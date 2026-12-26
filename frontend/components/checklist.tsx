"use client";
import { ClipboardList, Plus, ShoppingBasket } from "lucide-react";
import { useState } from "react";
import type { useGrocery } from "@/hooks/useGrocery";
import { api } from "@/lib/api";
import type { Item } from "@/lib/types";
import { ConflictDialog } from "./conflict-dialog";
import { StaleBanner } from "./stale-banner";
import { ItemDialog, type ItemInput } from "./item-dialog";
import { ItemRow } from "./item-row";
import { RemainingDialog } from "./remaining-dialog";
import { Suggestions } from "./suggestions";
import { Summary } from "./summary";
import { EmptyState } from "./states";
import { Button } from "./ui/button";

const uid = () => crypto.randomUUID();

type G = ReturnType<typeof useGrocery>;

export function Checklist({ list, tick, act, remove, conflicts, resolveConflict, stale }: Pick<G, "tick" | "act" | "remove" | "conflicts" | "resolveConflict" | "stale"> & { list: NonNullable<G["list"]> }) {
  const [dialog, setDialog] = useState<{ item: Item | null; op: string } | null>(null);
  const [remainingOpen, setRemainingOpen] = useState(false);
  const items = list.sections.flatMap((s) => s.items);

  function submit(v: ItemInput) {
    const { item, op } = dialog!;
    const data = { name: v.name, quantity: v.quantity, unit: v.unit, unit_price: v.price };
    if (item) void act(() => api("/api/items", { method: "PATCH", body: { updates: [{ id: item.id, ...data }] } }));
    else void act(() => api("/api/items", { method: "POST", body: { operation_id: op, items: [{ ...data, extra: true }] } }));
  }

  return (
    <>
      <StaleBanner stale={stale} />
      {items.length > 0 ? <Summary list={list} /> : <EmptyState icon={ShoppingBasket} title="Sua lista está vazia" hint="Peça para a IA adicionar o que acabou ou adicione um item aqui." />}
      {list.suggestions.length > 0 && (
        <Suggestions
          items={list.suggestions}
          onAdd={(s) => void act(() => api(`/api/suggestions/${s.product_id}/confirm`, { method: "POST", body: { operation_id: uid() } }))}
          onDismiss={(s) => void act(() => api(`/api/suggestions/${s.product_id}/dismiss`, { method: "POST" }))}
        />
      )}
      {list.sections.map((s) => (
        <section key={s.name} aria-label={s.name} className="mb-3">
          <div className="flex items-baseline justify-between px-1 pb-1 pt-2">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">{s.name}</h2>
            <span className="text-xs tabular-nums text-muted-foreground">
              {s.items.filter((i) => i.checked).length}/{s.items.length}
            </span>
          </div>
          <ul className="overflow-hidden rounded-xl border bg-card">
            {s.items.map((i) => (
              <ItemRow key={i.id} item={i} onTick={(c) => void tick(i, c)} onEdit={() => setDialog({ item: i, op: "" })} onRemove={() => remove(i)} />
            ))}
          </ul>
        </section>
      ))}
      <nav aria-label="Ações" className="fixed inset-x-0 bottom-0 z-30 flex justify-center gap-2 border-t bg-background/90 px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 backdrop-blur">
        <Button variant="outline" className="max-w-76 flex-1" onClick={() => setRemainingOpen(true)}>
          <ClipboardList aria-hidden className="size-5" />
          Ainda faltam <b className="tabular-nums">{items.filter((i) => !i.checked).length}</b>
        </Button>
        <Button className="max-w-76 flex-1" onClick={() => setDialog({ item: null, op: uid() })}>
          <Plus aria-hidden className="size-5" />
          Adicionar item
        </Button>
      </nav>
      <ItemDialog open={dialog !== null} item={dialog?.item ?? null} onClose={() => setDialog(null)} onSubmit={submit} />
      <ConflictDialog conflict={conflicts[0]} onResolve={resolveConflict} />
      <RemainingDialog open={remainingOpen} items={items.filter((i) => !i.checked)} onClose={() => setRemainingOpen(false)} />
    </>
  );
}
