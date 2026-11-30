// Pick a key combo: click the field and press the keys (it records one combo,
// e.g. ⌘⇧4, or modifiers alone, e.g. ⇧, when you let go of them), or add keys
// one at a time from a searchable list of every key the engine knows. The
// list is how you get keys a browser can't see (media keys, Caps Lock) or
// combos the OS keeps for itself (⌘Tab, ⌘Space).
//
// Only catalog keys can ever end up in the combo (KeyboardEvent.code is
// mapped through the catalog's browser_codes), so it's valid by construction;
// the engine still checks it on save.

import { Plus, X } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { keyLabel } from "../../lib/describe";
import { comboKeys, joinCombo, MODIFIERS } from "../../lib/draft";
import type { Catalog } from "../../lib/types";
import { Button } from "../../ui/Button";
import { Cap } from "../../ui/Controls";
import { Icon } from "../../ui/Icon";

interface Props {
  label: string;
  value: string;
  onChange: (combo: string) => void;
  catalog: Catalog;
  error?: string | null;
}

const heldModifiers = (e: KeyboardEvent) =>
  MODIFIERS.filter((m) => ({ cmd: e.metaKey, ctrl: e.ctrlKey, alt: e.altKey, shift: e.shiftKey })[m]);

export function KeyComboPicker({ label, value, onChange, catalog, error }: Props) {
  const [recording, setRecording] = useState(false);
  const [held, setHeld] = useState<string[]>([]);
  const [note, setNote] = useState<string | null>(null);
  const peak = useRef<string[]>([]); // every modifier held during this recording
  const keys = comboKeys(value);
  const title = (k: string) => catalog.keys.groups.flatMap((g) => g.keys).find((x) => x.name === k)?.title || k;

  const start = () => {
    setRecording(true);
    setHeld([]);
    setNote(null);
    peak.current = [];
  };
  const stop = () => {
    setRecording(false);
    setHeld([]);
  };

  const onKeyDown = (e: KeyboardEvent) => {
    if (!recording) return; // Enter / Space click the button, which starts recording
    e.preventDefault();
    e.stopPropagation(); // Escape is a key here, not "close the panel"
    const mods = heldModifiers(e);
    const name = catalog.keys.browser_codes[e.code];
    if (name && MODIFIERS.includes(name)) {
      const now = [...new Set([...mods, name])];
      setHeld(now);
      peak.current = [...new Set([...peak.current, ...now])];
      return;
    }
    if (!name) {
      setNote("That key can't be recorded. Add it from the list instead.");
      return;
    }
    onChange(joinCombo([...mods, name]));
    stop();
  };

  const onKeyUp = (e: KeyboardEvent) => {
    if (!recording) return;
    e.preventDefault();
    e.stopPropagation();
    const mods = heldModifiers(e);
    setHeld(mods);
    if (mods.length === 0 && peak.current.length) {
      onChange(joinCombo(peak.current)); // modifiers alone, e.g. "shift"
      stop();
    }
  };

  const shown = recording ? held : keys;
  return (
    <div className="flex flex-col gap-2">
      <div className="flex gap-2">
        <button
          type="button"
          aria-label={`${label}: ${keys.length ? keys.map((k) => title(k)).join(" + ") : "no keys"}. ${recording ? "Recording: press the keys." : "Click to record."}`}
          aria-invalid={Boolean(error) || undefined}
          onClick={() => (recording ? stop() : start())}
          onKeyDown={onKeyDown}
          onKeyUp={onKeyUp}
          onBlur={stop}
          data-recording={recording}
          className={[
            "flex h-10 min-w-0 flex-1 items-center gap-1 rounded-control border bg-bg px-2 text-left",
            "transition-colors duration-150 ease-out",
            recording ? "border-accent" : error ? "border-bad" : "border-border hover:border-fg-3",
          ].join(" ")}
        >
          {shown.map((k) => (
            <Cap key={k} title={title(k)}>{keyLabel(k, catalog)}</Cap>
          ))}
          {shown.length === 0 && (
            <span className={`truncate text-sm ${recording ? "text-fg-2" : "text-fg-3"}`}>
              {recording ? "Press keys" : "Click, then press keys"}
            </span>
          )}
        </button>
        {keys.length > 0 && !recording && (
          <Button variant="ghost" icon size="lg" aria-label={`Clear ${label}`} onClick={() => onChange("")}>
            <Icon icon={X} />
          </Button>
        )}
        <KeySearch catalog={catalog} label={label} onPick={(k) => onChange(joinCombo([...keys, k]))} />
      </div>
      {error ? (
        <p className="text-xs text-bad" data-testid="field-error">{error}</p>
      ) : note ? (
        <p className="text-xs text-warn">{note}</p>
      ) : recording ? (
        <p className="text-xs text-fg-3">Press a combo, or hold modifiers and let go. Click again to stop.</p>
      ) : null}
    </div>
  );
}

