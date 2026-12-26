"use client";
import { useEffect } from "react";
import { flushPending } from "@/lib/pending";
import { syncStore, toast } from "@/lib/store";

/** Imports receipts saved offline as soon as there is a connection (on load and when the signal returns). */
export function ReceiptSync() {
  const { signedIn } = syncStore.use();
  useEffect(() => {
    if (!signedIn) return;
    const sync = () =>
      void flushPending().then(({ imported, failed }) => {
        if (imported) toast(`${imported} nota(s) importada(s). Use "Fechar compra" para fechar a compra com ela.`);
        failed.forEach((f) => toast(`Nota não importada: ${f}`));
      });
    sync();
    addEventListener("online", sync);
    return () => removeEventListener("online", sync);
  }, [signedIn]);
  return null;
}
