<script lang="ts">
  import { CircleAlert, FileText } from '@lucide/svelte';

  let { report }: { report: Record<string, any> } = $props();

  const percent = (value: number | null | undefined, digits = 1) =>
    value == null ? '–' : `${(value * 100).toFixed(digits)} %`;
  const count = (value: number | null | undefined) => (value == null ? '–' : Math.round(value).toLocaleString());
  const compact = (value: number) =>
    value >= 1e6 ? `${(value / 1e6).toFixed(1)} M` : value >= 1e3 ? `${(value / 1e3).toFixed(1)} k` : String(value);

  const targets = $derived(report.tp + report.fn);
  const others = $derived(report.fp + report.tn);
  const bins = $derived((report.bins ?? []) as { start_s: number; tp: number; fp: number; fn: number; tn: number }[]);
  const peak = $derived(Math.max(1, ...bins.map((b) => b.tp + b.fn + b.fp)));
  const labels = $derived((report.labels ?? []) as any[]);
  const targetText = $derived(report.target_labels?.length ? `label ${report.target_labels.join(', ')}` : 'all labels other than 0');

  // the main verdict: how many targets were found, how many found events are wrong
  const metrics = $derived([
    { name: 'Precision', value: report.precision, hint: 'found events that are targets' },
    { name: 'Recall', value: report.recall, hint: 'target events found' },
    { name: 'F1', value: report.f1, hint: 'balance of both' },
    { name: 'IoU', value: report.iou, hint: 'TP / (TP + FP + FN)' },
  ]);

  // chart
  const W = 640;
  const H = 150;
  let hover = $state<number | null>(null);
  const barWidth = $derived(W / Math.max(1, bins.length));

  // pixel maps
  const MAPS = [
    { key: 'tp', title: 'True positives', hint: 'targets found', color: [52, 211, 153] },
    { key: 'fp', title: 'False positives', hint: 'found, no target', color: [251, 113, 133] },
    { key: 'fn', title: 'False negatives', hint: 'targets missed', color: [251, 191, 36] },
  ];

  function paint(canvas: HTMLCanvasElement, args: { values: number[][]; color: number[] }) {
    function draw({ values, color }: { values: number[][]; color: number[] }) {
      const rows = values.length;
      const cols = rows ? values[0].length : 0;
      canvas.width = Math.max(1, cols);
      canvas.height = Math.max(1, rows);
      const context = canvas.getContext('2d');
      if (!context || !rows || !cols) return;
      const image = context.createImageData(cols, rows);
      let max = 0;
      for (const row of values) for (const v of row) if (v > max) max = v;
      const scale = max > 0 ? Math.log1p(max) : 1;
      for (let y = 0; y < rows; y++) {
        for (let x = 0; x < cols; x++) {
          const v = values[y][x];
          const i = (y * cols + x) * 4;
          const a = v > 0 ? 0.25 + 0.75 * (Math.log1p(v) / scale) : 0;
          image.data[i] = color[0];
          image.data[i + 1] = color[1];
          image.data[i + 2] = color[2];
          image.data[i + 3] = Math.round(a * 255);
        }
      }
      context.putImageData(image, 0, 0);
    }
    draw(args);
    return { update: draw };
  }
</script>

