import { Sparkles } from "lucide-react";
import type { Suggestion } from "@/lib/types";
import { Button } from "./ui/button";

export function Suggestions({ items, onAdd, onDismiss }: { items: Suggestion[]; onAdd: (s: Suggestion) => void; onDismiss: (s: Suggestion) => void }) {
  return (
    <section aria-label="Sugestões" className="mb-4 rounded-xl border bg-card p-4">
      <h2 className="mb-2 flex items-center gap-2 text-base font-semibold">
        <Sparkles aria-hidden className="size-4" />
        Talvez esteja faltando
      </h2>
      {items.map((s) => (
        <div key={s.product_id} className="flex items-center gap-2 py-1">
          <span className="flex-1">{s.name}</span>
          <Button size="sm" onClick={() => onAdd(s)}>
            Adicionar
          </Button>
          <Button size="sm" variant="outline" onClick={() => onDismiss(s)}>
            Dispensar
          </Button>
        </div>
      ))}
    </section>
  );
}
