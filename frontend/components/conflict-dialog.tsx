import { num } from "@/lib/format";
import type { Conflict } from "@/lib/types";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "./ui/dialog";

/** A tick made offline met a change made elsewhere: the shopper decides, nothing is dropped silently. */
export function ConflictDialog({ conflict, onResolve }: { conflict: Conflict | undefined; onResolve: (c: Conflict, apply: boolean) => void }) {
  if (!conflict) return null;
  const removed = conflict.reason === "removed";
  return (
    <Dialog open onOpenChange={(o) => !o && onResolve(conflict, false)}>
      <DialogContent>
        <DialogTitle>{removed ? `${conflict.name} foi removido` : `${conflict.name} mudou`}</DialogTitle>
        <DialogDescription className="mb-4 text-sm text-muted-foreground">
          {removed
            ? `Você marcou este item, mas outra pessoa o removeu da lista. Quer adicionar de novo?`
            : `Você marcou este item com ${num(conflict.oldQuantity)} ${conflict.unit}, mas a quantidade agora é ${num(conflict.quantity ?? 0)}. Marcar mesmo assim?`}
        </DialogDescription>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => onResolve(conflict, false)}>
            {removed ? "Deixar removido" : "Deixar como está"}
          </Button>
          <Button onClick={() => onResolve(conflict, true)}>{removed ? "Adicionar de novo" : "Marcar mesmo assim"}</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