<div class="flex flex-col gap-5">
  <div class="flex flex-wrap items-center gap-2 text-xs text-ink-400">
    <span class="chip" title="found events">{report.predictions}</span>
    <span>against</span>
    <span class="chip" title="labeled recording">{report.reference}</span>
    <span>· targets: {targetText} · {report.duration_s?.toFixed(1)} s</span>
    {#if report.time_offset_us}<span>· shifted by {(report.time_offset_us / 1e6).toFixed(3)} s</span>{/if}
  </div>

  <div class="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-ink-800 bg-ink-800 sm:grid-cols-4">
    {#each metrics as m (m.name)}
      <div class="bg-ink-900 px-4 py-3">
        <div class="label">{m.name}</div>
        <div class="mt-1 font-mono text-xl tabular-nums text-ink-50">{percent(m.value)}</div>
        <div class="mt-0.5 text-[11px] text-ink-500">{m.hint}</div>
      </div>
    {/each}
  </div>

  <!-- confusion matrix -->
  <div class="grid gap-5 lg:grid-cols-[auto_1fr]">
    <table class="text-sm">
      <thead>
        <tr class="text-[11px] uppercase tracking-wider text-ink-500">
          <th></th>
          <th class="px-2 pb-1.5 font-medium">found</th>
          <th class="px-2 pb-1.5 font-medium">not found</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th class="pr-3 text-right text-[11px] font-medium uppercase tracking-wider text-ink-500">target<div class="font-mono normal-case tracking-normal text-ink-400">{count(targets)}</div></th>
          <td class="p-1">
            <div class="min-w-36 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2">
              <div class="text-[11px] text-emerald-400">True positives</div>
              <div class="font-mono text-lg tabular-nums text-ink-50">{count(report.tp)}</div>
              <div class="font-mono text-[11px] text-ink-400">{percent(targets ? report.tp / targets : null)} of the targets</div>
            </div>
          </td>
          <td class="p-1">
            <div class="min-w-36 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2">
              <div class="text-[11px] text-amber-400 light:text-amber-700">False negatives</div>
              <div class="font-mono text-lg tabular-nums text-ink-50">{count(report.fn)}</div>
              <div class="font-mono text-[11px] text-ink-400">{percent(targets ? report.fn / targets : null)} missed</div>
            </div>
          </td>
        </tr>
        <tr>
          <th class="pr-3 text-right text-[11px] font-medium uppercase tracking-wider text-ink-500">no target<div class="font-mono normal-case tracking-normal text-ink-400">{count(others)}</div></th>
          <td class="p-1">
            <div class="min-w-36 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2">
              <div class="text-[11px] text-rose-400">False positives</div>
              <div class="font-mono text-lg tabular-nums text-ink-50">{count(report.fp)}</div>
              <div class="font-mono text-[11px] text-ink-400">{percent(report.fp_rate, 3)} of the others</div>
            </div>
          </td>
          <td class="p-1">
            <div class="min-w-36 rounded-lg border border-ink-700 bg-ink-900 px-3 py-2">
              <div class="text-[11px] text-ink-400">True negatives</div>
              <div class="font-mono text-lg tabular-nums text-ink-50">{count(report.tn)}</div>
              <div class="font-mono text-[11px] text-ink-400">accuracy {percent(report.accuracy, 2)}</div>
            </div>
          </td>
        </tr>
      </tbody>
    </table>

    {#if labels.length}
      <div class="min-w-0">
        <div class="label mb-1.5">Per label of the recording</div>
        <table class="w-full text-sm [&_td]:pr-4 [&_th]:pr-4 [&_td:last-child]:pr-0 [&_th:last-child]:pr-0">
          <thead>
            <tr class="text-left text-[11px] uppercase tracking-wider text-ink-500">
              <th class="pb-1.5 font-medium">Label</th>
              <th class="pb-1.5 text-right font-medium">Events</th>
              <th class="pb-1.5 text-right font-medium">Found</th>
              <th class="pb-1.5 font-medium"></th>
            </tr>
          </thead>
          <tbody>
            {#each labels as l (l.label)}
              {@const share = l.events ? l.found / l.events : 0}
              <tr class="border-t border-ink-800">
                <td class="py-1.5 font-mono text-ink-200">{l.label}<span class="ml-2 font-sans text-[11px] text-ink-500">{l.target ? 'target' : 'no target'}</span></td>
                <td class="py-1.5 text-right font-mono text-ink-300">{count(l.events)}</td>
                <td class="py-1.5 text-right font-mono text-ink-200">{count(l.found)}</td>
                <td class="w-2/5 py-1.5">
                  <div class="flex items-center gap-2">
                    <div class="h-1.5 flex-1 overflow-hidden rounded-full bg-ink-800">
                      <div class={l.target ? 'h-full bg-emerald-400' : 'h-full bg-rose-400'} style={`width: ${Math.min(100, share * 100)}%`}></div>
                    </div>
                    <span class={['w-16 text-right font-mono text-[11px]', l.target ? 'text-emerald-400' : 'text-rose-400']}>{percent(share)}</span>
                  </div>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
        <p class="mt-1.5 text-[11px] text-ink-500">Share found: recall for targets, false positives for the others.</p>
      </div>
    {/if}
  </div>

  {#if report.unmatched}
    <p class="text-xs text-ink-400">
      {count(report.unmatched)} of {count(report.predicted_events)} found events are not in the recording and are not counted.
    </p>
  {/if}
  {#each report.warnings ?? [] as warning (warning)}
    <p class="flex items-start gap-2 text-sm text-amber-400 light:text-amber-700"><CircleAlert class="mt-0.5 size-4 shrink-0" />{warning}</p>
  {/each}

  <!-- over time -->
  {#if bins.length > 1}
    {@const shown = hover != null ? bins[hover] : null}
    <div>
      <div class="mb-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-ink-400">
        <span class="label">Over time</span>
        <span class="flex items-center gap-1.5"><span class="size-2 rounded-sm bg-emerald-400"></span>true positives</span>
        <span class="flex items-center gap-1.5"><span class="size-2 rounded-sm bg-amber-400"></span>false negatives</span>
        <span class="flex items-center gap-1.5"><span class="size-2 rounded-sm bg-rose-400"></span>false positives</span>
        <span class="ml-auto font-mono text-ink-300">
          {#if shown}
            {shown.start_s.toFixed(1)} s · TP {compact(shown.tp)} · FN {compact(shown.fn)} · FP {compact(shown.fp)}
            · recall {percent(shown.tp + shown.fn ? shown.tp / (shown.tp + shown.fn) : null, 0)}
            · precision {percent(shown.tp + shown.fp ? shown.tp / (shown.tp + shown.fp) : null, 0)}
          {:else}
            bins of {report.bin_ms} ms, peak {compact(peak)} events
          {/if}
        </span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} class="h-40 w-full rounded-lg border border-ink-800 bg-ink-950/50" preserveAspectRatio="none" role="img"
        aria-label="true positives, false negatives and false positives per time bin" onmouseleave={() => (hover = null)}>
        {#each bins as b, i (i)}
          {@const x = i * barWidth}
          {@const hTp = (b.tp / peak) * (H - 6)}
          {@const hFn = (b.fn / peak) * (H - 6)}
          {@const hFp = (b.fp / peak) * (H - 6)}
          <g role="presentation" onmouseenter={() => (hover = i)}>
            <rect x={x} y="0" width={barWidth} height={H} fill={hover === i ? 'rgba(148,163,184,0.08)' : 'transparent'} />
            <rect x={x + barWidth * 0.12} y={H - hTp} width={barWidth * 0.76} height={hTp} class="fill-emerald-400" />
            <rect x={x + barWidth * 0.12} y={H - hTp - hFn} width={barWidth * 0.76} height={hFn} class="fill-amber-400" />
            <rect x={x + barWidth * 0.12} y={H - hTp - hFn - hFp} width={barWidth * 0.76} height={hFp} class="fill-rose-400" />
          </g>
        {/each}
      </svg>
      <div class="mt-1 flex justify-between font-mono text-[10px] text-ink-500">
        <span>{bins[0].start_s.toFixed(1)} s</span><span>{(bins[bins.length - 1].start_s + report.bin_ms / 1000).toFixed(1)} s</span>
      </div>
    </div>
  {/if}

  <!-- where on the sensor -->
  {#if report.maps}
    <div>
      <div class="label mb-1.5">Where on the sensor</div>
      <div class="grid gap-3 sm:grid-cols-3">
        {#each MAPS as m (m.key)}
          <figure class="min-w-0">
            <div class="overflow-hidden rounded-lg border border-ink-800 bg-ink-950" style={`aspect-ratio: ${report.resolution.width} / ${report.resolution.height}`}>
              <canvas use:paint={{ values: report.maps[m.key], color: m.color }} class="size-full [image-rendering:pixelated]"></canvas>
            </div>
            <figcaption class="mt-1 text-[11px] text-ink-400"><span class="text-ink-200">{m.title}</span> · {m.hint} · {compact(report[m.key])}</figcaption>
          </figure>
        {/each}
      </div>
      <p class="mt-1.5 text-[11px] text-ink-500">
        {report.resolution.width} × {report.resolution.height} pixels{report.maps.factor > 1 ? `, in blocks of ${report.maps.factor} × ${report.maps.factor}` : ''}; brighter: more events (logarithmic).
      </p>
    </div>
  {/if}

  {#if report.saved}<div class="flex items-center gap-2 text-xs text-ink-400"><FileText class="size-3.5" /><span class="chip">{report.saved}</span></div>{/if}
</div>
