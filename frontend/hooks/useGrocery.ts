"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { loadList, loadQueue, persistStorage, saveList, saveQueue } from "@/lib/offline";
import { syncStore, toast } from "@/lib/store";
import type { Conflict, Item, ListData, TickOp } from "@/lib/types";

export type Status = "loading" | "ready" | "login" | "error";
/** Why the list on screen may be out of date: the session expired, or there is no connection. */
export type Stale = "signedOut" | "offline" | null;
const UNDO_MS = 6000;
const uid = () => crypto.randomUUID();

/** The checklist: list state, offline tick queue and saves. Ticks are stored on the phone first and synced when online. */
export function useGrocery() {
  const [status, setStatus] = useState<Status>("loading");
  const [list, setListState] = useState<ListData | null>(null);
  const listRef = useRef<ListData | null>(null);
  const queue = useRef<TickOp[]>([]);
  const [pending, setPending] = useState(0);
  const [stale, setStale] = useState<Stale>(null);
  const [conflicts, setConflicts] = useState<Conflict[]>([]);

  const setList = useCallback((next: ListData) => {
    listRef.current = next;
    setListState(next);
    return saveList(next);
  }, []);

  const refresh = useCallback(async (own: string[] = []) => {
    const fresh = await api<ListData>("/api/list");
    const known = new Set(listRef.current?.sections.flatMap((s) => s.items.map((i) => i.id)));
    for (const item of fresh.sections.flatMap((s) => s.items)) {
      if (listRef.current && !known.has(item.id) && !own.includes(item.id)) item.isNew = true; // added by someone else since the last look
      const queued = queue.current.find((q) => q.id === item.id);
      if (queued) item.checked = queued.checked;
    }
    await setList(fresh);
    setStale(null);
    setStatus("ready");
  }, [setList]);

  const flush = useCallback(async () => {
    if (!queue.current.length) return syncStore.set((s) => ({ ...s, state: navigator.onLine ? "ok" : "offline", label: undefined }));
    if (!navigator.onLine) return syncStore.set((s) => ({ ...s, state: "offline", label: `Offline · ${queue.current.length} pendentes` }));
    syncStore.set((s) => ({ ...s, state: "saving", label: undefined }));
    const sent = [...queue.current];
    try {
      const res = await api<{ id: string; status: string; reason?: Conflict["reason"]; quantity?: number }[]>("/api/items/check", {
        method: "POST",
        body: { changes: sent.map(({ id, checked, base_qty_rev }) => ({ id, checked, base_qty_rev })) },
      });
      queue.current = queue.current.filter((q) => !sent.includes(q));
      setPending(queue.current.length);
      await saveQueue(queue.current);
      const items = listRef.current!.sections.flatMap((s) => s.items); // a tick implies a loaded list
      const found = res.filter((r) => r.status === "conflict").map((r): Conflict => {
        const it = items.find((i) => i.id === r.id)!;
        return { id: r.id, name: it.name, reason: r.reason!, checked: sent.find((q) => q.id === r.id)!.checked, unit: it.unit, oldQuantity: it.quantity, quantity: r.quantity, extra: it.extra, unitPrice: it.unit_price ?? null };
      }); // asked of the shopper, never silently dropped
      if (found.length) setConflicts((c) => [...c, ...found]);
      await refresh();
      syncStore.set((s) => ({ ...s, state: "ok", label: undefined }));
    } catch (e) {
      const expired = e instanceof ApiError && e.status === 401;
      if (expired) setStale("signedOut");
      syncStore.set((s) => ({ ...s, state: "bad", label: expired ? "Sessão expirada" : "Não salvo · tentaremos de novo", signedIn: !expired }));
    }
  }, [refresh]);

  /** An edit or add: salvando, salvo or não salvo, with a retry that reuses the same operation id. */
  const act = useCallback(
    (fn: () => Promise<unknown>) => {
      async function run(): Promise<void> {
        syncStore.set((s) => ({ ...s, state: "saving", label: undefined, retry: undefined }));
        try {
          const done = await fn();
          await refresh(Array.isArray(done) ? done.map((i: { id: string }) => i.id) : []); // what I just created is not "novo"
          syncStore.set((s) => ({ ...s, state: "ok" }));
        } catch (e) {
          syncStore.set((s) => ({ ...s, state: "bad", label: undefined, retry: () => void run() }));
          toast(e instanceof ApiError && e.status === 401 ? "Sessão expirada. Entre novamente." : e instanceof Error ? e.message : "Erro");
        }
      }
      return run();
    },
    [refresh],
  );

  const tick = useCallback(
    async (item: Item, checked: boolean) => {
      const cur = listRef.current!;
      const next = { ...cur, sections: cur.sections.map((s) => ({ ...s, items: s.items.map((i) => (i.id === item.id ? { ...i, checked } : i)) })) };
      queue.current = [...queue.current.filter((q) => q.id !== item.id), { op_id: uid(), id: item.id, checked, base_qty_rev: item.qty_rev }]; // last tick wins
      setPending(queue.current.length);
      await Promise.all([setList(next), saveQueue(queue.current)]);
      await flush();
    },
    [flush, setList],
  );

  /** The shopper's answer to a conflicting offline tick: apply it anyway (or add the item back), or leave things as they are. */
  const resolveConflict = useCallback(
    (c: Conflict, apply: boolean) => {
      setConflicts((all) => all.filter((x) => x.id !== c.id));
      if (!apply) return refresh();
      if (c.reason === "removed") {
        // add it back as it was: quantity, unit, typed price, extra flag and its tick
        return act(async () => {
          const added = await api<{ id: string }[]>("/api/items", {
            method: "POST",
            body: { operation_id: uid(), items: [{ name: c.name, unit: c.unit, quantity: c.oldQuantity, extra: c.extra, ...(c.unitPrice != null && { unit_price: c.unitPrice }) }] },
          });
          if (c.checked && !c.extra) await api("/api/items/check", { method: "POST", body: { changes: [{ id: added[0].id, checked: true }] } }); // extras start ticked
          return added;
        });
      }
      return act(() => api("/api/items/check", { method: "POST", body: { changes: [{ id: c.id, checked: c.checked }] } }));
    },
    [act, refresh],
  );

  /** Optimistic removal with an undo window; the server call happens after it. */
  const remove = useCallback(
    (item: Item) => {
      const cur = listRef.current!;
      void setList({ ...cur, sections: cur.sections.map((s) => ({ ...s, items: s.items.filter((i) => i.id !== item.id) })).filter((s) => s.items.length) });
      const timer = setTimeout(() => void act(() => api("/api/items/remove", { method: "POST", body: { ids: [item.id] } })), UNDO_MS);
      toast(`${item.name} removido`, "Desfazer", () => {
        clearTimeout(timer);
        void refresh();
      }, UNDO_MS);
    },
    [act, refresh, setList],
  );

  useEffect(() => {
    void (async () => {
      void persistStorage();
      const [cached, q] = await Promise.all([loadList(), loadQueue()]);
      queue.current = q;
      setPending(q.length);
      if (cached) {
        listRef.current = cached;
        setListState(cached);
        setStatus("ready");
      }
      if (!(await getToken())) {
        syncStore.set((s) => ({ ...s, signedIn: false }));
        if (cached) setStale("signedOut"); // never show a saved copy as if it were current
        return void (!cached && setStatus("login"));
      }
      syncStore.set((s) => ({ ...s, signedIn: true }));
      try {
        await flush();
        await refresh();
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          setStale("signedOut");
          return void (!cached && setStatus("login"));
        }
        if (cached) {
          setStale("offline");
          syncStore.set((s) => ({ ...s, state: "offline", label: undefined }));
        } else setStatus("error");
      }
    })();
    const online = () => void flush();
    addEventListener("online", online);
    addEventListener("offline", online);
    return () => {
      removeEventListener("online", online);
      removeEventListener("offline", online);
    };
  }, [flush, refresh]);

  return { status, list, pending, stale, conflicts, resolveConflict, tick, act, remove, reload: () => { setStatus("loading"); void refresh().catch(() => setStatus("error")); } };
}
