import AxeBuilder from "@axe-core/playwright";
import { createHash, randomBytes } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";

const api = `http://localhost:${process.env.API_PORT ?? "31851"}`;
const callback = "https://finance.test/grocery/callback"; // FINANCE_APP_REDIRECT_URI in docker-compose.yml; intercepted here
const verifier = randomBytes(32).toString("base64url");
const authorizeUrl = `${api}/oauth/authorize?${new URLSearchParams({
  response_type: "code",
  client_id: "finance-app",
  redirect_uri: callback,
  code_challenge: createHash("sha256").update(verifier).digest("base64url"),
  code_challenge_method: "S256",
  state: "e2e",
  scope: "grocery:spending.read",
})}`;

const noViolations = async (page: Page) => {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag22aa"]).analyze();
  expect(results.violations, results.violations.map((v) => v.id).join(", ")).toEqual([]);
};

test.beforeEach(async ({ page, request }) => {
  await page.route("https://finance.test/**", (route) => route.fulfill({ contentType: "text/html", body: "<p>Finance app</p>" }));
  await page.goto("/login/");
  await expect(page.getByRole("button", { name: "Adicionar item" })).toBeVisible();
  // the one-per-household grant outlives list resets: start disconnected
  const headers = { Authorization: `Bearer ${await page.evaluate(() => localStorage.getItem("grocery_token"))}` };
  for (const c of await (await request.get(`${api}/api/mcp/connections`, { headers })).json())
    await request.delete(`${api}/api/mcp/connections/${c.id}`, { headers });
});

test("A finance app revoking its own token frees the household to connect again", async ({ page, request }) => {
  const post = (path: string, form: Record<string, string>) => request.post(`${api}/oauth/${path}`, { form: { client_id: "finance-app", ...form } });
  await page.goto(authorizeUrl);
  await page.getByRole("button", { name: "Confirmar" }).click();
  await page.waitForURL(`${callback}?**`);
  const code = new URL(page.url()).searchParams.get("code")!;
  const tokens = await (await post("token", { grant_type: "authorization_code", code, redirect_uri: callback, code_verifier: verifier })).json();

  expect((await post("revoke", { token: tokens.refresh_token })).status()).toBe(200);
  const refreshed = await post("token", { grant_type: "refresh_token", refresh_token: tokens.refresh_token });
  expect((await refreshed.json()).error).toBe("invalid_grant");

  await page.goto(authorizeUrl);
  await expect(page.getByRole("button", { name: "Confirmar" })).toBeVisible();
  await expect(page.getByText("Já conectado a outro workspace")).toHaveCount(0);
});

test("A finance app connects with a read-only grant, a second try is refused, and revoking disconnects it", async ({ page, request }) => {
  await page.goto(authorizeUrl);
  await expect(page.getByRole("img", { name: "App de finanças e Grocery" })).toBeVisible();
  await expect(page.getByText("o total gasto em mercado por mês", { exact: true })).toBeVisible();
  await noViolations(page);
  await page.getByRole("button", { name: "Confirmar" }).click();
  await page.waitForURL(`${callback}?**`);
  const code = new URL(page.url()).searchParams.get("code")!;
  const token = (data: Record<string, string>) => request.post(`${api}/oauth/token`, { form: { client_id: "finance-app", ...data } });
  const tokens = await (await token({ grant_type: "authorization_code", code, redirect_uri: callback, code_verifier: verifier })).json();
  expect(tokens.scope).toBe("grocery:spending.read");
  const bearer = { Authorization: `Bearer ${tokens.access_token}` };
  expect((await request.get(`${api}/api/list`, { headers: bearer })).status()).toBe(401);
  expect((await request.post(`${api}/mcp`, { headers: bearer, data: {} })).status()).toBe(401);

  await page.goto(authorizeUrl);
  await expect(page.getByText("Já conectado a outro workspace")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirmar" })).toHaveCount(0);
  await expect(page.getByText("Só leitura: total gasto em mercado por mês")).toBeVisible();
  await noViolations(page);
  await page.getByRole("button", { name: "Desconectar" }).click();
  await expect(page.getByRole("button", { name: "Confirmar" })).toBeVisible();
  const refreshed = await token({ grant_type: "refresh_token", refresh_token: tokens.refresh_token });
  expect(refreshed.status()).toBe(400);
  expect((await refreshed.json()).error).toBe("invalid_grant");

  await page.getByRole("button", { name: "Cancelar" }).click();
  await page.waitForURL(`${callback}?**`);
  expect(new URL(page.url()).searchParams.get("error")).toBe("access_denied");
});
