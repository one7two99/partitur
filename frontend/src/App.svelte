<script lang="ts">
  import Keyboard from "./lib/Keyboard.svelte";
  import KeyDetail from "./lib/KeyDetail.svelte";
  import DataPanel from "./lib/DataPanel.svelte";
  import AnalysisView from "./lib/AnalysisView.svelte";
  import TypingView from "./lib/TypingView.svelte";
  import ProposalsView from "./lib/ProposalsView.svelte";
  import { fetchHosts, fetchKeybrSummary, fetchLayout } from "./lib/api";
  import { LAYER_NAMES, layerHue } from "./lib/format";
  import type { HostInfo, KeyData, KeybrSummary, Layout } from "./lib/types";

  type View = "grid" | "layer" | "analysis" | "typing" | "proposals" | "data";
  const VIEWS: View[] = ["grid", "layer", "analysis", "typing", "proposals", "data"];

  let hosts = $state<HostInfo[]>([]);
  let host = $state("us-intl");
  let layout = $state<Layout | null>(null);
  let keybr = $state<KeybrSummary | null>(null);
  let error = $state<string | null>(null);
  // Ansicht und Layer stehen im URL-Hash (#grid, #layer/7, #data), damit Links funktionieren.
  function parseHash(): { view: View; layer: number } {
    const [v, n] = location.hash.replace(/^#/, "").split("/");
    const view: View = VIEWS.includes(v as View) ? (v as View) : "grid";
    return { view, layer: Math.max(0, Math.min(15, Number(n) || 0)) };
  }
  const initial = parseHash();
  let view = $state<View>(initial.view);
  let current = $state(initial.layer);
  let selected = $state<KeyData | null>(null);
  let showEmpty = $state(false);

  // Tasten, die den Layer `n` aktivieren (MO/LT/Tap-Dance-Hold/Tap-Hold/DF …)
  type Trig = { label: string; mode: string; src: number; row: number; col: number };
  function triggersFor(n: number): Trig[] {
    // L0 ist der Default-Layer: immer aktiv, kein Trigger (DF(0) auf L5 ist nur der Rückweg)
    if (!layout || n === 0) return [];
    const out: Trig[] = [];
    for (const l of layout.layers) {
      for (const k of l.keys) {
        for (const s of k.slots) {
          if (s.kind !== "layer" || s.layer !== n) continue;
          if (l.index === n && !["DF", "TO", "TG"].includes(s.layer_op ?? "")) continue;
          const base = layout.layers[0].keys.find((b) => b.row === k.row && b.col === k.col);
          const baseTap = base?.slots.find((x) => x.state === "tap");
          const name =
            l.index === 0
              ? (baseTap?.kind === "char" && baseTap.label.length === 1
                  ? baseTap.label.toUpperCase()
                  : baseTap?.label) || s.label
              : s.label;
          const lock = ["DF", "TO", "TG"].includes(s.layer_op ?? "");
          const mode = lock
            ? "rastet ein"
            : s.state === "tap_hold"
              ? "tap+halten"
              : s.state === "double_tap"
                ? "2× tippen"
                : "halten";
          out.push({ label: name, mode, src: l.index, row: k.row, col: k.col });
        }
      }
    }
    return out;
  }
  const currentTriggers = $derived(triggersFor(current));
  const toMap = (ts: Trig[]) => Object.fromEntries(ts.map((t) => [`${t.row},${t.col}`, t]));
  const triggerMap = $derived(toMap(currentTriggers));
  // Für die Übersicht: Trigger aller Layer
  const allTriggerMaps = $derived(
    layout ? layout.layers.map((l) => toMap(triggersFor(l.index))) : [],
  );

  const usedLayers = $derived(layout ? layout.layers.filter((l) => !l.empty) : []);
  const emptyLayers = $derived(layout ? layout.layers.filter((l) => l.empty) : []);
  const tabLayers = $derived(showEmpty ? (layout?.layers ?? []) : usedLayers);

  async function load() {
    error = null;
    try {
      layout = await fetchLayout(host);
      if (selected)
        selected =
          layout.layers[selected.layer].keys.find(
            (k) => k.row === selected!.row && k.col === selected!.col,
          ) ?? null;
    } catch (e) {
      error = (e as Error).message;
    }
  }

  $effect(() => {
    fetchHosts()
      .then((h) => (hosts = h))
      .catch(() => {});
    fetchKeybrSummary()
      .then((s) => (keybr = s))
      .catch(() => (keybr = null));
  });
  $effect(() => {
    void host;
    load();
  });

  $effect(() => {
    const h = view === "layer" ? `#layer/${current}` : `#${view}`;
    if (location.hash !== h && !location.hash.startsWith(h + "/"))
      history.replaceState(null, "", h);
  });

  function openLayer(n: number) {
    current = n;
    view = "layer";
    selected = null;
  }
</script>

<header class="top">
  <div class="brand">
    <span class="logo">𝄞</span>
    <div>
      <h1>Partitur</h1>
      <p class="muted small">{layout?.source ?? "…"} · {layout?.keyboard.name ?? ""}</p>
    </div>
  </div>

  <nav class="tabs" aria-label="Ansicht">
    <button class:active={view === "grid"} onclick={() => (view = "grid")}>Alle Layer</button>
    <button class:active={view === "layer"} onclick={() => (view = "layer")}>Einzeln</button>
    <button class:active={view === "analysis"} onclick={() => (view = "analysis")}>Analyse</button>
    <button class:active={view === "typing"} onclick={() => (view = "typing")}>Tippdaten</button>
    <button class:active={view === "proposals"} onclick={() => (view = "proposals")}
      >Vorschläge</button
    >
    <button class:active={view === "data"} onclick={() => (view = "data")}>Datei</button>
  </nav>

  <div class="controls">
    <label>
      Host-Layout
      <select bind:value={host}>
        {#each hosts as h (h.id)}
          <option value={h.id}>{h.id} – {h.name}</option>
        {/each}
        {#if !hosts.length}<option value="us-intl">us-intl</option>{/if}
      </select>
    </label>
    {#if keybr}
      <div class="keybr" title="keybr: Sessions gesamt / im Sweep-Filter (en-colemak-dh-matrix)">
        keybr: {keybr.total_sessions.toLocaleString("de-DE")} Sessions ·
        {keybr.filtered.sessions.toLocaleString("de-DE")} Matrix · ⌀
        {keybr.filtered.avg_wpm.toFixed(1)} WPM
      </div>
    {/if}
  </div>
</header>

<main>
  {#if error}
    <div class="error-box">{error}</div>
  {:else if !layout}
    <p class="muted">Lade Layout …</p>
  {:else if view === "grid"}
    <div class="legend muted small">
      <span><i class="sw td"></i>Tap-Dance</span>
      <span><i class="sw lt"></i>Layer-/Mod-Tap</span>
      <span><i class="dot"></i>Tottaste ({layout.host.xkb})</span>
      <span><i class="sw trns"></i>transparent</span>
      <span><i class="sw trig"></i>zum Aktivieren gedrückt</span>
      <span>unten: Hold · TH = Tap-Hold · DT = Double-Tap</span>
    </div>
    <div class="layer-grid">
      {#each usedLayers as l (l.index)}
        <button class="layer-card" onclick={() => openLayer(l.index)}>
          <h2 style="--hue: {layerHue(l.index)}">
            <span class="chip">L{l.index}</span>
            {LAYER_NAMES[l.index] ?? ""}
          </h2>
          <Keyboard
            layer={l}
            phys={layout.keyboard.keys}
            compact
            triggers={allTriggerMaps[l.index]}
          />
        </button>
      {/each}
    </div>
    <details class="empty-layers">
      <summary
        >{emptyLayers.length} leere Layer ({emptyLayers
          .map((l) => `L${l.index}`)
          .join(", ")})</summary
      >
      <div class="layer-grid">
        {#each emptyLayers as l (l.index)}
          <div class="layer-card static">
            <h2 style="--hue: {layerHue(l.index)}"><span class="chip">L{l.index}</span> leer</h2>
            <Keyboard layer={l} phys={layout.keyboard.keys} compact />
          </div>
        {/each}
      </div>
    </details>
  {:else if view === "layer"}
    <nav class="layer-tabs" aria-label="Layer">
      {#each tabLayers as l (l.index)}
        <button
          class:active={current === l.index}
          class:empty={l.empty}
          style="--hue: {layerHue(l.index)}"
          onclick={() => {
            current = l.index;
            selected = null;
          }}
        >
          L{l.index}
          <span class="small">{LAYER_NAMES[l.index] ?? (l.empty ? "leer" : "")}</span>
        </button>
      {/each}
      <label class="small muted toggle">
        <input type="checkbox" bind:checked={showEmpty} /> leere zeigen
      </label>
    </nav>
    <div class="single">
      <div class="board">
        <Keyboard
          layer={layout.layers[current]}
          phys={layout.keyboard.keys}
          {selected}
          triggers={triggerMap}
          onselect={(k) => (selected = k)}
        />
        <p class="trig-info small">
          {#if current === 0}
            Basis-Layer – immer aktiv.
          {:else if currentTriggers.length}
            <span class="trig-swatch"></span>
            Aktivierung:
            {currentTriggers
              .map((t) => `${t.label} ${t.mode}${t.src !== 0 ? ` (auf L${t.src})` : ""}`)
              .join(" · oder ")}
          {:else}
            Kein Zugang – dieser Layer ist nicht erreichbar.
          {/if}
        </p>
      </div>
      {#if selected}
        <KeyDetail
          key={selected}
          phys={layout.keyboard.keys.find(
            (p) => p.row === selected!.row && p.col === selected!.col,
          )}
        />
      {:else}
        <aside class="hint muted">
          Taste anklicken für Details (alle Tap-Dance-Zustände, Keycode, Finger).
        </aside>
      {/if}
    </div>
  {:else if view === "analysis"}
    <AnalysisView {layout} {host} />
  {:else if view === "typing"}
    <TypingView {layout} {keybr} />
  {:else if view === "proposals"}
    <ProposalsView {layout} {host} />
  {:else}
    <DataPanel {layout} />
  {/if}
</main>

<style>
  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px 24px;
    padding: 12px 20px;
    border-bottom: 1px solid var(--border);
    background: var(--panel);
    position: sticky;
    top: 0;
    z-index: 2;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .logo {
    font-size: 2rem;
    color: var(--accent);
    line-height: 1;
  }
  h1 {
    margin: 0;
    font-size: 1.2rem;
    letter-spacing: 0.02em;
  }
  .brand p {
    margin: 0;
  }
  .tabs {
    display: flex;
    gap: 4px;
  }
  .controls {
    margin-left: auto;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
    font-size: 0.85rem;
  }
  .controls label {
    display: flex;
    gap: 6px;
    align-items: center;
    color: var(--muted);
  }
  .keybr {
    background: var(--code-bg);
    padding: 4px 10px;
    border-radius: 99px;
  }
  main {
    padding: 16px 20px 40px;
    max-width: 1500px;
    margin: 0 auto;
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    margin-bottom: 12px;
    align-items: center;
  }
  .legend span {
    display: inline-flex;
    gap: 6px;
    align-items: center;
  }
  .sw {
    width: 14px;
    height: 14px;
    border-radius: 3px;
    border: 2px solid;
    display: inline-block;
  }
  .sw.td {
    border-color: var(--td);
  }
  .sw.lt {
    border-color: var(--lt);
  }
  .sw.trig {
    border-color: var(--hl-trigger);
    background: var(--hl-trigger-bg);
  }
  .sw.trns {
    border: 2px dashed var(--key-border);
    opacity: 0.5;
  }
  .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--dead);
    display: inline-block;
  }
  .layer-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 430px), 1fr));
    gap: 14px;
  }
  .layer-card {
    all: unset;
    box-sizing: border-box;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 8px 10px 4px;
    cursor: pointer;
  }
  .layer-card:hover,
  .layer-card:focus-visible {
    border-color: var(--accent);
  }
  .layer-card.static {
    cursor: default;
  }
  .layer-card h2 {
    font-size: 0.95rem;
    margin: 2px 0 4px;
    display: flex;
    gap: 8px;
    align-items: center;
  }
  .chip,
  .layer-tabs button {
    --c: hsl(var(--hue) 65% var(--chip-l));
  }
  .chip {
    background: var(--c);
    color: var(--chip-fg);
    border-radius: 6px;
    padding: 1px 7px;
    font-family: var(--mono);
    font-size: 0.85rem;
  }
  .empty-layers {
    margin-top: 18px;
  }
  .empty-layers summary {
    cursor: pointer;
    color: var(--muted);
    margin-bottom: 10px;
  }
  .layer-tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 14px;
    align-items: center;
  }
  .layer-tabs button {
    border-left: 4px solid var(--c);
  }
  .layer-tabs button.empty {
    opacity: 0.55;
  }
  .toggle {
    margin-left: 8px;
    display: inline-flex;
    gap: 4px;
    align-items: center;
  }
  .single {
    display: grid;
    grid-template-columns: minmax(0, 2fr) minmax(280px, 1fr);
    gap: 18px;
    align-items: start;
  }
  @media (max-width: 900px) {
    .single {
      grid-template-columns: 1fr;
    }
  }
  .board {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px;
  }
  .trig-info {
    margin: 6px 4px 0;
    color: var(--muted);
    display: flex;
    gap: 6px;
    align-items: center;
    flex-wrap: wrap;
  }
  .trig-swatch {
    width: 14px;
    height: 14px;
    border-radius: 3px;
    border: 2px solid var(--hl-trigger);
    background: var(--hl-trigger-bg);
    display: inline-block;
  }
  .hint {
    padding: 14px;
    border: 1px dashed var(--border);
    border-radius: 10px;
  }
  .error-box {
    background: var(--warn-bg);
    color: var(--error);
    padding: 12px 16px;
    border-radius: 8px;
  }
  .small {
    font-size: 0.8rem;
  }
</style>
