<script lang="ts">
  import type { KeyData, PhysKey } from "./types";
  import {
    KIND_LABEL,
    LAYER_NAMES,
    STATE_LABEL,
    describeOutput,
    fingerLabel,
    rowLabel,
    show,
  } from "./format";

  interface Props {
    key: KeyData;
    phys: PhysKey | undefined;
  }
  let { key, phys }: Props = $props();
</script>

<aside class="detail">
  <header>
    <h3>
      L{key.layer}
      {LAYER_NAMES[key.layer] ?? ""} · Matrix [{key.row},{key.col}]
    </h3>
    {#if phys}
      <p class="muted">
        {phys.hand === "L" ? "links" : "rechts"}, {fingerLabel(phys.finger)}, {rowLabel(
          phys.row_name,
        )}
      </p>
    {/if}
  </header>

  <dl>
    <dt>Keycode</dt>
    <dd><code>{key.raw}</code></dd>
    <dt>Art</dt>
    <dd>{KIND_LABEL[key.kind] ?? key.kind}</dd>
    {#if key.tap_dance !== undefined}
      <dt>Tap-Dance</dt>
      <dd>TD{key.tap_dance} · Tapping Term {key.tapping_term} ms</dd>
    {/if}
  </dl>

  {#if key.slots.length}
    <table>
      <thead><tr><th>Zustand</th><th>Ausgabe</th><th>Keycode</th></tr></thead>
      <tbody>
        {#each key.slots as s (s.state)}
          <tr class:dead={s.kind === "dead"}>
            <td>{STATE_LABEL[s.state]}</td>
            <td title={describeOutput(s)}>
              <strong>{show(s)}</strong>
              {#if s.kind === "dead"}<span class="badge dead">Tottaste</span>{/if}
              {#if s.uncertain}<span class="badge warn">unsicher</span>{/if}
              <div class="muted small">{describeOutput(s)}</div>
            </td>
            <td><code>{s.raw}</code></td>
          </tr>
        {/each}
      </tbody>
    </table>
  {/if}

  {#if key.transparent_origin}
    <p class="muted">
      Transparent: fällt auf L{key.transparent_origin.layer} durch (<code
        >{key.transparent_origin.raw}</code
      >, angenommen: Layer wurde aus dem Basis-Layer aktiviert).
    </p>
  {/if}
  {#if key.unknown?.length}
    <p class="error">
      Unbekannte Keycodes: {key.unknown.map((u) => `${u.raw} (${u.reason})`).join(", ")}
    </p>
  {/if}
</aside>

<style>
  .detail {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }
  h3 {
    margin: 0 0 2px;
    font-size: 1rem;
  }
  header p {
    margin: 0 0 10px;
  }
  dl {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 4px 12px;
    margin: 0 0 12px;
  }
  dt {
    color: var(--muted);
  }
  dd {
    margin: 0;
  }
  table {
    width: 100%;
    border-collapse: collapse;
  }
  th,
  td {
    text-align: left;
    padding: 6px 6px;
    border-top: 1px solid var(--border);
    vertical-align: top;
  }
  th {
    color: var(--muted);
    font-weight: 500;
    font-size: 0.85rem;
  }
  .small {
    font-size: 0.8rem;
  }
  .badge {
    font-size: 0.7rem;
    padding: 1px 6px;
    border-radius: 99px;
    margin-left: 4px;
  }
  .badge.dead {
    background: var(--dead-bg);
    color: var(--dead);
  }
  .badge.warn {
    background: var(--warn-bg);
    color: var(--warn);
  }
  .error {
    color: var(--error);
  }
</style>
