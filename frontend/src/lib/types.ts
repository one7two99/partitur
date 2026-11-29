// Mirrors the JSON structure of GET /api/layout (backend/partitur/engine/model.py).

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

// ---------------------------------------------------------------- Analysis (GET /api/analysis)

export interface WayKey {
  layer: number;
  row: number;
  col: number;
  role: "trigger" | "mod" | "final";
}

export interface Way {
  target: string;
  kind: "direct" | "dead_space" | "compose";
  cost: number;
  breakdown: Record<string, number>;
  held: number;
  cumbersome: boolean;
  layer: number;
  access: string;
  steps: string[];
  keys: WayKey[];
  output: Output;
  flags: string[];
}

export type Severity = "error" | "warn" | "info";

export interface Finding {
  id: string;
  severity: Severity;
  category: string;
  message: string;
  layer: number | null;
  positions: { layer: number; row: number; col: number }[];
  evidence: Record<string, unknown>;
  hypothesis?: string;
  constraint?: string;
}

export type CoverageStatus = "covered" | "cumbersome" | "missing";

export interface CompletenessItem {
  char?: string;
  label?: string;
  id?: string;
  group: string;
  status: CoverageStatus;
  best: Way | null;
  ways_total?: number;
  alternatives?: Way[];
}

export interface CompletenessSection {
  name: string;
  items: CompletenessItem[];
  covered: number;
  cumbersome: number;
  missing: number;
  total: number;
}

export interface Metrics {
  profile: string;
  name: string;
  coverage: {
    covered: number;
    missing: number;
    outside_target_charset: number;
    missing_chars: Record<string, number>;
  };
  cost_per_char: number | null;
  layer_accesses_per_1000: number;
  modifiers_per_1000: number;
  dead_key_resolutions_per_1000: number;
  same_finger_bigrams: number | null;
  hand_alternation_rate: number | null;
  layer_switches_per_1000: number | null;
  finger_load: Record<string, number>;
}

export interface NavEdge {
  from: number;
  to: number;
  via: string;
  op: string;
  state: string;
  held: boolean;
  hand: "L" | "R" | null;
  depth: number;
  cost: number;
}

export interface Report {
  source: string | null;
  host: { id: string; xkb: string };
  mix: Record<string, number>;
  summary: Record<Severity, number>;
  findings: Finding[];
  rules: { id: string; title: string; passed: boolean; violations: string[]; locked: boolean }[];
  constraints: { id: string; kind: string; title: string; locked: boolean }[];
  completeness: Record<"de" | "en" | "functions" | "shortcuts", CompletenessSection>;
  metrics: Record<"de" | "en" | "shell" | "mix", Metrics>;
  navigation: {
    nodes: { layer: number; empty: boolean; reachable: boolean }[];
    edges: NavEdge[];
  };
}

// ---------------------------------------------------------------- Typing data (GET /api/typing)

export interface HeatKey {
  char: string;
  layer: number;
  row: number;
  col: number;
  hand: string;
  finger: string;
  row_name: string;
  type: string;
  chars: string[];
  hits: number;
  misses: number;
  ms: number | null;
  error_rate: number;
}

export interface WeakKey {
  char: string;
  ms: number;
  error_rate: number;
  hits: number;
  score: number;
  finger: string;
  hand: string;
  row: string;
  type: string;
  layer: number;
}

export interface WeakGroup {
  name: string;
  chars: string;
  ms: number;
  error_rate: number;
  hits: number;
}

export interface TypingData {
  heatmap: { keys: HeatKey[]; unmapped: string[] };
  weaknesses: { keys: WeakKey[]; fingers: WeakGroup[]; rows: WeakGroup[]; types: WeakGroup[] };
  trends: {
    bucket: string;
    overall: {
      bucket: string;
      start: string;
      sessions: number;
      wpm: number;
      accuracy: number | null;
      layout: string;
    }[];
    layout_switches: { layout: string; first: string }[];
    filtered: {
      buckets: string[];
      series: Record<string, (number | null)[]>;
      chars: Record<string, (number | null)[]>;
    };
  };
  td_effect: {
    conclusion: string[];
    regression: { coefficients_ms: Record<string, number>; r2: number; n: number } | null;
    same_finger: {
      group: string;
      td: string;
      normal: string;
      td_ms: number;
      normal_ms: number;
      diff_ms: number;
    }[];
    era_comparison: {
      per_type: Record<string, { factor: number; chars: string }>;
      per_char: {
        char: string;
        type: string;
        now_ms: number;
        before_ms: number;
        factor: number;
      }[];
    } | null;
  };
}

// ---------------------------------------------------------------- Proposals

export type ProposalStatus = "new" | "accepted" | "rejected";

export interface ProposalItem {
  id: string;
  title: string;
  category: string;
  status: ProposalStatus;
  file: string | null;
  mtime: number | null;
  status_changed_at?: string | null;
  valid?: boolean;
  summary?: { before: Record<Severity, number>; after: Record<Severity, number> };
  cost_delta?: number | null;
  error?: string;
}

export interface MetricDelta {
  before: number | null;
  after: number | null;
  delta: number | null;
}

export interface Simulation {
  proposal: {
    id: string;
    title: string;
    category: string;
    rationale: string;
    expected_effect: string;
    risk: string;
    author?: string;
    created?: string;
    addresses?: string[];
  };
  status: ProposalStatus;
  valid: boolean;
  problems: string[];
  constraint_violations: string[];
  summary: { before: Record<Severity, number>; after: Record<Severity, number> };
  /** Delta shape: profile -> metric -> before/after/delta (differs from Report.metrics). */
  metrics: Record<string, Record<string, MetricDelta>>;
  findings: {
    added: Finding[];
    removed: Finding[];
    changed: { id: string; before: string; after: string; severity: Severity[] }[];
  };
  /** Delta shape per section (differs from Report.completeness). */
  completeness: Record<
    string,
    {
      before: Record<string, number>;
      after: Record<string, number>;
      changed: {
        name: string;
        status: (string | null)[];
        cost: (number | null)[];
        steps: string[] | null;
      }[];
    }
  >;
  changed_keys: { layer: number; row: number; col: number; before: string; after: string }[];
  layout_after: Layout;
  simulated_at?: string;
}

// ---------------------------------------------------------------- Export

export interface ExportResult {
  version_old: string;
  version_new: string;
  level: "patch" | "minor" | "major";
  level_suggested: "patch" | "minor" | "major";
  reasons: string[];
  proposals: string[];
  diff: Record<string, unknown>[];
  changelog: string;
  filename: string;
  files: string[];
}

export interface ExportFile {
  name: string;
  size: number;
  mtime: number;
}
