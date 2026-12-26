"use client";
import { User } from "lucide-react";
import { useState } from "react";

/** Profile photo, or a person glyph when there is none or it fails to load. Decorative: the button carries the label. */
export function Avatar({ picture, size = 36 }: { picture?: string; size?: number }) {
  const [broken, setBroken] = useState(false);
  if (picture && !broken)
    return <img src={picture} alt="" width={size} height={size} referrerPolicy="no-referrer" onError={() => setBroken(true)} className="rounded-full object-cover" style={{ width: size, height: size }} />;
  return (
    <span aria-hidden className="grid place-items-center rounded-full bg-muted text-muted-foreground" style={{ width: size, height: size }}>
      <User className="size-5" />
    </span>
  );
}
