import { beforeEach, describe, expect, it, vi } from "vitest";

const um = vi.hoisted(() => ({ getUser: vi.fn(), signinRedirect: vi.fn(), signinCallback: vi.fn(), removeUser: vi.fn(), signinSilent: vi.fn(), signoutRedirect: vi.fn() }));
vi.mock("oidc-client-ts", () => ({
  UserManager: class {
    getUser = um.getUser;
    signinRedirect = um.signinRedirect;
    signinCallback = um.signinCallback;
    removeUser = um.removeUser;
    signoutRedirect = um.signoutRedirect;
    signinSilent = um.signinSilent;
  },
  WebStorageStateStore: class {},
}));

const loc = { hostname: "localhost", origin: "http://localhost", search: "", pathname: "/connect/", replace: vi.fn() };
const cfg = (c: object) => vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => c }));
const fresh = async () => {
  vi.resetModules();
  return import("@/lib/auth");
};

beforeEach(() => {
  vi.stubGlobal("location", { ...loc, replace: vi.fn() });
  localStorage.clear();
  sessionStorage.clear();
  Object.values(um).forEach((m) => m.mockReset());
});

describe("dev mode (localhost, no identity provider)", () => {
  it("mints a dev token and goes home", async () => {
    cfg({ clientId: "", issuer: "", logoutUrl: "" });
    const a = await fresh();
    expect(await a.isDev()).toBe(true);
    expect(await a.isConfigured()).toBe(true);
    expect(await a.getToken()).toBeNull();
    vi.stubGlobal("fetch", vi.fn().mockImplementation((u: string) => Promise.resolve({ ok: true, json: async () => (u === "/config.json" ? { clientId: "" } : { token: "T" }) })));
    await a.login();
    expect(localStorage.getItem("grocery_token")).toBe("T");
    expect(location.replace).toHaveBeenCalledWith("/");
    expect(await a.getToken()).toBe("T");
  });
  it("finishLogin logs in and logout goes to signed-out", async () => {
    cfg({ clientId: "" });
    const a = await fresh();
    vi.stubGlobal("fetch", vi.fn().mockImplementation((u: string) => Promise.resolve({ ok: true, json: async () => (u === "/config.json" ? { clientId: "" } : { token: "T" }) })));
    expect(await a.finishLogin()).toBeNull();
    await a.logout();
    expect(location.replace).toHaveBeenLastCalledWith("/signed-out/");
    expect(localStorage.getItem("grocery_token")).toBeNull();
  });
});

describe("not configured", () => {
  it("is not configured off localhost without a client id", async () => {
    vi.stubGlobal("location", { ...loc, hostname: "grocery.example" });
    cfg({ clientId: "" });
    const a = await fresh();
    expect(await a.isConfigured()).toBe(false);
    expect(await a.getToken()).toBeNull();
  });
});

