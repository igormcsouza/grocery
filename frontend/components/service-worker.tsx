"use client";
import { useEffect } from "react";

/** Registers the app-shell cache so the page opens offline after one online visit. */
export function ServiceWorker() {
  useEffect(() => {
    if (process.env.NODE_ENV === "production") navigator.serviceWorker?.register("/sw.js").catch((e) => console.warn("sw", e));
  }, []);
  return null;
}
