<script lang="ts">
  import type { KeyData, Layer, Output, PhysKey } from "./types";
  import { keyLabel, layerHue, show, slot } from "./format";

  interface Props {
    layer: Layer;
    phys: PhysKey[];
    compact?: boolean;
    selected?: { row: number; col: number } | null;
    onselect?: (key: KeyData) => void;
    /** Hervorhebung: "row,col" -> Rolle (trigger | mod | final | finding) */
    highlight?: Record<string, string>;
    /** Tasten, die zum Aktivieren dieses Layers gedrückt werden: "row,col" -> Trigger */
    triggers?: Record<string, { label: string; mode: string }>;
    /** Heatmap: "row,col" -> t (0 = gut … 1 = schlecht) und Beschriftung */
    heat?: Record<string, { t: number; text: string }>;
  }
  let {
    layer,
    phys,
    compact = false,
    selected = null,
    onselect,
    highlight = {},
    triggers = {},
    heat,
  }: Props = $props();
  const hasHighlight = $derived(Object.keys(highlight).length > 0);

  const U = 58;
  const KEY = 0.9 * U;
  const PAD = 0.15;

  const bounds = $derived.by(() => {
    const xs = phys.map((k) => k.x);
    const ys = phys.map((k) => k.y);
    return {
      x0: (Math.min(...xs) - 0.5 - PAD) * U,
      y0: (Math.min(...ys) - 0.5 - PAD) * U,
      w: (Math.max(...xs) - Math.min(...xs) + 1 + 2 * PAD) * U,
      h: (Math.max(...ys) - Math.min(...ys) + 1 + 2 * PAD + 0.25) * U,
    };
  });

  // grün (gut) → gelb → rot (schlecht), in hell und dunkel lesbar
  function heatColor(t: number): string {
    const c = Math.max(0, Math.min(1, t));
    return `hsl(${120 - 120 * c} 70% var(--heat-l))`;
  }

  function keyAt(p: PhysKey): KeyData | undefined {
    return layer.keys.find((k) => k.row === p.row && k.col === p.col);
  }

  function fontSize(text: string): number {
    const n = [...text].length;
    if (n <= 2) return 19;
    if (n <= 4) return 14;
    if (n <= 6) return 11.5;
    return 9.5;
  }

  function clip(text: string, max = 9): string {
    const chars = [...text];
    return chars.length > max ? chars.slice(0, max - 1).join("") + "…" : text;
  }

  function holdColor(o: Output | undefined): string {
    if (!o) return "var(--muted)";
    if (o.kind === "layer" && o.layer !== undefined)
      return `hsl(${layerHue(o.layer)} 70% var(--chip-l))`;
    if (o.kind === "modifier") return "var(--mod)";
    return "var(--muted)";
  }

  function tooltip(k: KeyData): string {
    const lines = [`L${k.layer} [${k.row},${k.col}] ${k.raw}`];
    for (const s of k.slots)
      lines.push(`${s.state}: ${show(s)}${s.kind === "dead" ? " (Tottaste)" : ""}`);
    if (k.transparent_origin) lines.push(`fällt durch auf L${k.transparent_origin.layer}`);
    return lines.join("\n");
  }
</script>

<svg
  viewBox="{bounds.x0} {bounds.y0} {bounds.w} {bounds.h}"
  class:compact
  role="group"
  aria-label="Layer {layer.index}"
