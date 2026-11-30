// The editor for one control's mapping. Which editor you get comes from the
// control's KIND in the catalog (its mapping "shape"), never from the node
// name, like the engine:
//   action      a button: one action
//   on_off      a switch: actions for on and off, or keys held while it's on
//   directions  an axis: an action per direction, plus deadzone and release point
//   modes       a knob or distance sensor: zones, or steps
//
// A mapping with no actions left in it is removed (the control is unassigned).

import { useState } from "react";
import { signed } from "../../lib/describe";
import { errorAt } from "../../lib/draft";
import type { ActionJson, Catalog, ControlDef, KindDef, MappingJson, NodeTypeDef } from "../../lib/types";
import { Field, NumberInput, Segmented, Slider } from "../../ui/Controls";
import { ActionEditor } from "./ActionEditor";
import { KeyComboPicker } from "./KeyComboPicker";
import { ZoneEditor } from "./ZoneEditor";

export interface MappingEditorProps {
  slot: number;
  nodeType: NodeTypeDef;
  control: ControlDef;
  mapping: MappingJson | undefined;
  catalog: Catalog;
  errors: Record<string, string>; // this mapping's save errors, by path inside it
  live: number | undefined; // the control's current value
  onChange: (m: MappingJson | null) => void;
}

const title = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** Set (or, for null, remove) one field of a mapping. */
function withField(m: MappingJson, key: string, value: unknown): MappingJson {
  const { [key]: _old, ...rest } = m;
  return (value === null || value === undefined ? rest : { ...rest, [key]: value }) as MappingJson;
}

const hasAny = (m: MappingJson, keys: string[]) => keys.some((k) => m[k] !== undefined && m[k] !== null);

export function MappingEditor(props: MappingEditorProps) {
  const { control, catalog } = props;
  const kind = catalog.kinds[control.kind];
  if (!kind) return <p className="text-sm text-fg-3">This control's kind ({control.kind}) isn't known to this engine.</p>;
  const base: MappingJson = {
    ...(props.mapping?.label !== undefined ? { label: props.mapping.label } : {}),
    ...(props.mapping?._comment !== undefined ? { _comment: props.mapping._comment } : {}),
    slot: props.slot,
    node: props.nodeType.name,
    control: control.index,
  };
  const p = { ...props, kind, base };
  switch (kind.mapping.shape) {
    case "action":
      return <ButtonEditor {...p} />;
    case "on_off":
      return <SwitchEditor {...p} />;
    case "directions":
      return <AxisEditor {...p} />;
    case "modes":
      return <ModesEditor {...p} />;
    default:
      return <p className="text-sm text-fg-3">This control can't be assigned.</p>;
  }
}

type Inner = MappingEditorProps & { kind: KindDef; base: MappingJson };

function ButtonEditor({ mapping, kind, base, catalog, errors, onChange }: Inner) {
  return (
    <ActionEditor
      label="When pressed"
      value={mapping?.action as ActionJson | undefined}
      allowed={kind.mapping.actions ?? []}
      optional={false}
      path="action"
      errors={errors}
      catalog={catalog}
      holdHint="Held down while the button is."
      onChange={(a) => onChange(a ? { ...base, action: a } : null)}
    />
  );
}

