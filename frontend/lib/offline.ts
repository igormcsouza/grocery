import { get, set } from "idb-keyval";
import type { ListData, TickOp } from "./types";

/** The active list and the queued ticks live on the phone (IndexedDB) so the page works offline. */
export const loadList = async () => (await get<ListData>("list")) ?? null;
export const saveList = (list: ListData) => set("list", list);
export const loadQueue = async () => (await get<TickOp[]>("queue")) ?? [];
export const saveQueue = (queue: TickOp[]) => set("queue", queue);
/** Ask the phone not to clear the offline data. */
export const persistStorage = () => navigator.storage?.persist?.();
