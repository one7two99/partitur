<script lang="ts">
  import Chart from "./Chart.svelte";
  import Keyboard from "./Keyboard.svelte";
  import { fetchTyping } from "./api";
  import { fingerLabel } from "./format";
  import type { KeybrSummary, Layout, TypingData } from "./types";

  interface Props {
    layout: Layout;
    keybr: KeybrSummary | null;
  }
  let { layout, keybr }: Props = $props();

  type Metric = "ms" | "error_rate" | "hits";
  let filterLayout = $state("en-colemak-dh-matrix");
  let last = $state<number | null>(1000);
  let textTypes = $state<string[]>([]);
  let bucket = $state("week");
  let chars = $state("au ");
  let metric = $state<Metric>("ms");
  let data = $state<TypingData | null>(null);
  let error = $state<string | null>(null);
  let loading = $state(false);

  let timer: ReturnType<typeof setTimeout> | undefined;
  $effect(() => {
    const params = { layout: filterLayout, last, textTypes: [...textTypes], chars, bucket };
    clearTimeout(timer);
    timer = setTimeout(async () => {
      loading = true;
      try {
        data = await fetchTyping(params);
        error = null;
      } catch (e) {
        error = (e as Error).message;
      } finally {
        loading = false;
      }
    }, 300);
  });

  const TYPE_LABEL: Record<string, string> = {
    normal: "normal",
    td_hrm: "Tap dance (HRM)",
    td_layer: "Tap dance (layer)",
    td: "Tap dance",
    lt: "Layer-tap",
    layer_key: "on layer",
  };
  const TYPE_COLOR: Record<string, string> = {
    normal: "#2e8b57",
    td_hrm: "#c2570c",
    td_layer: "#7c5cc4",
    td: "#a16207",
    lt: "#2f7fc1",
    layer_key: "#6b7280",
  };
  const CHAR_COLORS = ["#e11d48", "#0891b2", "#65a30d", "#9333ea", "#ea580c", "#0d9488"];

  // Heatmap for L0 (digits live on L3 and are only shown in the table)
  const heat = $derived.by(() => {
    if (!data) return {};
    const keys = data.heatmap.keys.filter((k) => k.layer === 0);
    const val = (k: (typeof keys)[number]) =>
      metric === "ms" ? (k.ms ?? 0) : metric === "error_rate" ? k.error_rate : k.hits;
    const vals = keys.map(val);
    const lo = Math.min(...vals);
    const hi = Math.max(...vals);
    const out: Record<string, { t: number; text: string }> = {};
    for (const k of keys) {
      const v = val(k);
      let t = hi > lo ? (v - lo) / (hi - lo) : 0;
      if (metric === "hits") t = 1 - t; // many hits = well covered
      const text =
        metric === "ms"
          ? `${Math.round(v)}ms`
          : metric === "error_rate"
            ? `${(100 * v).toFixed(1)}%`
            : v >= 1000
              ? `${(v / 1000).toFixed(1)}k`
              : String(v);
      out[`${k.row},${k.col}`] = { t, text };
    }
    return out;
  });

  function bucketDate(b: string): number {
    if (bucket === "month") {
      const [y, m] = b.split("-").map(Number);
      return Date.UTC(y, m - 1, 1) / 1000;
    }
    if (bucket === "week") {
      const [y, w] = b.split("-").map(Number);
      return Date.UTC(y, 0, 1 + w * 7) / 1000;
    }
    return Date.parse(b) / 1000;
  }

  const overallChart = $derived.by(() => {
    if (!data) return null;
    const o = data.trends.overall;
    return {
      x: o.map((r) => bucketDate(r.bucket)),
      series: [
        { label: "WPM (all layouts)", values: o.map((r) => r.wpm), color: "#b5832a" },
        {
          label: "Accuracy %",
          values: o.map((r) => (r.accuracy !== null ? 100 * r.accuracy - 40 : null)),
          color: "#6b7280",
          dash: true,
        },
      ],
      markers: data.trends.layout_switches
        .filter((s) => (keybr?.layouts.find((l) => l.layout === s.layout)?.sessions ?? 0) >= 500)
        .map((s) => ({ x: Date.parse(s.first) / 1000, label: s.layout.replace("en-", "") })),
    };
  });

  const typeChart = $derived.by(() => {
    if (!data) return null;
    const f = data.trends.filtered;
    const x = f.buckets.map(bucketDate);
    const series = Object.entries(f.series)
      .filter(([k]) => k.startsWith("type:"))
      .map(([k, v]) => {
        const t = k.slice(5);
        return { label: TYPE_LABEL[t] ?? t, values: v, color: TYPE_COLOR[t] ?? "#888" };
      });
    const charSeries = Object.entries(f.chars).map(([c, v], i) => ({
      label: `"${c === " " ? "Space" : c}"`,
      values: v,
      color: CHAR_COLORS[i % CHAR_COLORS.length],
      dash: true,
    }));
    return { x, series: [...series, ...charSeries] };
  });

  const fingerChart = $derived.by(() => {
    if (!data) return null;
    const f = data.trends.filtered;
    const hues: Record<string, number> = {
      pinky: 0,
      ring: 40,
      middle: 200,
      index: 140,
      thumb: 280,
    };
    return {
      x: f.buckets.map(bucketDate),
      series: Object.entries(f.series)
        .filter(([k]) => k.startsWith("finger:"))
        .map(([k, v]) => {
          const [hand, finger] = k.slice(7).split("-");
          return {
            label: `${hand} ${fingerLabel(finger)}`,
            values: v,
            color: `hsl(${hues[finger] ?? 0} 65% ${hand === "L" ? 40 : 60}%)`,
            dash: hand === "R",
          };
        }),
    };
  });

  const coefLabel: Record<string, string> = {
    intercept: "Baseline (index finger, home row, plain key)",
    finger_pinky: "+ pinky",
    finger_ring: "+ ring finger",
    finger_middle: "+ middle finger",
    row_top: "+ top row",
    row_bottom: "+ bottom row",
    td_hrm: "+ tap dance (HRM)",
    td_layer: "+ tap dance (layer)",
  };
  const show = (c: string) => (c === " " ? "Space" : c);
