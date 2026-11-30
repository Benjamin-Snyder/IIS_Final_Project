// A macro: steps that run in order. Tap a combo, press keys down, release
// them, type text, or wait. Steps can be added, removed and reordered (drag
// the handle, or focus it and use the arrow keys). A key pressed down and
// never released is flagged on its step, with a one-click fix.

import { Reorder, useDragControls } from "framer-motion";
import { GripVertical, Plus, X } from "lucide-react";
import { useRef } from "react";
import { formatCombo } from "../../lib/describe";
import { errorAt, unmatchedDowns } from "../../lib/draft";
import type { Catalog, MacroStepJson } from "../../lib/types";
import { Button } from "../../ui/Button";
import { NumberInput, TextInput } from "../../ui/Controls";
import { Icon } from "../../ui/Icon";
import { KeyComboPicker } from "./KeyComboPicker";

type StepType = "tap" | "down" | "up" | "text" | "delay_ms";

const TYPES: { value: StepType; label: string }[] = [
  { value: "tap", label: "Tap" },
  { value: "down", label: "Press" },
  { value: "up", label: "Release" },
  { value: "text", label: "Type" },
  { value: "delay_ms", label: "Wait" },
];

const typeOf = (s: MacroStepJson) => Object.keys(s)[0] as StepType;

function convert(s: MacroStepJson, type: StepType): MacroStepJson {
  const old = Object.values(s)[0];
  if (type === "delay_ms") return { delay_ms: typeof old === "number" ? old : 100 };
  if (type === "text") return { text: typeOf(s) === "text" ? String(old) : "" };
  const keys = typeOf(s) === "tap" || typeOf(s) === "down" || typeOf(s) === "up" ? String(old) : "";
  return { [type]: keys } as MacroStepJson;
}

interface Props {
  steps: MacroStepJson[];
  onChange: (steps: MacroStepJson[]) => void;
  catalog: Catalog;
  errors: Record<string, string>;
  path: string; // e.g. "action.steps"
}

/** Stable ids for the steps (Reorder needs them; steps have none). */
function useIds(count: number) {
  const ids = useRef<number[]>([]);
  const next = useRef(1);
  while (ids.current.length < count) ids.current.push(next.current++);
  if (ids.current.length > count) ids.current = ids.current.slice(0, count);
  return ids;
}

export function MacroEditor({ steps, onChange, catalog, errors, path }: Props) {
  const ids = useIds(steps.length);
  const unmatched = new Set(unmatchedDowns(steps));

  const set = (i: number, s: MacroStepJson) => onChange(steps.map((x, j) => (j === i ? s : x)));
  const remove = (i: number) => {
    ids.current.splice(i, 1);
    onChange(steps.filter((_, j) => j !== i));
  };
  const move = (from: number, to: number) => {
    if (to < 0 || to >= steps.length) return;
    const order = steps.map((_, i) => i);
    order.splice(to, 0, order.splice(from, 1)[0]);
    ids.current = order.map((i) => ids.current[i]);
    onChange(order.map((i) => steps[i]));
  };
  const onReorder = (newIds: number[]) => {
    const order = newIds.map((id) => ids.current.indexOf(id));
    ids.current = newIds;
    onChange(order.map((i) => steps[i]));
  };
  const listError = errors[path];

  return (
    <div className="flex flex-col gap-2">
      <Reorder.Group as="ol" axis="y" values={ids.current.slice(0, steps.length)} onReorder={onReorder}
        className="flex flex-col" aria-label="Macro steps">
        {steps.map((s, i) => (
          <Step
            key={ids.current[i]}
            id={ids.current[i]}
            index={i}
            count={steps.length}
            step={s}
            catalog={catalog}
            error={errorAt(errors, `${path}[${i}]`)}
            unreleased={unmatched.has(i)}
            onChange={(x) => set(i, x)}
            onRemove={() => remove(i)}
            onMove={(to) => move(i, to)}
            onAddRelease={() => onChange([...steps, { up: (s as { down: string }).down }])}
          />
        ))}
      </Reorder.Group>
      {steps.length === 0 && <p className="text-sm text-fg-3">No steps yet</p>}
      {listError && <p className="text-xs text-bad" data-testid="field-error">{listError}</p>}
      <div>
        <Button variant="secondary" onClick={() => onChange([...steps, { tap: "" }])}>
          <Icon icon={Plus} />
          Add step
        </Button>
      </div>
    </div>
  );
}

function Step({ id, index, count, step, catalog, error, unreleased, onChange, onRemove, onMove, onAddRelease }: {
  id: number;
  index: number;
  count: number;
  step: MacroStepJson;
  catalog: Catalog;
  error: string | null;
  unreleased: boolean;
  onChange: (s: MacroStepJson) => void;
  onRemove: () => void;
  onMove: (to: number) => void;
  onAddRelease: () => void;
}) {
  const drag = useDragControls();
  const type = typeOf(step);
  const value = Object.values(step)[0];
  const name = `Step ${index + 1}`;
  return (
    <Reorder.Item as="li" value={id} dragListener={false} dragControls={drag}
      className="flex flex-col gap-2 border-b border-border bg-surface py-3" data-testid="macro-step">
      <div className="flex items-center gap-2">
        <button
          type="button"
          aria-label={`Move ${name}. Use the arrow keys, or drag.`}
          onPointerDown={(e) => drag.start(e)}
          onKeyDown={(e) => {
            if (e.key === "ArrowUp" || e.key === "ArrowDown") {
              e.preventDefault();
              onMove(index + (e.key === "ArrowUp" ? -1 : 1));
            }
          }}
          disabled={count < 2}
          className="flex h-8 w-4 cursor-grab touch-none items-center justify-center rounded-control text-fg-3 hover:text-fg-1 disabled:cursor-default disabled:opacity-40"
        >
          <Icon icon={GripVertical} />
        </button>
        <span className="w-4 text-sm tabular-nums text-fg-3">{index + 1}</span>
        <select
          aria-label={`${name} type`}
          value={type}
          onChange={(e) => onChange(convert(step, e.target.value as StepType))}
          className="h-8 rounded-control border border-border bg-bg px-2 text-sm text-fg-1 transition-colors duration-150 ease-out hover:border-fg-3"
        >
          {TYPES.map((t) => (
            <option key={t.value} value={t.value}>{t.label}</option>
          ))}
        </select>
        <div className="flex-1" />
        <Button variant="ghost" icon aria-label={`Remove ${name}`} onClick={onRemove}>
          <Icon icon={X} />
        </Button>
      </div>
      <div className="pl-10">
        {type === "text" ? (
          <TextInput label={`${name} text`} value={String(value)} onChange={(t) => onChange({ text: t })}
            placeholder="Text to type" error={Boolean(error)} />
        ) : type === "delay_ms" ? (
          <NumberInput label={`${name} wait`} value={Number(value)} unit="ms" error={Boolean(error)}
            onChange={(v) => onChange({ delay_ms: v ?? 0 })} />
        ) : (
          <KeyComboPicker label={`${name} keys`} value={String(value)} catalog={catalog} error={null}
            onChange={(k) => onChange({ [type]: k } as MacroStepJson)} />
        )}
        {error && <p className="mt-2 text-xs text-bad" data-testid="field-error">{error}</p>}
        {unreleased && !error && (
          <div className="mt-2 flex items-center gap-2 text-xs text-warn" role="status">
            <span>{formatCombo(String(value), catalog)} stays pressed. Nothing is saved until it's released.</span>
            <Button variant="ghost" size="sm" onClick={onAddRelease}>Add release</Button>
          </div>
        )}
      </div>
    </Reorder.Item>
  );
}
