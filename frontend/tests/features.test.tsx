import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { clear } from "idb-keyval";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AccountMenu } from "@/components/account-menu";
import { ConflictDialog } from "@/components/conflict-dialog";
import { QrScanner, scannerAvailable } from "@/components/qr-scanner";
import { Spending } from "@/components/spending";
import { api as realApi, ApiError } from "@/lib/api";
import { ReceiptSync } from "@/components/receipt-sync";
import { flushPending, loadPending, savePending } from "@/lib/pending";
import { syncStore, toastStore } from "@/lib/store";
import type { Conflict } from "@/lib/types";
import { item, list } from "./helpers";

vi.mock("@/components/ui/dropdown-menu", () => import("./menu-mock"));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: vi.fn() }));
vi.mock("@/lib/auth", () => ({ getProfile: vi.fn().mockResolvedValue({ name: "Alex", picture: "" }), logout: vi.fn() }));
vi.mock("next/link", () => ({ default: ({ href, children, ...p }: any) => <a href={href} {...p}>{children}</a> }));
const api = vi.mocked(realApi);

beforeEach(async () => {
  await clear();
  vi.clearAllMocks();
  toastStore.set([]);
  syncStore.set({ state: "ok", signedIn: true });
});

describe("AccountMenu dialogs", () => {
  const open = async (item: RegExp) => {
    render(<AccountMenu />);
    await userEvent.click(await screen.findByRole("menuitem", { name: item }));
  };

  it("links to the connected apps page", async () => {
    render(<AccountMenu />);
    expect(await screen.findByRole("menuitem", { name: /Apps conectados/ })).toHaveAttribute("href", "/connect/");
  });

  it("shows an invite code and copies it", async () => {
    api.mockImplementation(async (path: string) => (path === "/api/household/invite" ? { code: "ABC123" } : { members: 2 }) as never);
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await open(/Convidar/);
    expect(await screen.findByLabelText("Código de convite")).toHaveTextContent("ABC123");
    expect(screen.getByText(/Hoje 2 pessoa/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Copiar código" }));
    expect(writeText).toHaveBeenCalledWith("ABC123");
    await waitFor(() => expect(toastStore.get()[0].text).toBe("Código copiado"));
    await userEvent.click(screen.getByRole("button", { name: "Fechar" }));
  });

  it("reports an invite that could not be created", async () => {
    api.mockImplementation(async (path: string) => {
      if (path === "/api/household/invite") throw new Error("sem rede");
      throw new Error("x");
    });
    await open(/Convidar/);
    expect(await screen.findByRole("alert")).toHaveTextContent("sem rede");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    api.mockRejectedValue("texto");
    await userEvent.click(screen.getByRole("menuitem", { name: /Convidar/ }));
    expect(await screen.findByText("Erro")).toBeInTheDocument();
  });

  it("joins another household and reloads, with clear errors", async () => {
    const reload = vi.fn();
    vi.stubGlobal("location", { reload });
    api.mockResolvedValue({} as never);
    await open(/Entrar em outra casa/);
    const join = screen.getByRole("button", { name: "Entrar" });
    expect(join).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Código"), " XYZ ");
    api.mockRejectedValueOnce(new ApiError(409));
    await userEvent.click(join);
    expect(await screen.findByText(/já tem uma lista/)).toBeInTheDocument();
    api.mockRejectedValueOnce(new ApiError(404));
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByText(/Código inválido/)).toBeInTheDocument();
    api.mockRejectedValueOnce(new Error("falhou"));
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByText("falhou")).toBeInTheDocument();
    api.mockRejectedValueOnce("estranho");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByText("Erro")).toBeInTheDocument();
    api.mockResolvedValueOnce({} as never);
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
    await waitFor(() => expect(reload).toHaveBeenCalled());
    expect(api).toHaveBeenLastCalledWith("/api/household/join", { method: "POST", body: { code: "XYZ" } });
  });

  it("reorders the sections and saves", async () => {
    const reload = vi.fn();
    vi.stubGlobal("location", { reload });
    api.mockImplementation(async (path: string) => (path === "/api/sections" ? ["hortifruti", "mercearia", "padaria"] : {}) as never);
    await open(/Ordem das seções/);
    await screen.findByText("padaria");
    expect(screen.getByRole("button", { name: "Subir hortifruti" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Descer padaria" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Subir padaria" }));
    await userEvent.click(screen.getByRole("button", { name: "Descer hortifruti" }));
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(reload).toHaveBeenCalled());
    expect(api).toHaveBeenCalledWith("/api/sections", { method: "PUT", body: { order: ["padaria", "hortifruti", "mercearia"] } });
  });

  it("opens the sections dialog even when the current order cannot be loaded", async () => {
    api.mockRejectedValue(new Error("x"));
    await open(/Ordem das seções/);
    expect(await screen.findByText("Ordem das seções", { selector: "h2" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Subir/ })).toBeNull();
  });

  it("keeps working when the sections cannot be saved", async () => {
    vi.stubGlobal("location", { reload: vi.fn() });
    api.mockImplementation(async (path: string, init?: { method?: string }) => {
      if (init?.method === "PUT") throw new Error("não salvou");
      return ["a", "b"] as never;
    });
    await open(/Ordem das seções/);
    await screen.findByText("a");
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(toastStore.get()[0].text).toBe("não salvou"));
    api.mockImplementation(async (path: string, init?: { method?: string }) => {
      if (init?.method === "PUT") throw "x";
      return ["a", "b"] as never;
    });
    await userEvent.click(screen.getByRole("menuitem", { name: /Ordem das seções/ }));
    await screen.findByText("a");
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(toastStore.get().at(-1)!.text).toBe("Erro"));
  });

  it("closes the join and sections dialogs with Escape", async () => {
    api.mockResolvedValue(["a", "b"] as never);
    await open(/Entrar em outra casa/);
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByLabelText("Código")).toBeNull());
    await userEvent.click(screen.getByRole("menuitem", { name: /Ordem das seções/ }));
    await screen.findByText("a");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByText("Ordem das seções", { selector: "h2" })).toBeNull());
  });

  it("renders nothing when signed out, and a plain label without a name", async () => {
    syncStore.set({ state: "ok", signedIn: false });
    const { container, rerender } = render(<AccountMenu />);
    expect(container).toBeEmptyDOMElement();
    const auth = await import("@/lib/auth");
    vi.mocked(auth.getProfile).mockResolvedValueOnce({ name: "", picture: "" });
    syncStore.set({ state: "ok", signedIn: true });
    rerender(<AccountMenu />);
    expect(await screen.findByRole("button", { name: "Conta" })).toBeInTheDocument();
  });
});

