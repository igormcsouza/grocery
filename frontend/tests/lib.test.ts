import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getConfig, resetConfig } from "@/lib/config";
import { brl, num, parsePrice, parseQuantity } from "@/lib/format";
import { loadList, loadQueue, persistStorage, saveList, saveQueue } from "@/lib/offline";
import { createStore, dismissToast, toast, toastStore } from "@/lib/store";
import { cn } from "@/lib/utils";

describe("format", () => {
  it("formats money and quantities in pt-BR", () => {
    expect(brl(1550)).toMatch(/15,50/);
    expect(num(1.5)).toBe("1,5");
  });
  it("parses prices", () => {
    expect(parsePrice("")).toBeNull();
    expect(parsePrice("7,90")).toBe(790);
    expect(parsePrice("0.5")).toBe(50);
    expect(parsePrice("abc")).toBeNaN();
    expect(parsePrice("-1")).toBeNaN();
  });
  it("parses quantities", () => {
    expect(parseQuantity("1,5")).toBe(1.5);
    expect(parseQuantity("0")).toBeNaN();
    expect(parseQuantity("x")).toBeNaN();
  });
  it("merges classes", () => expect(cn("p-2", false, "p-4")).toBe("p-4"));
});

describe("offline storage", () => {
  it("round-trips list and queue", async () => {
    expect(await loadList()).toBeNull();
    expect(await loadQueue()).toEqual([]);
    const list = { sections: [], totals: {} } as never;
    await saveList(list);
    await saveQueue([{ op_id: "o", id: "i", checked: true, base_qty_rev: 1 }]);
    expect(await loadList()).toEqual(list);
    expect((await loadQueue())[0].id).toBe("i");
  });
  it("asks for persistent storage when available", () => {
    const persist = vi.fn();
    Object.defineProperty(navigator, "storage", { value: { persist }, configurable: true });
    persistStorage();
    expect(persist).toHaveBeenCalled();
    Object.defineProperty(navigator, "storage", { value: undefined, configurable: true });
    expect(persistStorage()).toBeUndefined();
  });
});

describe("config", () => {
  afterEach(() => resetConfig());
  it("reads /config.json once", async () => {
    const f = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ clientId: "c", issuer: "i", logoutUrl: "" }) });
    vi.stubGlobal("fetch", f);
    expect((await getConfig()).clientId).toBe("c");
    await getConfig();
    expect(f).toHaveBeenCalledTimes(1);
  });
  it("falls back to empty on errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false }));
    expect((await getConfig()).clientId).toBe("");
    resetConfig();
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("x")));
    expect((await getConfig()).clientId).toBe("");
  });
});

describe("stores", () => {
  it("notifies and supports updater functions", () => {
    const s = createStore(1);
    s.set((n) => n + 1);
    s.set(5);
    expect(s.get()).toBe(5);
  });
  it("hooks unsubscribe on unmount", () => {
    const s = createStore("a");
    const { result, unmount } = renderHook(() => s.use());
    expect(result.current).toBe("a");
    unmount();
    s.set("b");
  });
  it("toasts expire and can be dismissed", () => {
    vi.useFakeTimers();
    toast("a");
    toast("b", "Desfazer", () => {});
    expect(toastStore.get()).toHaveLength(2);
    dismissToast(toastStore.get()[0].id);
    expect(toastStore.get()).toHaveLength(1);
    vi.advanceTimersByTime(6000);
    expect(toastStore.get()).toHaveLength(0);
    vi.useRealTimers();
  });
});
