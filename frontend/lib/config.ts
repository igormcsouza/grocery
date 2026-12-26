export type Config = { clientId: string; issuer: string; logoutUrl: string };
const EMPTY: Config = { clientId: "", issuer: "", logoutUrl: "" };
let cached: Promise<Config> | undefined;

/** Runtime config written at deploy time (`/config.json`): empty until an identity provider is configured. */
export const getConfig = (): Promise<Config> =>
  (cached ??= fetch("/config.json").then((r) => (r.ok ? r.json() : EMPTY), () => EMPTY));
export const resetConfig = () => (cached = undefined);
