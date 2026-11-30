import { OctagonAlert } from "lucide-react";
import { useState } from "react";
import { api } from "../lib/api";
import { store } from "../lib/store";

/** Releases every key the engine holds and cancels queued actions. */
export function PanicButton({ disabled }: { disabled: boolean }) {
  const [busy, setBusy] = useState(false);
  const panic = async () => {
    setBusy(true);
    try {
      await api("/api/panic", { method: "POST" });
    } catch (e) {
      store.toast("error", `Panic failed: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };
  return (
    <button
      type="button"
      onClick={panic}
      disabled={disabled || busy}
      aria-label="Panic: release every key"
      title="Release every key the engine is holding"
      className="flex h-9 items-center gap-2 rounded-xl border border-bad/40 px-3.5 text-[13px] font-medium text-bad transition-colors duration-150 hover:bg-bad/10 active:bg-bad/20 disabled:cursor-not-allowed disabled:opacity-40"
    >
      <OctagonAlert size={16} strokeWidth={2.2} />
      Panic
    </button>
  );
}