function SwitchEditor({ mapping, kind, base, catalog, errors, onChange }: Inner) {
  const on = mapping?.on as ActionJson | undefined;
  const off = mapping?.off as ActionJson | undefined;
  const mode = on?.type === "hold" ? "hold" : "onoff";
  const set = (next: { on?: ActionJson | null; off?: ActionJson | null }) => {
    const m = withField(withField(base, "on", "on" in next ? next.on : on), "off", "off" in next ? next.off : off);
    onChange(hasAny(m, ["on", "off"]) ? m : null);
  };
  const onActions = (kind.mapping.on?.actions ?? []).filter((t) => t !== "hold");
  return (
    <div className="flex flex-col gap-6">
      {errors[""] && <p className="text-xs text-bad" data-testid="field-error">{errors[""]}</p>}
      <Field label="Works as">
        <Segmented
          label="Switch mode"
          value={mode}
          options={[{ value: "onoff", label: "On and off" }, { value: "hold", label: "Hold while on" }]}
          onChange={(v) =>
            v === "hold"
              ? onChange({ ...base, on: { type: "hold", keys: on && (on.type === "tap" || on.type === "hold") ? on.keys : "" } })
              : set({ on: on?.type === "hold" ? { type: "tap", keys: on.keys } : on, off: null })
          }
        />
      </Field>
      {mode === "hold" ? (
        <Field hint={`Held down while the switch is on, released when it turns off.`}>
          <KeyComboPicker label="Keys to hold" value={on?.type === "hold" ? on.keys : ""} catalog={catalog}
            error={errorAt(errors, "on")} onChange={(keys) => onChange({ ...base, on: { type: "hold", keys } })} />
        </Field>
      ) : (
        <>
          <ActionEditor label="When turned on" value={on} allowed={onActions} optional path="on" errors={errors}
            catalog={catalog} onChange={(a) => set({ on: a })} />
          <div className="border-t border-border pt-4">
            <ActionEditor label="When turned off" value={off} allowed={kind.mapping.off?.actions ?? []} optional path="off"
              errors={errors} catalog={catalog} onChange={(a) => set({ off: a })} />
          </div>
        </>
      )}
    </div>
  );
}

function AxisEditor({ mapping, kind, base, catalog, errors, control, live, onChange }: Inner) {
  const [neg, pos] = kind.mapping.directions?.[control.label] ?? ["negative", "positive"];
  const deadzone = typeof mapping?.deadzone === "number" ? mapping.deadzone : (catalog.defaults.deadzone ?? 0.3);
  const release = typeof mapping?.deactivate_at === "number" ? mapping.deactivate_at : (catalog.defaults.deactivate_at ?? 0.2);
  const current = mapping ?? base;
  const setDir = (dir: string, a: ActionJson | null) => {
    const m = withField(current, dir, a);
    onChange(hasAny(m, [neg, pos]) ? m : null);
  };
  return (
    <div className="flex flex-col gap-6">
      {errors[""] && <p className="text-xs text-bad" data-testid="field-error">{errors[""]}</p>}
      {[neg, pos].map((dir, i) => (
        <div key={dir} className={i ? "border-t border-border pt-4" : ""}>
          <ActionEditor label={title(dir)} value={current[dir] as ActionJson | undefined} allowed={kind.mapping.actions ?? []}
            optional path={dir} errors={errors} catalog={catalog} holdHint={`Held down while the stick is pushed ${dir}.`}
            onChange={(a) => setDir(dir, a)} />
        </div>
      ))}
      <div className="flex flex-col gap-4 border-t border-border pt-4">
        <AxisPreview value={live} deadzone={deadzone} release={release} neg={title(neg)} pos={title(pos)} />
        <Slider label="Deadzone" value={deadzone} min={0.05} max={0.95} step={0.01} format={(v) => v.toFixed(2)}
          disabled={!mapping}
          onChange={(v) => mapping && onChange({ ...mapping, deadzone: v, deactivate_at: Math.min(release, Number((v - 0.05).toFixed(2))) })} />
        <Slider label="Release at" value={release} min={0} max={Math.max(0, Number((deadzone - 0.01).toFixed(2)))} step={0.01}
          format={(v) => v.toFixed(2)} disabled={!mapping} onChange={(v) => mapping && onChange({ ...mapping, deactivate_at: v })} />
        <p className="text-xs text-fg-3">
          {mapping
            ? "A direction turns on past the deadzone and off again below the release point, so a stick resting near the edge doesn't flicker."
            : "Assign a direction first."}
        </p>
        {(errors.deadzone || errors.deactivate_at) && (
          <p className="text-xs text-bad" data-testid="field-error">{errors.deadzone ?? errors.deactivate_at}</p>
        )}
      </div>
    </div>
  );
}

