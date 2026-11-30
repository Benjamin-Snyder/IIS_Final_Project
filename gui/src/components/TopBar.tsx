import { Grid2x2, Settings } from "lucide-react";
import type { ConnectionView } from "../lib/connection";
import type { GridState } from "../lib/store";
import { Button } from "../ui/Button";
import { Icon } from "../ui/Icon";
import { ConnectionStatus } from "./ConnectionStatus";
import { PanicButton } from "./PanicButton";
import { ProfileMenu } from "./ProfileMenu";

export function TopBar({ grid, view }: { grid: GridState; view: ConnectionView }) {
  const online = grid.socket === "open" && grid.synced;
  return (
    <header className="relative z-20 flex h-12 shrink-0 items-center gap-3 border-b border-border px-4">
      <div className="flex items-center gap-2 pl-2 pr-1">
        <Icon icon={Grid2x2} size={20} className="text-fg-1" />
        <span className="text-sm font-semibold text-fg-1">Modular Grid</span>
      </div>
      {grid.profile && (
        <>
          <span className="h-5 w-px bg-border" />
          <ProfileMenu name={grid.profile.name} disabled={!online} />
        </>
      )}
      <div className="flex-1" />
      {grid.dryRun && (
        <span
          className="flex h-6 items-center rounded-control border border-warn/40 px-2 text-xs font-medium text-warn"
          title="Dry run: actions are shown, but no keys are pressed"
        >
          Dry run
        </span>
      )}
      <ConnectionStatus view={view} port={grid.connection.port} />
      <span className="h-5 w-px bg-border" />
      <PanicButton disabled={!online} />
      <Button variant="ghost" icon disabled aria-label="Settings" title="Settings aren't available yet (see HANDOFF.md)">
        <Icon icon={Settings} />
      </Button>
    </header>
  );
}
