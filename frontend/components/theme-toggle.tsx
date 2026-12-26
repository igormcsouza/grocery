"use client";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes"; // <ThemeProvider attribute="class" defaultTheme="system" enableSystem> in the root layout
import { useSyncExternalStore } from "react";
import { Button } from "@/components/ui/button";

export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  // The resolved theme only exists on the client: render the server's guess first so hydration matches.
  const mounted = useSyncExternalStore(() => () => {}, () => true, () => false);
  const dark = mounted && resolvedTheme === "dark";
  return (
    <Button variant="ghost" size="icon" aria-label={dark ? "Mudar para o tema claro" : "Mudar para o tema escuro"} onClick={() => setTheme(dark ? "light" : "dark")}>
      {dark ? <Sun aria-hidden className="size-5" /> : <Moon aria-hidden className="size-5" />}
    </Button>
  );
}
