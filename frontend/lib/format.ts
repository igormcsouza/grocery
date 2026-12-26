export const brl = (centavos: number) => (centavos / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
export const num = (n: number) => Number(n).toLocaleString("pt-BR", { maximumFractionDigits: 3 });

/** "7,90" -> 790. Empty -> null (no price). Anything else that is not a non-negative amount -> NaN. */
export function parsePrice(text: string): number | null {
  const t = text.trim();
  if (!t) return null;
  const v = Number(t.replace(",", "."));
  return Number.isFinite(v) && v >= 0 ? Math.round(v * 100) : NaN;
}

/** Comma or dot decimal, greater than zero; NaN otherwise. */
export const parseQuantity = (text: string): number => {
  const v = Number(text.trim().replace(",", "."));
  return Number.isFinite(v) && v > 0 ? v : NaN;
};
