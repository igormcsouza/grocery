import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/lib/api";
import * as auth from "@/lib/auth";

vi.mock("@/lib/auth", () => ({ API: "", getToken: vi.fn() }));

beforeEach(() => vi.mocked(auth.getToken).mockResolvedValue("T"));

describe("api", () => {
  it("sends the bearer token and JSON body", async () => {
    const f = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ a: 1 }) });
    vi.stubGlobal("fetch", f);
    expect(await api("/api/x", { method: "POST", body: { b: 2 } })).toEqual({ a: 1 });
    expect(f.mock.calls[0][1].headers.Authorization).toBe("Bearer T");
    expect(f.mock.calls[0][1].body).toBe('{"b":2}');
    await api("/api/x");
    expect(f.mock.calls[1][1].body).toBeUndefined();
  });
  it("returns undefined on 204", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 204 }));
    expect(await api("/api/x")).toBeUndefined();
  });
  it("throws ApiError with the server detail", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 400, json: async () => ({ detail: "bad unit" }) }));
    await expect(api("/api/x")).rejects.toMatchObject({ status: 400, message: "bad unit" });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500, json: async () => ({ detail: [1] }) }));
    await expect(api("/api/x")).rejects.toMatchObject({ status: 500, message: "HTTP 500" });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 502, json: async () => { throw new Error("x"); } }));
    await expect(api("/api/x")).rejects.toBeInstanceOf(ApiError);
  });
  it("throws 401 without calling fetch when signed out", async () => {
    vi.mocked(auth.getToken).mockResolvedValue(null);
    const f = vi.fn();
    vi.stubGlobal("fetch", f);
    await expect(api("/api/x")).rejects.toMatchObject({ status: 401 });
    expect(f).not.toHaveBeenCalled();
  });
});
