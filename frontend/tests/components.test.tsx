import { ClientIcon } from "@/components/client-icon";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Checklist } from "@/components/checklist";
import { Header, SyncPill } from "@/components/header";
import { ItemDialog } from "@/components/item-dialog";
import { ItemRow } from "@/components/item-row";
import { ListSkeleton } from "@/components/list-skeleton";
import { LoginPrompt } from "@/components/login-prompt";
import { RemainingDialog } from "@/components/remaining-dialog";
import { ServiceWorker } from "@/components/service-worker";
import { StaleBanner } from "@/components/stale-banner";
import { Suggestions } from "@/components/suggestions";
import { Summary } from "@/components/summary";
import { Toaster } from "@/components/toaster";
import { Button } from "@/components/ui/button";
import { api as realApi } from "@/lib/api";
import { Avatar } from "@/components/avatar";
import { isConfigured, logout } from "@/lib/auth";
import { syncStore, toast, toastStore } from "@/lib/store";
import type { Item } from "@/lib/types";
import { item, list } from "./helpers";

vi.mock("@/lib/api", () => ({ api: vi.fn() }));
vi.mock("@/lib/auth", () => ({ isConfigured: vi.fn(), logout: vi.fn(), getProfile: vi.fn().mockResolvedValue({ name: "Alex", picture: "https://x.example/p.png" }) }));
vi.mock("next-themes", () => ({ useTheme: () => ({ resolvedTheme: "light", setTheme: vi.fn() }) }));
vi.mock("@/components/ui/dropdown-menu", () => import("./menu-mock"));
vi.mock("next/image", () => ({ default: (p: any) => <img alt="" {...p} /> }));
vi.mock("next/link", () => ({ default: ({ href, children, ...p }: any) => <a href={href} {...p}>{children}</a> }));
const api = vi.mocked(realApi);

beforeEach(() => {
  vi.clearAllMocks();
  toastStore.set([]);
  syncStore.set({ state: "ok", signedIn: false });
});

describe("Summary", () => {
  it("shows totals, progress and the missing-price note (singular and plural)", () => {
    const l = list([item({ checked: true }), item({ id: "i2" })], { totals: { full_list: 1000, ticked_list: 500, ticked_extras: 50, in_cart: 550, missing_price: 1 } });
    const { rerender } = render(<Summary list={l} />);
    expect(screen.getByText(/1 de 2 itens marcados/)).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "1");
    expect(screen.getByText(/1 item sem preço fora/)).toBeInTheDocument();
    rerender(<Summary list={{ ...l, totals: { ...l.totals, missing_price: 3 } }} />);
    expect(screen.getByText(/3 itens sem preço fora/)).toBeInTheDocument();
    rerender(<Summary list={{ ...l, totals: { ...l.totals, missing_price: 0 } }} />);
    expect(screen.queryByText(/sem preço fora/)).toBeNull();
  });
});

describe("ItemRow", () => {
  const handlers = () => ({ onTick: vi.fn(), onEdit: vi.fn(), onRemove: vi.fn() });
  it("renders price variants and badges", () => {
    const h = handlers();
    const { rerender } = render(<ul><ItemRow item={item({ extra: true, isNew: true, checked: true })} {...h} /></ul>);
    expect(screen.getByText("extra")).toBeInTheDocument();
    expect(screen.getByText("novo")).toBeInTheDocument();
    for (const [props, text] of ([[{ effective_price: null }, /sem preço/], [{ price_source: "web", price_date: "2026-11-28" }, /\(web, 28\/11\)/], [{ price_approx: true }, /≈ R\$/], [{ price_range: [450, 550] }, /R\$.*5,50|–/], [{ price_stale: true }, /preço antigo/]] as [Partial<Item>, RegExp][])) {
      rerender(<ul><ItemRow item={item(props)} {...h} /></ul>);
      expect(screen.getByText(text)).toBeInTheDocument();
    }
  });
  it("ticks, edits and removes", async () => {
    const h = handlers();
    render(<ul><ItemRow item={item()} {...h} /></ul>);
    await userEvent.click(screen.getByRole("checkbox"));
    expect(h.onTick).toHaveBeenCalledWith(true);
    await userEvent.click(screen.getByRole("button", { name: "Editar leite" }));
    await userEvent.click(screen.getByRole("button", { name: "Remover leite" }));
    expect(h.onEdit).toHaveBeenCalled();
    expect(h.onRemove).toHaveBeenCalled();
  });
});

