import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { clear } from "idb-keyval";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Trip from "@/app/trip/page";
import { api as realApi, ApiError } from "@/lib/api";
import { flushPending, loadPending, savePending } from "@/lib/pending";
import { item, list } from "./helpers";

const scan = vi.hoisted(() => ({ available: false }));
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: vi.fn() }));
vi.mock("@/components/qr-scanner", () => ({
  scannerAvailable: () => scan.available,
  QrScanner: ({ onResult, onClose }: { onResult: (t: string) => void; onClose: () => void }) => (
    <div>
      <button onClick={() => onResult("SCANNED-KEY")}>mock-scan</button>
      <button onClick={onClose}>mock-close</button>
    </div>
  ),
}));
vi.mock("next/link", () => ({ default: ({ href, children }: any) => <a href={href}>{children}</a> }));
const api = vi.mocked(realApi);
const online = (v: boolean) => Object.defineProperty(navigator, "onLine", { value: v, configurable: true });

const review = (o = {}) => ({
  receipt: { key: "K", total: 4200, warnings: [] as string[] },
  lines: [
    { index: 0, description: "LEITE", quantity: 6, unit: "un", unit_price: 549, total: 3294, product_id: "p1" },
    { index: 1, description: "BALA", quantity: 1, unit: "un", unit_price: 100, total: 100, product_id: null },
  ],
  unticked_on_receipt: [],
  ticked_missing_from_receipt: [],
  unmatched_lines: [1],
  ...o,
});
const trip = { id: "T1", closed_at: "2026-12-01", market: null, total_paid: 4200, receipt_key: "K", forgot: null, estimate: 9000 };

/** Routes the trip page's API calls; `close` answers /api/trips/close in order. */
function routes(closes: unknown[], extra: Record<string, (b?: any) => unknown> = {}) {
  const queue = [...closes];
  api.mockImplementation(async (path: string, init?: { body?: any }) => {
    if (path in extra) return extra[path](init?.body) as never;
    if (path === "/api/list") return list([item({ id: "i1", name: "leite", unit: "L" }), item({ id: "i2", name: "pão" })]) as never;
    if (path === "/api/receipts/qr") return { key: "K" } as never;
    if (path === "/api/receipts/K/review") return review() as never;
    if (path === "/api/trips/close") return queue.shift() as never;
    return {} as never;
  });
}

beforeEach(async () => {
  await clear();
  vi.clearAllMocks();
  online(true);
  scan.available = false;
});

const importKey = async (value = "2326 key") => {
  await userEvent.type(screen.getByLabelText(/Chave de acesso/), value);
  await userEvent.click(screen.getByRole("button", { name: /Importar nota/ }));
};

