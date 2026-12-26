import { TriangleAlert } from "lucide-react";
import { brl } from "@/lib/format";
import type { ListData } from "@/lib/types";

export function Summary({ list }: { list: ListData }) {
  const items = list.sections.flatMap((s) => s.items);
  const done = items.filter((i) => i.checked).length;
  const t = list.totals;
  const stats = [
    ["Estimada", t.full_list],
    ["Da lista", t.ticked_list],
    ["Extras", t.ticked_extras],
  ] as const;
  return (
    <section aria-label="Resumo" className="mb-4 rounded-xl border bg-card p-4">
      <p className="text-sm text-muted-foreground">Total no carrinho</p>
      <p className="text-3xl font-semibold tabular-nums tracking-tight">{brl(t.in_cart)}</p>
      <div
        role="progressbar"
        aria-label="Itens marcados"
        aria-valuemin={0}
        aria-valuemax={items.length}
        aria-valuenow={done}
        className="my-3 h-2 overflow-hidden rounded-full bg-muted"
      >
        <span className="block h-full rounded-full bg-primary transition-[width] duration-300 ease-out" style={{ width: `${(done / items.length) * 100}%` }} />
      </div>
      <p className="text-sm text-muted-foreground">
        {done} de {items.length} itens marcados
      </p>
      <dl className="mt-3 grid grid-cols-3 gap-2">
        {stats.map(([label, value]) => (
          <div key={label} className="rounded-md bg-muted px-3 py-2">
            <dt className="text-xs text-muted-foreground">{label}</dt>
            <dd className="text-sm font-semibold tabular-nums">{brl(value)}</dd>
          </div>
        ))}
      </dl>
      {t.missing_price > 0 && (
        <p className="mt-3 flex items-center gap-2 text-sm text-muted-foreground">
          <TriangleAlert aria-hidden className="size-4" />
          {t.missing_price} {t.missing_price === 1 ? "item sem preço fora" : "itens sem preço fora"} dos totais
        </p>
      )}
    </section>
  );
}
