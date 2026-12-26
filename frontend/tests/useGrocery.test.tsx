import { act, renderHook, waitFor } from "@testing-library/react";
import { clear } from "idb-keyval";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useGrocery } from "@/hooks/useGrocery";
import { api as realApi, ApiError } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { loadList, loadQueue, saveList, saveQueue } from "@/lib/offline";
import { syncStore, toastStore } from "@/lib/store";
import { item, list } from "./helpers";

vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: vi.fn() }));
vi.mock("@/lib/auth", () => ({ getToken: vi.fn() }));
const api = vi.mocked(realApi);

function route(handlers: Record<string, (body?: any) => unknown>) {
  api.mockImplementation(async (path: string, init?: { body?: unknown }) => {
    const h = handlers[path];
    if (!h) throw new Error("unexpected " + path);
    return h(init?.body) as never;
  });
}
const online = (v: boolean) => Object.defineProperty(navigator, "onLine", { value: v, configurable: true });

beforeEach(async () => {
  await clear();
  vi.resetAllMocks();
  vi.mocked(getToken).mockResolvedValue("T");
  syncStore.set({ state: "ok", signedIn: false });
  toastStore.set([]);
  online(true);
});

describe("boot", () => {
  it("asks to sign in when there is no token and no cache", async () => {
    vi.mocked(getToken).mockResolvedValue(null);
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(result.current.status).toBe("login"));
    expect(syncStore.get().signedIn).toBe(false);
  });
  it("keeps showing the cached list when signed out, but says it is a saved copy", async () => {
    vi.mocked(getToken).mockResolvedValue(null);
    await saveList(list());
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(result.current.status).toBe("ready"));
    expect(result.current.stale).toBe("signedOut");
    expect(result.current.list?.sections[0].items[0].name).toBe("leite");
  });
  it("loads and caches the list, marking items added by others as new", async () => {
    await saveList(list([item()]));
    route({ "/api/list": () => list([item(), item({ id: "i2", name: "pão" })]) });
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(result.current.list?.sections[0].items).toHaveLength(2));
    const [a, b] = result.current.list!.sections[0].items;
    expect(a.isNew).toBeUndefined();
    expect(b.isNew).toBe(true);
    expect(syncStore.get().signedIn).toBe(true);
    expect((await loadList())!.sections[0].items).toHaveLength(2);
  });
  it("shows an error without cache, and goes offline with cache", async () => {
    api.mockRejectedValue(new Error("down"));
    const first = renderHook(() => useGrocery());
    await waitFor(() => expect(first.result.current.status).toBe("error"));
    await saveList(list());
    const second = renderHook(() => useGrocery());
    await waitFor(() => expect(syncStore.get().state).toBe("offline"));
    expect(second.result.current.status).toBe("ready");
    expect(second.result.current.stale).toBe("offline");
  });
  it("treats a 401 as signed out", async () => {
    api.mockRejectedValue(new ApiError(401));
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(result.current.status).toBe("login"));
    await saveList(list());
    const cached = renderHook(() => useGrocery());
    await waitFor(() => expect(cached.result.current.status).toBe("ready"));
    expect(cached.result.current.stale).toBe("signedOut"); // a 401 with a saved copy: flagged, not trusted
  });
  it("a saved copy stops being stale as soon as a refresh succeeds", async () => {
    await saveList(list());
    api.mockRejectedValueOnce(new Error("down"));
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(result.current.stale).toBe("offline"));
    route({ "/api/list": () => list([]) });
    act(() => result.current.reload());
    await waitFor(() => expect(result.current.stale).toBeNull());
    expect(result.current.list!.sections).toEqual([]); // the server's list (e.g. after a reset) replaces the old copy
  });
  it("reload refreshes, or errors", async () => {
    route({ "/api/list": () => list() });
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(result.current.status).toBe("ready"));
    api.mockRejectedValue(new Error("x"));
    act(() => result.current.reload());
    await waitFor(() => expect(result.current.status).toBe("error"));
    route({ "/api/list": () => list() });
    act(() => result.current.reload());
    await waitFor(() => expect(result.current.status).toBe("ready"));
  });
});

