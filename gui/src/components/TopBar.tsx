import { Settings } from "lucide-react";
import type { ConnectionView } from "../lib/connection";
import type { GridState } from "../lib/store";
import { ConnectionPill } from "./ConnectionPill";
import { PanicButton } from "./PanicButton";
import { ProfileMenu } from "./ProfileMenu";

function Logo() {
  return (
    <svg viewBox="0 0 32 32" className="h-7 w-7" aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="#1a1e26" />
      <g fill="#5b8cff">
        <rect x="7" y="7" width="8" height="8" rx="2.5" />
        <rect x="17" y="7" width="8" height="8" rx="2.5" opacity=".5" />
        <rect x="7" y="17" width="8" height="8" rx="2.5" opacity=".5" />
        <rect x="17" y="17" width="8" height="8" rx="2.5" />
      </g>
    </svg>
  );
}

export function TopBar({ grid, view }: { grid: GridState; view: ConnectionView }) {
  const online = grid.socket === "open" && grid.synced;
  return (
    <header className="relative z-20 flex h-16 shrink-0 items-center gap-3 border-b border-line bg-surface/85 px-6 backdrop-blur">
      <Logo />
      <span className="text-[15px] font-semibold tracking-tight">Modular Grid</span>
      <div className="mx-2 h-6 w-px bg-line" />
      <ProfileMenu name={grid.profile?.name ?? null} disabled={!online} />
      <div className="flex-1" />
      {grid.dryRun && (
        <span
          className="rounded-full border border-warn/40 px-3 py-1 text-[12px] font-medium uppercase tracking-wider text-warn"
          title="Dry run: actions are shown but no keys are pressed"
        >
          Dry run
        </span>
      )}
      <ConnectionPill view={view} port={grid.connection.port} />
      <PanicButton disabled={!online} />
      <button
        type="button"
        disabled
        aria-label="Settings (coming in a later step)"
        title="Settings arrive in a later step"
        className="flex h-9 w-9 items-center justify-center rounded-xl text-muted transition-colors duration-150 hover:bg-surface-2 disabled:opacity-40"
      >
        <Settings size={18} />
      </button>
    </header>
  );
}
