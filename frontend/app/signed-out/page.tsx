import Link from "next/link";
import { Button } from "@/components/ui/button";

export default function SignedOut() {
  return (
    <div className="flex flex-col items-center gap-3 py-16 text-center">
      <h2 className="text-xl font-semibold">Você saiu</h2>
      <Button asChild>
        <Link href="/login/">Entrar de novo</Link>
      </Button>
    </div>
  );
}
