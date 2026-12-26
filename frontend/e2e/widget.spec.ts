import { expect, test } from "@playwright/test";

// The checklist Claude draws with its own visuals (show_list): ticking and adding are local, "Salvar" sends one message
// through sendPrompt, and Claude applies it with set_checked / add_items. Here a stub plays Claude's sandbox and the test
// plays Claude by applying the message through the same tools.
const api = `http://localhost:${process.env.API_PORT ?? "31851"}`;
const tool = (request: import("@playwright/test").APIRequestContext, name: string, data: object) => request.post(`${api}/dev/tools/${name}`, { data });

test.beforeEach(async ({ request }) => {
  await tool(request, "reset_household", { confirm: "APAGAR TUDO" });
  await tool(request, "add_items", {
    operation_id: "w",
    items: [
      { name: "tomate", section: "hortifruti", unit: "kg", unit_price: 790 },
      { name: "café", section: "mercearia", unit: "pacote", unit_price: 1590 },
      { name: "detergente", section: "limpeza" },
    ],
  });
});

const prompt = (page: import("@playwright/test").Page) => page.evaluate(() => (window as unknown as { lastPrompt?: string }).lastPrompt);

test("renders like the mockup and the totals follow the ticks", async ({ page }) => {
  await page.goto(`${api}/dev/widget`);
  await expect(page.getByText("Lista de compras", { exact: true })).toBeVisible();
  await expect(page.getByText("0 de 3")).toBeVisible();
  await expect(page.getByText("sem preço").first()).toBeVisible();
  await expect(page.getByText(/1 item sem preço fora dos totais/)).toBeVisible();
  await page.getByRole("checkbox", { name: /Tomate/ }).click();
  await expect(page.getByText("1 de 3")).toBeVisible();
  await expect(page.getByText(/No carrinho\s+R\$\s7,90/)).toBeVisible();
  await expect(page.getByText(/Estimado\s+R\$\s23,80/)).toBeVisible();
  await page.getByRole("checkbox", { name: /Tomate/ }).click(); // untick again
  await expect(page.getByText("0 de 3")).toBeVisible();
  await expect(page.getByRole("button", { name: "Salvar alterações" })).toBeDisabled(); // nothing changed
});

test("saving sends one message that Claude can apply with set_checked and add_items", async ({ page, request }) => {
  await page.goto(`${api}/dev/widget`);
  await page.getByRole("checkbox", { name: /Café/ }).click();
  await page.getByRole("button", { name: "Adicionar item" }).click();
  await page.getByRole("button", { name: "Incluir na lista" }).click();
  await expect(page.getByRole("alert")).toHaveText("Informe o nome do item.");
  await page.getByLabel("Nome do item").fill("chiclete");
  await page.getByLabel(/Preço em reais/).fill("1,50");
  await page.getByLabel(/Já coloquei no carrinho/).check();
  await page.getByRole("button", { name: "Incluir na lista" }).click();
  await expect(page.getByText("chiclete").first()).toBeVisible();
  await expect(page.getByText("novo", { exact: true })).toBeVisible();
  await expect(page.getByText(/No carrinho\s+R\$\s17,40/)).toBeVisible(); // café 15,90 + the extra 1,50
  expect(await prompt(page)).toBeUndefined(); // nothing is sent until "Salvar"
  await page.getByRole("button", { name: "Salvar alterações" }).click();
  await expect(page.getByRole("button", { name: "Enviado" })).toBeDisabled();
  const sent = (await prompt(page))!;
  expect(sent).toContain("Salvar minhas alterações na lista de compras.");
  expect(sent).toContain("Marquei: café.");
  expect(sent).toContain("Adicionar: chiclete (1 un, R$ 1,50, já no carrinho).");
  const dados = JSON.parse(sent.slice(sent.indexOf("dados: ") + 7));
  expect(Object.values(dados.check)).toEqual([true]);
  expect(dados.add).toEqual([{ name: "chiclete", quantity: 1, unit: "un", extra: true, unit_price: 150 }]);
  // what Claude does with it:
  await tool(request, "set_checked", { changes: Object.entries(dados.check).map(([id, checked]) => ({ id, checked })) });
  await tool(request, "add_items", { operation_id: "from-widget", items: dados.add });
  const list = (await (await tool(request, "get_list", {})).json()).structuredContent;
  expect(list.totals.in_cart).toBe(1590 + 150);
  type Row = { name: string; checked: boolean };
  const ticked = (list.sections as { items: Row[] }[]).flatMap((s) => s.items).filter((i: Row) => i.checked).map((i: Row) => i.name);
  expect(ticked.sort()).toEqual(["café", "chiclete"]);
});

test("unticking and adding without a price or cart flag are reported correctly", async ({ page, request }) => {
  await tool(request, "set_checked", { changes: [{ id: (await (await tool(request, "get_list", {})).json()).structuredContent.sections[0].items[0].id, checked: true }] });
  await page.goto(`${api}/dev/widget`);
  await page.getByRole("checkbox", { name: /Tomate/ }).click(); // ticked on the server, now unticked
  await page.getByRole("button", { name: "Adicionar item" }).click();
  await page.getByLabel("Nome do item").fill("ovos");
  await page.getByLabel("Quantidade").fill("12");
  await page.getByRole("button", { name: "Incluir na lista" }).click();
  await page.getByRole("button", { name: "Salvar alterações" }).click();
  const sent = (await prompt(page))!;
  expect(sent).toContain("Desmarquei: tomate.");
  expect(sent).toContain("Adicionar: ovos (12 un).");
  const dados = JSON.parse(sent.slice(sent.indexOf("dados: ") + 7));
  expect(Object.values(dados.check)).toEqual([false]);
  expect(dados.add).toEqual([{ name: "ovos", quantity: 12, unit: "un", extra: false }]);
});

test("without sendPrompt the widget shows the message to copy instead of failing", async ({ page }) => {
  await page.goto(`${api}/dev/widget?nosend=true`);
  await page.getByRole("checkbox", { name: /Tomate/ }).click();
  await page.getByRole("button", { name: "Salvar alterações" }).click();
  await expect(page.getByText(/Copie e envie esta mensagem/)).toBeVisible();
  await expect(page.locator("#gmanual")).toContainText("Marquei: tomate.");
});

for (const dark of [false, true]) {
  test(`the text stays readable in ${dark ? "dark" : "light"} mode`, async ({ page }) => {
    await page.goto(`${api}/dev/widget${dark ? "?dark=true" : ""}`);
    await expect(page.getByText("Tomate")).toBeVisible();
    const [fg, bg] = await page.locator(".gl .n").first().evaluate((el) => [getComputedStyle(el).color, getComputedStyle(el.closest(".gl")!).backgroundColor]);
    const lum = (rgb: string) => {
      const [r, g, b] = rgb.match(/[\d.]+/g)!.slice(0, 3).map((v) => {
        const c = Number(v) / 255;
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const [hi, lo] = [lum(fg), lum(bg)].sort((a, b) => b - a);
    expect((hi + 0.05) / (lo + 0.05)).toBeGreaterThan(4.5);
  });
}
