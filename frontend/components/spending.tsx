"use client";
import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { brl } from "@/lib/format";
import type { Trip } from "@/lib/types";
import { ErrorState } from "./states";
import { Skeleton } from "./skeleton";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "./ui/dialog";

const day = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`;

/** Closed trips and what they cost. Deleting one also removes its receipt and recorded prices (it can't be undone). */
export function Spending() {
  const [trips, setTrips] = useState<Trip[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [asking, setAsking] = useState<Trip | null>(null);
  const load = () => {
    setFailed(false);
    api<Trip[]>("/api/trips").then(setTrips, () => setFailed(true));
  };
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(load, []);
  if (failed) return <ErrorState title="Não foi possível carregar os gastos" onRetry={load} />;
  if (!trips)
    return (
      <div role="status" aria-busy aria-label="Carregando os gastos" className="space-y-2">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-14 w-full" />
      </div>
    );
  const month = new Date().toISOString().slice(0, 7);
  const inMonth = trips.filter((t) => t.purchased_on.startsWith(month));
  const total = (list: Trip[]) => list.reduce((a, t) => a + (t.total_paid ?? 0), 0);
  const answered = trips.filter((t) => t.forgot !== null);
  const nothing = answered.filter((t) => t.forgot!.length === 0).length;

  async function remove(t: Trip) {
    setAsking(null);
    await api(`/api/trips/${t.id}`, { method: "DELETE" });
    load();
  }

  return (
    <>
      <h2 className="mb-3 text-xl font-semibold">Gastos</h2>
      <section aria-label="Resumo" className="mb-4 grid grid-cols-2 gap-2">
        <div className="rounded-xl border bg-card p-3">
          <p className="text-sm text-muted-foreground">Este mês</p>
          <p className="text-2xl font-semibold tabular-nums">{brl(total(inMonth))}</p>
          <p className="text-xs text-muted-foreground">{inMonth.length} compra(s)</p>
        </div>
        <div className="rounded-xl border bg-card p-3">
          <p className="text-sm text-muted-foreground">Esqueceu algo?</p>
          <p className="text-2xl font-semibold tabular-nums">
            {nothing}/{trips.length}
          </p>
          <p className="text-xs text-muted-foreground">compras sem esquecimento</p>
        </div>
      </section>
      {trips.length === 0 ? (
        <p className="py-8 text-center text-muted-foreground">Nenhuma compra fechada ainda.</p>
      ) : (
        <ul className="overflow-hidden rounded-xl border bg-card">
          {trips.map((t) => (
            <li key={t.id} className="flex items-center border-b last:border-b-0">
              <div className="min-w-0 flex-1 px-4 py-3">
                <p className="font-medium">{t.market ?? "Compra"}</p>
                <p className="text-sm text-muted-foreground">
                  {day(t.purchased_on)}
                  {t.paid_credit > 0 && ` · ${brl(t.paid_credit)} no crédito`}
                  {t.forgot ? (t.forgot.length ? ` · esqueceu: ${t.forgot.join(", ")}` : " · nada esquecido") : " · sem resposta"}
                </p>
              </div>
              <span className="pr-2 tabular-nums">{t.total_paid != null ? brl(t.total_paid) : "—"}</span>
              <Button variant="ghost" size="icon" aria-label={`Apagar compra de ${day(t.purchased_on)}`} onClick={() => setAsking(t)}>
                <Trash2 aria-hidden className="size-5" />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <Dialog open={!!asking} onOpenChange={(o) => !o && setAsking(null)}>
        <DialogContent>
          <DialogTitle>Apagar esta compra?</DialogTitle>
          <DialogDescription className="mb-4 text-sm text-muted-foreground">
            A nota e os preços dela também saem. Isso não pode ser desfeito.
          </DialogDescription>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setAsking(null)}>
              Cancelar
            </Button>
            <Button variant="destructive" onClick={() => void remove(asking!)}>
              Apagar
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
