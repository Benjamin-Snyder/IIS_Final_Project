import type { LucideIcon } from "lucide-react";

/** Every icon in the app: lucide, one size scale, one stroke width (DESIGN.md). */
export function Icon({ icon: Glyph, size = 16, className }: { icon: LucideIcon; size?: 12 | 16 | 20; className?: string }) {
  return <Glyph size={size} strokeWidth={1.5} absoluteStrokeWidth aria-hidden="true" className={className} />;
}
