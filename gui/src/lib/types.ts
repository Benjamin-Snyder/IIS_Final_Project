// Shapes of what the engine's local server sends (node-engine/README.md,
// "Server"). The GUI hardcodes no node, control, kind or key: it renders from
// the catalog (GET /api/catalog) and the live stream (/ws).

export type ConnStatus = "connected" | "simulated" | "disconnected" | "reconnecting";

export interface Connection {
  status: ConnStatus;
  transport: "sim" | "serial" | null;
  port: string | null;
  fw: string | null;
  slots: number | null;
  reason: string | null;
}

export interface NodeState {
  node: string;
  values: number[];
}

export interface ActionEvent {
  type: "action";
  text: string;
  slot: number | null;
  control: number | null;
  latency_ms: number;
  time: number;
  seq: number;
}

export interface Snapshot {
  type: "snapshot";
  seq: number;
  connection: Connection;
  grid: { slots: number | null; stale: boolean; nodes: Record<string, NodeState> };
  keys_held: string[];
  profile: { file: string; name: string };
  dry_run: boolean;
  recent_actions: ActionEvent[];
}

export interface ValueChange {
  slot: number;
  control: number;
  value: number;
}

export type ServerEvent =
  | Snapshot
  | ({ type: "connection"; seq: number } & Connection)
  | { type: "node_added"; slot: number; node: string; values: number[]; seq: number }
  | { type: "node_removed"; slot: number; seq: number }
  | { type: "grid"; nodes: Record<string, NodeState>; stale: boolean; seq: number }
  | { type: "values"; changes: ValueChange[]; seq: number }
  | { type: "keys_held"; keys: string[]; seq: number }
  | ActionEvent
  | { type: "warning"; msg: string; seq: number }
  | { type: "grid_error"; msg: string; slot: number | null; seq: number }
  | { type: "profile"; file: string; name: string; reason: string; seq: number }
  | { type: "dry_run"; enabled: boolean; seq: number }
  | { type: "panic"; seq: number };

// ---- catalog (GET /api/catalog) -------------------------------------------

export interface ControlDef {
  index: number;
  label: string;
  display: string;
  symbol: string;
  kind: string;
}

export interface NodeTypeDef {
  name: string;
  display: string;
  controls: ControlDef[];
}

export interface SettingDef {
  default: number | null;
  min: number;
  max?: number;
  min_exclusive?: boolean;
  unit?: string;
  note?: string;
}

export interface KindMapping {
  shape: "action" | "on_off" | "directions" | "modes" | "none";
  actions?: string[];
  directions?: Record<string, [string, string]>;
  settings?: Record<string, SettingDef>;
  unit?: string;
  on?: { actions: string[]; hold_means: string };
  off?: { actions: string[] };
  modes?: {
    steps: { increase: string; decrease: string; actions: string[]; settings: Record<string, SettingDef> };
    zones: {
      boundaries: "custom" | "equal";
      actions: string[];
      settings: Record<string, SettingDef>;
      null_means?: string;
      hold_means?: string | null;
    };
  };
}

export interface KindDef {
  range: [number, number];
  binary: boolean;
  words: string[];
  unit: string;
  threshold: number | null;
  endpoints: number[];
  no_detection: number | null;
  mapping: KindMapping;
}

export interface KeyDef {
  name: string;
  label: string;
  title: string;
}

export interface Catalog {
  node_types: NodeTypeDef[];
  kinds: Record<string, KindDef>;
  keys: {
    groups: { name: string; keys: KeyDef[] }[];
    all: string[];
    separator: string;
    browser_codes: Record<string, string>;
    not_capturable: string[];
  };
  defaults: Record<string, number>;
}

// ---- profiles (GET /api/profiles/{file}) --------------------------------------

export type MacroStepJson =
  | { tap: string }
  | { down: string }
  | { up: string }
  | { text: string }
  | { delay_ms: number };

export type ActionJson =
  | { type: "tap"; keys: string }
  | { type: "hold"; keys: string }
  | { type: "type"; text: string }
  | { type: "macro"; steps: MacroStepJson[] };

export interface MappingJson {
  slot: number;
  node: string;
  control: number;
  _comment?: string;
  [field: string]: unknown;
}

export interface ProfileJson {
  version: number;
  name?: string;
  _comment?: string;
  mappings: MappingJson[];
}

export interface ProfileSummary {
  file: string;
  name: string;
  active: boolean;
  valid: boolean;
  error_count: number;
}
