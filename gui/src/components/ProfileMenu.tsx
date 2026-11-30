// The profile dropdown in the top bar: lists profiles and switches the active
// one. (Creating, renaming, duplicating, deleting and import/export join it
// in the profiles step.) Switching is safe: the engine releases every key
// and rebuilds without firing anything (server/host.py, Engine.set_profile).

import { AnimatePresence, motion } from "framer-motion";
import { Check, ChevronDown, CircleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { DURATION, EASE_OUT } from "../lib/layout";
import { store } from "../lib/store";
import type { ProfileSummary } from "../lib/types";
import { Icon } from "../ui/Icon";

export function ProfileMenu({ name, disabled }: { name: string; disabled: boolean }) {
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
        aria-label={`Profile: ${name}. Change profile`}
        className={[
          "flex h-8 items-center gap-2 rounded-control px-2 text-sm transition-colors duration-150 ease-out",
          "hover:bg-hover active:bg-border disabled:pointer-events-none disabled:opacity-40",
          open ? "bg-hover" : "",
        ].join(" ")}
      >
        <span className="text-fg-3">Profile</span>
        <span className="max-w-48 truncate font-medium text-fg-1">{name}</span>
        <Icon icon={ChevronDown} className="text-fg-2" />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: DURATION.press, ease: EASE_OUT }}
            className="absolute left-0 top-10 z-30 w-72 rounded-surface border border-border bg-surface p-1 shadow-pop"
          >
            {profiles === null ? (
              <p className="flex h-8 items-center px-2 text-sm text-fg-3">Loading profiles</p>
            ) : (
              <ul ref={list} role="listbox" aria-label="Profiles">
                {profiles.map((p) => (
                  <li key={p.file} role="option" aria-selected={p.active}>
                    <button
                      type="button"
                      disabled={!p.valid}
                      onClick={() => activate(p)}
                      title={p.valid ? p.file : `${p.file} has ${p.error_count} error(s), so it can't be activated`}
                      className={[
                        "flex h-8 w-full items-center gap-2 rounded-control px-2 text-left text-sm text-fg-1",
                        "transition-colors duration-150 ease-out hover:bg-hover focus-visible:bg-hover active:bg-border",
                        "disabled:pointer-events-none disabled:text-fg-3",
                      ].join(" ")}
                    >
                      <span className="flex w-4 justify-center text-accent">{p.active && <Icon icon={Check} />}</span>
                      <span className="flex-1 truncate">{p.name}</span>
                      {!p.valid && (
                        <span className="flex items-center gap-1 text-xs text-warn">
                          <Icon icon={CircleAlert} size={12} /> {p.error_count}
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
