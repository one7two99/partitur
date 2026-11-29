<script lang="ts">
  import LayerHighlights from "./LayerHighlights.svelte";
  import NavGraph from "./NavGraph.svelte";
  import { fetchAnalysis } from "./api";
  import type {
    CompletenessItem,
    CompletenessSection,
    Finding,
    Layout,
    Metrics,
    Report,
    Severity,
  } from "./types";

  interface Props {
    layout: Layout;
    host: string;
  }
  let { layout, host }: Props = $props();

  type Tab = "findings" | "completeness" | "metrics" | "nav" | "rules";
  const TABS: Tab[] = ["findings", "completeness", "metrics", "nav", "rules"];
  const hashTab = location.hash.split("/")[1] as Tab;
  let tab = $state<Tab>(TABS.includes(hashTab) ? hashTab : "findings");
  $effect(() => {
    history.replaceState(null, "", `#analysis/${tab}`);
  });
  let report = $state<Report | null>(null);
  let error = $state<string | null>(null);
  let loading = $state(false);
  let mix = $state({ de: 40, en: 30, shell: 30 });

  // Debounce for the mix sliders
  let timer: ReturnType<typeof setTimeout> | undefined;
  $effect(() => {
    const m = { ...mix };
    const h = host;
    clearTimeout(timer);
    timer = setTimeout(async () => {
      loading = true;
      try {
        report = await fetchAnalysis(h, m);
        error = null;
      } catch (e) {
        error = (e as Error).message;
      } finally {
        loading = false;
      }
    }, 250);
  });

  // ---------------------------------------------------------------- Findings
  let sevFilter = $state<Record<Severity, boolean>>({ error: true, warn: true, info: true });
  let catFilter = $state("all");
  let onlyHyp = $state(false);
  let openFinding = $state<string | null>(null);
  const categories = $derived(
    report ? ["all", ...new Set(report.findings.map((f) => f.category))] : ["all"],
  );
  const visible = $derived(
    (report?.findings ?? []).filter(
      (f) =>
        sevFilter[f.severity] &&
        (catFilter === "all" || f.category === catFilter) &&
        (!onlyHyp || f.hypothesis),
    ),
  );
  const SEV_LABEL: Record<Severity, string> = { error: "Error", warn: "Warning", info: "Note" };
  const CAT_LABEL: Record<string, string> = {
    reachability: "Reachability",
    completeness: "Completeness",
    conflict: "Conflict",
    latency: "Latency",
    ergonomics: "Ergonomics",
    resources: "Resources",
    host: "Host/dead keys",
    rule: "Rule",
    redundancy: "Duplicate assignment",
  };

  function findingKeys(f: Finding) {
    return f.positions.map((p) => ({ ...p, role: "finding" }));
  }

  // ---------------------------------------------------------------- Completeness
  type CSec = "de" | "en" | "functions" | "shortcuts";
  let csec = $state<CSec>("de");
  let onlyProblems = $state(false);
  let openItem = $state<string | null>(null);
  let wayIdx = $state(0);
  const INLINE_ALTS = 2;
  const STATUS_LABEL = { covered: "comfortable", cumbersome: "cumbersome", missing: "missing" };
  const section = $derived<CompletenessSection | null>(report ? report.completeness[csec] : null);
  const items = $derived(
    (section?.items ?? []).filter((i) => !onlyProblems || i.status !== "covered"),
  );
  function itemName(i: CompletenessItem): string {
    if (i.char !== undefined) return i.char === " " ? "Space" : i.char;
    return i.label ?? i.id ?? "?";
  }

  // ---------------------------------------------------------------- Metrics
  const PROFILE_LABEL: Record<string, string> = {
    de: "German",
    en: "English",
    shell: "Shell/code",
    mix: "Mix",
  };
  const METRIC_ROWS: { key: keyof Metrics; label: string; fmt: (v: number) => string }[] = [
    { key: "cost_per_char", label: "Cost per character", fmt: (v) => v.toFixed(2) },
    {
      key: "layer_accesses_per_1000",
      label: "Layer accesses / 1000 chars",
      fmt: (v) => v.toFixed(0),
    },
    {
      key: "layer_switches_per_1000",
      label: "Layer switches / 1000 chars",
      fmt: (v) => v.toFixed(0),
    },
    { key: "modifiers_per_1000", label: "Modifiers / 1000 chars", fmt: (v) => v.toFixed(0) },
    {
      key: "dead_key_resolutions_per_1000",
      label: "Dead-key resolutions / 1000",
      fmt: (v) => v.toFixed(1),
    },
    {
      key: "same_finger_bigrams",
      label: "Same-finger bigrams",
      fmt: (v) => (100 * v).toFixed(2) + " %",
    },
    {
      key: "hand_alternation_rate",
      label: "Hand alternation rate",
      fmt: (v) => (100 * v).toFixed(1) + " %",
    },
  ];
  const FINGERS = ["pinky", "ring", "middle", "index", "thumb"];
  const FINGER_SHORT: Record<string, string> = {
    pinky: "Pi",
    ring: "Ri",
    middle: "Mi",
    index: "In",
    thumb: "Th",
  };
  const fingerOrder = [
    ...FINGERS.map((f) => `L-${f}`),
    ...[...FINGERS].reverse().map((f) => `R-${f}`),
  ];
