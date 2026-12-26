"use client";
import { useEffect, useState } from "react";
import { ErrorState } from "@/components/states";
import { finishLogin, login } from "@/lib/auth";
import { Spinner } from "@/components/spinner";

export default function Login() {
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    void finishLogin().then(setError, (e) => setError(String(e)));
  }, []);
  if (error) return <ErrorState title="Não foi possível entrar" detail={error} onRetry={() => void login()} />;
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-muted-foreground">
      <Spinner label="Entrando" /> Entrando…
    </div>
  );
}
