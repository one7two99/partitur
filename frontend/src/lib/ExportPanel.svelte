<script lang="ts">
  import { fetchExportFiles, fetchExportPreview, runExport } from "./api";
  import type { ExportFile, ExportResult } from "./types";

  interface Props {
    host: string;
    /** ändert sich, wenn Vorschläge angenommen/abgelehnt werden */
    version: string;
  }
  let { host, version }: Props = $props();

  let preview = $state<ExportResult | null>(null);
  let hint = $state<string | null>(null);
  let bump = $state<string | null>(null);
  let done = $state<ExportResult | null>(null);
  let files = $state<ExportFile[]>([]);
  let error = $state<string | null>(null);
  let busy = $state(false);
  let showLog = $state(false);

  async function load() {
    try {
      const r = await fetchExportPreview(host, bump);
      if ("error" in r) {
        preview = null;
        hint = r.error;
      } else {
        preview = r;
        hint = null;
      }
      files = await fetchExportFiles();
      error = null;
    } catch (e) {
      error = (e as Error).message;
    }
  }

  $effect(() => {
    void version;
    void bump;
    void host;
    load();
  });

  async function doExport() {
    busy = true;
    try {
      done = await runExport(host, bump);
      await load();
    } catch (e) {
      error = (e as Error).message;
    } finally {
      busy = false;
    }
  }
</script>

<section class="export">
  <h3>Export als neue .vil</h3>
  {#if error}<div class="error-box">{error}</div>{/if}
  {#if hint}
    <p class="muted small">{hint}. Vorschläge annehmen, dann hier exportieren.</p>
  {:else if preview}
    <p>
      Angenommen: <strong>{preview.proposals.join(", ")}</strong> · Version
      <code>{preview.version_old}</code> → <code>{preview.version_new}</code>
      <label class="small">
        Stufe
        <select bind:value={bump}>
          <option value={null}>automatisch ({preview.level_suggested})</option>
          <option value="patch">patch</option>
          <option value="minor">minor</option>
          <option value="major">major</option>
        </select>
      </label>
    </p>
    <ul class="small muted">
      {#each preview.reasons as r, i (i)}<li>{r}</li>{/each}
    </ul>
    <div class="row">
      <button class="primary" onclick={doExport} disabled={busy}>
        {busy ? "exportiere …" : `${preview.filename} schreiben`}
      </button>
      <button onclick={() => (showLog = !showLog)}>
        {showLog ? "Changelog ausblenden" : "Changelog-Vorschau"}
      </button>
    </div>
    {#if showLog}<pre>{preview.changelog}</pre>{/if}
  {/if}
  {#if done}
    <p class="ok small">
      Geschrieben: {done.files.join(", ")} – in Vial über „File → Load saved layout“ laden.
    </p>
  {/if}
  {#if files.length}
    <h4>Exportierte Dateien (data/export)</h4>
    <ul class="files">
      {#each files as f (f.name)}
        <li>
          <a href="/api/export/files/{encodeURIComponent(f.name)}" download={f.name}>{f.name}</a>
          <span class="muted small">{(f.size / 1024).toFixed(1)} KB</span>
        </li>
      {/each}
    </ul>
  {/if}
  <p class="muted small">
    Die Original-Datei bleibt unverändert. Bitte die neue Datei auch mit
    <code>scripts/vial_check.py</code> prüfen (siehe README).
  </p>
</section>

<style>
  .export {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 16px;
    margin-bottom: 14px;
  }
  h3 {
    margin: 0 0 6px;
    font-size: 1rem;
  }
  h4 {
    font-size: 0.85rem;
    color: var(--muted);
    margin: 12px 0 4px;
    font-weight: 500;
  }
  label {
    margin-left: 10px;
  }
  .row {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }
  .primary {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--chip-fg);
  }
  pre {
    font-size: 0.75rem;
    background: var(--code-bg);
    padding: 10px;
    border-radius: 6px;
    white-space: pre-wrap;
    max-height: 420px;
    overflow: auto;
  }
  .files {
    padding-left: 18px;
    margin: 0;
  }
  .files a {
    color: var(--accent);
  }
  .ok {
    color: var(--ok);
  }
  .small {
    font-size: 0.8rem;
  }
  .error-box {
    background: var(--warn-bg);
    color: var(--error);
    padding: 10px 14px;
    border-radius: 8px;
  }
</style>
