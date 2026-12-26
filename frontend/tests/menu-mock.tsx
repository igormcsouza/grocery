import * as React from "react";

// Radix's menu needs real pointer events and focus management that jsdom lacks: render it inline for unit tests.
export const DropdownMenu = ({ children }: { children: React.ReactNode }) => <div>{children}</div>;
export const DropdownMenuTrigger = ({ children }: { children: React.ReactElement }) => children;
export const DropdownMenuContent = ({ children }: { children: React.ReactNode }) => <div role="menu">{children}</div>;
export const DropdownMenuSeparator = () => <hr />;
export function DropdownMenuItem({ children, onSelect, asChild }: { children: React.ReactElement; onSelect?: () => void; asChild?: boolean }) {
  return asChild ? React.cloneElement(children, { role: "menuitem" } as object) : <button role="menuitem" onClick={onSelect}>{children}</button>;
}
