// A control's symbol from the catalog (△ ○ ✕ □ ↑ ↓ ← →), drawn as a lucide
// icon so every glyph has the same size and stroke as the rest of the app
// (font fallbacks draw these characters at random sizes). Anything else,
// like a zone number, stays text.

import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Circle, Square, Triangle, X, type LucideIcon } from "lucide-react";
import { Icon } from "./Icon";

const ICONS: Record<string, LucideIcon> = {
  "△": Triangle,
  "○": Circle,
  "✕": X,
  "□": Square,
  "↑": ArrowUp,
  "↓": ArrowDown,
  "←": ArrowLeft,
  "→": ArrowRight,
};

export function Glyph({ symbol, size = 12 }: { symbol: string; size?: 12 | 16 }) {
  const icon = ICONS[symbol];
  if (icon) return <Icon icon={icon} size={size} />;
  return <span className="tabular-nums">{symbol}</span>;
}