>
  {#each phys as p (p.row * 10 + p.col)}
    {@const k = keyAt(p)}
    {#if k}
      {@const origin = k.transparent_origin}
      {@const src = origin ? origin.slots : k.slots}
      {@const tap = src.find((s) => s.state === "tap")}
      {@const hold = src.find((s) => s.state === "hold")}
      {@const th = slot(k, "tap_hold")}
      {@const dt = slot(k, "double_tap")}
      {@const main = clip(keyLabel(tap))}
      {@const isSel = selected?.row === k.row && selected?.col === k.col}
      {@const trig = triggers[`${k.row},${k.col}`]}
      {@const showTrigOnly = trig && (k.kind === "none" || !!origin)}
      {@const ht = heat?.[`${k.row},${k.col}`]}
      <g
        transform="translate({p.x * U} {p.y * U}) rotate({p.rot})"
        class="key kind-{k.kind}"
        class:dead={tap?.kind === "dead"}
        class:trns={!!origin}
        class:selected={isSel}
        class:trigger={!!trig}
        class:dim={hasHighlight && !highlight[`${k.row},${k.col}`]}
        data-role={highlight[`${k.row},${k.col}`] ?? null}
        class:unknown={(k.unknown?.length ?? 0) > 0}
        role="button"
        tabindex={compact ? -1 : 0}
        onclick={() => onselect?.(k)}
        onkeydown={(e) => (e.key === "Enter" || e.key === " ") && onselect?.(k)}
      >
        <title>{tooltip(k)}</title>
        <rect
          x={-KEY / 2}
          y={-KEY / 2}
          width={KEY}
          height={KEY}
          rx="7"
          style={ht ? `fill: ${heatColor(ht.t)}` : undefined}
        />
        {#if ht}
          <text class="heat-val" y={KEY / 2 - 7}>{ht.text}</text>
        {/if}
        {#if trig}
          <text class="trig-badge" y={-KEY / 2 + 9}
            >{showTrigOnly ? trig.mode : `▼ ${clip(trig.label, 7)}`}</text
          >
        {/if}
        {#if showTrigOnly}
          <text class="main trig-main" y={4} font-size={fontSize(trig.label)}
            >{clip(trig.label)}</text
          >
        {:else if k.kind !== "none"}
          <text class="main" y={hold ? -3 : 2} font-size={fontSize(main)}>{main}</text>
          {#if hold && !ht}
            <text class="hold" y={KEY / 2 - 6} fill={holdColor(hold)}
              >{clip(keyLabel(hold), 8)}</text
            >
          {/if}
          {#if th && !compact}
            <text class="corner" x={-KEY / 2 + 4} y={-KEY / 2 + 10} text-anchor="start"
              >TH {clip(keyLabel(th), 5)}</text
            >
          {/if}
          {#if dt && !compact}
            <text class="corner" x={KEY / 2 - 4} y={-KEY / 2 + 10} text-anchor="end"
              >DT {clip(keyLabel(dt), 5)}</text
            >
          {/if}
          {#if tap?.kind === "dead"}
            <circle class="dead-dot" cx={KEY / 2 - 7} cy={KEY / 2 - 7} r="3.5" />
          {/if}
        {/if}
      </g>
    {/if}
  {/each}
</svg>

<style>
  svg {
    width: 100%;
    height: auto;
    display: block;
    user-select: none;
  }
  .key {
    cursor: pointer;
    outline: none;
  }
  .compact .key {
    cursor: default;
  }
  rect {
    fill: var(--key-bg);
    stroke: var(--key-border);
    stroke-width: 1.2;
  }
  .kind-tapdance rect {
    stroke: var(--td);
    stroke-width: 1.8;
  }
  .kind-layertap rect,
  .kind-modtap rect {
    stroke: var(--lt);
    stroke-width: 1.8;
  }
  .kind-none rect {
    fill: transparent;
    stroke-dasharray: 3 3;
    stroke: var(--key-empty);
  }
  .trns {
    opacity: 0.38;
  }
  .trns rect {
    stroke-dasharray: 5 3;
  }
  .unknown rect {
    stroke: var(--error);
    stroke-width: 2.5;
  }
  .key:hover rect,
  .key:focus-visible rect {
    fill: var(--key-hover);
  }
  .selected rect {
    stroke: var(--accent);
    stroke-width: 3;
  }
  .trigger,
  .trigger.trns {
    opacity: 1;
  }
  .trigger rect {
    fill: var(--hl-trigger-bg);
    stroke: var(--hl-trigger);
    stroke-width: 2.5;
    stroke-dasharray: none;
  }
  .trig-badge {
    font-size: 8px;
    font-weight: 700;
    fill: var(--hl-trigger);
    font-family: system-ui, sans-serif;
  }
  .trig-main {
    fill: var(--hl-trigger);
  }
  .dim {
    opacity: 0.3;
  }
  [data-role] rect {
    stroke-width: 3.5;
  }
  [data-role="final"] rect {
    stroke: var(--hl-final);
    fill: var(--hl-final-bg);
  }
  [data-role="trigger"] rect {
    stroke: var(--hl-trigger);
    fill: var(--hl-trigger-bg);
  }
  [data-role="mod"] rect {
    stroke: var(--hl-mod);
    fill: var(--hl-mod-bg);
  }
  [data-role="finding"] rect {
    stroke: var(--warn);
    fill: var(--warn-bg);
  }
  text {
    text-anchor: middle;
    dominant-baseline: middle;
    fill: var(--fg);
    font-family: var(--mono);
    pointer-events: none;
  }
  .main {
    font-weight: 600;
  }
  .dead .main {
    fill: var(--dead);
  }
  .kind-macro .main {
    font-style: italic;
  }
  .hold {
    font-size: 10.5px;
    font-weight: 600;
  }
  .corner {
    font-size: 8px;
    fill: var(--muted);
  }
  .heat-val {
    font-size: 10px;
    font-weight: 700;
    fill: var(--fg);
  }
  .dead-dot {
    fill: var(--dead);
  }
</style>