</script>

<section class="typing">
  <div class="filters">
    <label>
      Layout
      <select bind:value={filterLayout}>
        <option value="all">all</option>
        {#each keybr?.layouts ?? [] as l (l.layout)}
          <option value={l.layout}>{l.layout} ({l.sessions})</option>
        {/each}
      </select>
    </label>
    <label>
      Period
      <select bind:value={last}>
        <option value={100}>last 100 sessions</option>
        <option value={500}>last 500</option>
        <option value={1000}>last 1000</option>
        <option value={null}>all</option>
      </select>
    </label>
    <span class="tt">
      {#each ["generated", "natural", "numbers"] as t (t)}
        <label
          ><input type="checkbox" value={t} bind:group={textTypes} />
          {t}</label
        >
      {/each}
      <span class="muted small">(none = all)</span>
    </span>
    {#if loading}<span class="muted small">loading …</span>{/if}
  </div>

  {#if error}
    <div class="error-box">{error}</div>
  {:else if !data}
    <p class="muted">Loading typing data …</p>
  {:else}
    <div class="two">
      <div class="card">
        <div class="head">
          <h3>Heatmap base layer</h3>
          <div class="seg">
            <button class:active={metric === "ms"} onclick={() => (metric = "ms")}>ms/char</button>
            <button class:active={metric === "error_rate"} onclick={() => (metric = "error_rate")}
              >Error rate</button
            >
            <button class:active={metric === "hits"} onclick={() => (metric = "hits")}>Hits</button>
          </div>
        </div>
        <Keyboard layer={layout.layers[0]} phys={layout.keyboard.keys} compact {heat} />
        <p class="muted small">
          green = good, red = bad (relative). No data for special characters, umlauts and the symbol
          layer – empty keys mean "no data", not "bad".
        </p>
      </div>

      <div class="card">
        <h3>Tap-dance effect vs. finger effect</h3>
        <ul class="conclusion">
          {#each data.td_effect.conclusion as f, i (i)}<li>{f}</li>{/each}
        </ul>
        {#if data.td_effect.regression}
          {@const r = data.td_effect.regression}
          <table>
            <thead><tr><th>Regression (weighted by hits)</th><th class="num">ms</th></tr></thead>
            <tbody>
              {#each Object.entries(r.coefficients_ms) as [k, v] (k)}
                <tr class:hl={k.startsWith("td_")}>
                  <td>{coefLabel[k] ?? k}</td><td class="num"
                    >{v > 0 && k !== "intercept" ? "+" : ""}{v}</td
                  >
                </tr>
              {/each}
            </tbody>
          </table>
          <p class="muted small">{r.n} letters, R² = {r.r2}</p>
        {/if}
        {#if data.td_effect.era_comparison}
          <h4>Same letter: now vs. Wide era (without tap dance)</h4>
          <div class="bars">
            {#each Object.entries(data.td_effect.era_comparison.per_type) as [t, v] (t)}
              <div class="bar-row">
                <span class="bl">{TYPE_LABEL[t] ?? t}</span>
                <span
                  class="bar"
                  style="width: {Math.min(100, v.factor * 70)}%; background: {TYPE_COLOR[t]}"
                ></span>
                <span class="num">×{v.factor.toFixed(2)}</span>
                <span class="muted small">{v.chars}</span>
              </div>
            {/each}
          </div>
          <p class="muted small">× &lt; 1 = got faster</p>
        {/if}
      </div>
    </div>

    <div class="card">
      <h3>Trends</h3>
      <div class="filters small">
        <label>
          Resolution
          <select bind:value={bucket}>
            <option value="day">Day</option>
            <option value="week">Week</option>
            <option value="month">Month</option>
          </select>
        </label>
        <label>
          Compare characters <input class="chars" bind:value={chars} placeholder="e.g. au" />
        </label>
      </div>
      {#if overallChart}
        <h4>Overall WPM across all layouts, with layout switches</h4>
        <Chart {...overallChart} yLabel="WPM" height={220} />
        <p class="muted small">dashed: accuracy in % minus 40 (to share the axis)</p>
      {/if}
      {#if typeChart}
        <h4>⌀ ms by key type (filtered layout) and selected characters</h4>
        <Chart {...typeChart} yLabel="ms" height={240} />
      {/if}
      {#if fingerChart}
        <h4>⌀ ms by finger</h4>
        <Chart {...fingerChart} yLabel="ms" height={240} />
      {/if}
    </div>

    <div class="three">
      <div class="card">
        <h3>Weaknesses by key</h3>
        <table>
          <thead
            ><tr
              ><th></th><th class="num">ms</th><th class="num">Errors</th><th>Type</th><th
                >Finger</th
              ></tr
            ></thead
          >
          <tbody>
            {#each data.weaknesses.keys.slice(0, 15) as k (k.char)}
              <tr>
                <td><code>{show(k.char)}</code></td>
                <td class="num">{k.ms}</td>
                <td class="num">{(100 * k.error_rate).toFixed(1)} %</td>
                <td
                  ><span class="tchip" style="--c: {TYPE_COLOR[k.type]}">{TYPE_LABEL[k.type]}</span
                  ></td
                >
                <td class="small">{k.hand} {fingerLabel(k.finger)}</td>
              </tr>
            {/each}
          </tbody>
        </table>
        <p class="muted small">Rank = 0.7 · z(ms) + 0.3 · z(error rate), min. 20 hits</p>
      </div>
      <div class="card">
        <h3>By finger</h3>
        <table>
          <tbody>
            {#each data.weaknesses.fingers as g (g.name)}
              <tr>
                <td>{g.name.split("-")[0]} {fingerLabel(g.name.split("-")[1])}</td>
                <td class="num">{g.ms} ms</td>
                <td class="num">{(100 * g.error_rate).toFixed(1)} %</td>
                <td class="muted small">{g.chars.replace(" ", "␣")}</td>
              </tr>
            {/each}
          </tbody>
        </table>
        <h3>By row</h3>
        <table>
          <tbody>
            {#each data.weaknesses.rows as g (g.name)}
              <tr>
                <td>{g.name}</td><td class="num">{g.ms} ms</td>
                <td class="num">{(100 * g.error_rate).toFixed(1)} %</td>
                <td class="muted small">{g.chars.replace(" ", "␣")}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
      <div class="card">
        <h3>Same finger: tap dance vs. normal</h3>
        <table>
          <thead><tr><th>Finger</th><th>TD</th><th>normal</th><th class="num">Δ ms</th></tr></thead>
          <tbody>
            {#each data.td_effect.same_finger as g (g.group)}
              <tr>
                <td>{g.group}</td>
                <td>{g.td} <span class="muted small">{g.td_ms}</span></td>
                <td>{g.normal} <span class="muted small">{g.normal_ms}</span></td>
                <td class="num">+{g.diff_ms}</td>
              </tr>
            {/each}
          </tbody>
        </table>
        {#if data.td_effect.era_comparison}
          <h3>Per letter (now / before)</h3>
          <table>
            <tbody>
              {#each data.td_effect.era_comparison.per_char as p (p.char)}
                <tr>
                  <td><code>{show(p.char)}</code></td>
                  <td
                    ><span class="tchip" style="--c: {TYPE_COLOR[p.type]}"
                      >{TYPE_LABEL[p.type]}</span
                    ></td
                  >
                  <td class="num small">{p.before_ms} → {p.now_ms}</td>
                  <td class="num">×{p.factor.toFixed(2)}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        {/if}
      </div>
    </div>
  {/if}
</section>

<style>
  .filters {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 16px;
    align-items: center;
    margin-bottom: 12px;
    font-size: 0.9rem;
  }
  .filters label {
    display: inline-flex;
    gap: 6px;
    align-items: center;
  }
  .tt {
    display: inline-flex;
    gap: 10px;
    align-items: center;
  }
  .chars {
    width: 90px;
    font: inherit;
    font-family: var(--mono);
    background: var(--panel);
    color: var(--fg);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 2px 6px;
  }
  .two {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 460px), 1fr));
    gap: 14px;
    margin-bottom: 14px;
  }
  .three {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr));
    gap: 14px;
    margin-top: 14px;
  }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 14px;
  }
  .head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
  }
  .seg {
    display: flex;
    gap: 4px;
  }
  .seg button {
    padding: 2px 8px;
    font-size: 0.8rem;
  }
  h3 {
    font-size: 1rem;
    margin: 4px 0 8px;
  }
  h4 {
    font-size: 0.85rem;
    color: var(--muted);
    font-weight: 500;
    margin: 12px 0 4px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 8px;
  }
  td,
  th {
    padding: 3px 6px;
    border-top: 1px solid var(--border);
    text-align: left;
    font-size: 0.88rem;
  }
  th {
    color: var(--muted);
    font-weight: 500;
  }
  .num {
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  tr.hl td {
    font-weight: 600;
  }
  .conclusion {
    padding-left: 18px;
    margin: 0 0 10px;
    font-size: 0.9rem;
  }
  .conclusion li {
    margin-bottom: 4px;
  }
  .bars {
    display: grid;
    gap: 5px;
  }
  .bar-row {
    display: grid;
    grid-template-columns: 140px 1fr 50px 90px;
    gap: 8px;
    align-items: center;
    font-size: 0.85rem;
  }
  .bar {
    height: 12px;
    border-radius: 3px;
  }
  .tchip {
    font-size: 0.72rem;
    border-radius: 99px;
    padding: 0 7px;
    border: 1px solid var(--c);
    color: var(--c);
    white-space: nowrap;
  }
  .small {
    font-size: 0.8rem;
  }
  .error-box {
    background: var(--warn-bg);
    color: var(--error);
    padding: 12px 16px;
    border-radius: 8px;
  }
</style>
