<script lang="ts">
  import Keyboard from "./Keyboard.svelte";
  import ExportPanel from "./ExportPanel.svelte";
  import { fetchProposal, fetchProposals, setProposalStatus } from "./api";
  import { LAYER_NAMES, layerHue } from "./format";
  import type { Layout, ProposalItem, ProposalStatus, Simulation } from "./types";

  interface Props {
    layout: Layout;
    host: string;
  }
  let { layout, host }: Props = $props();

  let items = $state<ProposalItem[]>([]);
  let fileErrors = $state<{ file: string; error: string }[]>([]);
  let selected = $state<string | null>(null);
  let sim = $state<Simulation | null>(null);
  let loadingList = $state(false);
  let loadingSim = $state(false);
  let error = $state<string | null>(null);
  let lastSeen = "";

  async function loadList() {
    loadingList = true;
    try {
      const r = await fetchProposals(host);
      const sig = JSON.stringify(r.proposals.map((p) => [p.id, p.mtime, p.status]));
      if (sig !== lastSeen) {
        items = r.proposals;
        fileErrors = r.errors;
        lastSeen = sig;
        if (!selected && items.length) select(items[items.length - 1].id);
      }
      error = null;
    } catch (e) {
      error = (e as Error).message;
    } finally {
      loadingList = false;
    }
  }

  async function select(id: string) {
    selected = id;
    sim = null;
    loadingSim = true;
    try {
      sim = await fetchProposal(id, host);
    } catch (e) {
      error = (e as Error).message;
    } finally {
      loadingSim = false;
    }
  }

  async function setStatus(status: ProposalStatus) {
    if (!sim) return;
    await setProposalStatus(sim.proposal.id, status);
    sim = { ...sim, status };
    await loadList();
  }

  // Neue Vorschläge automatisch einlesen (Ordner-Polling)
  $effect(() => {
    void host;
    loadList();
    const t = setInterval(loadList, 10000);
    return () => clearInterval(t);
  });

  const STATUS_LABEL: Record<ProposalStatus, string> = {
    neu: "neu",
    angenommen: "angenommen",
    abgelehnt: "abgelehnt",
  };
  const METRIC_LABEL: Record<string, [string, boolean, boolean]> = {
    // Label, Prozent, kleiner ist besser
    kosten_pro_zeichen: ["Kosten pro Zeichen", false, true],
    layer_zugriffe_pro_1000: ["Layer-Zugriffe / 1000", false, true],
    layer_wechsel_pro_1000: ["Layer-Wechsel / 1000", false, true],
    modifier_pro_1000: ["Modifier / 1000", false, true],
    tottasten_aufloesungen_pro_1000: ["Tottasten-Auflösungen / 1000", false, true],
    same_finger_bigramme: ["Same-Finger-Bigramme", true, true],
    handwechselrate: ["Handwechselrate", true, false],
  };
  const PROFILE_LABEL: Record<string, string> = {
    de: "Deutsch",
    en: "Englisch",
    shell: "Shell/Code",
    own: "Eigenes",
    mix: "Mischung",
  };

  function fmt(v: number | null, pct: boolean): string {
    if (v === null || v === undefined) return "–";
    return pct ? `${(100 * v).toFixed(2)} %` : v.toFixed(2);
  }
  function deltaClass(d: number | null, lowerBetter: boolean): string {
    if (!d) return "";
    return d < 0 === lowerBetter ? "better" : "worse";
  }

  const changedLayers = $derived.by(() => {
    if (!sim) return [];
    const m: Record<number, Record<string, string>> = {};
    for (const k of sim.geaenderte_tasten) (m[k.layer] ??= {})[`${k.row},${k.col}`] = "final";
    return Object.entries(m).map(([l, h]) => ({ layer: Number(l), highlight: h }));
  });
</script>