/** "Add key": a searchable list of every key the engine knows, grouped. */
export function KeySearch({ catalog, label, onPick }: { catalog: Catalog; label: string; onPick: (key: string) => void }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const listId = useId();

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    return catalog.keys.groups
      .map((g) => ({
        name: g.name,
        keys: g.keys.filter((k) => !q || [k.name, k.label, k.title].some((s) => s.toLowerCase().includes(q))),
      }))
      .filter((g) => g.keys.length);
  }, [catalog, query]);
  const flat = groups.flatMap((g) => g.keys);

  useEffect(() => {
    if (!open) return;
    const outside = (e: MouseEvent) => !root.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", outside);
    return () => document.removeEventListener("mousedown", outside);
  }, [open]);

  const pick = (name: string) => {
    onPick(name);
    setOpen(false);
    setQuery("");
  };

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      setOpen(false);
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => (a + (e.key === "ArrowDown" ? 1 : flat.length - 1)) % Math.max(1, flat.length));
    } else if (e.key === "Enter" && flat[active]) {
      e.preventDefault();
      pick(flat[active].name);
    }
  };

  return (
    <div className="relative" ref={root}>
      <Button variant="secondary" size="lg" aria-haspopup="listbox" aria-expanded={open}
        aria-label={`Add a key to ${label}`} onClick={() => setOpen((o) => !o)}>
        <Icon icon={Plus} />
        Key
      </Button>
      {open && (
        <div className="absolute right-0 top-12 z-30 w-72 rounded-surface border border-border bg-surface p-1 shadow-pop">
          <input
            autoFocus
            role="combobox"
            aria-expanded="true"
            aria-controls={listId}
            aria-activedescendant={flat[active] ? `${listId}-${flat[active].name}` : undefined}
            aria-label="Search keys"
            placeholder="Search keys"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
            }}
            onKeyDown={onKeyDown}
            className="h-8 w-full rounded-control border border-border bg-bg px-2 text-sm text-fg-1 placeholder:text-fg-3"
          />
          <ul id={listId} role="listbox" aria-label="Keys" className="mt-1 max-h-64 overflow-auto">
            {groups.length === 0 && <li className="px-2 py-2 text-sm text-fg-3">No key matches</li>}
            {groups.map((g) => (
              <li key={g.name} role="presentation">
                <p className="px-2 pb-1 pt-2 text-xs font-medium uppercase tracking-wide text-fg-3">{g.name}</p>
                <ul role="presentation">
                  {g.keys.map((k) => {
                    const i = flat.indexOf(k);
                    return (
                      <li
                        key={k.name}
                        id={`${listId}-${k.name}`}
                        role="option"
                        aria-selected={i === active}
                        onMouseDown={(e) => {
                          e.preventDefault();
                          pick(k.name);
                        }}
                        onMouseEnter={() => setActive(i)}
                        className={`flex h-8 cursor-pointer items-center gap-2 rounded-control px-2 text-sm ${i === active ? "bg-hover" : ""}`}
                      >
                        <Cap>{keyLabel(k.name, catalog)}</Cap>
                        <span className="text-fg-1">{k.name}</span>
                        {k.title && <span className="truncate text-fg-3">{k.title}</span>}
                      </li>
                    );
                  })}
                </ul>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
