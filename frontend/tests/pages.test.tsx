import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Connect from "@/app/connect/page";
import Login from "@/app/login/page";
import Home from "@/app/page";
import SignedOut from "@/app/signed-out/page";
import { api as realApi, ApiError } from "@/lib/api";
import { finishLogin, login, returnAfterLogin } from "@/lib/auth";
import { item, list } from "./helpers";

const g = vi.hoisted(() => ({ value: {} as any }));
vi.mock("@/hooks/useGrocery", () => ({ useGrocery: () => g.value }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: vi.fn() }));
vi.mock("@/lib/auth", () => ({ finishLogin: vi.fn(), login: vi.fn(), returnAfterLogin: vi.fn(), isConfigured: vi.fn().mockResolvedValue(true) }));
vi.mock("next-themes", () => ({ useTheme: () => ({ resolvedTheme: "dark", setTheme: vi.fn() }) }));
vi.mock("next/link", () => ({ default: ({ href, children }: any) => <a href={href}>{children}</a> }));
const api = vi.mocked(realApi);

const loc = (search: string) => {
  const replace = vi.fn();
  vi.stubGlobal("location", { search, pathname: "/connect/", href: `http://localhost/connect/${search}`, replace }); // href: next/image resolves against it
  return replace;
};

beforeEach(() => vi.clearAllMocks());

describe("Home", () => {
  const base = { tick: vi.fn(), act: vi.fn(), remove: vi.fn(), reload: vi.fn(), conflicts: [], resolveConflict: vi.fn(), stale: null };
  it("renders each status", async () => {
    g.value = { ...base, status: "login", list: null };
    const { rerender } = render(<Home />);
    expect(await screen.findByText(/Lista de compras da casa/)).toBeInTheDocument();
    g.value = { ...base, status: "error", list: null };
    rerender(<Home />);
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(base.reload).toHaveBeenCalled();
    g.value = { ...base, status: "loading", list: null };
    rerender(<Home />);
    expect(screen.getByRole("status")).toHaveAttribute("aria-busy");
    g.value = { ...base, status: "ready", list: list([item()]) };
    rerender(<Home />);
    expect(screen.getByText("leite")).toBeInTheDocument();
  });
});

