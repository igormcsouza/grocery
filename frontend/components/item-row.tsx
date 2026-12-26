import { Check, Pencil, Trash2 } from "lucide-react";
import { brl, num } from "@/lib/format";
import type { Item } from "@/lib/types";
import { Button } from "./ui/button";

const day = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

/** The price as known: ≈ when it comes from a different but compatible unit, the low–high range of past purchases, and
 *  the date of a web quote. */
export function priceText(it: Item) {
  if (it.effective_price == null) return "sem preço";
  const range = it.price_range && it.price_range[0] !== it.price_range[1] ? ` (${brl(it.price_range[0])}–${brl(it.price_range[1])})` : "";
  const web = it.price_source === "web" && it.price_date ? ` (web, ${day(it.price_date)})` : "";
  return `${it.price_approx ? "≈ " : ""}${brl(it.effective_price)}${range}${web}${it.price_stale ? " (preço antigo)" : ""}`;
}

export function ItemRow({ item, onTick, onEdit, onRemove }: { item: Item; onTick: (checked: boolean) => void; onEdit: () => void; onRemove: () => void }) {
  return (
    <li className="flex items-center border-b last:border-b-0">
      <label className="relative flex min-h-14 min-w-0 flex-1 cursor-pointer items-center gap-3 px-3 py-2">
        <input type="checkbox" className="peer absolute size-6 opacity-0" checked={item.checked} onChange={(e) => onTick(e.target.checked)} />
        <span className="grid size-6 flex-none place-items-center rounded-lg border-2 border-input text-transparent transition-colors peer-checked:border-primary peer-checked:bg-primary peer-checked:text-primary-foreground peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ring">
          <Check aria-hidden className="size-4" strokeWidth={3} />
        </span>
        <span className="min-w-0">
          <span className={`block break-words ${item.checked ? "text-muted-foreground line-through" : ""}`}>
            {item.name}
            {item.extra && <span className="ml-2 rounded-full border px-2 text-xs font-semibold text-muted-foreground">extra</span>}
            {item.isNew && <span className="ml-2 rounded-full border border-success px-2 text-xs font-semibold text-success">novo</span>}
          </span>
          <span className="block text-sm tabular-nums text-muted-foreground">
            {num(item.quantity)} {item.unit} · {priceText(item)}
          </span>
        </span>
      </label>
      <Button variant="ghost" size="icon" aria-label={`Editar ${item.name}`} onClick={onEdit}>
        <Pencil aria-hidden className="size-5" />
      </Button>
      <Button variant="ghost" size="icon" aria-label={`Remover ${item.name}`} onClick={onRemove}>
        <Trash2 aria-hidden className="size-5" />
      </Button>
    </li>
  );
}
