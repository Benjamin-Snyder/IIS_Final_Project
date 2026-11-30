// The profile dropdown in the top bar: lists profiles and switches the active
// one. (Creating, renaming, duplicating, deleting and import/export join it
// in the profiles step.) Switching is safe: the engine releases every key
// and rebuilds without firing anything (server/host.py, Engine.set_profile).

import { AnimatePresence, motion } from "framer-motion";
import { Check, ChevronDown, CircleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { store } from "../lib/store";
import type { ProfileSummary } from "../lib/types";

export function ProfileMenu({ name, disabled }: { name: string | null; disabled: boolean }) {
  const [open, setOpen] = useState(false);
  const [profiles, setProfiles] = useState<ProfileSummary[] | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);

  useEffect(() => {
    if (!open) return;
    api<ProfileSummary[]>("/api/profiles")
      .then(setProfiles)
      .catch((e) => store.toast("error", `Couldn't list profiles: ${(e as Error).message}`));
    const outside = (e: MouseEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", outside);
    return () => document.removeEventListener("mousedown", outside);
  }, [open]);

  useEffect(() => {
    if (open && profiles) list.current?.querySelector<HTMLButtonElement>("button:not(:disabled)")?.focus();
  }, [open, profiles]);

  const activate = async (p: ProfileSummary) => {
    setOpen(false);
    if (p.active) return;
    try {
      await api(`/api/profiles/${encodeURIComponent(p.file)}/activate`, { method: "POST" });
    } catch (e) {
      store.toast("error", `Couldn't switch to ${p.name}: ${(e as Error).message}`);
    }
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      setOpen(false);
      root.current?.querySelector<HTMLButtonElement>("button")?.focus();
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const items = [...(list.current?.querySelectorAll<HTMLButtonElement>("button:not(:disabled)") ?? [])];
    const at = items.indexOf(document.activeElement as HTMLButtonElement);
    items[(at + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]?.focus();
  };

  return (
    <div className="relative" ref={root} onKeyDown={onKeyDown}>
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`Profile: ${name ?? "none"}. Change profile`}
        className="flex h-9 items-center gap-2 rounded-xl px-3 text-[14px] font-medium text-ink transition-colors duration-150 hover:bg-surface-2 disabled:opacity-40"
      >
        <span className="text-muted">Profile</span>
        <span className="max-w-[200px] truncate">{name ?? "…"}</span>
        <ChevronDown size={15} className={`text-muted transition-transform duration-200 ${open ? "rotate-180" : ""}`} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: -6, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.98 }}
            transition={{ duration: 0.16 }}
            className="absolute left-0 top-11 z-30 w-72 overflow-hidden rounded-2xl border border-line bg-surface-2 p-1.5 shadow-2xl shadow-black/50"
          >
            {profiles === null ? (
              <p className="px-3 py-2.5 text-[13px] text-muted">Loading…</p>
            ) : (
              <ul ref={list} role="listbox" aria-label="Profiles">
                {profiles.map((p) => (
                  <li key={p.file} role="option" aria-selected={p.active}>
                    <button
                      type="button"
                      disabled={!p.valid}
                      onClick={() => activate(p)}
                      className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-[13px] transition-colors duration-150 hover:bg-surface-3 focus-visible:bg-surface-3 disabled:cursor-not-allowed disabled:opacity-50"
                      title={p.valid ? p.file : `${p.file} has ${p.error_count} error(s), so it can't be activated`}
                    >
                      <span className="w-4 text-accent">{p.active && <Check size={15} />}</span>
                      <span className="flex-1 truncate">{p.name}</span>
                      {!p.valid && (
                        <span className="flex items-center gap-1 text-warn">
                          <CircleAlert size={13} /> {p.error_count}
                        </span>
                      )}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