describe("ConflictDialog", () => {
  const conflict = (o: Partial<Conflict> = {}): Conflict => ({ id: "i1", name: "leite", reason: "quantity_changed", checked: true, unit: "L", oldQuantity: 1, quantity: 3, extra: false, unitPrice: null, ...o });
  it("explains a quantity change and lets the shopper choose", async () => {
    const onResolve = vi.fn();
    const { rerender } = render(<ConflictDialog conflict={conflict()} onResolve={onResolve} />);
    expect(screen.getByText(/agora é 3/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Marcar mesmo assim" }));
    expect(onResolve).toHaveBeenLastCalledWith(expect.anything(), true);
    await userEvent.click(screen.getByRole("button", { name: "Deixar como está" }));
    expect(onResolve).toHaveBeenLastCalledWith(expect.anything(), false);
    rerender(<ConflictDialog conflict={conflict({ quantity: undefined })} onResolve={onResolve} />);
    expect(screen.getByText(/agora é 0/)).toBeInTheDocument();
    rerender(<ConflictDialog conflict={conflict({ reason: "removed" })} onResolve={onResolve} />);
    expect(screen.getByText(/outra pessoa o removeu/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Adicionar de novo" }));
    expect(onResolve).toHaveBeenLastCalledWith(expect.anything(), true);
    await userEvent.keyboard("{Escape}");
    expect(onResolve).toHaveBeenLastCalledWith(expect.anything(), false);
    rerender(<ConflictDialog conflict={undefined} onResolve={onResolve} />);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("QrScanner", () => {
  const stop = vi.fn();
  const fakeStream = { getTracks: () => [{ stop }] } as unknown as MediaStream;
  beforeEach(() => {
    stop.mockClear();
    HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia: vi.fn().mockResolvedValue(fakeStream) }, configurable: true });
  });

  it("knows whether the browser can scan", () => {
    delete (window as any).BarcodeDetector;
    expect(scannerAvailable()).toBe(false);
    (window as any).BarcodeDetector = class {};
    expect(scannerAvailable()).toBe(true);
    Object.defineProperty(navigator, "mediaDevices", { value: undefined, configurable: true });
    expect(scannerAvailable()).toBe(false);
  });

  it("reads a QR once and stops the camera", async () => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    const detect = vi.fn().mockRejectedValueOnce(new Error("busy")).mockResolvedValueOnce([]).mockResolvedValue([{ rawValue: "QR-TEXT" }]);
    (window as any).BarcodeDetector = class { detect = detect; };
    const onResult = vi.fn();
    const { unmount } = render(<QrScanner onResult={onResult} onClose={vi.fn()} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
    expect(onResult).toHaveBeenCalledTimes(1);
    expect(onResult).toHaveBeenCalledWith("QR-TEXT");
    unmount();
    expect(stop).toHaveBeenCalled();
    vi.useRealTimers();
  });

  it("explains when the camera cannot open, and closes", async () => {
    (window as any).BarcodeDetector = class { detect = vi.fn(); };
    (navigator.mediaDevices.getUserMedia as any).mockRejectedValueOnce(new Error("denied"));
    const onClose = vi.fn();
    render(<QrScanner onResult={vi.fn()} onClose={onClose} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível abrir a câmera");
    await userEvent.click(screen.getByRole("button", { name: "Fechar" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("releases a camera that arrives after the scanner was closed", async () => {
    (window as any).BarcodeDetector = class { detect = vi.fn(); };
    let resolve!: (s: MediaStream) => void;
    (navigator.mediaDevices.getUserMedia as any).mockReturnValueOnce(new Promise((r) => (resolve = r)));
    const { unmount } = render(<QrScanner onResult={vi.fn()} onClose={vi.fn()} />);
    unmount();
    await act(async () => resolve(fakeStream));
    expect(stop).toHaveBeenCalled();
  });
});

describe("pending receipts storage", () => {
  it("round-trips", async () => {
    expect(await loadPending()).toEqual([]);
    await savePending(["a", "b"]);
    expect(await loadPending()).toEqual(["a", "b"]);
  });
});

describe("flushPending", () => {
  const online = (v: boolean) => Object.defineProperty(navigator, "onLine", { value: v, configurable: true });
  beforeEach(() => online(true));

  it("imports everything saved and clears it only after the server has it", async () => {
    await savePending(["k1", "k2"]);
    api.mockResolvedValue({} as never);
    const done = vi.fn();
    window.addEventListener("receipts-synced", done);
    expect(await flushPending()).toEqual({ imported: 2, failed: [] });
    expect(await loadPending()).toEqual([]);
    expect(done).toHaveBeenCalledTimes(1);
    window.removeEventListener("receipts-synced", done);
  });

  it("is a no-op offline: nothing is lost", async () => {
    await savePending(["k1"]);
    online(false);
    expect(await flushPending()).toEqual({ imported: 0, failed: [] });
    expect(await loadPending()).toEqual(["k1"]);
    expect(api).not.toHaveBeenCalled();
  });

  it("keeps what could not be sent (no signal, signed out) and drops what the service rejects", async () => {
    await savePending(["bad-key-0000000", "k2", "k3"]);
    api.mockRejectedValueOnce(new ApiError(400, "SEFAZ: chave inválida")).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const out = await flushPending();
    expect(out.imported).toBe(0);
    expect(out.failed).toEqual(["bad-key-0000…: SEFAZ: chave inválida"]);
    expect(await loadPending()).toEqual(["k2", "k3"]); // the failing network call stopped the run; both stay
    api.mockRejectedValueOnce(new ApiError(401));
    await flushPending();
    expect(await loadPending()).toEqual(["k2", "k3"]);
  });

  it("runs only one import at a time", async () => {
    await savePending(["k1"]);
    api.mockResolvedValue({} as never);
    const [a, b] = await Promise.all([flushPending(), flushPending()]);
    expect(a).toBe(b);
    expect(api).toHaveBeenCalledTimes(1);
  });
});

describe("ReceiptSync", () => {
  it("imports saved receipts when signed in and when the signal returns, and says so", async () => {
    await savePending(["k1"]);
    api.mockResolvedValue({} as never);
    syncStore.set({ state: "ok", signedIn: true });
    render(<ReceiptSync />);
    await waitFor(() => expect(toastStore.get()[0]?.text).toMatch(/1 nota\(s\) importada/));
    await savePending(["bad-key-0000000"]);
    api.mockRejectedValue(new ApiError(400, "inválida"));
    window.dispatchEvent(new Event("online"));
    await waitFor(() => expect(toastStore.get().some((t) => t.text.includes("Nota não importada"))).toBe(true));
  });

  it("does nothing while signed out", async () => {
    await savePending(["k1"]);
    syncStore.set({ state: "ok", signedIn: false });
    render(<ReceiptSync />);
    await new Promise((r) => setTimeout(r, 20));
    expect(api).not.toHaveBeenCalled();
  });

  it("stays quiet when there is nothing to import", async () => {
    syncStore.set({ state: "ok", signedIn: true });
    render(<ReceiptSync />);
    await new Promise((r) => setTimeout(r, 20));
    expect(toastStore.get()).toEqual([]);
  });
});

describe("Spending", () => {
  const trip = (o: { purchased_on?: string; [k: string]: unknown } = {}) => ({ id: "t1", closed_at: "2020-01-01", purchased_on: new Date().toISOString().slice(0, 10), paid_cash: 4200, paid_credit: 0, market: "Mercado Exemplo", total_paid: 4200, receipt_key: "k", forgot: null as string[] | null, ...o });
  it("shows the month total, forgot stats and trips, and deletes one after confirming", async () => {
    const trips = [trip(), trip({ id: "t2", market: null, total_paid: null, purchased_on: "2020-01-05", forgot: [] }), trip({ id: "t3", forgot: ["sal"], paid_credit: 500 }), trip({ id: "t4", total_paid: null })];
    api.mockImplementation(async (path: string, init?: { method?: string }) => (init?.method === "DELETE" ? {} : trips) as never);
    render(<Spending />);
    expect((await screen.findAllByText("Mercado Exemplo", { selector: "p" })).length).toBe(3);
    expect(screen.getByText("3 compra(s)")).toBeInTheDocument(); // only the three in the current month
    expect(screen.getByText("1/4")).toBeInTheDocument();
    expect(screen.getAllByText(/sem resposta/)).toHaveLength(2);
    expect(screen.getByText(/nada esquecido/)).toBeInTheDocument();
    expect(screen.getByText(/R\$\s5,00 no crédito · esqueceu: sal/)).toBeInTheDocument();
    expect(screen.getByText("Compra")).toBeInTheDocument(); // no market name
    expect(screen.getAllByText("—")).toHaveLength(2); // no total
    await userEvent.click(screen.getAllByRole("button", { name: /Apagar compra/ })[0]);
    await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));
    await userEvent.click(screen.getAllByRole("button", { name: /Apagar compra/ })[0]);
    await userEvent.click(screen.getByRole("button", { name: "Apagar" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith("/api/trips/t1", { method: "DELETE" }));
  });
  it("handles an empty history and loading failures with retry", async () => {
    api.mockRejectedValueOnce(new Error("x"));
    render(<Spending />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar os gastos");
    api.mockResolvedValueOnce([] as never);
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Nenhuma compra fechada ainda.")).toBeInTheDocument();
    expect(screen.getByText("0/0")).toBeInTheDocument();
  });
  it("closes the delete confirmation with Escape without deleting", async () => {
    api.mockResolvedValue([trip()] as never);
    render(<Spending />);
    await userEvent.click(await screen.findByRole("button", { name: /Apagar compra/ }));
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByText("Apagar esta compra?")).toBeNull());
    expect(api).not.toHaveBeenCalledWith(expect.stringContaining("/api/trips/"), { method: "DELETE" });
  });
  it("is served as its own page", async () => {
    api.mockResolvedValue([] as never);
    const { default: Page } = await import("@/app/spending/page");
    render(<Page />);
    expect(await screen.findByText("Gastos")).toBeInTheDocument();
  });
  it("shows a skeleton while loading", () => {
    api.mockReturnValue(new Promise(() => {}));
    render(<Spending />);
    expect(screen.getByRole("status")).toHaveAttribute("aria-busy");
  });
});

void [fireEvent, item, list];
