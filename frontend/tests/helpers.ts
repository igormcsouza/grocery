import type { Item, ListData } from "@/lib/types";

export const item = (o: Partial<Item> = {}): Item => ({
  id: "i1", product_id: "p1", name: "leite", section: "outros", quantity: 1, unit: "un", checked: false, extra: false,
  qty_rev: 1, effective_price: 500, price_source: "receipt", price_stale: false, ...o,
}); // prettier-ignore

export const list = (items: Item[] = [item()], o: Partial<ListData> = {}): ListData => ({
  sections: items.length ? [{ name: "outros", items }] : [],
  totals: { full_list: 500, ticked_list: 0, ticked_extras: 0, in_cart: 0, missing_price: 0 },
  remaining: [],
  suggestions: [],
  ...o,
});
