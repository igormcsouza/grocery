"use client";
import { ArrowLeftRight, Wallet } from "lucide-react";
import Image from "next/image";
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { ActionButton } from "@/components/action-button";
import { ClientIcon } from "@/components/client-icon";
import { ErrorState } from "@/components/states";
import { Spinner } from "@/components/spinner";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import { returnAfterLogin } from "@/lib/auth";

// Only the server's one known finance client can hold this scope, so it (never the client's name) picks the branding.
const SPENDING = "grocery:spending.read";

type Pending = { client_name: string; scope: string; already_connected: boolean };
type Connection = { id: string; name: string; scope: string };

const AppMark = ({ name, icon }: { name: string; icon: React.ReactNode }) => (
  <span className="flex flex-col items-center gap-2 text-sm font-medium">
    {icon}
    {name}
  </span>
);

/** Consent screen: the OAuth server sends you here to approve or deny a chat connector (Claude, ChatGPT) or the finance app. */
export default function Connect() {
  // The request id from ?p=: "" while prerendering (static export), the real value once on the client.
  const pending = useSyncExternalStore(
    () => () => {},
    () => new URLSearchParams(location.search).get("p") ?? "",
    () => "",
  );
  const [request, setRequest] = useState<Pending | null>(null);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [connections, setConnections] = useState<Connection[] | null>(null);

  const toLogin = () => {
    returnAfterLogin(location.pathname + location.search);
    location.replace("/login/");
  };
  const fail = (e: unknown) =>
    e instanceof ApiError && e.status === 401 ? toLogin() : setError(true);

  const load = useCallback(() => {
    if (pending)
      api<Pending>(`/api/mcp/pending/${pending}`).then(setRequest, fail);
    api<Connection[]>("/api/mcp/connections").then(setConnections, fail);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pending]);
  useEffect(load, [load]);

  async function decide(approve: boolean) {
    setBusy(true);
    try {
      const { redirect_url } = await api<{ redirect_url: string }>(
        "/api/mcp/consent",
        { method: "POST", body: { pending_id: pending, approve } },
      );
      location.replace(redirect_url);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) load(); // someone connected meanwhile: show that instead
      else fail(e);
      setBusy(false);
    }
  }
  async function disconnect(id: string) {
    try {
      await api(`/api/mcp/connections/${id}`, { method: "DELETE" });
      load(); // a pending finance app request may be possible now
    } catch (e) {
      fail(e);
    }
  }

  if (error)
    return (
      <ErrorState
        title="Pedido inválido ou expirado"
        detail="Comece a conexão de novo no app que você estava conectando."
      />
    );
  const spending = request?.scope === SPENDING;
  const taken = !!request?.already_connected;
  const buttons = (deny: string, allow: string) => (
    <div className="flex justify-end gap-2">
      <Button
        variant="outline"
        disabled={busy}
        onClick={() => void decide(false)}
      >
        {deny}
      </Button>
      {!taken && (
        <ActionButton pending={busy} onClick={() => void decide(true)}>
          {allow}
        </ActionButton>
      )}
    </div>
  );
  return (
    <>
      <h2 className="mb-3 text-xl font-semibold">
        {spending ? "Conectar ao app de finanças" : "Conectar um app de IA"}
      </h2>
      {pending && !request && <Spinner label="Carregando" />}
      {request && spending && (
        <section className="mb-6 space-y-4 rounded-xl border bg-card p-4">
          <div
            role="img"
            aria-label="App de finanças e Grocery"
            className="flex items-center justify-center gap-6"
          >
            <AppMark name="App de finanças" icon={<Wallet aria-hidden className="size-14" />} />
            <ArrowLeftRight
              aria-hidden
              className="mb-7 size-6 text-muted-foreground"
            />
            <AppMark
              name="Grocery"
              icon={<Image src="/icon-192.png" alt="" width={56} height={56} className="rounded-xl" />}
            />
          </div>
          {taken ? (
            <div role="alert">
              <p className="font-semibold">Já conectado a outro workspace</p>
              <p className="text-sm text-muted-foreground">
                Esta casa só pode ter uma conexão com o app de finanças. Para
                conectar este workspace, desconecte a atual em Conexões ativas,
                abaixo.
              </p>
            </div>
          ) : (
            <>
              <p>
                O app de finanças vai ver <b>o total gasto em mercado por mês</b> da
                sua casa, com a divisão entre débito/Pix e crédito, o número de
                compras e a data da última.
              </p>
              <p className="text-sm text-muted-foreground">
                Ele não vê nem altera a lista, os itens ou as notas. Qualquer
                pessoa da casa pode desconectar quando quiser.
              </p>
            </>
          )}
          {buttons("Cancelar", "Confirmar")}
        </section>
      )}
      {request && !spending && (
        <section className="mb-6 rounded-xl border bg-card p-4">
          <p className="mb-4 flex items-start gap-2">
            <ClientIcon
              name={request.client_name}
              className="mt-0.5 size-5 shrink-0"
            />
            <span>
              <b>{request.client_name}</b> quer ler e alterar a lista de compras
              da sua casa. Você pode desconectar quando quiser.
            </span>
          </p>
          {buttons("Negar", "Permitir")}
        </section>
      )}
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
        Conexões ativas
      </h3>
      <ul className="overflow-hidden rounded-xl border bg-card">
        {connections?.length ? (
          connections.map((c) => (
            <li
              key={c.id}
              className="flex items-center justify-between gap-3 border-b px-4 py-2 last:border-b-0"
            >
              <span className="flex items-center gap-3">
                {c.scope === SPENDING ? (
                  <Wallet aria-hidden className="size-5" />
                ) : (
                  <ClientIcon name={c.name} />
                )}
                <span>
                  {c.name}
                  {c.scope === SPENDING && (
                    <span className="block text-sm text-muted-foreground">
                      Só leitura: total gasto em mercado por mês
                    </span>
                  )}
                </span>
              </span>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void disconnect(c.id)}
              >
                Desconectar
              </Button>
            </li>
          ))
        ) : (
          <li className="px-4 py-3 text-muted-foreground">
            Nenhuma conexão ainda.
          </li>
        )}
      </ul>
    </>
  );
}
