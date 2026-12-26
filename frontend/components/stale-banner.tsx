import { CloudOff, LogIn } from "lucide-react";
import Link from "next/link";
import type { Stale } from "@/hooks/useGrocery";
import { Button } from "./ui/button";

/** The list on screen is the copy saved on this phone, not the current one: say so, and say how to fix it. */
export function StaleBanner({ stale }: { stale: Stale }) {
  if (!stale) return null;
  const signedOut = stale === "signedOut";
  return (
    <div role="status" className="mb-4 flex items-center gap-3 rounded-xl border bg-card p-3 text-sm">
      {signedOut ? <LogIn aria-hidden className="size-5 flex-none text-destructive" /> : <CloudOff aria-hidden className="size-5 flex-none text-muted-foreground" />}
      <p className="flex-1">
        {signedOut
          ? "Sua sessão expirou. Esta é a última lista salva neste celular e pode estar desatualizada."
          : "Sem conexão. Esta é a última lista salva neste celular; suas marcações ficam guardadas."}
      </p>
      {signedOut && (
        <Button asChild size="sm">
          <Link href="/login/">Entrar</Link>
        </Button>
      )}
    </div>
  );
}
