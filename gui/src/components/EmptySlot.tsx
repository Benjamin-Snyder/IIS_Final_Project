import { useIsPresent } from "framer-motion";
import { Plug } from "lucide-react";

export function EmptySlot({ slot, note, loading }: { slot: number; note: string | null; loading?: boolean }) {
  const present = useIsPresent(); // see SlotCard: a leaving copy steps aside
  return (
    <section
      aria-label={`Slot ${slot}: empty`}
      aria-hidden={!present || undefined}
      inert={!present}
      data-testid={present ? `slot-${slot}` : undefined}
      data-node=""
      className={`flex h-full min-h-[360px] flex-col rounded-[26px] border-2 border-dashed border-line/80 p-4 ${loading ? "shimmer" : ""}`}
    >
      <span className="px-1 text-[11px] font-medium uppercase tracking-[0.16em] text-faint">Slot {slot}</span>
      <div className="flex flex-1 flex-col items-center justify-center gap-3 text-center">
        {!loading && (
          <>
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-surface-2 text-faint">
              <Plug size={20} />
            </span>
            <span className="text-[13px] text-muted">Plug in a node</span>
            {note && <span className="max-w-[200px] text-[11.5px] leading-snug text-faint">{note}</span>}
          </>
        )}
      </div>
    </section>
  );
}
