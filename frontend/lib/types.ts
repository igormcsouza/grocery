export type Item = {
  id: string;
  product_id: string;
  name: string;
  section: string;
  quantity: number;
  unit: string;
  checked: boolean;
  extra: boolean;
  qty_rev: number;
  unit_price?: number | null;
  effective_price: number | null;
  price_source: string | null;
  price_stale: boolean;
  price_approx?: boolean;
  price_range?: [number, number] | null;
  price_date?: string | null;
  isNew?: boolean;
};
export type Section = { name: string; items: Item[] };
export type Totals = { full_list: number; ticked_list: number; ticked_extras: number; in_cart: number; missing_price: number };
export type Suggestion = { product_id: string; name: string };
export type ListData = { sections: Section[]; totals: Totals; remaining: string[]; suggestions: Suggestion[] };
export type TickOp = { op_id: string; id: string; checked: boolean; base_qty_rev: number };
export const UNITS = ["un", "kg", "g", "L", "ml", "pacote", "caixa"] as const;

export type Conflict = {
  id: string;
  name: string;
  reason: "removed" | "quantity_changed";
  checked: boolean;
  unit: string;
  oldQuantity: number;
  quantity?: number;
  extra: boolean;
  unitPrice: number | null;
};
export type ReceiptSummary = { key: string; date: string; total: number | null; lines: number; source: string; warnings: string[] };
export type Trip = { id: string; closed_at: string; purchased_on: string; market: string | null; total_paid: number | null; paid_cash: number; paid_credit: number; receipt_key: string | null; forgot: string[] | null };
export type ReceiptLine = { index: number; description: string; quantity: number; unit: string; unit_price: number; total: number; product_id: string | null };
export type Review = {
  receipt: { key: string; total: number | null; warnings: string[] };
  lines: ReceiptLine[];
  unticked_on_receipt: string[];
  ticked_missing_from_receipt: string[];
  unmatched_lines: number[];
};
export type CloseResult =
  | { status: "needs_review"; unticked_on_receipt: string[]; ticked_missing_from_receipt: string[] }
  | { status: "needs_leftover_decision"; unticked: { id: string; name: string }[] }
  | { status: "closed"; trip: Trip & { estimate: number }; ask?: string; ask_payment?: string; duplicate?: boolean };
