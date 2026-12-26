import { UserManager, WebStorageStateStore } from "oidc-client-ts";
import { getConfig } from "./config";

const TOKEN_KEY = "grocery_token";
const RETURN_KEY = "grocery_return";
export const API = process.env.NEXT_PUBLIC_API_BASE ?? "";

/** Remember the page that needed a sign-in (e.g. the connector consent page) so /login/ can send you back to it. */
export const returnAfterLogin = (path: string) => sessionStorage.setItem(RETURN_KEY, path);
const takeReturn = () => {
  const path = sessionStorage.getItem(RETURN_KEY);
  sessionStorage.removeItem(RETURN_KEY);
  return path && /^\/(?![/\\])/.test(path) ? path : "/"; // same-origin paths only
};

/** Local development: no identity provider configured and the page runs on localhost, so the dev token endpoint is used. */
export const isDev = async () => !(await getConfig()).clientId && ["localhost", "127.0.0.1"].includes(location.hostname);
export const isConfigured = async () => !!(await getConfig()).clientId || (await isDev());

let manager: UserManager | undefined;
async function oidc() {
  const c = await getConfig();
  return (manager ??= new UserManager({
    authority: c.issuer,
    client_id: c.clientId,
    redirect_uri: `${location.origin}/login/`,
    response_type: "code",
    scope: "openid profile", // profile adds the photo claim shown on the sign-out button
    automaticSilentRenew: true,
    userStore: new WebStorageStateStore({ store: localStorage }),
  }));
}

/** The ID token the API validates, or null when signed out. An expired token is renewed with the refresh token (30 days)
 *  instead of treating the person as signed out: a phone reopened hours later should not ask for a new login. */
export async function getToken(): Promise<string | null> {
  if (await isDev()) return localStorage.getItem(TOKEN_KEY);
  if (!(await getConfig()).clientId) return null;
  const manager = await oidc();
  const user = await manager.getUser();
  if (user && !user.expired) return user.id_token ?? null;
  if (!user?.refresh_token) return null;
  try {
    return (await manager.signinSilent())?.id_token ?? null;
  } catch {
    return null; // the refresh token was revoked or expired: a real sign-in is needed
  }
}

/** Dev: mint a local token and go home. OIDC: redirect to the hosted login. */
export async function login() {
  if (!(await isDev())) return (await oidc()).signinRedirect();
  const res = await fetch(`${API}/api/dev/token`, { method: "POST" });
  localStorage.setItem(TOKEN_KEY, (await res.json()).token);
  location.replace("/");
}

/** /login/ landing: returns an error message to show (never redirects again on an OIDC error, which would loop). */
export async function finishLogin(): Promise<string | null> {
  const params = new URLSearchParams(location.search);
  if (params.has("error")) return params.get("error_description") ?? params.get("error");
  if (!(await isDev()) && params.has("code")) {
    await (await oidc()).signinCallback();
    location.replace(takeReturn());
  } else await login();
  return null;
}

/** Clears the local session and the provider's own; otherwise the next login signs straight back in. `logoutUrl` is for
 *  providers with no standard end-session endpoint (Amazon Cognito is one): without it the OIDC one is used. */
export async function logout() {
  localStorage.removeItem(TOKEN_KEY);
  if (await isDev()) return location.replace("/signed-out/");
  const c = await getConfig();
  const back = `${location.origin}/signed-out/`;
  const manager = await oidc();
  if (!c.logoutUrl) return manager.signoutRedirect({ post_logout_redirect_uri: back });
  await manager.removeUser();
  location.replace(`${c.logoutUrl}?${new URLSearchParams({ client_id: c.clientId, logout_uri: back })}`);
}

export type Profile = { name: string; picture: string };

/** Display name and photo from the ID token (`name`, `picture` claims). Cosmetic only: the server validates tokens. */
export async function getProfile(): Promise<Profile> {
  try {
    const payload = (await getToken())!.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const c = JSON.parse(atob(payload));
    const picture = typeof c.picture === "string" && c.picture.startsWith("https://") ? c.picture : ""; // https only
    return { name: String(c.name ?? c.preferred_username ?? c.username ?? ""), picture };
  } catch {
    return { name: "", picture: "" };
  }
}
