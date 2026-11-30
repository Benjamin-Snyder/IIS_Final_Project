// The app's buttons. Every variant has hover, active, focus-visible (global
// ring) and disabled states, built only from the design tokens.

import type { ComponentProps, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-accent-ink hover:bg-accent/90 active:bg-accent/80",
  secondary: "border border-border text-fg-1 hover:bg-hover active:bg-border",
  ghost: "text-fg-2 hover:bg-hover hover:text-fg-1 active:bg-border",
  danger: "border border-bad/40 text-bad hover:bg-bad/10 active:bg-bad/20",
};

export function Button({
  variant = "secondary",
  icon = false,
  className = "",
  children,
  ...rest
}: ComponentProps<"button"> & { variant?: Variant; icon?: boolean; children: ReactNode }) {
  return (
    <button
      type="button"
      {...rest}
      className={[
        "inline-flex h-8 shrink-0 items-center justify-center gap-2 rounded-control text-sm font-medium",
        "transition-colors duration-150 ease-out disabled:pointer-events-none disabled:opacity-40",
        icon ? "w-8" : "px-3",
        VARIANTS[variant],
        className,
      ].join(" ")}
    >
      {children}
    </button>
  );
}

/** A key cap hint, e.g. <Kbd>Esc</Kbd>. */
export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="inline-flex h-5 items-center rounded-control border border-border px-1 font-sans text-xs text-fg-2">
      {children}
    </kbd>
  );
}
