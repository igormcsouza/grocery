"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { brl, parsePrice } from "@/lib/format";
import { ActionButton } from "./action-button";
import { Input, Label } from "./ui/input";

/** "Como pagou?", asked when the receipt does not say. Unanswered, the whole trip counts as debit, Pix or cash. */
export function PaymentQuestion({ tripId, total, question }: { tripId: string; total: number; question: string }) {
  const [split, setSplit] = useState("");
  const [sending, setSending] = useState<"cash" | "credit" | "split" | null>(null);
  const [saved, setSaved] = useState<number | null>(null);
  const [error, setError] = useState("");
  const part = parsePrice(split) ?? 0;
  const validPart = part > 0 && part <= total;

  async function save(which: "cash" | "credit" | "split", paidCredit: number) {
    setSending(which);
    setError("");
    try {
      await api(`/api/trips/${tripId}/payment`, { method: "PUT", body: { paid_credit: paidCredit } });
      setSaved(paidCredit);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(null);
    }
  }

  if (saved !== null)
    return (
      <p role="status" className="mb-6 text-sm text-muted-foreground">
        Pagamento salvo: <span className="tabular-nums">{brl(total - saved)}</span> no débito/Pix, <span className="tabular-nums">{brl(saved)}</span> no crédito.
      </p>
    );
  return (
    <section aria-labelledby="payment" className="mb-6">
      <h3 id="payment" className="mb-2 text-base font-semibold">{question}</h3>
      <div className="flex flex-wrap gap-2">
        <ActionButton pending={sending === "cash"} disabled={!!sending} variant="outline" onClick={() => void save("cash", 0)}>
          Débito, Pix ou dinheiro
        </ActionButton>
        <ActionButton pending={sending === "credit"} disabled={!!sending} variant="outline" onClick={() => void save("credit", total)}>
          Crédito
        </ActionButton>
      </div>
      <Label htmlFor="split" className="mt-3 block">Dividiu? Parte no crédito (R$)</Label>
      <div className="flex gap-2">
        <Input id="split" value={split} onChange={(e) => setSplit(e.target.value)} inputMode="decimal" autoComplete="off" />
        <ActionButton pending={sending === "split"} disabled={!!sending || !validPart} variant="outline" onClick={() => void save("split", part)}>
          Salvar divisão
        </ActionButton>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-destructive">{error}</p>}
    </section>
  );
}
