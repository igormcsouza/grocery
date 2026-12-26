import { useSyncExternalStore } from "react";

/** Tiny external stores (toasts, sync status) shared between the page hook and the layout's header/toaster. */
export function createStore<T>(initial: T) {
  let state = initial;
  const listeners = new Set<() => void>();
  const get = () => state;
  const subscribe = (l: () => void) => {
    listeners.add(l);
    return () => void listeners.delete(l);
  };
  return {
    get,
    set(next: T | ((prev: T) => T)) {
      state = typeof next === "function" ? (next as (p: T) => T)(state) : next;
      listeners.forEach((l) => l());
    },
    use: () => useSyncExternalStore(subscribe, get, get),
  };
}

export type SyncState = "ok" | "saving" | "offline" | "bad";
export const syncStore = createStore<{ state: SyncState; label?: string; retry?: () => void; signedIn: boolean }>({ state: "ok", signedIn: false });

export type Toast = { id: number; text: string; action?: string; onAction?: () => void };
export const toastStore = createStore<Toast[]>([]);
let nextId = 1;
export function toast(text: string, action?: string, onAction?: () => void, ms = 6000) {
  const id = nextId++;
  toastStore.set((t) => [...t, { id, text, action, onAction }]);
  setTimeout(() => dismissToast(id), ms);
}
export const dismissToast = (id: number) => toastStore.set((t) => t.filter((x) => x.id !== id));
