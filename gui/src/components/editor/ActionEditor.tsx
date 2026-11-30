// One action slot: what happens on a press, a direction, a zone, "on", ...
// The choice of action types comes from the catalog (a switch's "off" can't
// be a hold, a knob step can't be a hold, ...). Optional slots get "None".

import type { ReactNode } from "react";
import { convertAction, errorAt, type ActionType } from "../../lib/draft";
import type { ActionJson, Catalog } from "../../lib/types";
import { Field, Segmented, TextInput } from "../../ui/Controls";
import { KeyComboPicker } from "./KeyComboPicker";
import { MacroEditor } from "./MacroEditor";

const LABELS: Record<ActionType, string> = { tap: "Tap", hold: "Hold", type: "Type", macro: "Macro" };

export interface ActionEditorProps {
  label: string; // "When pressed", "Left", "Zone 1"
  value: ActionJson | null | undefined;
  allowed: string[]; // action types this slot may use (from the catalog)
  optional: boolean; // offer "None"
  path: string; // where this action sits in the mapping, for errors: "action", "zones[1]"
  errors: Record<string, string>;
  catalog: Catalog;
  holdHint?: string;
  aside?: ReactNode; // shown at the end of the label row (a remove button, a live dot)
  onChange: (a: ActionJson | null) => void;
}

const HINTS: Record<ActionType, string> = {
  tap: "Pressed and released once.",
  hold: "Held down until you let go.",
  type: "Types the text exactly as written.",
  macro: "Runs the steps in order.",
};

export function ActionEditor({ label, value, allowed, optional, path, errors, catalog, holdHint, aside, onChange }: ActionEditorProps) {
  const types = allowed.filter((t): t is ActionType => t in LABELS);
  const options = [
    ...(optional ? [{ value: "none", label: "None" }] : []),
    ...types.map((t) => ({ value: t, label: LABELS[t] })),
  ];
  const current = value ? value.type : optional ? "none" : null;
  const own = errors[path] ?? null; // an error about the action as a whole

  return (
    <section className="flex flex-col gap-3" aria-label={label}>
      <Field error={own}>
        <div className="flex h-6 items-center justify-between gap-2">
          <span className="text-sm text-fg-2">{label}</span>
          {aside}
        </div>
        <Segmented
          label={`${label}: action`}
          value={current}
          options={options}
          onChange={(t) => onChange(t === "none" ? null : convertAction(value, t as ActionType))}
        />
      </Field>
      {value && (value.type === "tap" || value.type === "hold") && (
        <Field hint={value.type === "hold" ? (holdHint ?? HINTS.hold) : HINTS.tap}>
          <KeyComboPicker label={`${label} keys`} value={value.keys} catalog={catalog}
            error={errorAt(errors, `${path}.keys`)} onChange={(keys) => onChange({ ...value, keys })} />
        </Field>
      )}
      {value?.type === "type" && (
        <Field hint={HINTS.type} error={errorAt(errors, `${path}.text`)}>
          <TextInput label={`${label} text`} value={value.text} placeholder="Text to type"
            error={Boolean(errorAt(errors, `${path}.text`))} onChange={(text) => onChange({ ...value, text })} />
        </Field>
      )}
      {value?.type === "macro" && (
        <MacroEditor steps={value.steps} catalog={catalog} errors={errors} path={`${path}.steps`}
          onChange={(steps) => onChange({ ...value, steps })} />
      )}
    </section>
  );
}
