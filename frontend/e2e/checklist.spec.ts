import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const api = `http://localhost:${process.env.API_PORT ?? "31851"}`;

test.beforeEach(async ({ page, request }) => {
  await page.goto("/login/"); // dev sign-in mints a token and lands on the list
  await expect(page.getByRole("button", { name: "Adicionar item" })).toBeVisible();
  const token = await page.evaluate(() => localStorage.getItem("grocery_token"));
  const list = await (await request.get(`${api}/api/list`, { headers: { Authorization: `Bearer ${token}` } })).json();
  const ids = list.sections.flatMap((s: { items: { id: string }[] }) => s.items.map((i) => i.id));
  if (ids.length) await request.post(`${api}/api/items/remove`, { headers: { Authorization: `Bearer ${token}` }, data: { ids } });
  await page.reload();
});

test("shows the empty state, then a new extra goes into the cart", async ({ page }) => {
  await expect(page.getByText("Sua lista está vazia")).toBeVisible();
  await page.getByRole("button", { name: "Adicionar item" }).click();
  await page.getByLabel("Nome").fill("chiclete");
  await page.getByLabel(/Preço/).fill("0,50");
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(page.getByText("chiclete")).toBeVisible();
  await expect(page.getByText("R$ 0,50").first()).toBeVisible();
  await expect(page.getByText("1 de 1 itens marcados")).toBeVisible();
});

test("ticking updates the cart and the remaining count, and survives a reload", async ({ page }) => {
  await page.getByRole("button", { name: "Adicionar item" }).click();
  await page.getByLabel("Nome").fill("leite");
  await page.getByRole("button", { name: "Salvar" }).click();
  await page.getByRole("checkbox").first().uncheck({ force: true });
  await expect(page.getByRole("button", { name: /Ainda faltam/ })).toContainText("1");
  await page.getByRole("checkbox").first().check({ force: true });
  await expect(page.getByRole("button", { name: /Ainda faltam/ })).toContainText("0");
  await page.reload();
  await expect(page.getByRole("checkbox").first()).toBeChecked();
});

test("validation keeps the input and removal can be undone", async ({ page }) => {
  await page.getByRole("button", { name: "Adicionar item" }).click();
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Informe o nome" })).toBeVisible();
  await page.getByLabel("Nome").fill("pão");
  await page.getByRole("button", { name: "Salvar" }).click();
  await page.getByRole("button", { name: "Remover pão" }).click();
  await page.getByRole("button", { name: "Desfazer" }).click();
  await expect(page.getByText("pão")).toBeVisible();
});

test("main pages have no accessibility violations", async ({ page }) => {
  await page.getByRole("button", { name: "Adicionar item" }).click();
  await page.getByLabel("Nome").fill("café");
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(page.getByText("café")).toBeVisible();
  for (const path of ["/", "/connect/", "/signed-out/"]) {
    await page.goto(path);
    await expect(page.locator("main")).toBeVisible();
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze();
    expect(results.violations, `${path}: ${results.violations.map((v) => v.id).join(", ")}`).toEqual([]);
  }
});
