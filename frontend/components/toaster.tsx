"use client";
import { dismissToast, toastStore } from "@/lib/store";

export function Toaster() {
  const toasts = toastStore.use();
  return (
    <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-24 z-50 flex flex-col items-center gap-2 px-4">
      {toasts.map((t) => (
        <div key={t.id} className="pointer-events-auto flex items-center gap-3 rounded-lg bg-foreground py-2 pl-4 pr-2 text-background shadow-lg">
          <span>{t.text}</span>
          {t.action && (
            <button
              className="min-h-11 px-3 font-semibold underline"
              onClick={() => {
                t.onAction?.();
                dismissToast(t.id);
              }}
            >
              {t.action}
            </button>
          )}
        </div>
      ))}
    </div>
  );
}