</script>

<section class="analysis">
  <div class="bar">
    <nav class="subtabs" aria-label="Analysis">
      <button class:active={tab === "findings"} onclick={() => (tab = "findings")}>
        Findings
        {#if report}
          <span class="cnt err">{report.summary.error}</span><span class="cnt warn"
            >{report.summary.warn}</span
          ><span class="cnt info">{report.summary.info}</span>
        {/if}
      </button>
      <button class:active={tab === "completeness"} onclick={() => (tab = "completeness")}
        >Completeness</button
      >
      <button class:active={tab === "metrics"} onclick={() => (tab = "metrics")}>Metrics</button>
      <button class:active={tab === "nav"} onclick={() => (tab = "nav")}>Layer navigation</button>
      <button class:active={tab === "rules"} onclick={() => (tab = "rules")}>Rules</button>
    </nav>
    <div class="mix" title="Weighting of the frequency models for the metrics">
      {#each ["de", "en", "shell"] as const as k (k)}
        <label>
          {PROFILE_LABEL[k]}
          <input type="range" min="0" max="100" step="5" bind:value={mix[k]} />
          <span class="num">{mix[k]}</span>
        </label>
      {/each}
      {#if loading}<span class="muted small">computing …</span>{/if}
    </div>
  </div>

  {#if error}
    <div class="error-box">{error}</div>
  {:else if !report}
    <p class="muted">Running analysis …</p>
  {:else if tab === "findings"}
    <div class="filters">
      {#each ["error", "warn", "info"] as const as s (s)}
        <label class="sev-{s}"
          ><input type="checkbox" bind:checked={sevFilter[s]} /> {SEV_LABEL[s]}</label
        >
      {/each}
      <select bind:value={catFilter}>
        {#each categories as c (c)}<option value={c}
            >{c === "all" ? "all categories" : (CAT_LABEL[c] ?? c)}</option
          >{/each}
      </select>
      <label><input type="checkbox" bind:checked={onlyHyp} /> only appendix B hypotheses</label>
      <span class="muted small">{visible.length} of {report.findings.length}</span>
    </div>
    <ul class="findings">
      {#each visible as f (f.id)}
        <li class="sev-{f.severity}" class:open={openFinding === f.id}>
          <button class="fhead" onclick={() => (openFinding = openFinding === f.id ? null : f.id)}>
            <span class="badge">{SEV_LABEL[f.severity]}</span>
            {#if f.hypothesis}<span class="hyp">{f.hypothesis}</span>{/if}
            <span class="cat">{CAT_LABEL[f.category] ?? f.category}</span>
            <span class="msg">{f.message}</span>
          </button>
          {#if openFinding === f.id}
            <div class="fbody">
              {#if f.constraint}<p class="small muted">
                  Constraint: <code>{f.constraint}</code>
                </p>{/if}
              {#if f.positions.length}
                <LayerHighlights {layout} keys={findingKeys(f)} />
              {/if}
              <details>
                <summary class="small muted">Evidence</summary>
                <pre>{JSON.stringify(f.evidence, null, 2)}</pre>
              </details>
            </div>
          {/if}
        </li>
      {/each}
    </ul>
  {:else if tab === "completeness"}
    <div class="filters">
      {#each ["de", "en", "functions", "shortcuts"] as const as k (k)}
        {@const s = report.completeness[k]}
        <button class:active={csec === k} onclick={() => (csec = k)}>
          {s.name}
          <span class="cnt ok">{s.covered}</span>{#if s.cumbersome}<span class="cnt warn"
              >{s.cumbersome}</span
            >{/if}{#if s.missing}<span class="cnt err">{s.missing}</span>{/if}
        </button>
      {/each}
      <label><input type="checkbox" bind:checked={onlyProblems} /> only problems</label>
    </div>
    <p class="muted small">
      comfortable = cost ≤ 5 and at most 2 held keys · cost in effort units (home-row index finger
      tap = 1.0)
    </p>
    <table class="comp">
      <thead>
        <tr>
          <th></th><th>Group</th><th>Status</th><th class="num">Cost</th>
          <th class="num" title="Number of distinct ways (layer access, key, state)">Ways</th>
          <th>Ways (cheapest first)</th>
        </tr>
      </thead>
      <tbody>
        {#each items as i (itemName(i) + i.group)}
          {@const key = itemName(i) + i.group}
          {@const alts = i.alternatives ?? []}
          {@const shown = alts.slice(0, INLINE_ALTS)}
          {@const more = (i.ways_total ?? 0) - 1 - shown.length}
          <tr
            class="st-{i.status}"
            class:open={openItem === key}
            onclick={() => {
              openItem = openItem === key ? null : key;
              wayIdx = 0;
            }}
          >
            <td class="ch"><code>{itemName(i)}</code></td>
            <td class="muted small">{i.group}</td>
            <td><span class="status">{STATUS_LABEL[i.status]}</span></td>
            <td class="num">{i.best ? i.best.cost.toFixed(1) : "–"}</td>
            <td class="num">{i.ways_total ?? (i.best ? 1 : 0)}</td>
            <td class="small">
              {#if i.best}
                <div>
                  {i.best.steps.join(" · ")}
                  {#if i.best.flags.includes("dead_key")}<span class="flag">dead key</span>{/if}
                </div>
                {#each shown as a, n (n)}
                  <div class="alt">
                    or {a.steps.join(" · ")} <span class="muted">({a.cost.toFixed(1)})</span>
                    {#if a.flags.includes("dead_key")}<span class="flag">dead key</span>{/if}
                  </div>
                {/each}
                {#if more > 0}<div class="alt muted">+ {more} more</div>{/if}
              {:else}<span class="err-text">no way</span>{/if}
            </td>
          </tr>
          {#if openItem === key && i.best}
            {@const ways = [i.best, ...alts]}
            {@const w = ways[Math.min(wayIdx, ways.length - 1)]}
            <tr class="detail-row">
              <td colspan="6">
                {#if ways.length > 1}
                  <div class="waytabs">
                    {#each ways as a, n (n)}
                      <button
                        class:active={n === wayIdx}
                        onclick={(e) => {
                          e.stopPropagation();
                          wayIdx = n;
                        }}>{n === 0 ? "cheapest" : `Way ${n + 1}`} ({a.cost.toFixed(1)})</button
                      >
                    {/each}
                    {#if (i.ways_total ?? 0) > ways.length}
                      <span class="muted small"
                        >{(i.ways_total ?? 0) - ways.length} more expensive not listed</span
                      >
                    {/if}
                  </div>
                {/if}
                <p class="small">{w.steps.join(" · ")}</p>
                <LayerHighlights {layout} keys={w.keys} />
                <p class="small muted">
                  Cost {w.cost.toFixed(2)}: {Object.entries(w.breakdown)
                    .map(([k, v]) => `${k} ${v}`)
                    .join(" + ")}
                </p>
                <p class="legend small">
                  <span class="lg trigger">Layer trigger</span><span class="lg mod">Modifier</span
                  ><span class="lg final">Target key</span>
                </p>
              </td>
            </tr>
          {/if}
        {/each}
      </tbody>
    </table>
    <p class="muted small">
      Ways = distinct combinations of layer access, key and tap-dance state. If a modifier has
      several sources (e.g. Shift via T or N), the cheapest one counts.
    </p>
  {:else if tab === "metrics"}
    <p class="muted small">
      Weighting: {Object.entries(report.mix)
        .map(([k, v]) => `${PROFILE_LABEL[k]} ${Math.round(v * 100)} %`)
        .join(" · ")} · cheapest way per character in each case · sources: docs/data-sources.md
    </p>
    <table class="metrics">
      <thead>
        <tr
          ><th></th>{#each ["de", "en", "shell", "mix"] as const as p (p)}<th class="num"
              >{PROFILE_LABEL[p]}</th
            >{/each}</tr
        >
      </thead>
      <tbody>
        {#each METRIC_ROWS as r (r.key)}
          <tr>
            <td>{r.label}</td>
            {#each ["de", "en", "shell", "mix"] as const as p (p)}
              {@const v = report.metrics[p][r.key]}
              <td class="num">{typeof v === "number" ? r.fmt(v) : "–"}</td>
            {/each}
          </tr>
        {/each}
        <tr>
          <td>Not covered (target charset)</td>
          {#each ["de", "en", "shell", "mix"] as const as p (p)}
            <td class="num">{(100 * report.metrics[p].coverage.missing).toFixed(3)} %</td>
          {/each}
        </tr>
      </tbody>
    </table>
    <h3>Finger load (mix)</h3>
    <div class="fingers">
      {#each fingerOrder as f (f)}
        {@const v = report.metrics.mix.finger_load[f] ?? 0}
        <div class="fcol" title="{f}: {(100 * v).toFixed(1)} %">
          <div class="fbar" style="height: {Math.min(100, v * 400)}%"></div>
          <span class="small">{(100 * v).toFixed(0)}</span>
          <span class="small muted">{f[0]}·{FINGER_SHORT[f.slice(2)]}</span>
        </div>
      {/each}
    </div>
  {:else if tab === "nav"}
    <p class="muted small">
      Arrows: access by holding (solid) or locking (dashed), with trigger key and hand.
    </p>
    <div class="navbox"><NavGraph nav={report.navigation} /></div>
  {:else}
    <h3>Design rules</h3>
    <ul class="rules">
      {#each report.rules as r (r.id)}
        <li class:fail={!r.passed}>
          <span>{r.passed ? "✓" : "✗"}</span>
          {r.title}
          {#if r.locked}<span class="lock" title="locked">🔒</span>{/if}
          {#if r.violations.length}<div class="small err-text">{r.violations.join("; ")}</div>{/if}
        </li>
      {/each}
    </ul>
    <h3>Constraints</h3>
    <ul class="rules">
      {#each report.constraints as c (c.id)}
        <li>
          <span class="muted small">{c.kind}</span>
          {c.title}
          {#if c.locked}<span class="lock" title="locked">🔒</span>{/if}
        </li>
      {/each}
    </ul>
  {/if}
</section>

<style>
  .bar {
    display: flex;
    flex-wrap: wrap;
    gap: 10px 20px;
    align-items: center;
    margin-bottom: 14px;
  }
  .subtabs {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .mix {
    margin-left: auto;
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    align-items: center;
    font-size: 0.85rem;
  }
  .mix label {
    display: flex;
    gap: 6px;
    align-items: center;
  }
  .mix input {
    width: 90px;
  }
  .num {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .cnt {
    display: inline-block;
    min-width: 1.5em;
    margin-left: 4px;
    padding: 0 5px;
    border-radius: 99px;
    font-size: 0.75rem;
    text-align: center;
  }
  .cnt.err {
    background: var(--error);
    color: #fff;
  }
  .cnt.warn {
    background: var(--warn-bg);
    color: var(--warn);
  }
  .cnt.info,
  .cnt.ok {
    background: var(--code-bg);
    color: var(--muted);
  }
  .filters {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 14px;
    align-items: center;
    margin-bottom: 10px;
    font-size: 0.9rem;
  }
  .findings {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 6px;
  }
  .findings li {
    background: var(--panel);
    border: 1px solid var(--border);
    border-left: 4px solid var(--muted);
    border-radius: 8px;
  }
  .findings li.sev-error {
    border-left-color: var(--error);
  }
  .findings li.sev-warn {
    border-left-color: var(--warn);
  }
  .fhead {
    all: unset;
    box-sizing: border-box;
    display: flex;
    gap: 8px;
    align-items: baseline;
    width: 100%;
    padding: 8px 12px;
    cursor: pointer;
  }
  .badge {
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--muted);
    min-width: 5.5em;
  }
  .sev-error .badge {
    color: var(--error);
  }
  .sev-warn .badge {
    color: var(--warn);
  }
  .hyp {
    font-family: var(--mono);
    font-size: 0.75rem;
    background: var(--accent);
    color: var(--chip-fg);
    border-radius: 4px;
    padding: 0 5px;
  }
  .cat {
    font-size: 0.75rem;
    color: var(--muted);
    white-space: nowrap;
  }
  .msg {
    flex: 1;
    font-size: 0.92rem;
  }
  .fbody {
    padding: 0 12px 12px;
  }
  pre {
    font-size: 0.75rem;
    background: var(--code-bg);
    padding: 8px;
    border-radius: 6px;
    overflow-x: auto;
    max-height: 320px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    background: var(--panel);
    border-radius: 8px;
  }
  th,
  td {
    padding: 5px 8px;
    border-top: 1px solid var(--border);
    text-align: left;
  }
  th {
    color: var(--muted);
    font-weight: 500;
    font-size: 0.85rem;
  }
  .comp tr:not(.detail-row) {
    cursor: pointer;
  }
  .comp tr:not(.detail-row):hover {
    background: var(--key-hover);
  }
  .ch code {
    font-size: 1rem;
  }
  .status {
    font-size: 0.75rem;
    padding: 1px 7px;
    border-radius: 99px;
    background: var(--code-bg);
  }
  .st-cumbersome .status {
    background: var(--warn-bg);
    color: var(--warn);
  }
  .st-missing .status {
    background: var(--error);
    color: #fff;
  }
  .flag {
    font-size: 0.7rem;
    background: var(--dead-bg);
    color: var(--dead);
    border-radius: 99px;
    padding: 0 6px;
    margin-left: 4px;
  }
  .alt {
    color: var(--muted);
    margin-top: 2px;
  }
  .waytabs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
    margin-bottom: 4px;
  }
  .waytabs button {
    padding: 2px 9px;
    font-size: 0.8rem;
  }
  .detail-row td {
    background: var(--bg);
  }
  .legend {
    display: flex;
    gap: 12px;
  }
  .lg::before {
    content: "";
    display: inline-block;
    width: 10px;
    height: 10px;
    border-radius: 3px;
    margin-right: 4px;
    border: 2px solid;
  }
  .lg.trigger::before {
    border-color: var(--hl-trigger);
    background: var(--hl-trigger-bg);
  }
  .lg.mod::before {
    border-color: var(--hl-mod);
    background: var(--hl-mod-bg);
  }
  .lg.final::before {
    border-color: var(--hl-final);
    background: var(--hl-final-bg);
  }
  .fingers {
    display: flex;
    gap: 6px;
    align-items: flex-end;
    height: 170px;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px;
    max-width: 640px;
  }
  .fcol {
    flex: 1;
    height: 100%;
    display: flex;
    flex-direction: column;
    justify-content: flex-end;
    align-items: center;
    gap: 2px;
  }
  .fbar {
    width: 70%;
    background: var(--accent);
    border-radius: 4px 4px 0 0;
  }
  .navbox {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px;
    max-width: 900px;
  }
  .rules {
    list-style: none;
    padding: 0;
    display: grid;
    gap: 6px;
  }
  .rules li {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 8px 12px;
  }
  .rules li span:first-child {
    color: var(--ok);
    margin-right: 6px;
  }
  .rules li.fail span:first-child {
    color: var(--error);
  }
  .lock {
    margin-left: 6px;
    font-size: 0.8rem;
  }
  h3 {
    font-size: 1rem;
    margin: 18px 0 8px;
  }
  .small {
    font-size: 0.8rem;
  }
  .err-text {
    color: var(--error);
  }
  .error-box {
    background: var(--warn-bg);
    color: var(--error);
    padding: 12px 16px;
    border-radius: 8px;
  }
</style>
