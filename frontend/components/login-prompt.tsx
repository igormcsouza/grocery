"use client";
import { ShoppingBasket } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { isConfigured } from "@/lib/auth";
import { Button } from "./ui/button";

export function LoginPrompt() {
  const [configured, setConfigured] = useState<boolean | null>(null);
  useEffect(() => {
    void isConfigured().then(setConfigured);
  }, []);
  return (
    <div className="flex flex-col items-center gap-3 py-16 text-center">
      <ShoppingBasket aria-hidden className="size-10 text-primary" />
      <h2 className="text-xl font-semibold">Lista de compras da casa</h2>
      <p className="max-w-sm text-sm text-muted-foreground">
        {configured === false ? "Entrar ainda não está configurado neste ambiente." : "Entre para ver e marcar a lista da sua casa."}
      </p>
      {configured !== false && (
        <Button asChild>
          <Link href="/login/">Entrar</Link>
        </Button>
      )}
    </div>
  );
}
