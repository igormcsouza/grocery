"use client";
import { Checklist } from "@/components/checklist";
import { ListSkeleton } from "@/components/list-skeleton";
import { LoginPrompt } from "@/components/login-prompt";
import { ErrorState } from "@/components/states";
import { useGrocery } from "@/hooks/useGrocery";

export default function Home() {
  const { status, list, tick, act, remove, reload, conflicts, resolveConflict, stale } = useGrocery();
  if (status === "login") return <LoginPrompt />;
  if (status === "error") return <ErrorState title="Não foi possível carregar a lista" detail="Confira sua conexão." onRetry={reload} />;
  if (status === "loading" || !list) return <ListSkeleton />;
  return <Checklist list={list} tick={tick} act={act} remove={remove} conflicts={conflicts} resolveConflict={resolveConflict} stale={stale} />;
}
