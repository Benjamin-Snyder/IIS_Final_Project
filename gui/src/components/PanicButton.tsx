import { OctagonX } from "lucide-react";
import { useState } from "react";
import { api } from "../lib/api";
import { store } from "../lib/store";
import { Button } from "../ui/Button";
import { Icon } from "../ui/Icon";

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
    <Button variant="danger" onClick={panic} disabled={disabled || busy} aria-label="Panic: release every key"
      title="Release every key the engine is holding">
      <Icon icon={OctagonX} />
      Panic
    </Button>
  );
}