describe("ticks", () => {
  it("reports offline at boot with nothing queued, and only changes the ticked item", async () => {
    online(false);
    let ticked = false;
    route({ "/api/list": () => list([item({ checked: ticked }), item({ id: "i2", name: "pão" })]), "/api/items/check": () => ((ticked = true), []) });
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(result.current.status).toBe("ready"));
    expect(syncStore.get().state).toBe("offline");
    online(true);
    await act(() => result.current.tick(result.current.list!.sections[0].items[0], true));
    const [a, b] = result.current.list!.sections[0].items;
    expect([a.checked, b.checked]).toEqual([true, false]);
  });
  async function ready(items = [item()]) {
    route({ "/api/list": () => list(items), "/api/items/check": () => [{ id: "i1", status: "ok" }] });
    const hook = renderHook(() => useGrocery());
    await waitFor(() => expect(hook.result.current.status).toBe("ready"));
    return hook;
  }
  it("stores the tick locally, syncs it once and clears the queue", async () => {
    const { result } = await ready();
    await act(() => result.current.tick(result.current.list!.sections[0].items[0], true));
    expect(api).toHaveBeenCalledWith("/api/items/check", { method: "POST", body: { changes: [{ id: "i1", checked: true, base_qty_rev: 1 }] } });
    expect(await loadQueue()).toEqual([]);
    expect(result.current.pending).toBe(0);
    expect(syncStore.get().state).toBe("ok");
  });
  it("asks about conflicts instead of dropping the tick, and applies the shopper's answer", async () => {
    const { result } = await ready([item({ qty_rev: 1 })]);
    route({
      "/api/list": () => list([item()]),
      "/api/items/check": (b) => (b?.changes?.[0]?.base_qty_rev === undefined ? [{ id: "i1", status: "ok" }] : [{ id: "i1", status: "conflict", reason: "quantity_changed", quantity: 3 }]),
      "/api/x": () => [],
    });
    await act(() => result.current.tick(result.current.list!.sections[0].items[0], true));
    expect(result.current.conflicts).toEqual([expect.objectContaining({ id: "i1", reason: "quantity_changed", checked: true, quantity: 3, oldQuantity: 1 })]);
    await act(() => result.current.resolveConflict(result.current.conflicts[0], true)); // tick anyway
    expect(api).toHaveBeenLastCalledWith("/api/list");
    expect(api).toHaveBeenCalledWith("/api/items/check", { method: "POST", body: { changes: [{ id: "i1", checked: true }] } });
    expect(result.current.conflicts).toEqual([]);
  });
  it("conflicts on a removed item can be added back exactly as it was, or left removed", async () => {
    const { result } = await ready([item({ unit_price: 549, quantity: 6, unit: "L" })]);
    route({
      "/api/list": () => list([]),
      "/api/items/check": (b) => (b?.changes?.[0]?.id === "new" ? [{ id: "new", status: "ok" }] : [{ id: "i1", status: "conflict", reason: "removed" }]),
      "/api/items": () => [{ id: "new" }],
    });
    await act(() => result.current.tick(result.current.list!.sections[0].items[0], true));
    const c = result.current.conflicts[0];
    expect(c).toMatchObject({ reason: "removed", name: "leite", unit: "L", oldQuantity: 6, extra: false, unitPrice: 549, checked: true });
    await act(() => result.current.resolveConflict(c, true));
    expect(api).toHaveBeenCalledWith("/api/items", { method: "POST", body: { operation_id: expect.any(String), items: [{ name: "leite", unit: "L", quantity: 6, extra: false, unit_price: 549 }] } });
    expect(api).toHaveBeenCalledWith("/api/items/check", { method: "POST", body: { changes: [{ id: "new", checked: true }] } }); // its tick comes back too
    await act(() => result.current.tick({ ...item(), id: "i1" }, true).catch(() => {}));
    await act(() => result.current.resolveConflict(result.current.conflicts[0], false));
    expect(result.current.conflicts).toEqual([]);
  });
  it("adding back an extra needs no second tick (extras start ticked) and keeps a missing price empty", async () => {
    const { result } = await ready([item({ extra: true, checked: true })]);
    route({
      "/api/list": () => list([]),
      "/api/items/check": () => [{ id: "i1", status: "conflict", reason: "removed" }],
      "/api/items": () => [{ id: "new" }],
    });
    await act(() => result.current.tick(result.current.list!.sections[0].items[0], true));
    await act(() => result.current.resolveConflict(result.current.conflicts[0], true));
    expect(api).toHaveBeenCalledWith("/api/items", { method: "POST", body: { operation_id: expect.any(String), items: [{ name: "leite", unit: "un", quantity: 1, extra: true }] } });
    expect(api).not.toHaveBeenCalledWith("/api/items/check", { method: "POST", body: { changes: [{ id: "new", checked: true }] } });
  });
  it("keeps ticks queued while offline, with the last tick winning", async () => {
    const { result } = await ready();
    online(false);
    const it0 = result.current.list!.sections[0].items[0];
    await act(() => result.current.tick(it0, true));
    await act(() => result.current.tick(it0, false));
    expect(result.current.pending).toBe(1);
    expect(syncStore.get()).toMatchObject({ state: "offline", label: "Offline · 1 pendentes" });
    expect((await loadQueue())[0].checked).toBe(false);
    act(() => window.dispatchEvent(new Event("offline")));
  });
  it("syncs queued ticks on boot and when back online", async () => {
    await saveList(list());
    await saveQueue([{ op_id: "o", id: "i1", checked: true, base_qty_rev: 1 }]);
    route({ "/api/list": () => list(), "/api/items/check": () => [{ id: "i1", status: "ok" }] });
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(result.current.status).toBe("ready"));
    await waitFor(() => expect(api).toHaveBeenCalledWith("/api/items/check", expect.anything()));
    expect(result.current.pending).toBe(0);
    act(() => window.dispatchEvent(new Event("online")));
  });
  it("applies queued ticks over the server list", async () => {
    await saveQueue([{ op_id: "o", id: "i1", checked: true, base_qty_rev: 1 }]);
    route({ "/api/list": () => list(), "/api/items/check": () => { throw new Error("down"); } });
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(syncStore.get().label).toBe("Não salvo · tentaremos de novo"));
    await waitFor(() => expect(result.current.status).toBe("ready"));
    expect(result.current.list!.sections[0].items[0].checked).toBe(true);
    expect(result.current.pending).toBe(1);
  });
  it("marks an expired session on the page too", async () => {
    await saveList(list());
    await saveQueue([{ op_id: "o", id: "i1", checked: true, base_qty_rev: 1 }]);
    api.mockRejectedValue(new ApiError(401));
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(result.current.stale).toBe("signedOut"));
  });
  it("marks an expired session", async () => {
    await saveQueue([{ op_id: "o", id: "i1", checked: true, base_qty_rev: 1 }]);
    api.mockRejectedValue(new ApiError(401));
    renderHook(() => useGrocery());
    await waitFor(() => expect(syncStore.get().label).toBe("Sessão expirada"));
  });
});

