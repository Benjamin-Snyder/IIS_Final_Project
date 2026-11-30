// Non-blocking notices: grid errors, engine warnings, "Switched to …".
// They never cover the grid and go away on their own.

import { AnimatePresence, motion } from "framer-motion";
import { CircleAlert, Info, TriangleAlert, X } from "lucide-react";
import { useEffect } from "react";
import { store, type Toast } from "../lib/store";

const STYLE = {
  info: { icon: Info, cls: "text-accent", ms: 3500 },
  warning: { icon: TriangleAlert, cls: "text-warn", ms: 6000 },
  error: { icon: CircleAlert, cls: "text-bad", ms: 9000 },
} as const;

function ToastItem({ toast }: { toast: Toast }) {
  const { icon: Icon, cls, ms } = STYLE[toast.kind];
  useEffect(() => {
    const t = setTimeout(() => store.dismissToast(toast.id), ms);
    return () => clearTimeout(t);
  }, [toast.id, toast.at, ms]);
  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 12, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, x: 24 }}
      transition={{ duration: 0.2 }}
      role={toast.kind === "error" ? "alert" : "status"}
      className="pointer-events-auto flex w-[360px] items-start gap-3 rounded-2xl border border-line bg-surface-2/95 px-4 py-3 text-[13px] shadow-2xl shadow-black/50 backdrop-blur"
    >
      <Icon size={16} className={`mt-0.5 shrink-0 ${cls}`} />
      <span className="flex-1 leading-snug text-ink">
        {toast.text}
        {toast.count > 1 && <span className="ml-1.5 text-faint">×{toast.count}</span>}
      </span>
      <button
        type="button"
        onClick={() => store.dismissToast(toast.id)}
        aria-label="Dismiss"
        className="rounded-md p-0.5 text-faint transition-colors hover:text-ink"
      >
        <X size={14} />
      </button>
    </motion.div>
  );
}

export function Toasts({ toasts }: { toasts: Toast[] }) {
  return (
    <div className="pointer-events-none fixed bottom-16 right-6 z-40 flex flex-col items-end gap-2">
      <AnimatePresence initial={false}>
        {toasts.map((t) => (
          <ToastItem key={t.id} toast={t} />
        ))}
      </AnimatePresence>
    </div>
  );
}
