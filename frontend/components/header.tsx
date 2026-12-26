"use client";
import { CloudCheck, CloudOff, CircleAlert } from "lucide-react";
import Image from "next/image";
import { syncStore } from "@/lib/store";
import { AccountMenu } from "./account-menu";
import { ThemeToggle } from "./theme-toggle";
import { Spinner } from "./spinner";

const LABEL = { ok: "Salvo", saving: "Salvando", offline: "Offline", bad: "Não salvo" } as const;
const ICON = { ok: <CloudCheck aria-hidden className="size-4" />, saving: <Spinner label="" />, offline: <CloudOff aria-hidden className="size-4" />, bad: <CircleAlert aria-hidden className="size-4" /> };

/** Sync status as icon + text (never colour alone), announced politely. */
export function SyncPill() {
  const { state, label, retry } = syncStore.use();
  const tone = state === "ok" ? "text-success" : state === "bad" ? "text-destructive" : "text-muted-foreground";
  return (
    <span role="status" aria-live="polite" className={`inline-flex max-w-48 items-center gap-1.5 truncate rounded-full bg-muted px-3 py-1 text-sm ${tone}`}>
      {ICON[state]}
      {/* on small screens the icon alone says it (the text stays for screen readers); a failure always keeps its words */}
      <span className={state === "bad" ? "" : "sr-only sm:not-sr-only"}>{label ?? LABEL[state]}</span>
      {state === "bad" && retry && (
        <button className="min-h-6 underline" onClick={retry}>
          Tentar de novo
        </button>
      )}
    </span>
  );
}

export function Header() {
  return (
    <header className="sticky top-0 z-30 flex items-center gap-2 border-b bg-background/85 px-4 py-2 backdrop-blur">
      <Image src="/icon-192.png" alt="" width={32} height={32} className="rounded-lg" />
      <h1 className="flex-1 text-lg font-semibold tracking-tight">Compras</h1>
      <SyncPill />
      <ThemeToggle />
      <AccountMenu />
    </header>
  );
}