<section class="proposals">
  <div class="bar">
    <p class="muted small">
      Vorschläge erzeugt Claude Code mit <code>/optimize</code> in
      <code>data/proposals/</code>. Das Tool rechnet jeden nach; neue Dateien erscheinen automatisch
      (alle 10 s).
    </p>
    <button onclick={loadList} disabled={loadingList}>{loadingList ? "lade …" : "Neu laden"}</button
    >
  </div>

  <ExportPanel {host} version={items.map((p) => `${p.id}:${p.status}`).join(",")} />

  {#if error}<div class="error-box">{error}</div>{/if}
  {#each fileErrors as e (e.file)}
    <div class="error-box">{e.file}: {e.error}</div>
  {/each}

  {#if !items.length}
    <div class="empty">
      <p>Noch keine Vorschläge.</p>
      <p class="muted small">
        In Claude Code im Projektordner <code>/optimize</code> ausführen (optional mit Fokus, z. B.
        <code>/optimize L10 erreichbar machen</code>).
      </p>
    </div>
  {:else}
    <div class="layout">
      <ul class="list">
        {#each items as p (p.id)}
          <li>
            <button class:active={selected === p.id} onclick={() => select(p.id)}>
              <span class="pid">{p.id}</span>
              <span class="st st-{p.status}">{STATUS_LABEL[p.status]}</span>
              <span class="title">{p.title}</span>
              <span class="meta small">
                {#if p.fehler}<span class="worse">Fehler</span>
                {:else if p.gueltig === false}<span class="worse">ungültig</span>
                {:else if p.summary}
                  W {p.summary.vorher.warn}→{p.summary.nachher.warn} · F {p.summary.vorher.error}→{p
                    .summary.nachher.error}
                  {#if p.kosten_delta}· Δ Kosten {p.kosten_delta > 0
                      ? "+"
                      : ""}{p.kosten_delta}{/if}
                {/if}
              </span>
            </button>
          </li>
        {/each}
      </ul>

      <div class="detail">
        {#if loadingSim}
          <p class="muted">Simuliere …</p>
        {:else if sim}
          {@const pr = sim.proposal}
          <header>
            <h2>{pr.id}: {pr.title}</h2>
            <div class="actions">
              <span class="st st-{sim.status}">{STATUS_LABEL[sim.status]}</span>
              <button onclick={() => setStatus("angenommen")} disabled={!sim.gueltig}
                >Annehmen</button
              >
              <button onclick={() => setStatus("abgelehnt")}>Ablehnen</button>
              {#if sim.status !== "neu"}<button onclick={() => setStatus("neu")}
                  >Zurücksetzen</button
                >{/if}
            </div>
          </header>
          <p class="muted small">
            {pr.category}{pr.author ? ` · ${pr.author}` : ""}{pr.created ? ` · ${pr.created}` : ""}
          </p>

          {#if !sim.gueltig}
            <div class="error-box">
              <strong>Nicht gültig.</strong>
              <ul>
                {#each [...sim.probleme, ...sim.constraint_verstoesse] as x, i (i)}<li>
                    {x}
                  </li>{/each}
              </ul>
            </div>
          {/if}

          <dl>
            <dt>Begründung</dt>
            <dd>{pr.rationale}</dd>
            <dt>Erwarteter Effekt</dt>
            <dd>{pr.expected_effect}</dd>
            <dt>Risiko</dt>
            <dd>{pr.risk}</dd>
          </dl>

          <h3>Nachgerechnet</h3>
          <div class="sumrow">
            {#each ["error", "warn", "info"] as const as s (s)}
              {@const a = sim.summary.vorher[s]}
              {@const b = sim.summary.nachher[s]}
              <div class="sum">
                <span class="muted small"
                  >{s === "error" ? "Fehler" : s === "warn" ? "Warnungen" : "Hinweise"}</span
                >
                <strong>{a} → {b}</strong>
                {#if b !== a}<span class={b < a ? "better" : "worse"}
                    >{b - a > 0 ? "+" : ""}{b - a}</span
                  >{/if}
              </div>
            {/each}
          </div>

          <table class="metrics">
            <thead>
              <tr>
                <th></th>
                {#each Object.keys(sim.kennzahlen) as p (p)}<th class="num"
                    >{PROFILE_LABEL[p] ?? p}</th
                  >{/each}
              </tr>
            </thead>
            <tbody>
              {#each Object.entries(METRIC_LABEL) as [k, [label, pct, lower]] (k)}
                <tr>
                  <td>{label}</td>
                  {#each Object.values(sim.kennzahlen) as m, i (i)}
                    {@const d = m[k]}
                    <td class="num">
                      {fmt(d.nachher, pct)}
                      {#if d.delta}<span class="small {deltaClass(d.delta, lower)}"
                          >({d.delta > 0 ? "+" : ""}{pct
                            ? (100 * d.delta).toFixed(2)
                            : d.delta.toFixed(2)})</span
                        >{/if}
                    </td>
                  {/each}
                </tr>
              {/each}
            </tbody>
          </table>

          {#if sim.findings.entfallen.length || sim.findings.neu.length || sim.findings.geaendert.length}
            <h3>Findings</h3>
            <ul class="fd">
              {#each sim.findings.entfallen as f (f.id)}
                <li class="better">− entfällt [{f.severity}] {f.message}</li>
              {/each}
              {#each sim.findings.neu as f (f.id)}
                <li class="worse">+ neu [{f.severity}] {f.message}</li>
              {/each}
              {#each sim.findings.geaendert as f (f.id)}
                <li>~ {f.id}: {f.nachher}</li>
              {/each}
            </ul>
          {/if}

          {#each Object.entries(sim.vollstaendigkeit) as [sec, c] (sec)}
            {#if c.geaendert.length}
              <h3>Vollständigkeit: {sec}</h3>
              <table>
                <tbody>
                  {#each c.geaendert.slice(0, 20) as i (i.name)}
                    <tr>
                      <td><code>{i.name}</code></td>
                      <td class="small">{i.status[0] ?? "–"} → {i.status[1]}</td>
                      <td class="num small">{i.kosten[0] ?? "–"} → {i.kosten[1] ?? "–"}</td>
                      <td class="small muted">{i.weg?.join(" · ") ?? ""}</td>
                    </tr>
                  {/each}
                </tbody>
              </table>
            {/if}
          {/each}

          <h3>Vorher / Nachher</h3>
          {#each changedLayers as { layer, highlight } (layer)}
            <div class="ba">
              <figure>
                <figcaption style="--hue: {layerHue(layer)}">
                  <span class="chip">L{layer}</span>
                  {LAYER_NAMES[layer] ?? ""} – vorher
                </figcaption>
                <Keyboard
                  layer={layout.layers[layer]}
                  phys={layout.keyboard.keys}
                  compact
                  {highlight}
                />
              </figure>
              <figure>
                <figcaption style="--hue: {layerHue(layer)}">
                  <span class="chip">L{layer}</span> nachher
                </figcaption>
                <Keyboard
                  layer={sim.layout_nachher.layers[layer]}
                  phys={layout.keyboard.keys}
                  compact
                  {highlight}
                />
              </figure>
            </div>
          {/each}
          {#if !changedLayers.length}
            <p class="muted small">
              Keine sichtbare Tastenänderung (nur Combos, Macros oder Tap-Dance-Zeiten geändert).
            </p>
          {/if}
          <ul class="small muted">
            {#each sim.geaenderte_tasten as k, i (i)}
              <li>
                L{k.layer}[{k.row},{k.col}]:
                {#if k.vorher === k.nachher}
                  <code>{k.vorher}</code> – Tap-Dance-/Macro-Inhalt geändert
                {:else}
                  <code>{k.vorher}</code> → <code>{k.nachher}</code>
                {/if}
              </li>
            {/each}
          </ul>
        {/if}
      </div>
    </div>
  {/if}
</section>

<style>
  .bar {
    display: flex;
    gap: 12px;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
  }
  .layout {
    display: grid;
    grid-template-columns: minmax(240px, 320px) minmax(0, 1fr);
    gap: 16px;
    align-items: start;
  }
  @media (max-width: 900px) {
    .layout {
      grid-template-columns: 1fr;
    }
  }
  .list {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 6px;
  }
  .list button {
    width: 100%;
    text-align: left;
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 2px 8px;
    padding: 8px 10px;
  }
  .list button.active {
    border-color: var(--accent);
    background: var(--key-hover);
    color: var(--fg);
  }
  .pid {
    font-family: var(--mono);
    font-weight: 700;
  }
  .title {
    grid-column: 1 / -1;
  }
  .meta {
    grid-column: 1 / -1;
    color: var(--muted);
  }
  .st {
    justify-self: end;
    font-size: 0.72rem;
    border-radius: 99px;
    padding: 0 8px;
    background: var(--code-bg);
  }
  .st-angenommen {
    background: var(--hl-mod-bg);
    color: var(--hl-mod);
  }
  .st-abgelehnt {
    background: var(--warn-bg);
    color: var(--error);
  }
  .detail {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }
  header {
    display: flex;
    justify-content: space-between;
    align-items: start;
    gap: 10px;
    flex-wrap: wrap;
  }
  h2 {
    font-size: 1.1rem;
    margin: 0;
  }
  h3 {
    font-size: 0.95rem;
    margin: 16px 0 6px;
  }
  .actions {
    display: flex;
    gap: 6px;
    align-items: center;
  }
  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 6px 14px;
  }
  dt {
    color: var(--muted);
  }
  dd {
    margin: 0;
  }
  .sumrow {
    display: flex;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }
  .sum {
    background: var(--bg);
    border-radius: 8px;
    padding: 6px 12px;
    display: flex;
    gap: 8px;
    align-items: baseline;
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
  .better {
    color: var(--ok);
  }
  .worse {
    color: var(--error);
  }
  .fd {
    padding-left: 18px;
    font-size: 0.88rem;
  }
  .ba {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr));
    gap: 10px;
    margin-bottom: 10px;
  }
  figure {
    margin: 0;
    background: var(--bg);
    border-radius: 8px;
    padding: 6px;
  }
  figcaption {
    font-size: 0.8rem;
    display: flex;
    gap: 6px;
    align-items: center;
  }
  .chip {
    background: hsl(var(--hue) 65% var(--chip-l));
    color: var(--chip-fg);
    border-radius: 5px;
    padding: 0 6px;
    font-family: var(--mono);
  }
  .empty {
    background: var(--panel);
    border: 1px dashed var(--border);
    border-radius: 10px;
    padding: 20px;
  }
  .small {
    font-size: 0.8rem;
  }
  .error-box {
    background: var(--warn-bg);
    color: var(--error);
    padding: 10px 14px;
    border-radius: 8px;
    margin-bottom: 8px;
  }
</style>
