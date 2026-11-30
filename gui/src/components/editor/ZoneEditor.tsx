// Zones: the range split into parts, each with its own action (or none).
// Distance zones have boundaries you set (drag the handles on the bar, or
// focus one and use the arrow keys; Shift moves 10 times as far). Knob zones
// are always equal, so you only choose how many.

import { Minus, Plus } from "lucide-react";
import { useRef, useState } from "react";
import { zoneBoundaries, zoneLabels } from "../../lib/describe";
import { errorAt } from "../../lib/draft";
import type { ActionJson, Catalog, KindDef, MappingJson } from "../../lib/types";
import { Button } from "../../ui/Button";
import { Field, NumberInput } from "../../ui/Controls";
import { Icon } from "../../ui/Icon";
import { ActionEditor } from "./ActionEditor";

interface Props {
  mapping: MappingJson; // mode "zones"
  kindName: string;
  kind: KindDef;
  catalog: Catalog;
  errors: Record<string, string>;
  live: number | undefined;
  onChange: (m: MappingJson) => void;
}

/** The bar's far end: a bit past the last boundary, not the whole 400 cm. */
export function barMax(boundaries: number[], [, hi]: [number, number], custom: boolean) {
  if (!custom) return hi;
  return Math.min(hi, Math.max(60, Math.ceil(((boundaries.at(-1) ?? 0) * 1.5) / 10) * 10));
}

const round = (v: number, step: number) => Math.round(v / step) * step;