describe("saves", () => {
  async function ready() {
    route({ "/api/list": () => list(), "/api/x": () => ({}) });
    const hook = renderHook(() => useGrocery());
    await waitFor(() => expect(hook.result.current.status).toBe("ready"));
    return hook;
  }
  it("act: salvando then salvo", async () => {
    const { result } = await ready();
    await act(() => result.current.act(() => api("/api/x")));
    expect(syncStore.get().state).toBe("ok");
  });
  it("act: an item I just added is not marked new, one added by someone else is", async () => {
    let items = [item()];
    route({ "/api/list": () => list(items), "/api/x": () => [{ id: "mine" }] });
    const { result } = renderHook(() => useGrocery());
    await waitFor(() => expect(result.current.status).toBe("ready"));
    items = [item(), item({ id: "mine", name: "meu" }), item({ id: "theirs", name: "dela" })];
    await act(() => result.current.act(() => api("/api/x")));
    const flags = Object.fromEntries(result.current.list!.sections[0].items.map((i) => [i.id, i.isNew]));
    expect(flags).toEqual({ i1: undefined, mine: undefined, theirs: true });
  });
  it("act: não salvo with a retry that runs the same call again", async () => {
    const { result } = await ready();
    const fn = vi.fn().mockRejectedValueOnce(new Error("sem rede")).mockResolvedValueOnce({});
    await act(() => result.current.act(fn));
    expect(syncStore.get().state).toBe("bad");
    expect(toastStore.get()[0].text).toBe("sem rede");
    await act(async () => syncStore.get().retry!());
    await waitFor(() => expect(syncStore.get().state).toBe("ok"));
    expect(fn).toHaveBeenCalledTimes(2);
  });
  it("act: explains an expired session and unknown errors", async () => {
    const { result } = await ready();
    await act(() => result.current.act(() => Promise.reject(new ApiError(401))));
    expect(toastStore.get().at(-1)!.text).toMatch(/Sessão expirada/);
    await act(() => result.current.act(() => Promise.reject("x")));
    expect(toastStore.get().at(-1)!.text).toBe("Erro");
  });
  it("remove: optimistic, undo cancels the server call", async () => {
    const { result } = await ready();
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    act(() => result.current.remove(result.current.list!.sections[0].items[0]));
    expect(result.current.list!.sections).toEqual([]);
    await act(async () => toastStore.get()[0].onAction!());
    await vi.advanceTimersByTimeAsync(7000);
    expect(api).not.toHaveBeenCalledWith("/api/items/remove", expect.anything());
    vi.useRealTimers();
  });
  it("remove: calls the server after the undo window", async () => {
    const { result } = await ready();
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    route({ "/api/list": () => list([]), "/api/items/remove": () => ({}) });
    act(() => result.current.remove(result.current.list!.sections[0].items[0]));
    await act(async () => void (await vi.advanceTimersByTimeAsync(6100)));
    expect(api).toHaveBeenCalledWith("/api/items/remove", { method: "POST", body: { ids: ["i1"] } });
    vi.useRealTimers();
  });
});
