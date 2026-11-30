// The app's buttons. Every variant has hover, active, focus-visible (global
// ring) and disabled states, built only from the design tokens.

import type { ComponentProps, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-accent-ink hover:bg-accent/90 active:bg-accent/80",
  secondary: "border border-border text-fg-1 hover:bg-hover active:bg-border",
  ghost: "text-fg-2 hover:bg-hover hover:text-fg-1 active:bg-border",
  danger: "border border-bad/40 text-bad hover:bg-bad/10 active:bg-bad/20",
};

// sm: inline fixes in a line of text; md: everywhere; lg: beside 40 px fields.
const SIZES: Record<Size, { text: string; icon: string }> = {
  sm: { text: "h-6 px-2 text-xs", icon: "h-6 w-6 text-sm" },
  md: { text: "h-8 px-3 text-sm", icon: "h-8 w-8 text-sm" },
  lg: { text: "h-10 px-3 text-sm", icon: "h-10 w-10 text-sm" },
};

export function Button({
  variant = "secondary",
  size = "md",
  icon = false,
  className = "",
  children,
  ...rest
}: ComponentProps<"button"> & { variant?: Variant; size?: Size; icon?: boolean; children: ReactNode }) {
  return (
    <button
      type="button"
      {...rest}
      className={[
        "inline-flex shrink-0 items-center justify-center gap-2 rounded-control font-medium",
        "transition-colors duration-150 ease-out disabled:pointer-events-none disabled:opacity-40",
        icon ? SIZES[size].icon : SIZES[size].text,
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
