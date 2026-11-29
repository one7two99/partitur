<script lang="ts">
  import Keyboard from "./Keyboard.svelte";
  import { LAYER_NAMES, layerHue } from "./format";
  import type { Layout } from "./types";

  interface Props {
    layout: Layout;
    keys: { layer: number; row: number; col: number; role?: string }[];
  }
  let { layout, keys }: Props = $props();

  // Pro Layer eine Tastatur mit den beteiligten Tasten hervorgehoben
  const byLayer = $derived.by(() => {
    const m: Record<number, Record<string, string>> = {};
    for (const k of keys) (m[k.layer] ??= {})[`${k.row},${k.col}`] = k.role ?? "finding";
    return Object.entries(m)
      .map(([l, h]) => ({ layer: Number(l), highlight: h }))
      .sort((a, b) => a.layer - b.layer);
  });
</script>

<div class="hl">
  {#each byLayer as { layer, highlight } (layer)}
    <figure>
      <figcaption style="--hue: {layerHue(layer)}">
        <span class="chip">L{layer}</span>
        {LAYER_NAMES[layer] ?? ""}
      </figcaption>
      <Keyboard layer={layout.layers[layer]} phys={layout.keyboard.keys} compact {highlight} />
    </figure>
  {/each}
</div>

<style>
  .hl {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr));
    gap: 10px;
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
    margin-bottom: 2px;
  }
  .chip {
    background: hsl(var(--hue) 65% var(--chip-l));
    color: var(--chip-fg);
    border-radius: 5px;
    padding: 0 6px;
    font-family: var(--mono);
  }
</style>
