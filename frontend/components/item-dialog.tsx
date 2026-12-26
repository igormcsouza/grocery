"use client";
import { useState } from "react";
import { parsePrice, parseQuantity } from "@/lib/format";
import { UNITS, type Item } from "@/lib/types";
import { ActionButton } from "./action-button";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "./ui/dialog";
import { Input, Label, Select } from "./ui/input";

export type ItemInput = { name: string; quantity: string; unit: string; price: number | null };

/** Add (as an extra, ticked into the cart) or edit an item. Validates inline and keeps the input on error. */
export function ItemDialog({ open, item, onClose, onSubmit }: { open: boolean; item: Item | null; onClose: () => void; onSubmit: (v: ItemInput) => void }) {
  const [error, setError] = useState("");
  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const name = String(f.get("name")).trim();
    const qty = parseQuantity(String(f.get("quantity")));
    const price = parsePrice(String(f.get("price")));
    const err = !name ? "Informe o nome do item." : Number.isNaN(qty) ? "A quantidade deve ser maior que zero." : Number.isNaN(price) ? "Preço inválido." : "";
    setError(err);
    if (err) return;
    onSubmit({ name, quantity: String(qty), unit: String(f.get("unit")), price });
    onClose();
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogTitle>{item ? "Editar item" : "Adicionar item"}</DialogTitle>
        <DialogDescription className="sr-only">Nome, quantidade, unidade e preço do item</DialogDescription>
        <form onSubmit={submit} noValidate key={item?.id ?? "new"}>
          <Label htmlFor="f-name">Nome</Label>
          <Input id="f-name" name="name" autoComplete="off" defaultValue={item?.name} aria-invalid={!!error} aria-describedby="f-err" />
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label htmlFor="f-qty">Quantidade</Label>
              <Input id="f-qty" name="quantity" inputMode="decimal" defaultValue={item ? String(item.quantity).replace(".", ",") : "1"} />
            </div>
            <div>
              <Label htmlFor="f-unit">Unidade</Label>
              <Select id="f-unit" name="unit" defaultValue={item?.unit ?? "un"}>
                {UNITS.map((u) => (
                  <option key={u}>{u}</option>
                ))}
              </Select>
            </div>
          </div>
          <Label htmlFor="f-price">
            Preço unitário (R$) <span className="font-normal text-muted-foreground">opcional</span>
          </Label>
          <Input id="f-price" name="price" inputMode="decimal" autoComplete="off" defaultValue={item?.unit_price != null ? (item.unit_price / 100).toFixed(2).replace(".", ",") : ""} />
          <p id="f-err" role="alert" className="mt-2 text-sm text-destructive">
            {error}
          </p>
          <div className="mt-4 flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancelar
            </Button>
            <ActionButton type="submit">Salvar</ActionButton>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
