// Non-blocking notices: grid errors, engine warnings, "Switched to …".
// They never cover the grid and go away on their own.

import { AnimatePresence, motion } from "framer-motion";
import { CircleAlert, Info, TriangleAlert, X } from "lucide-react";
import { useEffect } from "react";
import { DURATION, EASE_OUT } from "../lib/layout";
import { store, type Toast } from "../lib/store";
import { Button } from "../ui/Button";
import { Icon } from "../ui/Icon";

const STYLE = {
  info: { icon: Info, cls: "text-fg-2", ms: 3500 },
  warning: { icon: TriangleAlert, cls: "text-warn", ms: 6000 },
  error: { icon: CircleAlert, cls: "text-bad", ms: 9000 },
} as const;

function ToastItem({ toast }: { toast: Toast }) {
  const { icon, cls, ms } = STYLE[toast.kind];
  useEffect(() => {
    const t = setTimeout(() => store.dismissToast(toast.id), ms);
    return () => clearTimeout(t);
  }, [toast.id, toast.at, ms]);
  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: DURATION.base, ease: EASE_OUT }}
      role={toast.kind === "error" ? "alert" : "status"}
      className="pointer-events-auto flex w-90 items-start gap-3 rounded-surface border border-border bg-surface py-2 pl-3 pr-2 text-sm shadow-pop"
    >
      <Icon icon={icon} className={`mt-1 shrink-0 ${cls}`} />
      <span className="flex-1 py-1 text-fg-1">
        {toast.text}
        {toast.count > 1 && <span className="ml-2 tabular-nums text-fg-3">×{toast.count}</span>}
      </span>
      <Button variant="ghost" icon onClick={() => store.dismissToast(toast.id)} aria-label="Dismiss">
        <Icon icon={X} />
      </Button>
    </motion.div>
  );
}

export function Toasts({ toasts }: { toasts: Toast[] }) {
  return (
    <div className="pointer-events-none fixed bottom-14 right-6 z-40 flex flex-col items-end gap-2">
      <AnimatePresence initial={false}>
        {toasts.map((t) => (
          <ToastItem key={t.id} toast={t} />
        ))}
      </AnimatePresence>
    </div>
  );
}
