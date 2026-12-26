import { get, set } from "idb-keyval";
import { api, ApiError } from "./api";

/** Receipt keys or QR addresses saved on the phone while offline; imported automatically when the connection is back. */
export const loadPending = async () => (await get<string[]>("pending-receipts")) ?? [];
export const savePending = (keys: string[]) => set("pending-receipts", keys);

let inflight: Promise<{ imported: number; failed: string[] }> | undefined;

/** Imports what was saved offline, one at a time. A receipt is removed from the phone only after the server has it;
 *  one the service rejects as invalid is dropped (and reported), anything else (no signal, signed out) stays. */
export function flushPending() {
  return (inflight ??= run().finally(() => (inflight = undefined)));
}

async function run() {
  const failed: string[] = [];
  let imported = 0;
  if (!navigator.onLine) return { imported, failed };
  const left = await loadPending();
  for (const key of [...left]) {
    try {
      await api("/api/receipts/qr", { method: "POST", body: { url: key } });
      imported++;
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 400)) break;
      failed.push(`${key.slice(0, 12)}…: ${e.message}`);
    }
    left.splice(left.indexOf(key), 1);
    await savePending(left);
  }
  if (imported) window.dispatchEvent(new Event("receipts-synced"));
  return { imported, failed };
}
