"use client";
import { QrCode, ScanLine } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { brl, num, parsePrice } from "@/lib/format";
import { flushPending, loadPending, savePending } from "@/lib/pending";
import type { CloseResult, ListData, ReceiptSummary, Review } from "@/lib/types";
import { ActionButton } from "./action-button";
import { PaymentQuestion } from "./payment-question";
import { QrScanner, scannerAvailable } from "./qr-scanner";
import { Button } from "./ui/button";
import { Input, Label } from "./ui/input";

type Step = "receipt" | "review" | "mismatch" | "leftovers" | "forgot" | "done";
type Closed = Extract<CloseResult, { status: "closed" }>;
const errorText = (e: unknown) => (e instanceof ApiError && e.status === 401 ? "Sessão expirada. Entre novamente." : e instanceof Error ? e.message : "Erro");

/** Finishing a trip, one question at a time: the receipt (key, QR or none), mismatches, leftovers, "Esqueceu algo?". */
export function TripFlow() {
  const [step, setStep] = useState<Step>("receipt");
  const [names, setNames] = useState<Record<string, string>>({});
  const [text, setText] = useState("");
  const [paid, setPaid] = useState("");
  const [pending, setPending] = useState<string[]>([]);
  const [scanning, setScanning] = useState(false);
  const [key, setKey] = useState<string | null>(null);
  const [review, setReview] = useState<Review | null>(null);
  const [mismatch, setMismatch] = useState<{ unticked: string[]; missing: string[] } | null>(null);
  const [unticked, setUnticked] = useState<Record<string, "bought" | "not">>({});
  const [imported, setImported] = useState<ReceiptSummary[]>([]);
  const [answers, setAnswers] = useState<Record<string, "bought" | "not">>({});
  const [leftovers, setLeftovers] = useState<{ id: string; name: string }[]>([]);
  const [decisions, setDecisions] = useState<Record<string, "keep" | "remove">>({});
  const [result, setResult] = useState<Closed | null>(null);
  const [forgot, setForgot] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  useEffect(() => {
    void api<ListData>("/api/list").then(
      (l) => setNames(Object.fromEntries(l.sections.flatMap((s) => s.items.map((i) => [i.id, `${num(i.quantity)} ${i.unit} ${i.name}`])))),
      () => {},
    );
    const refresh = () => {
      void loadPending().then(setPending);
      void api<ReceiptSummary[]>("/api/receipts").then(setImported, () => {});
    };
    void flushPending().then(refresh); // anything saved offline is imported now that this page is open
    window.addEventListener("receipts-synced", refresh);
    return () => window.removeEventListener("receipts-synced", refresh);
  }, []);

  const run = useCallback(async (fn: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }, []);

  async function importText(raw: string) {
    const value = raw.trim();
    if (!navigator.onLine) {
      const next = [...pending, value];
      await savePending(next);
      setPending(next);
      setText("");
      return setNote("Sem conexão: guardei a nota no celular. Ela é importada sozinha quando o sinal voltar.");
    }
    const r = await api<{ key: string }>("/api/receipts/qr", { method: "POST", body: { url: value } });
    await openReceipt(r.key);
  }

  async function openReceipt(receiptKey: string) {
    setKey(receiptKey);
    setReview(await api<Review>(`/api/receipts/${receiptKey}/review`, { method: "POST", body: {} }));
    setNote("");
    setStep("review");
  }

  async function close(extra: Record<string, unknown> = {}) {
    const res = await api<CloseResult>("/api/trips/close", {
      method: "POST",
      body: {
        receipt_key: key,
        bought_item_ids: Object.keys(unticked).filter((id) => unticked[id] === "bought"),
        not_bought_item_ids: Object.keys(unticked).filter((id) => unticked[id] === "not"),
        confirm_ticked: [],
        total_paid: key ? null : parsePrice(paid),
        ...extra,
      },
    });
    if (res.status === "needs_review") {
      setMismatch({ unticked: res.unticked_on_receipt, missing: res.ticked_missing_from_receipt });
      setUnticked(Object.fromEntries(res.unticked_on_receipt.map((id) => [id, "bought" as const]))); // proposed: mark as bought
      setStep("mismatch");
    } else if (res.status === "needs_leftover_decision") {
      setLeftovers(res.unticked);
      setDecisions(Object.fromEntries(res.unticked.map((u) => [u.id, "keep" as const])));
      setStep("leftovers");
    } else {
      setResult(res);
      setStep(res.duplicate ? "done" : "forgot");
    }
  }

  async function answerMismatch() {
    const ids = (v: "bought" | "not") => Object.keys(answers).filter((id) => answers[id] === v);
    for (const id of ids("not")) await api("/api/items/check", { method: "POST", body: { changes: [{ id, checked: false }] } });
    await close({ confirm_ticked: ids("bought") });
  }

  const label = (id: string) => names[id] ?? "Item";

  if (step === "receipt")
    return (
      <>
        <h2 className="mb-1 text-xl font-semibold">Fechar compra</h2>
        <p className="mb-4 text-sm text-muted-foreground">Use a nota para guardar os preços e o total pago.</p>
        {scanning && (
          <QrScanner
            onClose={() => setScanning(false)}
            onResult={(t) => {
              setScanning(false);
              setText(t);
              void run(() => importText(t));
            }}
          />
        )}
        <Label htmlFor="receipt">Chave de acesso ou endereço do QR</Label>
        <Input id="receipt" value={text} onChange={(e) => setText(e.target.value)} inputMode="numeric" autoComplete="off" placeholder="44 dígitos impressos na nota" />
        <div className="mt-3 flex flex-wrap gap-2">
          <ActionButton pending={busy} disabled={!text.trim()} onClick={() => void run(() => importText(text))}>
            <QrCode aria-hidden className="size-4" />
            Importar nota
          </ActionButton>
          {scannerAvailable() && (
            <Button variant="outline" onClick={() => setScanning(true)}>
              <ScanLine aria-hidden className="size-4" />
              Escanear QR
            </Button>
          )}
        </div>
        {note && <p role="status" className="mt-3 text-sm text-muted-foreground">{note}</p>}
        {imported.length > 0 && (
          <div className="mt-4 rounded-xl border bg-card p-3">
            <p className="mb-2 text-sm font-medium">Notas já importadas</p>
            {imported.map((r) => (
              <div key={r.key} className="flex items-center justify-between gap-2 py-1">
                <span className="text-sm tabular-nums">
                  {r.date.slice(8, 10)}/{r.date.slice(5, 7)} · {r.lines} itens · {r.total != null ? brl(r.total) : "—"}
                </span>
                <ActionButton pending={busy} variant="outline" size="sm" onClick={() => void run(() => openReceipt(r.key))}>
                  Usar esta nota
                </ActionButton>
              </div>
            ))}
          </div>
        )}
        {pending.length > 0 && (
          <p role="status" className="mt-4 rounded-xl border bg-card p-3 text-sm">
            {pending.length} nota(s) guardada(s) no celular. Elas entram sozinhas quando houver conexão.
          </p>
        )}
        <h3 className="mb-1 mt-6 text-sm font-semibold">Sem nota</h3>
        <Label htmlFor="paid">Total pago (R$) <span className="font-normal text-muted-foreground">opcional</span></Label>
        <Input id="paid" value={paid} onChange={(e) => setPaid(e.target.value)} inputMode="decimal" autoComplete="off" />
        <ActionButton pending={busy} variant="outline" className="mt-3" onClick={() => void run(() => close())}>
          Fechar sem nota
        </ActionButton>
        {error && <p role="alert" className="mt-3 text-sm text-destructive">{error}</p>}
      </>
    );

  if (step === "review" && review)
    return (
      <>
        <h2 className="mb-3 text-xl font-semibold">Confira a nota</h2>
        <ul className="mb-3 overflow-hidden rounded-xl border bg-card">
          {review.lines.map((l) => (
            <li key={l.index} className="flex justify-between gap-3 border-b px-4 py-2 text-sm last:border-b-0">
              <span>
                {num(l.quantity)} {l.unit} {l.description}
                {!l.product_id && <span className="ml-2 rounded-full border px-2 text-xs text-muted-foreground">novo produto</span>}
              </span>
              <span className="tabular-nums">{brl(l.total)}</span>
            </li>
          ))}
        </ul>
        <p className="mb-2 text-sm">
          Total da nota: <b className="tabular-nums">{review.receipt.total != null ? brl(review.receipt.total) : "—"}</b>
        </p>
        {review.receipt.warnings.map((w) => (
          <p key={w} role="alert" className="mb-2 text-sm text-destructive">
            {w}
          </p>
        ))}
        <ActionButton pending={busy} onClick={() => void run(() => close())}>
          Continuar
        </ActionButton>
        {error && <p role="alert" className="mt-3 text-sm text-destructive">{error}</p>}
      </>
    );

  if (step === "mismatch" && mismatch)
    return (
      <>
        <h2 className="mb-3 text-xl font-semibold">A nota não bate com a lista</h2>
        {mismatch.unticked.length > 0 && (
          <fieldset className="mb-4">
            <legend className="mb-1 text-sm font-medium">Estão na nota mas não foram marcados. Foram comprados?</legend>
            {mismatch.unticked.map((id) => (
              <div key={id} className="mb-2">
                <span>{label(id)}</span>
                <div className="flex gap-4">
                  <label className="flex min-h-11 items-center gap-2">
                    <input type="radio" name={`u-${id}`} checked={unticked[id] === "bought"} onChange={() => setUnticked({ ...unticked, [id]: "bought" })} />
                    Marcar como comprado
                  </label>
                  <label className="flex min-h-11 items-center gap-2">
                    <input type="radio" name={`u-${id}`} checked={unticked[id] === "not"} onChange={() => setUnticked({ ...unticked, [id]: "not" })} />
                    Não comprei
                  </label>
                </div>
              </div>
            ))}
          </fieldset>
        )}
        {mismatch.missing.length > 0 && (
          <fieldset className="mb-4">
            <legend className="mb-1 text-sm font-medium">Estavam marcados mas não aparecem na nota. Foram comprados?</legend>
            {mismatch.missing.map((id) => (
              <div key={id} className="mb-2">
                <span>{label(id)}</span>
                <div className="flex gap-4">
                  <label className="flex min-h-11 items-center gap-2">
                    <input type="radio" name={id} checked={answers[id] === "bought"} onChange={() => setAnswers({ ...answers, [id]: "bought" })} />
                    Foi comprado
                  </label>
                  <label className="flex min-h-11 items-center gap-2">
                    <input type="radio" name={id} checked={answers[id] === "not"} onChange={() => setAnswers({ ...answers, [id]: "not" })} />
                    Não, desmarcar
                  </label>
                </div>
              </div>
            ))}
          </fieldset>
        )}
        <ActionButton pending={busy} disabled={mismatch.missing.some((id) => !answers[id])} onClick={() => void run(answerMismatch)}>
          Continuar
        </ActionButton>
        {error && <p role="alert" className="mt-3 text-sm text-destructive">{error}</p>}
      </>
    );

  if (step === "leftovers")
    return (
      <>
        <h2 className="mb-3 text-xl font-semibold">O que sobrou na lista?</h2>
        <p className="mb-3 text-sm text-muted-foreground">Estes itens não foram marcados. Manter para a próxima ou remover?</p>
        {leftovers.map((l) => (
          <div key={l.id} className="mb-2 flex items-center justify-between gap-3">
            <span>{l.name}</span>
            <div className="flex gap-3">
              {(["keep", "remove"] as const).map((v) => (
                <label key={v} className="flex min-h-11 items-center gap-2">
                  <input type="radio" name={l.id} checked={decisions[l.id] === v} onChange={() => setDecisions({ ...decisions, [l.id]: v })} />
                  {v === "keep" ? "Manter" : "Remover"}
                </label>
              ))}
            </div>
          </div>
        ))}
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="outline" disabled={busy} onClick={() => void run(() => close({ keep_all: true }))}>
            Manter todos
          </Button>
          <ActionButton pending={busy} onClick={() => void run(() => close({ leftovers: decisions }))}>
            Fechar compra
          </ActionButton>
        </div>
        {error && <p role="alert" className="mt-3 text-sm text-destructive">{error}</p>}
      </>
    );

  if (step === "forgot" && result)
    return (
      <>
        <h2 className="mb-1 text-xl font-semibold">Compra fechada</h2>
        <p className="mb-4 text-sm text-muted-foreground">
          Total pago: <b className="tabular-nums">{result.trip.total_paid != null ? brl(result.trip.total_paid) : "não informado"}</b>
        </p>
        {result.ask_payment && <PaymentQuestion tripId={result.trip.id} total={result.trip.total_paid!} question={result.ask_payment} />}
        <h3 className="mb-1 text-base font-semibold">Esqueceu algo?</h3>
        <Label htmlFor="forgot">Um item por linha (eles entram na lista)</Label>
        <textarea id="forgot" value={forgot} onChange={(e) => setForgot(e.target.value)} rows={3} className="w-full rounded-lg border border-input bg-background p-3 text-base focus-visible:outline-2 focus-visible:outline-ring" />
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="outline" disabled={busy} onClick={() => void run(async () => { await api(`/api/trips/${result.trip.id}/forgot`, { method: "POST", body: { items: [] } }); setStep("done"); })}>
            Não esqueci nada
          </Button>
          <ActionButton pending={busy} disabled={!forgot.trim()} onClick={() => void run(async () => { await api(`/api/trips/${result.trip.id}/forgot`, { method: "POST", body: { items: forgot.split("\n") } }); setStep("done"); })}>
            Adicionar à lista
          </ActionButton>
        </div>
        {error && <p role="alert" className="mt-3 text-sm text-destructive">{error}</p>}
      </>
    );

  return (
    <div className="py-8 text-center">
      <h2 className="mb-2 text-xl font-semibold">Pronto</h2>
      <p className="mb-4 text-sm text-muted-foreground">A compra foi guardada. Os preços já entram nas próximas estimativas.</p>
      <Button asChild>
        <Link href="/">Voltar para a lista</Link>
      </Button>
    </div>
  );
}
