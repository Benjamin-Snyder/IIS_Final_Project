// Form controls for the editors, built only from the design tokens. Each has
// hover, focus-visible (the global accent ring), disabled and error states.

import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

/** A labelled field with its error (red) or hint (quiet) underneath. */
export function Field({ label, error, hint, children, id }: {
  label?: string;
  error?: string | null;
  hint?: ReactNode;
  children: ReactNode;
  id?: string;
}) {
  return (
    <div className="flex flex-col gap-2">
      {label && (
        <label htmlFor={id} className="text-sm text-fg-2">
          {label}
        </label>
      )}
      {children}
      {error ? (
        <p className="text-xs text-bad" data-testid="field-error">{error}</p>
      ) : hint ? (
        <p className="text-xs text-fg-3">{hint}</p>
      ) : null}
    </div>
  );
}

/** One choice out of a few, as a row of segments (a radio group; arrow keys move). */
export function Segmented<T extends string>({ label, value, options, onChange, disabled }: {
  label: string;
  value: T | null;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  disabled?: boolean;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const at = options.findIndex((o) => o.value === value);
  const onKeyDown = (e: KeyboardEvent, i: number) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = (i + step + options.length) % options.length;
    onChange(options[next].value);
    refs.current[next]?.focus();
  };
  return (
    <div role="radiogroup" aria-label={label} className="flex h-8 gap-1 rounded-control border border-border p-1">
      {options.map((o, i) => {
        const checked = o.value === value;
        return (
          <button
            key={o.value}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="radio"
            aria-checked={checked}
            tabIndex={checked || (at < 0 && i === 0) ? 0 : -1}
            disabled={disabled}
            onClick={() => onChange(o.value)}
            onKeyDown={(e) => onKeyDown(e, i)}
            className={[
              "flex-1 rounded-control text-sm transition-colors duration-150 ease-out disabled:opacity-40",
              checked ? "bg-hover text-fg-1" : "text-fg-2 hover:text-fg-1",
            ].join(" ")}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

const inputClass = (error: boolean) =>
  [
    "h-8 w-full min-w-0 rounded-control border bg-bg px-2 text-sm text-fg-1 placeholder:text-fg-3",
    "transition-colors duration-150 ease-out disabled:opacity-40",
    error ? "border-bad" : "border-border hover:border-fg-3",
  ].join(" ");

export function TextInput({ value, onChange, error, label, placeholder, id }: {
  value: string;
  onChange: (v: string) => void;
  error?: boolean;
  label: string;
  placeholder?: string;
  id?: string;
}) {
  return (
    <input id={id} type="text" value={value} aria-label={label} aria-invalid={error || undefined}
      placeholder={placeholder} onChange={(e) => onChange(e.target.value)} className={inputClass(Boolean(error))} />
  );
}

/** A number field that lets you type freely ("1.", "") and reports a number,
 *  or null when it's empty (= use the default, shown as the placeholder). */
export function NumberInput({ value, onChange, label, unit, placeholder, error, disabled, id }: {
  value: number | undefined | null;
  onChange: (v: number | null) => void;
  label: string;
  unit?: string;
  placeholder?: string;
  error?: boolean;
  disabled?: boolean;
  id?: string;
}) {
  const [text, setText] = useState(value == null ? "" : String(value));
  useEffect(() => {
    // Follow changes made elsewhere (a slider, a reset), but not while the text means the same number.
    setText((t) => (Number(t) === value && t !== "" ? t : value == null ? "" : String(value)));
  }, [value]);
  return (
    <div className="relative">
      <input
        id={id}
        type="text"
        inputMode="decimal"
        value={text}
        aria-label={label}
        aria-invalid={error || undefined}
        placeholder={placeholder}
        disabled={disabled}
        onChange={(e) => {
          const t = e.target.value;
          setText(t);
          if (t.trim() === "") onChange(null);
          else if (Number.isFinite(Number(t))) onChange(Number(t));
        }}
        className={`${inputClass(Boolean(error))} tabular-nums ${unit ? "pr-10" : ""}`}
      />
      {unit && <span className="pointer-events-none absolute right-2 top-1 text-sm text-fg-3">{unit}</span>}
    </div>
  );
}

/** A slider with its value shown beside the label (tabular, so it doesn't jitter). */
export function Slider({ label, value, min, max, step, onChange, format, disabled }: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
  format: (v: number) => string;
  disabled?: boolean;
}) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center justify-between text-sm">
        <label htmlFor={id} className="text-fg-2">{label}</label>
        <span className="tabular-nums text-fg-1">{format(value)}</span>
      </div>
      <input id={id} type="range" min={min} max={max} step={step} value={value} disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))} className="h-6 w-full accent-accent disabled:opacity-40" />
    </div>
  );
}

/** A key cap: one key of a combo. */
export function Cap({ children, title }: { children: ReactNode; title?: string }) {
  return (
    <kbd title={title}
      className="inline-flex h-6 min-w-6 items-center justify-center rounded-control border border-border bg-surface px-2 font-sans text-sm text-fg-1">
      {children}
    </kbd>
  );
}