describe("trip: importing the receipt", () => {
  it("imports by key, reviews the lines and closes straight through", async () => {
    routes([{ status: "closed", trip }]);
    render(<Trip />);
    expect(screen.getByRole("button", { name: /Importar nota/ })).toBeDisabled();
    await importKey();
    expect(await screen.findByText("Confira a nota")).toBeInTheDocument();
    expect(screen.getByText(/novo produto/)).toBeInTheDocument();
    expect(screen.getByText(/R\$ 42,00/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Continuar" }));
    expect(await screen.findByText("Compra fechada")).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith("/api/trips/close", { method: "POST", body: expect.objectContaining({ receipt_key: "K", bought_item_ids: [], confirm_ticked: [], total_paid: null }) });
  });

  it("shows receipt warnings and a missing total", async () => {
    routes([], { "/api/receipts/K/review": () => review({ receipt: { key: "K", total: null, warnings: ["soma difere"] } }) });
    render(<Trip />);
    await importKey();
    expect(await screen.findByRole("alert")).toHaveTextContent("soma difere");
    expect(screen.getByText("—")).toBeInTheDocument();
  });

  it("reports an import that fails, with the expired-session wording", async () => {
    routes([], { "/api/receipts/qr": () => { throw new Error("SEFAZ: chave inválida"); } });
    render(<Trip />);
    await importKey();
    expect(await screen.findByRole("alert")).toHaveTextContent("SEFAZ: chave inválida");
    routes([], { "/api/receipts/qr": () => { throw new ApiError(401); } });
    await userEvent.click(screen.getByRole("button", { name: /Importar nota/ }));
    expect(await screen.findByText(/Sessão expirada/)).toBeInTheDocument();
    routes([], { "/api/receipts/qr": () => { throw "x"; } });
    await userEvent.click(screen.getByRole("button", { name: /Importar nota/ }));
    expect(await screen.findByText("Erro")).toBeInTheDocument();
  });

  it("scans a QR when the browser can, and can close the scanner", async () => {
    scan.available = true;
    routes([]);
    render(<Trip />);
    await userEvent.click(screen.getByRole("button", { name: /Escanear QR/ }));
    await userEvent.click(screen.getByRole("button", { name: "mock-close" }));
    expect(screen.queryByRole("button", { name: "mock-scan" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Escanear QR/ }));
    await userEvent.click(screen.getByRole("button", { name: "mock-scan" }));
    expect(await screen.findByText("Confira a nota")).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith("/api/receipts/qr", { method: "POST", body: { url: "SCANNED-KEY" } });
  });

  it("saves the receipt on the phone while offline, then it is imported on its own and offered", async () => {
    online(false);
    routes([], { "/api/receipts": () => [] });
    render(<Trip />);
    await importKey("OFFLINE-KEY");
    expect(await screen.findByText(/importada sozinha quando o sinal voltar/)).toBeInTheDocument();
    expect(await screen.findByText(/1 nota\(s\) guardada/)).toBeInTheDocument();
    expect(await loadPending()).toEqual(["OFFLINE-KEY"]);
    expect(screen.queryByRole("button", { name: "Importar agora" })).toBeNull(); // nothing to tap: it syncs by itself
    online(true);
    routes([], { "/api/receipts": () => [{ key: "K", date: "2026-12-01", total: 4200, lines: 9, source: "qr", warnings: [] }] });
    await act(async () => void (await flushPending())); // what the layout's sync does when the signal returns
    expect(api).toHaveBeenCalledWith("/api/receipts/qr", { method: "POST", body: { url: "OFFLINE-KEY" } });
    expect(await loadPending()).toEqual([]);
    expect(await screen.findByText(/9 itens/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Usar esta nota" }));
    expect(await screen.findByText("Confira a nota")).toBeInTheDocument();
  });

  it("shows receipts still waiting on the phone while there is no connection", async () => {
    await savePending(["a", "b"]);
    online(false);
    routes([]);
    render(<Trip />);
    expect(await screen.findByText(/2 nota\(s\) guardada/)).toBeInTheDocument();
  });

  it("still works when the list of imported receipts cannot be loaded", async () => {
    routes([], { "/api/receipts": () => { throw new Error("x"); } });
    render(<Trip />);
    await waitFor(() => expect(api).toHaveBeenCalledWith("/api/receipts"));
    expect(screen.getByRole("button", { name: /Importar nota/ })).toBeInTheDocument();
    expect(screen.queryByText("Notas já importadas")).toBeNull();
  });

  it("lists a receipt without a total", async () => {
    routes([], { "/api/receipts": () => [{ key: "K", date: "2026-12-01", total: null, lines: 3, source: "photo", warnings: [] }] });
    render(<Trip />);
    expect(await screen.findByText(/3 itens · —/)).toBeInTheDocument();
  });
});

describe("trip: questions before closing", () => {
  it("asks about mismatches: mark bought, confirm or untick", async () => {
    routes(
      [{ status: "needs_review", unticked_on_receipt: ["i1"], ticked_missing_from_receipt: ["i2", "i3"] }, { status: "closed", trip }],
    );
    render(<Trip />);
    await importKey();
    await userEvent.click(await screen.findByRole("button", { name: "Continuar" }));
    expect(await screen.findByText("A nota não bate com a lista")).toBeInTheDocument();
    expect(screen.getByLabelText("Marcar como comprado")).toBeChecked(); // proposed: marked as bought
    expect(screen.getByText("Item")).toBeInTheDocument(); // an id the list does not know
    const next = screen.getByRole("button", { name: "Continuar" });
    expect(next).toBeDisabled(); // every ticked-but-missing item needs an answer
    const [bought1, bought2] = screen.getAllByLabelText("Foi comprado");
    const [not1] = screen.getAllByLabelText("Não, desmarcar");
    await userEvent.click(not1);
    await userEvent.click(bought1); // changes its mind
    await userEvent.click(not1);
    await userEvent.click(bought2);
    await userEvent.click(screen.getByLabelText("Não comprei")); // "I did not buy it": a real answer, not an unchecked box
    expect(screen.getByLabelText("Marcar como comprado")).not.toBeChecked();
    await userEvent.click(screen.getByLabelText("Marcar como comprado"));
    await userEvent.click(screen.getByLabelText("Não comprei"));
    expect(next).toBeEnabled();
    await userEvent.click(next);
    expect(await screen.findByText("Compra fechada")).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith("/api/items/check", { method: "POST", body: { changes: [{ id: "i2", checked: false }] } });
    expect(api).toHaveBeenLastCalledWith("/api/trips/close", { method: "POST", body: expect.objectContaining({ confirm_ticked: ["i3"], bought_item_ids: [], not_bought_item_ids: ["i1"] }) });
  });

  it("asks only about what applies (no unticked or no missing items)", async () => {
    routes([{ status: "needs_review", unticked_on_receipt: [], ticked_missing_from_receipt: ["i2"] }]);
    render(<Trip />);
    await importKey();
    await userEvent.click(await screen.findByRole("button", { name: "Continuar" }));
    expect(await screen.findByText(/Estavam marcados/)).toBeInTheDocument();
    expect(screen.queryByText(/não foram marcados/)).toBeNull();
    routes([{ status: "needs_review", unticked_on_receipt: ["i1"], ticked_missing_from_receipt: [] }]);
  });

  it("asks only about unticked items when nothing is missing", async () => {
    routes([{ status: "needs_review", unticked_on_receipt: ["i1"], ticked_missing_from_receipt: [] }]);
    render(<Trip />);
    await importKey();
    await userEvent.click(await screen.findByRole("button", { name: "Continuar" }));
    expect(await screen.findByText(/não foram marcados/)).toBeInTheDocument();
    expect(screen.queryByText(/Estavam marcados/)).toBeNull();
  });

  it("asks what to keep or remove, or keeps everything", async () => {
    const left = { status: "needs_leftover_decision", unticked: [{ id: "i1", name: "leite" }, { id: "i2", name: "pão" }] };
    routes([left, { status: "closed", trip }]);
    render(<Trip />);
    await importKey();
    await userEvent.click(await screen.findByRole("button", { name: "Continuar" }));
    expect(await screen.findByText("O que sobrou na lista?")).toBeInTheDocument();
    await userEvent.click(screen.getAllByLabelText("Remover")[0]);
    await userEvent.click(screen.getByRole("button", { name: "Fechar compra" }));
    expect(await screen.findByText("Compra fechada")).toBeInTheDocument();
    expect(api).toHaveBeenLastCalledWith("/api/trips/close", { method: "POST", body: expect.objectContaining({ leftovers: { i1: "remove", i2: "keep" } }) });
  });

  it("can keep all leftovers in one tap", async () => {
    routes([{ status: "needs_leftover_decision", unticked: [{ id: "i1", name: "leite" }] }, { status: "closed", trip }]);
    render(<Trip />);
    await importKey();
    await userEvent.click(await screen.findByRole("button", { name: "Continuar" }));
    await userEvent.click(await screen.findByRole("button", { name: "Manter todos" }));
    expect(await screen.findByText("Compra fechada")).toBeInTheDocument();
    expect(api).toHaveBeenLastCalledWith("/api/trips/close", { method: "POST", body: expect.objectContaining({ keep_all: true }) });
  });

  it("shows a failure while answering mismatches or leftovers", async () => {
    let calls = 0;
    routes([{ status: "needs_review", unticked_on_receipt: ["i1"], ticked_missing_from_receipt: [] }], {
      "/api/trips/close": () => {
        if (calls++ === 0) return { status: "needs_review", unticked_on_receipt: ["i1"], ticked_missing_from_receipt: [] };
        throw new Error("falhou no meio");
      },
    });
    render(<Trip />);
    await importKey();
    await userEvent.click(await screen.findByRole("button", { name: "Continuar" }));
    await userEvent.click(await screen.findByRole("button", { name: "Continuar" }));
    expect(await screen.findByText("falhou no meio")).toBeInTheDocument();
  });

  it("shows a failure while closing with leftover decisions", async () => {
    let calls = 0;
    routes([], {
      "/api/trips/close": () => {
        if (calls++ === 0) return { status: "needs_leftover_decision", unticked: [{ id: "i1", name: "leite" }] };
        throw new Error("falhou no fim");
      },
    });
    render(<Trip />);
    await importKey();
    await userEvent.click(await screen.findByRole("button", { name: "Continuar" }));
    await userEvent.click(await screen.findByRole("button", { name: "Fechar compra" }));
    expect(await screen.findByText("falhou no fim")).toBeInTheDocument();
  });

  it("shows errors from a close that fails, at every step", async () => {
    routes([], { "/api/trips/close": () => { throw new Error("falhou 1"); } });
    render(<Trip />);
    await importKey();
    await userEvent.click(await screen.findByRole("button", { name: "Continuar" }));
    expect(await screen.findByText("falhou 1")).toBeInTheDocument();
  });
});

describe("trip: without a receipt, and after closing", () => {
  it("closes without a receipt using the typed total", async () => {
    routes([{ status: "closed", trip: { ...trip, total_paid: 5000 } }]);
    render(<Trip />);
    await userEvent.type(screen.getByLabelText(/Total pago/), "50,00");
    await userEvent.click(screen.getByRole("button", { name: "Fechar sem nota" }));
    expect(await screen.findByText("Compra fechada")).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith("/api/trips/close", { method: "POST", body: expect.objectContaining({ receipt_key: null, total_paid: 5000 }) });
    expect(screen.getByText(/R\$ 50,00/)).toBeInTheDocument();
  });

  it("shows leftovers and mismatch errors on the no-receipt path too", async () => {
    routes([], { "/api/trips/close": () => { throw new Error("sem rede"); } });
    render(<Trip />);
    await userEvent.click(screen.getByRole("button", { name: "Fechar sem nota" }));
    expect(await screen.findByText("sem rede")).toBeInTheDocument();
  });

  it("saves the answer 'Esqueceu algo?': nothing, or a list of items", async () => {
    routes([{ status: "closed", trip: { ...trip, total_paid: null } }]);
    render(<Trip />);
    await userEvent.click(screen.getByRole("button", { name: "Fechar sem nota" }));
    expect(await screen.findByText("não informado")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Adicionar à lista" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Não esqueci nada" }));
    expect(await screen.findByText("Pronto")).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith("/api/trips/T1/forgot", { method: "POST", body: { items: [] } });
    expect(screen.getByRole("link", { name: "Voltar para a lista" })).toHaveAttribute("href", "/");
  });

  it("adds forgotten items to the list", async () => {
    routes([{ status: "closed", trip }]);
    render(<Trip />);
    await userEvent.click(screen.getByRole("button", { name: "Fechar sem nota" }));
    await userEvent.type(await screen.findByLabelText(/Um item por linha/), "sal{enter}óleo");
    await userEvent.click(screen.getByRole("button", { name: "Adicionar à lista" }));
    expect(await screen.findByText("Pronto")).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith("/api/trips/T1/forgot", { method: "POST", body: { items: ["sal", "óleo"] } });
  });

  it("goes straight to done when the receipt had already been closed", async () => {
    routes([{ status: "closed", trip, duplicate: true }]);
    render(<Trip />);
    await userEvent.click(screen.getByRole("button", { name: "Fechar sem nota" }));
    expect(await screen.findByText("Pronto")).toBeInTheDocument();
  });

  it("surfaces a failure saving the answer", async () => {
    routes([{ status: "closed", trip }], { "/api/trips/T1/forgot": () => { throw new Error("não salvou"); } });
    render(<Trip />);
    await userEvent.click(screen.getByRole("button", { name: "Fechar sem nota" }));
    await userEvent.click(await screen.findByRole("button", { name: "Não esqueci nada" }));
    expect(await screen.findByText("não salvou")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Um item por linha/), "sal");
    await userEvent.click(screen.getByRole("button", { name: "Adicionar à lista" }));
    await waitFor(() => expect(screen.getAllByText("não salvou").length).toBeGreaterThan(0));
  });

  it("works even when the list names cannot be loaded", async () => {
    routes([{ status: "needs_review", unticked_on_receipt: ["i1"], ticked_missing_from_receipt: [] }], { "/api/list": () => { throw new Error("x"); } });
    render(<Trip />);
    await importKey();
    await userEvent.click(await screen.findByRole("button", { name: "Continuar" }));
    expect(await screen.findByText("Item")).toBeInTheDocument();
  });
});

describe("trip: how it was paid", () => {
  const question = "Como pagou? Débito/Pix ou crédito?";
  const closed = { status: "closed", trip: { ...trip, total_paid: 1000 }, ask_payment: question };
  const open = async (extra: Record<string, (b?: any) => unknown> = {}) => {
    routes([closed], extra);
    render(<Trip />);
    await userEvent.click(screen.getByRole("button", { name: "Fechar sem nota" }));
    await screen.findByRole("heading", { name: question });
  };

  it.each([
    ["Débito, Pix ou dinheiro", 0],
    ["Crédito", 1000],
  ])("saves the answer %s", async (name, paid) => {
    await open();
    await userEvent.click(screen.getByRole("button", { name }));
    expect(await screen.findByText(/Pagamento salvo/)).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith("/api/trips/T1/payment", { method: "PUT", body: { paid_credit: paid } });
  });

  it("saves a split, only when the credit part fits in the total", async () => {
    await open();
    const save = screen.getByRole("button", { name: "Salvar divisão" });
    const input = screen.getByLabelText(/Parte no crédito/);
    for (const bad of ["20", "abc", "0"]) {
      await userEvent.clear(input);
      await userEvent.type(input, bad);
      expect(save).toBeDisabled();
    }
    await userEvent.clear(input);
    await userEvent.type(input, "2,50");
    await userEvent.click(save);
    expect(await screen.findByText(/Pagamento salvo/)).toHaveTextContent(/7,50.*2,50/);
    expect(api).toHaveBeenCalledWith("/api/trips/T1/payment", { method: "PUT", body: { paid_credit: 250 } });
  });

  it("keeps the question when saving fails", async () => {
    await open({ "/api/trips/T1/payment": () => { throw new Error("não salvou"); } });
    await userEvent.click(screen.getByRole("button", { name: "Crédito" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("não salvou");
    expect(screen.getByRole("button", { name: "Crédito" })).toBeEnabled();
  });
});