/** The axis from -1 to 1: the deadzone band, the release points, and the stick right now. */
export function AxisPreview({ value, deadzone, release, neg, pos }: {
  value: number | undefined; deadzone: number; release: number; neg: string; pos: string;
}) {
  const at = (v: number) => `${((Math.max(-1, Math.min(1, v)) + 1) / 2) * 100}%`;
  return (
    <div className="flex flex-col gap-1" data-testid="axis-preview">
      <div className="relative h-8 rounded-control border border-border bg-bg">
        <div className="absolute inset-y-0 bg-hover" style={{ left: at(-deadzone), right: `calc(100% - ${at(deadzone)})` }} />
        {[-release, release].map((r) => (
          <div key={r} className="absolute inset-y-0 border-l border-dashed border-fg-3" style={{ left: at(r) }} />
        ))}
        {value !== undefined && (
          <div className="absolute inset-y-0 border-l-2 border-accent" style={{ left: at(value) }} data-testid="axis-live" />
        )}
      </div>
      <div className="flex justify-between text-xs text-fg-3">
        <span>{neg}</span>
        <span className="tabular-nums text-fg-2">{value === undefined ? "–" : signed(value)}</span>
        <span>{pos}</span>
      </div>
    </div>
  );
}

function defaultZones(kind: KindDef, base: MappingJson): MappingJson {
  const custom = kind.mapping.modes?.zones.boundaries === "custom";
  return custom
    ? { ...base, mode: "zones", boundaries: [10, 30], zones: [null, null, null] }
    : { ...base, mode: "zones", zones: [null, null] };
}

function ModesEditor(props: Inner) {
  const { mapping, kind, base, onChange } = props;
  const [mode, setMode] = useState<"zones" | "steps">(mapping?.mode === "steps" ? "steps" : "zones");
  const shown = mapping?.mode === mode ? mapping : undefined;
  return (
    <div className="flex flex-col gap-6">
      {props.errors[""] && <p className="text-xs text-bad" data-testid="field-error">{props.errors[""]}</p>}
      <Field label="Works in">
        <Segmented
          label="Mode"
          value={mode}
          options={[{ value: "zones", label: "Zones" }, { value: "steps", label: "Steps" }]}
          onChange={(v) => {
            setMode(v);
            onChange(v === "zones" ? defaultZones(kind, base) : null);
          }}
        />
      </Field>
      {mode === "zones" ? (
        <ZoneEditor mapping={shown ?? defaultZones(kind, base)} kindName={props.control.kind} kind={kind}
          catalog={props.catalog} errors={props.errors} live={props.live} onChange={onChange} />
      ) : (
        <StepsEditor {...props} mapping={shown} />
      )}
    </div>
  );
}

function StepsEditor({ mapping, kind, base, catalog, errors, onChange }: Inner) {
  const steps = kind.mapping.modes!.steps;
  const current = mapping ?? { ...base, mode: "steps" };
  const unit = kind.unit;
  const setDir = (dir: string, a: ActionJson | null) => {
    const m = withField(current, dir, a);
    onChange(hasAny(m, [steps.increase, steps.decrease]) ? m : null);
  };
  const setting = (name: "step" | "reverse_hysteresis", label: string, hint: string) => {
    const def = steps.settings[name]?.default;
    return (
      <Field label={label} hint={mapping ? hint : "Assign a direction first."} error={errors[name] ?? null}>
        <NumberInput label={label} unit={unit || undefined} value={mapping?.[name] as number | undefined}
          placeholder={def == null ? "" : String(def)} disabled={!mapping} error={Boolean(errors[name])}
          onChange={(v) => mapping && onChange(withField(mapping, name, v))} />
      </Field>
    );
  };
  return (
    <div className="flex flex-col gap-6">
      {[steps.decrease, steps.increase].map((dir, i) => (
        <div key={dir} className={i ? "border-t border-border pt-4" : ""}>
          <ActionEditor label={title(dir)} value={current[dir] as ActionJson | undefined} allowed={steps.actions}
            optional path={dir} errors={errors} catalog={catalog} onChange={(a) => setDir(dir, a)} />
        </div>
      ))}
      <div className="flex flex-col gap-6 border-t border-border pt-4">
        {setting("step", "Step size", `Fires once for every step of movement${unit ? ` (in ${unit})` : ""}.`)}
        {setting("reverse_hysteresis", "Turn-around margin",
          "Extra movement needed before it fires the other way, so jitter doesn't flip it back and forth.")}
      </div>
    </div>
  );
}
