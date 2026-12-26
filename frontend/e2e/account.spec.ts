import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const api = `http://localhost:${process.env.API_PORT ?? "31851"}`;

test.beforeEach(async ({ page, request }) => {
  await request.post(`${api}/dev/tools/reset_household`, { data: { confirm: "APAGAR TUDO" } });
  await page.goto("/login/");
  await expect(page.getByRole("button", { name: "Adicionar item" })).toBeVisible();
});

const openMenu = async (page: import("@playwright/test").Page, item: RegExp) => {
  await page.getByRole("button", { name: /^Conta/ }).click();
  await page.getByRole("menuitem", { name: item }).click();
};

test("the account menu shares the household with an invite code", async ({ page }) => {
  await openMenu(page, /Convidar para a casa/);
  const code = page.getByLabel("Código de convite");
  await expect(code).not.toHaveText("…");
  await expect(page.getByText(/Hoje 1 pessoa/)).toBeVisible();
  await expect((await code.textContent())!.length).toBeGreaterThan(6);
});

test("section order can be changed and sticks", async ({ page, request }) => {
  await request.post(`${api}/dev/tools/add_items`, { data: { operation_id: "o", items: [{ name: "tomate", section: "hortifruti" }, { name: "sabão", section: "limpeza" }] } });
  await page.reload();
  await openMenu(page, /Ordem das seções/);
  for (let i = 0; i < 3; i++) await page.getByRole("button", { name: "Subir limpeza", exact: true }).click(); // limpeza starts fourth
  await expect(page.getByRole("button", { name: "Subir limpeza", exact: true })).toBeDisabled(); // now first
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(page.getByRole("heading", { level: 2 }).first()).toHaveText("limpeza");
});

test("finish a trip without a receipt, answer 'Esqueceu algo?', then see it in spending", async ({ page, request }) => {
  await request.post(`${api}/dev/tools/add_items`, { data: { operation_id: "o2", items: [{ name: "pão", unit_price: 500 }] } });
  await page.reload();
  await page.getByRole("checkbox").first().check({ force: true });
  await openMenu(page, /Fechar compra/);
  await expect(page.getByRole("heading", { name: "Fechar compra" })).toBeVisible();
  await page.getByLabel(/Total pago/).fill("5,00");
  await page.getByRole("button", { name: "Fechar sem nota" }).click();
  await expect(page.getByRole("heading", { name: "Compra fechada" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Como pagou? Débito/Pix ou crédito?" })).toBeVisible();
  expect((await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze()).violations).toEqual([]);
  await page.getByLabel(/Parte no crédito/).fill("2,00");
  await page.getByRole("button", { name: "Salvar divisão" }).click();
  await expect(page.getByText(/Pagamento salvo/)).toBeVisible();
  await page.getByLabel(/Um item por linha/).fill("sal");
  await page.getByRole("button", { name: "Adicionar à lista" }).click();
  await expect(page.getByRole("heading", { name: "Pronto" })).toBeVisible();
  await page.getByRole("link", { name: "Voltar para a lista" }).click();
  await expect(page.getByText("sal").first()).toBeVisible(); // what was forgotten went onto the list
  await openMenu(page, /Gastos/);
  await expect(page.getByText("1 compra(s)")).toBeVisible();
  await expect(page.getByText(/R\$\s2,00 no crédito · esqueceu: sal/)).toBeVisible();
  await page.getByRole("button", { name: /Apagar compra/ }).click();
  await page.getByRole("button", { name: "Apagar", exact: true }).click();
  await expect(page.getByText("Nenhuma compra fechada ainda.")).toBeVisible();
});

test("an unticked item on the receipt can be answered 'Não comprei' and the trip closes", async ({ page, request }) => {
  const tool = (name: string, data: object) => request.post(`${api}/dev/tools/${name}`, { data });
  const added = await (await tool("add_items", { operation_id: "nb", items: [{ name: "pão", unit_price: 100 }, { name: "leite", unit_price: 500 }] })).json();
  const [pao, leite] = added.structuredContent.result.map((i: { id: string }) => i.id);
  await tool("set_checked", { changes: [{ id: pao, checked: true }] });
  await tool("submit_receipt_lines", { key: "e2e-receipt", total: 600, lines: [
    { description: "PAO", quantity: "1", unit: "UN", unit_price: 100, total: 100 },
    { description: "LEITE", quantity: "1", unit: "UN", unit_price: 500, total: 500 },
  ] });
  await tool("review_receipt", { receipt_key: "e2e-receipt", alias_map: { PAO: "pão", LEITE: "leite" } });
  await page.goto("/trip/");
  await page.getByRole("button", { name: "Usar esta nota" }).click();
  await page.getByRole("button", { name: "Continuar" }).click();
  await expect(page.getByRole("heading", { name: "A nota não bate com a lista" })).toBeVisible();
  await page.getByLabel("Não comprei").check();
  await page.getByRole("button", { name: "Continuar" }).click();
  await expect(page.getByRole("heading", { name: "O que sobrou na lista?" })).toBeVisible(); // not asked about leite again
  await page.getByRole("button", { name: "Manter todos" }).click();
  await expect(page.getByRole("heading", { name: "Compra fechada" })).toBeVisible();
  await expect(page.getByText(/R\$\s6,00/)).toBeVisible();
  void leite;
});

test("trip and spending pages have no accessibility violations", async ({ page }) => {
  for (const path of ["/trip/", "/spending/"]) {
    await page.goto(path);
    await expect(page.locator("main h2").first()).toBeVisible();
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze();
    expect(results.violations, `${path}: ${results.violations.map((v) => v.id).join(", ")}`).toEqual([]);
  }
});
