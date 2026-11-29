<script lang="ts">
  import { LAYER_NAMES, layerHue } from "./format";
  import type { Report } from "./types";

  interface Props {
    nav: Report["navigation"];
  }
  let { nav }: Props = $props();

  const W = 720;
  const H = 470;
  const C = { x: W / 2, y: H / 2 - 10 };
  const R = 185;

  // Target layers of direct accesses in a circle around L0, unreachable ones bottom right
  const layout = $derived.by(() => {
    const direct = [
      ...new Set(nav.edges.filter((e) => e.from === 0 && e.depth === 1).map((e) => e.to)),
    ].sort((a, b) => a - b);
    const pos: Record<number, { x: number; y: number }> = { 0: C };
    direct.forEach((l, i) => {
      const a = -Math.PI / 2 + (2 * Math.PI * i) / direct.length;
      pos[l] = { x: C.x + R * 1.45 * Math.cos(a), y: C.y + R * Math.sin(a) };
    });
    const orphans = nav.nodes.filter((n) => !n.empty && !n.reachable).map((n) => n.layer);
    orphans.forEach((l, i) => (pos[l] = { x: W - 50 - i * 70, y: H - 28 }));
    return { pos, orphans };
  });

  type Group = { from: number; to: number; labels: string[]; lock: boolean; selfLoop: boolean };
  const groups = $derived.by(() => {
    const g: Record<string, Group> = {};
    for (const e of nav.edges) {
      const lock = ["DF", "TO", "TG"].includes(e.op);
      const from = lock && e.from === e.to ? e.to : e.from;
      const key = `${from}-${e.to}-${lock}`;
      const hand = e.hand ? ` (${e.hand})` : "";
      const last = e.via.split(" → ").at(-1) ?? e.via;
      (g[key] ??= { from, to: e.to, labels: [], lock, selfLoop: from === e.to }).labels.push(
        last + hand,
      );
    }
    return Object.values(g);
  });
</script>

<svg viewBox="0 0 {W} {H}" role="img" aria-label="Layer navigation graph">
  <defs>
    <marker
      id="arrow"
      viewBox="0 0 10 10"
      refX="9"
      refY="5"
      markerWidth="7"
      markerHeight="7"
      orient="auto-start-reverse"
    >
      <path d="M0,0 L10,5 L0,10 z" fill="var(--muted)" />
    </marker>
  </defs>
  {#each groups as g (`${g.from}-${g.to}-${g.lock}`)}
    {@const a = layout.pos[g.from]}
    {@const b = layout.pos[g.to]}
    {#if a && b}
      {#if g.selfLoop}
        <path
          class="edge lock"
          d="M{b.x - 18},{b.y - 20} C{b.x - 40},{b.y - 75} {b.x + 40},{b.y - 75} {b.x + 18},{b.y -
            20}"
          marker-end="url(#arrow)"
        />
        <text class="elabel" x={b.x} y={b.y - 66}>{g.labels.join(" / ")} locks</text>
      {:else}
        {@const dx = b.x - a.x}
        {@const dy = b.y - a.y}
        {@const len = Math.hypot(dx, dy)}
        {@const ux = dx / len}
        {@const uy = dy / len}
        <line
          class="edge"
          class:lock={g.lock}
          x1={a.x + ux * 34}
          y1={a.y + uy * 22}
          x2={b.x - ux * 34}
          y2={b.y - uy * 22}
          marker-end="url(#arrow)"
        />
        <text class="elabel" x={(a.x + b.x) / 2} y={(a.y + b.y) / 2 - 4}
          >{g.labels.join(" / ")}</text
        >
      {/if}
    {/if}
  {/each}
  {#each nav.nodes.filter((n) => layout.pos[n.layer]) as n (n.layer)}
    {@const p = layout.pos[n.layer]}
    <g class="node" class:orphan={!n.reachable} style="--hue: {layerHue(n.layer)}">
      <rect x={p.x - 34} y={p.y - 20} width="68" height="40" rx="9" />
      <text class="nid" x={p.x} y={p.y - 4}>L{n.layer}</text>
      <text class="nname" x={p.x} y={p.y + 11}>{LAYER_NAMES[n.layer] ?? ""}</text>
    </g>
  {/each}
  {#if layout.orphans.length}
    <text class="elabel orphan-label" x={W - 50} y={H - 56}>no access</text>
  {/if}
</svg>

<style>
  svg {
    width: 100%;
    height: auto;
    display: block;
  }
  .edge {
    stroke: var(--muted);
    stroke-width: 1.4;
    fill: none;
  }
  .edge.lock {
    stroke-dasharray: 5 4;
  }
  .elabel {
    font-size: 11px;
    fill: var(--fg);
    text-anchor: middle;
    paint-order: stroke;
    stroke: var(--panel);
    stroke-width: 4px;
  }
  .node rect {
    fill: hsl(var(--hue) 65% var(--chip-l));
  }
  .node.orphan rect {
    fill: var(--key-bg);
    stroke: var(--muted);
    stroke-dasharray: 4 3;
  }
  .node text {
    text-anchor: middle;
    fill: var(--chip-fg);
  }
  .node.orphan text {
    fill: var(--muted);
  }
  .nid {
    font-weight: 700;
    font-size: 13px;
    font-family: var(--mono);
  }
  .nname {
    font-size: 9.5px;
  }
  .orphan-label {
    fill: var(--muted);
  }
</style>