describe("Login and SignedOut", () => {
  it("shows progress, then an error with retry", async () => {
    vi.mocked(finishLogin).mockResolvedValueOnce("Nope");
    render(<Login />);
    expect(await screen.findByText("Nope")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(login).toHaveBeenCalled();
  });
  it("shows the spinner while signing in and survives failures", async () => {
    vi.mocked(finishLogin).mockReturnValueOnce(new Promise(() => {}));
    const { unmount } = render(<Login />);
    expect(screen.getByText(/Entrando…/)).toBeInTheDocument();
    unmount();
    vi.mocked(finishLogin).mockRejectedValueOnce(new Error("boom"));
    render(<Login />);
    expect(await screen.findByText(/boom/)).toBeInTheDocument();
  });
  it("signed-out offers to sign in again", () => {
    render(<SignedOut />);
    expect(screen.getByRole("link", { name: "Entrar de novo" })).toHaveAttribute("href", "/login/");
  });
});

describe("Connect", () => {
  it("approves a connection request and lists connections", async () => {
    const replace = loc("?p=abc");
    api.mockImplementation(async (path: string) => {
      if (path === "/api/mcp/pending/abc") return { client_name: "Claude" } as never;
      if (path === "/api/mcp/connections") return [{ id: "g1", name: "Claude" }] as never;
      if (path === "/api/mcp/consent") return { redirect_url: "https://claude.ai/cb?code=1" } as never;
      return undefined as never;
    });
    render(<Connect />);
    expect(await screen.findByText(/quer ler e alterar/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Permitir" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("https://claude.ai/cb?code=1"));
    expect(api).toHaveBeenCalledWith("/api/mcp/consent", { method: "POST", body: { pending_id: "abc", approve: true } });
  });
  it("denies, and disconnects a connection", async () => {
    loc("?p=abc");
    let rows = [{ id: "g1", name: "Claude app" }];
    api.mockImplementation(async (path: string) => {
      if (path === "/api/mcp/pending/abc") return { client_name: "Claude" } as never;
      if (path === "/api/mcp/connections") return rows as never;
      if (path === "/api/mcp/connections/g1") rows = [];
      return { redirect_url: "https://x" } as never;
    });
    render(<Connect />);
    await userEvent.click(await screen.findByRole("button", { name: "Negar" }));
    expect(api).toHaveBeenCalledWith("/api/mcp/consent", { method: "POST", body: { pending_id: "abc", approve: false } });
    await userEvent.click(await screen.findByRole("button", { name: "Desconectar" }));
    await waitFor(() => expect(screen.getByText("Nenhuma conexão ainda.")).toBeInTheDocument());
  });
  it("without a request it only lists connections", async () => {
    loc("");
    api.mockResolvedValue([] as never);
    render(<Connect />);
    expect(await screen.findByText("Nenhuma conexão ainda.")).toBeInTheDocument();
  });
  it("shows an error for an invalid request and a failed decision", async () => {
    loc("?p=bad");
    api.mockRejectedValue(new ApiError(404));
    const { unmount } = render(<Connect />);
    expect(await screen.findByText("Pedido inválido ou expirado")).toBeInTheDocument();
    unmount();
    loc("?p=abc");
    api.mockImplementation(async (path: string) => {
      if (path === "/api/mcp/pending/abc") return { client_name: "Claude" } as never;
      if (path === "/api/mcp/connections") return [] as never;
      throw new ApiError(400);
    });
    render(<Connect />);
    await userEvent.click(await screen.findByRole("button", { name: "Permitir" }));
    expect(await screen.findByText("Pedido inválido ou expirado")).toBeInTheDocument();
  });
  const spending = (over: object = {}) => ({ client_name: "App de finanças", scope: "grocery:spending.read", already_connected: false, ...over });

  it("shows the finance app beside Grocery, says what is shared and confirms", async () => {
    const replace = loc("?p=abc");
    api.mockImplementation(async (path: string) => {
      if (path === "/api/mcp/pending/abc") return spending() as never;
      if (path === "/api/mcp/connections") return [] as never;
      return { redirect_url: "https://api.finance.test/cb?code=1" } as never;
    });
    render(<Connect />);
    expect(await screen.findByRole("img", { name: "App de finanças e Grocery" })).toBeInTheDocument();
    expect(screen.getByText("o total gasto em mercado por mês")).toBeInTheDocument();
    expect(screen.queryByText(/quer ler e alterar/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancelar" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Confirmar" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("https://api.finance.test/cb?code=1"));
  });
  it("says the household is already connected, until that connection is removed", async () => {
    loc("?p=abc");
    let taken = true;
    api.mockImplementation(async (path: string) => {
      if (path === "/api/mcp/pending/abc") return spending({ already_connected: taken }) as never;
      if (path === "/api/mcp/connections") return (taken ? [{ id: "g1", name: "App de finanças", scope: "grocery:spending.read" }] : []) as never;
      if (path === "/api/mcp/connections/g1") taken = false;
      return undefined as never;
    });
    render(<Connect />);
    expect(await screen.findByText("Já conectado a outro workspace")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirmar" })).not.toBeInTheDocument();
    expect(screen.getByText("Só leitura: total gasto em mercado por mês")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Desconectar" }));
    expect(await screen.findByRole("button", { name: "Confirmar" })).toBeInTheDocument();
  });
  it("switches to already connected when someone else got there first, and reports a failed disconnect", async () => {
    loc("?p=abc");
    let taken = false;
    api.mockImplementation(async (path: string) => {
      if (path === "/api/mcp/pending/abc") return spending({ already_connected: taken }) as never;
      if (path === "/api/mcp/connections") return (taken ? [{ id: "g1", name: "App de finanças", scope: "grocery:spending.read" }] : []) as never;
      if (path === "/api/mcp/consent") {
        taken = true;
        throw new ApiError(409);
      }
      throw new ApiError(500);
    });
    render(<Connect />);
    await userEvent.click(await screen.findByRole("button", { name: "Confirmar" }));
    expect(await screen.findByText("Já conectado a outro workspace")).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Desconectar" }));
    expect(await screen.findByText("Pedido inválido ou expirado")).toBeInTheDocument();
  });
  it("sends a signed-out visitor to sign in and back", async () => {
    const replace = loc("?p=abc");
    api.mockRejectedValue(new ApiError(401));
    render(<Connect />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login/"));
    expect(returnAfterLogin).toHaveBeenCalledWith("/connect/?p=abc");
  });
});

describe("static prerender", () => {
  it("Connect renders without a request id on the server", async () => {
    const { renderToString } = await import("react-dom/server");
    vi.stubGlobal("location", { search: "?p=x", pathname: "/connect/", replace: vi.fn() });
    expect(renderToString(<Connect />)).toContain("Conectar um app de IA");
  });
});

describe("theme toggle on the server", () => {
  it("renders the neutral state before mounting", async () => {
    const { renderToString } = await import("react-dom/server");
    const { ThemeToggle } = await import("@/components/theme-toggle");
    expect(renderToString(<ThemeToggle />)).toContain("Mudar para o tema escuro");
  });
});