export function ZoneEditor({ mapping, kindName, kind, catalog, errors, live, onChange }: Props) {
  const zonesMode = kind.mapping.modes!.zones;
  const custom = zonesMode.boundaries === "custom";
  const [lo, hi] = kind.range;
  const zones = ((mapping.zones as (ActionJson | null)[] | undefined) ?? []);
  const bounds = zoneBoundaries(mapping, catalog, kindName);
  const labels = zoneLabels(bounds, kind.unit, kind.range);
  const step = kind.unit ? 0.5 : 0.01;
  const gap = kind.unit ? 1 : 0.02;
  const bar = useRef<HTMLDivElement>(null);
  const dragging = useRef<number | null>(null); // the boundary being dragged
  const [frozenMax, setFrozenMax] = useState<number | null>(null); // the bar's scale holds still while dragging
  const max = frozenMax ?? barMax(bounds, kind.range, custom);
  const pct = (v: number) => ((Math.min(Math.max(v, lo), max) - lo) / (max - lo)) * 100;
  const noHand = live === undefined || (kind.no_detection !== null && live >= kind.no_detection);
  const liveZone = noHand && kind.no_detection !== null ? zones.length - 1 : live === undefined ? -1 : bounds.filter((b) => live >= b).length;
  const fmt = (v: number) => (kind.unit ? `${Number(v.toFixed(1))}` : `${Math.round(v * 100)}%`);

  const setBoundary = (i: number, value: number) => {
    const below = i > 0 ? bounds[i - 1] + gap : lo + step;
    const above = i < bounds.length - 1 ? bounds[i + 1] - gap : hi - step;
    const v = round(Math.min(Math.max(value, below), above), step);
    if (v === bounds[i]) return;
    onChange({ ...mapping, boundaries: bounds.map((b, j) => (j === i ? Number(v.toFixed(2)) : b)) });
  };
  const fromPointer = (clientX: number) => {
    const r = bar.current!.getBoundingClientRect();
    return lo + ((clientX - r.left) / r.width) * (max - lo);
  };

  const setZone = (i: number, a: ActionJson | null) => onChange({ ...mapping, zones: zones.map((z, j) => (j === i ? a : z)) });
  const addZone = () => {
    if (!custom) return onChange({ ...mapping, zones: [...zones, null] });
    // Split the last zone shown on the bar, or the widest one if that's too narrow.
    const edges = [lo, ...bounds, max];
    let at = edges.length - 2;
    if (edges[at + 1] - edges[at] < 4 * gap) {
      at = edges.slice(0, -1).reduce((best, e, i) => (edges[i + 1] - e > edges[best + 1] - edges[best] ? i : best), 0);
    }
    const b = round((edges[at] + edges[at + 1]) / 2, step);
    const next = [...bounds.slice(0, at), b, ...bounds.slice(at)];
    onChange({ ...mapping, boundaries: next, zones: [...zones.slice(0, at + 1), null, ...zones.slice(at + 1)] });
  };
  const removeZone = (i: number) => {
    const next: MappingJson = { ...mapping, zones: zones.filter((_, j) => j !== i) };
    if (custom) next.boundaries = bounds.filter((_, j) => j !== (i === 0 ? 0 : i - 1));
    onChange(next);
  };

  const hysteresis = zonesMode.settings.hysteresis;
  const narrowest = Math.min(...[lo, ...bounds, hi].slice(1).map((e, i, a) => e - (i ? a[i - 1] : lo)));
  const hystDefault = Math.min(hysteresis.default ?? 0, narrowest / 4);
  const hystText = kind.unit ? `${fmt(hystDefault)} ${kind.unit}` : hystDefault.toFixed(3);

  return (
    <div className="flex flex-col gap-6">
      <Field label="Zones" error={errorAt(errors, "boundaries") ?? errors.zones ?? null}
        hint={custom ? "Drag a boundary, or focus it and use the arrow keys." : "Zones split the range equally."}>
        <div ref={bar} className="relative h-8 rounded-control border border-border bg-bg" data-testid="zone-bar">
          {zones.map((_, i) => {
            const from = pct(i === 0 ? lo : bounds[i - 1]);
            const to = pct(i === zones.length - 1 ? max : bounds[i]);
            return (
              <div key={i} className={`absolute inset-y-0 flex items-center justify-center text-xs tabular-nums transition-colors duration-150 ease-out ${
                i === liveZone ? "bg-hover text-fg-1" : "text-fg-3"}`}
                style={{ left: `${from}%`, width: `${Math.max(0, to - from)}%` }}>
                {i + 1}
              </div>
            );
          })}
          {!custom && bounds.map((b) => (
            <div key={b} className="absolute inset-y-0 border-l border-border" style={{ left: `${pct(b)}%` }} />
          ))}
          {!noHand && live !== undefined && (
            <div className="absolute inset-y-0 border-l-2 border-accent" style={{ left: `${pct(live)}%` }} data-testid="zone-live" />
          )}
          {custom && bounds.map((b, i) => (
            <div
              key={i}
              role="slider"
              tabIndex={0}
              aria-label={`Boundary ${i + 1}`}
              aria-valuemin={lo}
              aria-valuemax={hi}
              aria-valuenow={b}
              aria-valuetext={`${fmt(b)} ${kind.unit}`}
              onPointerDown={(e) => {
                e.currentTarget.setPointerCapture?.(e.pointerId);
                dragging.current = i;
                setFrozenMax(max);
              }}
              onPointerMove={(e) => dragging.current === i && setBoundary(i, fromPointer(e.clientX))}
              onPointerUp={() => {
                dragging.current = null;
                setFrozenMax(null);
              }}
              onKeyDown={(e) => {
                const dir = e.key === "ArrowRight" || e.key === "ArrowUp" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -1 : 0;
                if (!dir) return;
                e.preventDefault();
                setBoundary(i, b + dir * (e.shiftKey ? 10 : 1) * step);
              }}
              className="absolute -top-1 h-10 w-3 -translate-x-1/2 cursor-ew-resize touch-none rounded-control border border-fg-3 bg-surface transition-colors duration-150 ease-out hover:border-fg-1"
              style={{ left: `${pct(b)}%` }}
            />
          ))}
        </div>
        <div className="relative h-4 text-xs tabular-nums text-fg-3">
          <span className="absolute left-0">{fmt(lo)}</span>
          {custom && bounds.map((b, i) => (
            <span key={i} className="absolute -translate-x-1/2 text-fg-2" style={{ left: `${pct(b)}%` }}>{fmt(b)}</span>
          ))}
          <span className="absolute right-0">{fmt(max)}{kind.unit && ` ${kind.unit}`}</span>
        </div>
      </Field>

      {zones.map((z, i) => (
        <div key={i} className="border-t border-border pt-4">
          <ActionEditor
            label={`Zone ${i + 1} · ${labels[i]}`}
            value={z}
            allowed={zonesMode.actions}
            optional
            path={`zones[${i}]`}
            errors={errors}
            catalog={catalog}
            holdHint={zonesMode.hold_means ? `Held down while ${zonesMode.hold_means.replace(/^the keys stay down while /, "")}.` : undefined}
            onChange={(a) => setZone(i, a)}
            aside={
              <div className="flex items-center gap-2">
                {i === liveZone && <span className="size-2 rounded-full bg-accent" aria-label="Active now" />}
                {zones.length > 1 && (
                  <Button variant="ghost" size="sm" icon aria-label={`Remove zone ${i + 1}`} onClick={() => removeZone(i)}>
                    <Icon icon={Minus} size={12} />
                  </Button>
                )}
              </div>
            }
          />
        </div>
      ))}

      <div className="flex flex-col gap-6 border-t border-border pt-4">
        <div>
          <Button variant="secondary" onClick={addZone}>
            <Icon icon={Plus} />
            Add zone
          </Button>
        </div>
        <Field label="Hysteresis" error={errors.hysteresis ?? null}
          hint={`How far past a boundary the value must go before the zone changes. Default ${hystText}, at most half the narrowest zone.`}>
          <NumberInput label="Hysteresis" unit={kind.unit || undefined} value={mapping.hysteresis as number | undefined}
            placeholder={kind.unit ? fmt(hystDefault) : hystDefault.toFixed(3)} error={Boolean(errors.hysteresis)}
            onChange={(v) => {
              const { hysteresis: _old, ...rest } = mapping;
              onChange(v === null ? rest : { ...rest, hysteresis: v });
            }} />
        </Field>
      </div>
    </div>
  );
}
