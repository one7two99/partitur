<script lang="ts">
  import type { Layout } from "./types";
  import { show } from "./format";

  interface Props {
    layout: Layout;
  }
  let { layout }: Props = $props();

  const RES_LABEL: Record<string, string> = {
    tap_dance: "Tap dances",
    macro: "Macros",
    combo: "Combos",
    key_override: "Key overrides",
    alt_repeat_key: "Alt repeat keys",
    layers: "Layers",
  };
  const usedTds = $derived(layout.tap_dances.filter((t) => !t.empty));
  const usedMacros = $derived(layout.macros.filter((m) => !m.empty));
  const settingGroups = $derived.by(() => {
    const g: Record<string, typeof layout.settings> = {};
    for (const s of layout.settings) (g[s.group] ??= []).push(s);
    return Object.entries(g);
  });
</script>

<section class="grid">
  <div class="card">
    <h3>Resources</h3>
    <table>
      <tbody>
        {#each Object.entries(layout.resources) as [k, r] (k)}
          <tr>
            <td>{RES_LABEL[k] ?? k}</td>
            <td class="num">{r.used} / {r.total}</td>
            <td class="muted small">
              {#if r.free?.length}free: {r.free.join(", ")}{/if}
              {#if r.empty?.length}empty: {r.empty.map((n) => `L${n}`).join(", ")}{/if}
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
    <p class="small" class:ok={layout.unknown_keycodes.length === 0}>
      Unknown keycodes: {layout.unknown_keycodes.length}
    </p>
  </div>

  <div class="card">
    <h3>QMK settings</h3>
    {#each settingGroups as [group, items] (group)}
      <h4>{group}</h4>
      <table>
        <tbody>
          {#each items as s (s.id)}
            {#if s.flags}
              {#each Object.entries(s.flags) as [name, on] (name)}
                <tr class:off={!on}>
                  <td>{name}</td>
                  <td class="num">{on ? "on" : "off"}</td>
                </tr>
              {/each}
            {:else}
              <tr>
                <td>{s.name}</td>
                <td class="num">
                  {typeof s.value === "boolean" ? (s.value ? "on" : "off") : s.value}
                  {s.unit ?? ""}
                </td>
              </tr>
            {/if}
          {/each}
        </tbody>
      </table>
    {/each}
  </div>

  <div class="card wide">
    <h3>Tap dances ({usedTds.length})</h3>
    <table>
      <thead>
        <tr><th>#</th><th>Tap</th><th>Hold</th><th>Double-Tap</th><th>Tap-Hold</th><th>ms</th></tr>
      </thead>
      <tbody>
        {#each usedTds as t (t.index)}
          <tr>
            <td class="muted">TD{t.index}</td>
            {#each ["tap", "hold", "double_tap", "tap_hold"] as const as st (st)}
              <td title={t.slots[st].raw} class:dead={t.slots[st].kind === "dead"}>
                {show(t.slots[st])}
              </td>
            {/each}
            <td class="num">{t.term}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </div>

  <div class="card wide">
    <h3>Macros ({usedMacros.length})</h3>
    <table>
      <thead><tr><th>#</th><th>Result</th><th>Actions</th></tr></thead>
      <tbody>
        {#each usedMacros as m (m.index)}
          <tr>
            <td class="muted">M{m.index}</td>
            <td>
              <code class="preview">{m.preview}</code>
              {#if m.uncertain}<span class="warn small" title={m.notes?.join("\n")}
                  >⚠ uncertain</span
                >{/if}
            </td>
            <td class="muted small"><code>{JSON.stringify(m.steps)}</code></td>
          </tr>
        {/each}
      </tbody>
    </table>
  </div>
</section>

<style>
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
    gap: 16px;
  }
  .wide {
    grid-column: 1 / -1;
  }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
    overflow-x: auto;
  }
  h3 {
    margin: 0 0 8px;
    font-size: 1rem;
  }
  h4 {
    margin: 10px 0 4px;
    font-size: 0.85rem;
    color: var(--muted);
    font-weight: 500;
  }
  table {
    width: 100%;
    border-collapse: collapse;
  }
  td,
  th {
    padding: 4px 6px;
    border-top: 1px solid var(--border);
    text-align: left;
    font-size: 0.9rem;
  }
  th {
    color: var(--muted);
    font-weight: 500;
  }
  .num {
    text-align: right;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }
  .off {
    color: var(--muted);
  }
  .small {
    font-size: 0.8rem;
  }
  .ok {
    color: var(--ok);
  }
  .warn {
    color: var(--warn);
  }
  .dead {
    color: var(--dead);
  }
  .preview {
    white-space: pre;
    background: var(--code-bg);
    padding: 1px 5px;
    border-radius: 4px;
  }
</style>