describe("ItemDialog", () => {
  it("validates name, quantity and price, keeping the input", async () => {
    const onSubmit = vi.fn();
    render(<ItemDialog open item={null} onClose={vi.fn()} onSubmit={onSubmit} />);
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Informe o nome");
    await userEvent.type(screen.getByLabelText("Nome"), "chiclete");
    await userEvent.clear(screen.getByLabelText("Quantidade"));
    await userEvent.type(screen.getByLabelText("Quantidade"), "0");
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("quantidade");
    await userEvent.clear(screen.getByLabelText("Quantidade"));
    await userEvent.type(screen.getByLabelText("Quantidade"), "2");
    await userEvent.type(screen.getByLabelText(/Preço/), "abc");
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Preço inválido");
    expect(screen.getByLabelText("Nome")).toHaveValue("chiclete");
    expect(onSubmit).not.toHaveBeenCalled();
  });
  it("submits an add and closes", async () => {
    const onSubmit = vi.fn();
    const onClose = vi.fn();
    render(<ItemDialog open item={null} onClose={onClose} onSubmit={onSubmit} />);
    await userEvent.type(screen.getByLabelText("Nome"), " chiclete ");
    await userEvent.type(screen.getByLabelText(/Preço/), "0,50");
    await userEvent.selectOptions(screen.getByLabelText("Unidade"), "kg");
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    expect(onSubmit).toHaveBeenCalledWith({ name: "chiclete", quantity: "1", unit: "kg", price: 50 });
    expect(onClose).toHaveBeenCalled();
  });
  it("prefills an edit and cancels", async () => {
    const onClose = vi.fn();
    render(<ItemDialog open item={item({ unit_price: 790, quantity: 1.5, unit: "kg" })} onClose={onClose} onSubmit={vi.fn()} />);
    expect(screen.getByLabelText("Nome")).toHaveValue("leite");
    expect(screen.getByLabelText("Quantidade")).toHaveValue("1,5");
    expect(screen.getByLabelText(/Preço/)).toHaveValue("7,90");
    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(onClose).toHaveBeenCalled();
    await userEvent.keyboard("{Escape}");
  });
  it("edit without a price leaves it empty", () => {
    render(<ItemDialog open item={item({ unit_price: null })} onClose={vi.fn()} onSubmit={vi.fn()} />);
    expect(screen.getByLabelText(/Preço/)).toHaveValue("");
  });
});

describe("RemainingDialog and Suggestions", () => {
  it("lists what is missing or says nothing is", async () => {
    const onClose = vi.fn();
    const { rerender } = render(<RemainingDialog open items={[item({ quantity: 2, unit: "L" })]} onClose={onClose} />);
    expect(screen.getByText(/2 L leite/)).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Fechar" })[1]);
    expect(onClose).toHaveBeenCalled();
    rerender(<RemainingDialog open items={[]} onClose={onClose} />);
    expect(screen.getByText(/Nada falta/)).toBeInTheDocument();
  });
  it("adds or dismisses a suggestion", async () => {
    const onAdd = vi.fn();
    const onDismiss = vi.fn();
    render(<Suggestions items={[{ product_id: "p", name: "café" }]} onAdd={onAdd} onDismiss={onDismiss} />);
    await userEvent.click(screen.getByRole("button", { name: "Adicionar" }));
    await userEvent.click(screen.getByRole("button", { name: "Dispensar" }));
    expect(onAdd).toHaveBeenCalled();
    expect(onDismiss).toHaveBeenCalled();
  });
});

