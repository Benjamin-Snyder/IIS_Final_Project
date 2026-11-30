import type { ConnectionView, Tone } from "../lib/connection";

const DOT: Record<Tone, string> = {
  ok: "bg-ok",
  accent: "bg-accent",
  warn: "bg-warn",
  bad: "bg-bad",
};

export function ConnectionPill({ view, port }: { view: ConnectionView; port: string | null }) {
  return (
    <div
      className="flex h-9 items-center gap-2.5 rounded-full border border-line bg-surface-2 pl-3 pr-4 text-[13px]"
      title={port ? `Port: ${port}` : undefined}
      data-testid="connection"
    >
      <span className="relative flex h-2.5 w-2.5">
        {view.pulsing && (
          <span className={`absolute inline-flex h-full w-full rounded-full opacity-60 motion-safe:animate-ping ${DOT[view.tone]}`} />
        )}
        <span className={`relative inline-flex h-2.5 w-2.5 rounded-full ${DOT[view.tone]}`} />
      </span>
      <span className="font-medium text-ink">{view.label}</span>
      {view.detail && <span className="max-w-[220px] truncate text-muted">{view.detail}</span>}
    </div>
  );
}
