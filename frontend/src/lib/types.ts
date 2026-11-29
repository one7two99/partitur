// Spiegelt die JSON-Struktur von GET /api/layout (backend/partitur/engine/model.py).

export type OutputKind =
  | "char"
  | "dead"
  | "function"
  | "modifier"
  | "shortcut"
  | "layer"
  | "macro"
  | "mouse"
  | "media"
  | "firmware"
  | "none"
  | "transparent"
  | "unknown"
  | "tapdance"
  | string;

export interface Output {
  kind: OutputKind;
  label: string;
  text?: string;
  detail?: string;
  dead?: string;
  layer?: number;
  layer_op?: string;
  macro?: number;
  mods?: string[];
  uncertain?: boolean;
}

export type SlotState = "tap" | "hold" | "double_tap" | "tap_hold";

export interface Slot extends Output {
  state: SlotState;
  raw: string;
}

export interface KeyData {
  layer: number;
  row: number;
  col: number;
  raw: string;
  kind: string;
  slots: Slot[];
  tap_dance?: number;
  tapping_term?: number;
  transparent_origin?: { layer: number; raw: string; slots: Slot[] };
  unknown?: { raw: string; reason: string }[];
}

export interface PhysKey {
  row: number;
  col: number;
  x: number;
  y: number;
  rot: number;
  hand: "L" | "R";
  finger: string;
  row_name: string;
  column: string;
}

export interface Layer {
  index: number;
  empty: boolean;
  keys: KeyData[];
}

export interface Macro {
  index: number;
  empty: boolean;
  steps: unknown[][];
  preview: string;
  text: string;
  uncertain?: boolean;
  notes?: string[];
}

export interface TapDance {
  index: number;
  term: number;
  empty: boolean;
  slots: Record<SlotState, Output & { raw: string }>;
}

export interface Setting {
  id: number;
  group: string;
  name: string;
  type?: string;
  value: number | boolean;
  unit?: string | null;
  flags?: Record<string, boolean>;
  known: boolean;
}

export interface Resource {
  total: number;
  used: number;
  free?: number[];
  empty?: number[];
}

export interface Layout {
  source: string | null;
  host: { id: string; name: string; xkb: string };
  keyboard: { id: string; name: string; keys: PhysKey[] };
  layers: Layer[];
  tap_dances: TapDance[];
  macros: Macro[];
  settings: Setting[];
  resources: Record<string, Resource>;
  unknown_keycodes: Record<string, unknown>[];
}

export interface HostInfo {
  id: string;
  name: string;
  default: boolean;
}

export interface KeybrSummary {
  total_sessions: number;
  layouts: { layout: string; sessions: number; first: string; last: string }[];
  filtered: { sessions: number; avg_wpm: number; first: string | null; last: string | null };
}
