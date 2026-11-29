<script lang="ts">
  import uPlot from "uplot";
  import "uplot/dist/uPlot.min.css";

  interface Series {
    label: string;
    values: (number | null)[];
    color: string;
    dash?: boolean;
  }
  interface Props {
    x: number[]; // Unix-Sekunden
    series: Series[];
    yLabel?: string;
    markers?: { x: number; label: string }[];
    height?: number;
  }
  let { x, series, yLabel = "", markers = [], height = 260 }: Props = $props();

  let el: HTMLDivElement;
  let width = $state(600);

  function css(name: string): string {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";
  }

  $effect(() => {
    if (!el || !x.length) return;
    const fg = css("--muted");
    const grid = css("--border");
    const opts: uPlot.Options = {
      width,
      height,
      legend: { live: true },
      scales: { x: { time: true } },
      axes: [
        { stroke: fg, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid } },
        { stroke: fg, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid }, label: yLabel },
      ],
      series: [
        {},
        ...series.map((s) => ({
          label: s.label,
          stroke: s.color,
          width: 2,
          dash: s.dash ? [5, 4] : undefined,
          spanGaps: true,
          points: { show: false },
        })),
      ],
      hooks: {
        draw: [
          (u: uPlot) => {
            const ctx = u.ctx;
            ctx.save();
            ctx.strokeStyle = css("--accent");
            ctx.fillStyle = css("--accent");
            ctx.setLineDash([4, 4]);
            ctx.font = `${11 * devicePixelRatio}px system-ui`;
            for (const m of markers) {
              const px = u.valToPos(m.x, "x", true);
              if (px < u.bbox.left || px > u.bbox.left + u.bbox.width) continue;
              ctx.beginPath();
              ctx.moveTo(px, u.bbox.top);
              ctx.lineTo(px, u.bbox.top + u.bbox.height);
              ctx.stroke();
              ctx.fillText(m.label, px + 4, u.bbox.top + 12 * devicePixelRatio);
            }
            ctx.restore();
          },
        ],
      },
    };
    const data = [x, ...series.map((s) => s.values)] as uPlot.AlignedData;
    const plot = new uPlot(opts, data, el);
    return () => plot.destroy();
  });
</script>

<div class="chart" bind:clientWidth={width}>
  <div bind:this={el}></div>
</div>

<style>
  .chart {
    width: 100%;
    overflow: hidden;
  }
  .chart :global(.u-legend) {
    font-size: 0.8rem;
    color: var(--fg);
  }
</style>
