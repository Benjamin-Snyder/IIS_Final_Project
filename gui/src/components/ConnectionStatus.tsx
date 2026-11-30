import type { ConnectionView, Tone } from "../lib/connection";

const DOT: Record<Tone, string> = { ok: "bg-ok", warn: "bg-warn", bad: "bg-bad", neutral: "bg-fg-3" };

/** A static status dot (no pulsing) with the connection in words. */
export function ConnectionStatus({ view, port }: { view: ConnectionView; port: string | null }) {
  return (
    <div className="flex h-8 items-center gap-2 text-sm" title={port ? `Port: ${port}` : undefined} data-testid="connection">
      <span className={`size-2 shrink-0 rounded-full ${DOT[view.tone]}`} />
      <span className="text-fg-1">{view.label}</span>
      {view.detail && <span className="max-w-56 truncate text-fg-3">{view.detail}</span>}
    </div>
  );
}