describe("Checklist", () => {
  const props = () => ({ tick: vi.fn(), act: vi.fn(), remove: vi.fn(), conflicts: [] as never[], resolveConflict: vi.fn(), stale: null as null | "signedOut" | "offline" });
  it("shows the empty state", () => {
    render(<Checklist list={list([])} {...props()} />);
    expect(screen.getByText("Sua lista está vazia")).toBeInTheDocument();
  });
  it("ticks, removes, and opens the remaining list", async () => {
    const p = props();
    render(<Checklist list={list([item(), item({ id: "i2", name: "pão", checked: true })])} {...p} />);
    await userEvent.click(screen.getAllByRole("checkbox")[0]);
    expect(p.tick).toHaveBeenCalledWith(expect.objectContaining({ id: "i1" }), true);
    await userEvent.click(screen.getByRole("button", { name: "Remover pão" }));
    expect(p.remove).toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: /Ainda faltam/ }));
    expect(within(screen.getByRole("dialog")).getByText(/leite/)).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Fechar" })[1]);
    await userEvent.click(screen.getByRole("button", { name: "Adicionar item" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  it("adds an extra with a stable operation id and edits an item", async () => {
    const p = props();
    render(<Checklist list={list()} {...p} />);
    await userEvent.click(screen.getByRole("button", { name: "Adicionar item" }));
    await userEvent.type(screen.getByLabelText("Nome"), "chiclete");
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await p.act.mock.calls[0][0]();
    expect(api).toHaveBeenLastCalledWith("/api/items", { method: "POST", body: { operation_id: expect.any(String), items: [{ name: "chiclete", quantity: "1", unit: "un", unit_price: null, extra: true }] } });
    await userEvent.click(screen.getByRole("button", { name: "Editar leite" }));
    await userEvent.clear(screen.getByLabelText("Nome"));
    await userEvent.type(screen.getByLabelText("Nome"), "leite integral");
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await p.act.mock.calls[1][0]();
    expect(api).toHaveBeenLastCalledWith("/api/items", { method: "PATCH", body: { updates: [{ id: "i1", name: "leite integral", quantity: "1", unit: "un", unit_price: null }] } });
  });
  it("confirms and dismisses suggestions through the API", async () => {
    const p = props();
    render(<Checklist list={list([item()], { suggestions: [{ product_id: "p9", name: "café" }] })} {...p} />);
    await userEvent.click(screen.getByRole("button", { name: "Adicionar" }));
    await p.act.mock.calls[0][0]();
    expect(api).toHaveBeenLastCalledWith("/api/suggestions/p9/confirm", { method: "POST", body: { operation_id: expect.any(String) } });
    await userEvent.click(screen.getByRole("button", { name: "Dispensar" }));
    await p.act.mock.calls[1][0]();
    expect(api).toHaveBeenLastCalledWith("/api/suggestions/p9/dismiss", { method: "POST" });
  });
});

describe("StaleBanner", () => {
  it("labels a saved copy: signed out (with a way back in) or offline", () => {
    const { rerender, container } = render(<StaleBanner stale={null} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<StaleBanner stale="signedOut" />);
    expect(screen.getByRole("status")).toHaveTextContent("Sua sessão expirou");
    expect(screen.getByRole("link", { name: "Entrar" })).toHaveAttribute("href", "/login/");
    rerender(<StaleBanner stale="offline" />);
    expect(screen.getByRole("status")).toHaveTextContent("Sem conexão");
    expect(screen.queryByRole("link", { name: "Entrar" })).toBeNull();
  });
  it("shows above the checklist when its list is only a saved copy", () => {
    render(<Checklist list={list()} tick={vi.fn()} act={vi.fn()} remove={vi.fn()} conflicts={[]} resolveConflict={vi.fn()} stale="signedOut" />);
    expect(screen.getAllByRole("status")[0]).toHaveTextContent("última lista salva");
  });
});

describe("Header, toaster, login, skeleton, service worker", () => {
  it("SyncPill keeps its words for screen readers and always shows a failure's text", async () => {
    syncStore.set({ state: "ok", signedIn: false });
    const { rerender } = render(<SyncPill />);
    expect(screen.getByText("Salvo")).toHaveClass("sr-only", "sm:not-sr-only"); // icon only on small screens
    syncStore.set({ state: "bad", signedIn: false });
    rerender(<SyncPill />);
    expect(screen.getByText("Não salvo")).not.toHaveClass("sr-only");
  });
  it("SyncPill shows each state and a retry", async () => {
    const retry = vi.fn();
    const { rerender } = render(<SyncPill />);
    expect(screen.getByRole("status")).toHaveTextContent("Salvo");
    for (const state of ["saving", "offline"] as const) {
      syncStore.set({ state, signedIn: false });
      rerender(<SyncPill />);
    }
    syncStore.set({ state: "bad", signedIn: false, retry });
    rerender(<SyncPill />);
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(retry).toHaveBeenCalled();
    syncStore.set({ state: "bad", signedIn: false, label: "Sessão expirada" });
    rerender(<SyncPill />);
    expect(screen.getByText("Sessão expirada")).toBeInTheDocument();
  });
  it("Header shows the account menu only when signed in, and signs out from it", async () => {
    const { rerender } = render(<Header />);
    expect(screen.queryByRole("button", { name: /Conta/ })).toBeNull();
    syncStore.set({ state: "ok", signedIn: true });
    rerender(<Header />);
    const account = await screen.findByRole("button", { name: "Conta de Alex" });
    expect(account.querySelector("img")).toHaveAttribute("src", "https://x.example/p.png");
    expect(screen.getByRole("menuitem", { name: /Fechar compra/ })).toHaveAttribute("href", "/trip/");
    expect(screen.getByRole("menuitem", { name: /Gastos/ })).toHaveAttribute("href", "/spending/");
    expect(screen.queryByRole("menuitem", { name: /Sair/ })).toBeNull(); // signing out is its own button beside the menu
    expect(within(account.closest("div")!).getByText("Alex")).toBeInTheDocument(); // photo and name form one group
    await userEvent.click(screen.getByRole("button", { name: "Sair" }));
    expect(logout).toHaveBeenCalled();
  });
  it("Avatar falls back to a glyph when there is no photo or it breaks", () => {
    const { container, rerender } = render(<Avatar />);
    expect(container.querySelector("img")).toBeNull();
    rerender(<Avatar picture="https://x.example/p.png" size={40} />);
    fireEvent.error(container.querySelector("img")!);
    expect(container.querySelector("img")).toBeNull();
  });
  it("Toaster runs and dismisses actions", async () => {
    const act = vi.fn();
    render(<Toaster />);
    toast("removido", "Desfazer", act);
    toast("só texto");
    await userEvent.click(await screen.findByRole("button", { name: "Desfazer" }));
    expect(act).toHaveBeenCalled();
    expect(screen.queryByText("removido")).toBeNull();
  });
  it("LoginPrompt reflects configuration", async () => {
    vi.mocked(isConfigured).mockResolvedValue(true);
    const { unmount } = render(<LoginPrompt />);
    expect(await screen.findByRole("link", { name: "Entrar" })).toHaveAttribute("href", "/login/");
    unmount();
    vi.mocked(isConfigured).mockResolvedValue(false);
    render(<LoginPrompt />);
    await waitFor(() => expect(screen.queryByRole("link")).toBeNull());
    expect(screen.getByText(/ainda não está configurado/)).toBeInTheDocument();
  });
  it("ListSkeleton is a busy status", () => {
    render(<ListSkeleton />);
    expect(screen.getByRole("status")).toHaveAttribute("aria-busy");
  });
  it("ServiceWorker registers in production only, and survives failures", async () => {
    const register = vi.fn().mockResolvedValue({});
    Object.defineProperty(navigator, "serviceWorker", { value: { register }, configurable: true });
    render(<ServiceWorker />);
    expect(register).not.toHaveBeenCalled();
    vi.stubEnv("NODE_ENV", "production");
    render(<ServiceWorker />);
    expect(register).toHaveBeenCalledWith("/sw.js");
    register.mockRejectedValueOnce(new Error("x"));
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    render(<ServiceWorker />);
    await waitFor(() => expect(warn).toHaveBeenCalled());
    Object.defineProperty(navigator, "serviceWorker", { value: undefined, configurable: true });
    render(<ServiceWorker />);
    vi.unstubAllEnvs();
  });
  it("Button renders as a child element", () => {
    render(<Button asChild><a href="/x">go</a></Button>);
    expect(screen.getByRole("link", { name: "go" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link"));
  });
});

describe("ClientIcon", () => {
  it("draws a brand mark for Claude, ChatGPT and Gemini and a generic icon for anything else", () => {
    const paths = ["Claude", "ChatGPT", "Gemini CLI"].map((n) => {
      const { container, unmount } = render(<ClientIcon name={n} />);
      const d = container.querySelector("path")?.getAttribute("d");
      unmount();
      return d;
    });
    expect(new Set(paths).size).toBe(3);
    const { container } = render(<ClientIcon name="Mistral Le Chat" />);
    expect(container.querySelector("svg")).toHaveClass("lucide-bot");
  });
});
