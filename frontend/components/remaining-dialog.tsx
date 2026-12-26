import { num } from "@/lib/format";
import type { Item } from "@/lib/types";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "./ui/dialog";

/** "Ainda faltam": every unticked item, to check before paying. */
export function RemainingDialog({ open, items, onClose }: { open: boolean; items: Item[]; onClose: () => void }) {
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogTitle>Ainda faltam</DialogTitle>
        <DialogDescription className="sr-only">Itens ainda não marcados</DialogDescription>
        <ul>
          {items.length ? (
            items.map((i) => (
              <li key={i.id} className="border-b py-2 last:border-b-0">
                {num(i.quantity)} {i.unit} {i.name}
              </li>
            ))
          ) : (
            <li className="py-2">Nada falta. Pode fechar a compra.</li>
          )}
        </ul>
        <div className="mt-4 flex justify-end">
          <Button onClick={onClose}>Fechar</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
