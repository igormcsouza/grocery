"use client";
import { ArrowDown, ArrowUp, Copy, Plug, LogOut, Receipt, Share2, UserPlus, WalletCards } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { getProfile, logout, type Profile } from "@/lib/auth";
import { syncStore, toast } from "@/lib/store";
import { Avatar } from "./avatar";
import { ActionButton } from "./action-button";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "./ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "./ui/dropdown-menu";
import { Input, Label } from "./ui/input";

type Panel = "invite" | "join" | "sections" | null;

/** One group: photo and name open the account menu (trip, spending, sharing, section order);
 *  the icon beside it signs out. The name is dropped on small screens to leave room. */
export function AccountMenu() {
  const { signedIn } = syncStore.use();
  const [profile, setProfile] = useState<Profile>({ name: "", picture: "" });
  const [panel, setPanel] = useState<Panel>(null);
  useEffect(() => {
    if (signedIn) void getProfile().then(setProfile);
  }, [signedIn]);
  if (!signedIn) return null;
  return (
    <>
      <div className="flex items-center rounded-full border bg-card">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" className="h-11 gap-2 rounded-full px-1.5 sm:pr-3" aria-label={profile.name ? `Conta de ${profile.name}` : "Conta"}>
              <Avatar picture={profile.picture} />
              {profile.name && <span className="hidden max-w-32 truncate text-sm font-medium sm:inline">{profile.name}</span>}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent>
            <DropdownMenuItem asChild>
              <Link href="/trip/">
                <Receipt aria-hidden className="size-4" />
                Fechar compra
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link href="/spending/">
                <WalletCards aria-hidden className="size-4" />
                Gastos
              </Link>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={() => setPanel("invite")}>
              <Share2 aria-hidden className="size-4" />
              Convidar para a casa
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={() => setPanel("join")}>
              <UserPlus aria-hidden className="size-4" />
              Entrar em outra casa
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link href="/connect/">
                <Plug aria-hidden className="size-4" />
                Apps conectados
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={() => setPanel("sections")}>
              <ArrowDown aria-hidden className="size-4" />
              Ordem das seções
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <Button variant="ghost" size="icon" className="rounded-full" aria-label="Sair" title="Sair" onClick={() => void logout()}>
          <LogOut aria-hidden className="size-5" />
        </Button>
      </div>
      {panel === "invite" && <InviteDialog onClose={() => setPanel(null)} />}
      {panel === "join" && <JoinDialog onClose={() => setPanel(null)} />}
      {panel === "sections" && <SectionsDialog onClose={() => setPanel(null)} />}
    </>
  );
}

function InviteDialog({ onClose }: { onClose: () => void }) {
  const [code, setCode] = useState("");
  const [members, setMembers] = useState(1);
  const [error, setError] = useState("");
  useEffect(() => {
    api<{ code: string }>("/api/household/invite", { method: "POST" }).then((r) => setCode(r.code), (e) => setError(e instanceof Error ? e.message : "Erro"));
    api<{ members: number }>("/api/household").then((h) => setMembers(h.members), () => {});
  }, []);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogTitle>Convidar para a casa</DialogTitle>
        <DialogDescription className="mb-3 text-sm text-muted-foreground">
          Hoje {members} pessoa(s) usam esta lista. Passe o código abaixo (vale 24 horas). A pessoa entra uma vez no Grocery, com a lista vazia, e usa “Entrar em outra casa”.
        </DialogDescription>
        {error ? (
          <p role="alert" className="text-sm text-destructive">{error}</p>
        ) : (
          <div className="flex items-center gap-2">
            <output aria-label="Código de convite" className="flex-1 rounded-lg bg-muted px-3 py-3 text-center font-mono text-lg tracking-wider">{code || "…"}</output>
            <Button variant="outline" size="icon" aria-label="Copiar código" disabled={!code} onClick={() => navigator.clipboard.writeText(code).then(() => toast("Código copiado"))}>
              <Copy aria-hidden className="size-4" />
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function JoinDialog({ onClose }: { onClose: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function join() {
    setBusy(true);
    setError("");
    try {
      await api("/api/household/join", { method: "POST", body: { code: code.trim() } });
      location.reload(); // the list is now the shared one
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? "Esta conta já tem uma lista. Só é possível entrar com a lista vazia." : e instanceof ApiError && e.status === 404 ? "Código inválido ou vencido." : e instanceof Error ? e.message : "Erro");
      setBusy(false);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogTitle>Entrar em outra casa</DialogTitle>
        <DialogDescription className="mb-2 text-sm text-muted-foreground">Digite o código que recebeu. Depois disso vocês compartilham a mesma lista.</DialogDescription>
        <Label htmlFor="join-code">Código</Label>
        <Input id="join-code" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" aria-invalid={!!error} aria-describedby="join-err" />
        <p id="join-err" role="alert" className="mt-2 min-h-5 text-sm text-destructive">{error}</p>
        <div className="mt-2 flex justify-end">
          <ActionButton pending={busy} disabled={!code.trim()} onClick={() => void join()}>
            Entrar
          </ActionButton>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function SectionsDialog({ onClose }: { onClose: () => void }) {
  const [order, setOrder] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<string[]>("/api/sections").then(setOrder, () => {});
  }, []);
  const move = (i: number, d: number) => setOrder((o) => { const n = [...o]; [n[i], n[i + d]] = [n[i + d], n[i]]; return n; });
  async function save() {
    setBusy(true);
    await api("/api/sections", { method: "PUT", body: { order } }).catch((e) => toast(e instanceof Error ? e.message : "Erro"));
    setBusy(false);
    onClose();
    location.reload();
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogTitle>Ordem das seções</DialogTitle>
        <DialogDescription className="mb-2 text-sm text-muted-foreground">A lista segue esta ordem. Ajuste para o caminho que vocês fazem no mercado.</DialogDescription>
        <ol>
          {order.map((s, i) => (
            <li key={s} className="flex items-center justify-between border-b py-1 last:border-b-0">
              <span>{s}</span>
              <span>
                <Button variant="ghost" size="icon" aria-label={`Subir ${s}`} disabled={i === 0} onClick={() => move(i, -1)}>
                  <ArrowUp aria-hidden className="size-4" />
                </Button>
                <Button variant="ghost" size="icon" aria-label={`Descer ${s}`} disabled={i === order.length - 1} onClick={() => move(i, 1)}>
                  <ArrowDown aria-hidden className="size-4" />
                </Button>
              </span>
            </li>
          ))}
        </ol>
        <div className="mt-3 flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>Cancelar</Button>
          <ActionButton pending={busy} onClick={() => void save()}>Salvar</ActionButton>
        </div>
      </DialogContent>
    </Dialog>
  );
}