describe("OIDC provider", () => {
  const conf = { clientId: "cid", issuer: "https://issuer", logoutUrl: "https://sso.example/logout" };
  beforeEach(() => {
    vi.stubGlobal("location", { ...loc, hostname: "grocery.example", origin: "https://grocery.example" });
  });
  it("returns the id token only while valid", async () => {
    cfg(conf);
    const a = await fresh();
    um.getUser.mockResolvedValueOnce({ expired: false, id_token: "ID" });
    expect(await a.getToken()).toBe("ID");
    um.getUser.mockResolvedValueOnce({ expired: true, id_token: "ID" });
    expect(await a.getToken()).toBeNull();
    um.getUser.mockResolvedValueOnce({ expired: false });
    expect(await a.getToken()).toBeNull();
    um.getUser.mockResolvedValueOnce(null);
    expect(await a.getToken()).toBeNull();
  });
  it("renews an expired token with the refresh token instead of signing the person out", async () => {
    cfg(conf);
    const a = await fresh();
    um.getUser.mockResolvedValueOnce({ expired: true, id_token: "OLD", refresh_token: "R" });
    um.signinSilent.mockResolvedValueOnce({ id_token: "NEW" });
    expect(await a.getToken()).toBe("NEW");
    um.getUser.mockResolvedValueOnce({ expired: true, id_token: "OLD", refresh_token: "R" });
    um.signinSilent.mockResolvedValueOnce(null);
    expect(await a.getToken()).toBeNull();
    um.getUser.mockResolvedValueOnce({ expired: true, id_token: "OLD", refresh_token: "R" });
    um.signinSilent.mockRejectedValueOnce(new Error("revoked"));
    expect(await a.getToken()).toBeNull(); // a refresh token that no longer works means a real sign-in
    um.getUser.mockResolvedValueOnce({ expired: false, refresh_token: "R" });
    expect(await a.getToken()).toBeNull(); // a valid user without an id token
  });
  it("starts the hosted login", async () => {
    cfg(conf);
    const a = await fresh();
    await a.login();
    expect(um.signinRedirect).toHaveBeenCalled();
  });
  it("finishLogin: error, callback with safe return, callback with unsafe return, no code", async () => {
    cfg(conf);
    const a = await fresh();
    vi.stubGlobal("location", { ...loc, hostname: "grocery.example", origin: "https://grocery.example", search: "?error=access_denied&error_description=Nope", replace: vi.fn() });
    expect(await a.finishLogin()).toBe("Nope");
    vi.stubGlobal("location", { ...loc, hostname: "grocery.example", origin: "https://grocery.example", search: "?error=access_denied", replace: vi.fn() });
    expect(await a.finishLogin()).toBe("access_denied");
    vi.stubGlobal("location", { ...loc, hostname: "grocery.example", origin: "https://grocery.example", search: "?code=abc", replace: vi.fn() });
    a.returnAfterLogin("/connect/?p=1");
    expect(await a.finishLogin()).toBeNull();
    expect(um.signinCallback).toHaveBeenCalled();
    expect(location.replace).toHaveBeenCalledWith("/connect/?p=1");
    a.returnAfterLogin("//evil.example");
    await a.finishLogin();
    expect(location.replace).toHaveBeenLastCalledWith("/");
    sessionStorage.clear();
    await a.finishLogin();
    expect(location.replace).toHaveBeenLastCalledWith("/");
    vi.stubGlobal("location", { ...loc, hostname: "grocery.example", origin: "https://grocery.example", search: "", replace: vi.fn() });
    await a.finishLogin();
    expect(um.signinRedirect).toHaveBeenCalled();
  });
  it("logout clears the hosted session too", async () => {
    cfg(conf);
    const a = await fresh();
    await a.logout();
    expect(um.removeUser).toHaveBeenCalled();
    expect((location.replace as ReturnType<typeof vi.fn>).mock.calls[0][0]).toContain("https://sso.example/logout?client_id=cid");
  });
  it("logout uses the standard end-session endpoint when no logout address is configured", async () => {
    cfg({ ...conf, logoutUrl: "" });
    const a = await fresh();
    await a.logout();
    expect(um.signoutRedirect).toHaveBeenCalledWith({ post_logout_redirect_uri: "https://grocery.example/signed-out/" });
  });
});

describe("profile", () => {
  const token = (claims: object) => `h.${btoa(JSON.stringify(claims)).replace(/\+/g, "-").replace(/\//g, "_")}.s`;
  it("reads the name and an https photo from the token", async () => {
    cfg({ clientId: "" });
    const a = await fresh();
    localStorage.setItem("grocery_token", token({ name: "Alex", picture: "https://img.example/a.png" }));
    expect(await a.getProfile()).toEqual({ name: "Alex", picture: "https://img.example/a.png" });
    localStorage.setItem("grocery_token", token({ preferred_username: "alex", picture: "http://insecure.example/a.png" }));
    expect(await a.getProfile()).toEqual({ name: "alex", picture: "" });
    localStorage.setItem("grocery_token", token({ sub: "x" }));
    expect(await a.getProfile()).toEqual({ name: "", picture: "" });
    localStorage.setItem("grocery_token", token({ picture: 5 }));
    expect((await a.getProfile()).picture).toBe("");
  });
  it("is empty when there is no token", async () => {
    cfg({ clientId: "" });
    const a = await fresh();
    expect(await a.getProfile()).toEqual({ name: "", picture: "" });
  });
});
