import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// The in-chat checklist (MCP App) inside the local dev host, which runs the real MCP tools as the dev user.
const api = `http://localhost:${process.env.API_PORT ?? "31851"}`;
const tool = (request: import("@playwright/test").APIRequestContext, name: string, data: object) => request.post(`${api}/dev/tools/${name}`, { data });

test.beforeEach(async ({ page, request }) => {
  await tool(request, "reset_household", { confirm: "APAGAR TUDO" });
  await tool(request, "add_items", {
    operation_id: "e2e",
    items: [
      { name: "tomate", section: "hortifruti", unit: "kg", unit_price: 790 },
      { name: "café", section: "mercearia", unit: "pacote", unit_price: 1590 },
    ],
  });
  await page.goto(`${api}/dev/host`);
});

test("renders the list, ticks an item and adds an extra without leaving the chat", async ({ page }) => {
  const app = page.frameLocator("#f");
  await expect(app.getByText("tomate").first()).toBeVisible();
  await expect(app.getByText("0 de 2")).toBeVisible();
  await app.getByRole("checkbox").first().check({ force: true });
  await expect(app.getByText("1 de 2")).toBeVisible();
  await expect(app.getByRole("status")).toContainText("Salvo");
  await app.getByRole("button", { name: "Adicionar item" }).click();
  await app.getByLabel("Nome").fill("chiclete");
  await app.getByLabel(/Preço/).fill("1,50");
  await app.getByRole("button", { name: "Salvar" }).click();
  await expect(app.getByText("chiclete").first()).toBeVisible();
  await expect(app.getByText("extra", { exact: true })).toBeVisible();
  await expect(app.getByText("novo", { exact: true })).toHaveCount(0); // my own item is not "novo"
});

test("validation, edit and removal with undo", async ({ page }) => {
  const app = page.frameLocator("#f");
  await app.getByRole("button", { name: "Adicionar item" }).click();
  await app.getByRole("button", { name: "Salvar" }).click();
  await expect(app.getByText("Informe o nome do item.")).toBeVisible();
  await app.getByRole("button", { name: "Cancelar" }).click();
  await app.getByRole("button", { name: "Editar café" }).click();
  await app.getByLabel("Quantidade").fill("3");
  await app.getByRole("button", { name: "Salvar" }).click();
  await expect(app.getByText(/3 pacote/).first()).toBeVisible();
  await app.getByRole("button", { name: "Remover tomate" }).click();
  await expect(app.getByText("tomate removido")).toBeVisible();
  await app.getByRole("button", { name: "Desfazer" }).click();
  await expect(app.getByText("tomate").first()).toBeVisible();
});

test("the embedded app has no accessibility violations", async ({ page }) => {
  await expect(page.frameLocator("#f").getByText("tomate").first()).toBeVisible();
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze();
  expect(results.violations, results.violations.map((v) => v.id).join(", ")).toEqual([]);
});

test("a tick on an item that changed elsewhere warns instead of saying saved", async ({ page, request }) => {
  // Frozen timers, then released after the warning: nothing the card scheduled at startup may overwrite it later.
  await page.clock.install({ time: 0 });
  await page.clock.pauseAt(1000);
  await page.reload();
  const app = page.frameLocator("#f");
  await expect(app.getByText("tomate").first()).toBeVisible();
  const list = await (await tool(request, "get_list", {})).json();
  const id = list.structuredContent.sections[0].items[0].id;
  await tool(request, "update_items", { updates: [{ id, quantity: 4 }] }); // changed in another place
  await app.getByRole("checkbox").first().check({ force: true });
  await expect(app.getByRole("status")).toContainText("Item mudou");
  await expect(app.getByText(/mudou em outro lugar/)).toBeVisible();
  await expect(app.getByText(/4 kg/).first()).toBeVisible(); // the card shows the real state again
  await page.clock.runFor(2000);
  await expect(app.getByRole("status")).toContainText("Item mudou");
});

test("adding two different items in a row never drops one", async ({ page }) => {
  const app = page.frameLocator("#f");
  for (const name of ["alho", "cebola"]) {
    await app.getByRole("button", { name: "Adicionar item" }).click();
    await app.getByLabel("Nome").fill(name);
    await app.getByRole("button", { name: "Salvar" }).click();
    await expect(app.getByText(name).first()).toBeVisible();
  }
  await expect(app.getByText("alho").first()).toBeVisible();
});

test("closing the trip is started from the card by asking Claude", async ({ page }) => {
  const app = page.frameLocator("#f");
  await app.getByRole("checkbox").first().check({ force: true });
  await app.getByRole("button", { name: "Fechar compra" }).click();
  await expect(app.getByText("Pedi ao Claude para fechar a compra.")).toBeVisible();
  const sent = await page.evaluate(() => (window as unknown as { lastUiMessage: { content: { text: string } } }).lastUiMessage.content.text);
  expect(sent).toContain("fechar a compra");
});

// Regression: text must stay readable against the card in both themes, with and without Claude's color variables.
const luminance = (rgb: string) => {
  const [r, g, b] = rgb.match(/[\d.]+/g)!.slice(0, 3).map((v) => {
    const c = Number(v) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

for (const scheme of ["dark", "light"] as const) {
  for (const vars of [true, false]) {
    test(`the card is readable in ${scheme} mode ${vars ? "with" : "without"} the host's color variables`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto(`${api}/dev/host${vars ? "" : "?novars"}`);
      const app = page.frameLocator("#f");
      await expect(app.getByText("tomate").first()).toBeVisible();
      const colors = await app.locator("body").evaluate(() => {
        const card = document.querySelector(".card")!;
        const rgb = (el: Element, p: "color" | "backgroundColor") => getComputedStyle(el)[p];
        return {
          name: rgb(document.querySelector(".nm")!, "color"),
          muted: rgb(document.querySelector(".pr")!, "color"),
          surface: rgb(card, "backgroundColor"),
        };
      });
      expect(colors.surface).not.toBe("rgba(0, 0, 0, 0)"); // the card has a surface of its own
      expect(contrast(colors.name, colors.surface)).toBeGreaterThan(4.5);
      expect(contrast(colors.muted, colors.surface)).toBeGreaterThan(3);
    });
  }
}
