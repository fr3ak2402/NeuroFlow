<script lang="ts">
  import { LoaderCircle } from '@lucide/svelte';
  import { networkValues } from '../api';
  import { diverging, number } from './style';

  let { path, layer, weight, format = 'keras', safe = true }: { path: string; layer: string; weight: any; format?: string; safe?: boolean } = $props();

  let values = $state<Float32Array | null>(null);
  let shape = $state<number[]>([]);
  let loading = $state(false);
  let problem = $state<string | null>(null);
  let mode = $state<'matrix' | 'filters'>('matrix');
  let canvas: HTMLCanvasElement | undefined = $state();
  let hover = $state<{ x: number; y: number; text: string } | null>(null);
  let opened = $state(false);

  const stats = $derived(weight.stats ?? {});
  const histogram = $derived(stats.histogram as { edges: number[]; counts: number[] } | null);
  const oneD = $derived(weight.shape.length <= 1);
  // a convolution kernel: Keras keeps (kh, kw, in, out), TensorFlow Lite (out, kh, kw, in)
  const kernel = $derived.by(() => {
    const s = weight.shape as number[];
    if (s.length !== 4) return null;
    if (format === 'tflite') return s[1] <= 11 && s[2] <= 11 ? { layout: 'ohwi', kh: s[1], kw: s[2], cin: s[3], cout: s[0] } : null;
    return s[0] <= 11 && s[1] <= 11 ? { layout: 'hwio', kh: s[0], kw: s[1], cin: s[2], cout: s[3] } : null;
  });
  const light = () => document.documentElement.classList.contains('light');

  async function load() {
    if (values || loading) return;
    loading = true;
    problem = null;
    try {
      const result = await networkValues(path, layer, weight.index, safe);
      values = result.values;
      shape = result.shape;
      if (kernel) mode = 'filters';
    } catch (error) {
      problem = (error as Error).message;
    } finally {
      loading = false;
    }
  }

  // matrix: all axes but the last as rows, the last as columns
  function matrix() {
    const cols = shape.length ? shape[shape.length - 1] : 1;
    return { rows: Math.max(1, Math.round(values!.length / Math.max(1, cols))), cols };
  }

  // colour scale: the 99th percentile of the absolute values (a few large values would make the rest grey)
  const colourScale = $derived.by(() => {
    if (!values || !values.length) return 1;
    const sample = values.length > 20000 ? Array.from({ length: 20000 }, (_, i) => values![Math.floor((i * values!.length) / 20000)]) : Array.from(values);
    const sorted = sample.map(Math.abs).sort((a, b) => a - b);
    return sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.99))] || sorted[sorted.length - 1] || 1;
  });

  function draw() {
    if (!canvas || !values) return;
    const scale = colourScale;
    const isLight = light();
    let width: number, height: number;
    let pixel: (x: number, y: number) => number | null;
    if (mode === 'filters' && kernel) {
      const { kh, kw, cin, cout, layout } = kernel;
      width = cout * (kw + 1) - 1;
      height = cin * (kh + 1) - 1;
      pixel = (x, y) => {
        const o = Math.floor(x / (kw + 1)), j = x % (kw + 1), i0 = Math.floor(y / (kh + 1)), i = y % (kh + 1);
        if (j === kw || i === kh) return null;
        const index = layout === 'hwio' ? ((i * kw + j) * cin + i0) * cout + o : ((o * kh + i) * kw + j) * cin + i0;
        return values![index];
      };
    } else {
      const { rows, cols } = matrix();
      width = cols;
      height = rows;
      pixel = (x, y) => values![y * cols + x];
    }
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext('2d')!;
    const image = context.createImageData(width, height);
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const value = pixel(x, y);
        const offset = (y * width + x) * 4;
        if (value == null) {
          image.data[offset + 3] = 0;
          continue;
        }
        const [r, g, b] = diverging(value, scale, isLight);
        image.data[offset] = r;
        image.data[offset + 1] = g;
        image.data[offset + 2] = b;
        image.data[offset + 3] = 255;
      }
    }
    context.putImageData(image, 0, 0);
  }

  $effect(() => {
    void mode;
    void values;
    if (values && !oneD) draw();
  });

  function onmove(event: MouseEvent) {
    if (!canvas || !values) return;
    const box = canvas.getBoundingClientRect();
    const x = Math.floor(((event.clientX - box.left) / box.width) * canvas.width);
    const y = Math.floor(((event.clientY - box.top) / box.height) * canvas.height);
    let text = '';
    if (mode === 'filters' && kernel) {
      const { kh, kw, cin, cout, layout } = kernel;
      const o = Math.floor(x / (kw + 1)), j = x % (kw + 1), c = Math.floor(y / (kh + 1)), i = y % (kh + 1);
      if (j === kw || i === kh || o >= cout || c >= cin) return (hover = null);
      const index = layout === 'hwio' ? ((i * kw + j) * cin + c) * cout + o : ((o * kh + i) * kw + j) * cin + c;
      text = `filter ${o}, input ${c}, [${i}, ${j}]: ${number(values[index], 5)}`;
    } else {
      const { cols } = matrix();
      const index = y * cols + x;
      if (index >= values.length) return (hover = null);
      const position: number[] = [];
      let rest = index;
      for (let axis = shape.length - 1; axis >= 0; axis--) {
        position.unshift(rest % shape[axis]);
        rest = Math.floor(rest / shape[axis]);
      }
      text = `[${position.join(', ')}]: ${number(values[index], 5)}`;
    }
    hover = { x: event.clientX - box.left, y: event.clientY - box.top, text };
  }

  // histogram and bars as SVG paths
  const histogramBars = $derived.by(() => {
    if (!histogram) return [];
    const max = Math.max(...histogram.counts, 1);
    return histogram.counts.map((c, i) => ({ x: (i / histogram.counts.length) * 100, w: 100 / histogram.counts.length, h: (c / max) * 100, c,
      from: histogram.edges[i], to: histogram.edges[i + 1] }));
  });
  const zeroAt = $derived(histogram && stats.min < 0 && stats.max > 0 ? ((0 - stats.min) / (stats.max - stats.min)) * 100 : null);
  const bars = $derived.by(() => {
    if (!values || !oneD) return [];
    const scale = Math.max(Math.abs(stats.min ?? 0), Math.abs(stats.max ?? 0)) || 1;
    return Array.from(values, (v, i) => ({ i, v, h: (Math.abs(v) / scale) * 50 }));
  });
</script>

<div class="rounded-lg border border-ink-800 bg-ink-900/50">
  <button class="flex w-full items-center gap-2 px-3 py-2 text-left" onclick={() => { opened = !opened; if (opened) load(); }}>
    <span class="font-mono text-[13px] font-medium text-ink-100">{weight.name}</span>
    <span class="font-mono text-[11px] text-ink-400">{weight.shape.join(' × ') || 'scalar'}</span>
    <span class="chip ml-auto px-1.5 py-0 text-[10px]">{weight.dtype}</span>
  </button>
  <div class="grid grid-cols-4 gap-x-3 gap-y-1 border-t border-ink-800 px-3 py-2 font-mono text-[11px]">
    <div><div class="text-[9px] uppercase tracking-wider text-ink-500">min</div><div class="text-ink-200">{number(stats.min)}</div></div>
    <div><div class="text-[9px] uppercase tracking-wider text-ink-500">max</div><div class="text-ink-200">{number(stats.max)}</div></div>
    <div><div class="text-[9px] uppercase tracking-wider text-ink-500">mean</div><div class="text-ink-200">{number(stats.mean)}</div></div>
    <div><div class="text-[9px] uppercase tracking-wider text-ink-500">std</div><div class="text-ink-200">{number(stats.std)}</div></div>
  </div>
  {#if histogram}
    <div class="px-3 pb-2">
      <svg viewBox="0 0 100 30" preserveAspectRatio="none" class="h-12 w-full">
        {#each histogramBars as bar, index (index)}
          <rect x={bar.x + 0.1} y={30 - bar.h * 0.3} width={Math.max(0.2, bar.w - 0.2)} height={bar.h * 0.3} class="fill-accent-500/70">
            <title>{number(bar.from)} … {number(bar.to)}: {bar.c.toLocaleString()}</title>
          </rect>
        {/each}
        {#if zeroAt != null}<line x1={zeroAt} x2={zeroAt} y1="0" y2="30" class="stroke-ink-500" stroke-width="0.3" vector-effect="non-scaling-stroke" stroke-dasharray="2 2" />{/if}
      </svg>
      <div class="flex justify-between font-mono text-[9px] text-ink-500"><span>{number(stats.min, 3)}</span>{#if zeroAt != null}<span>0</span>{/if}<span>{number(stats.max, 3)}</span></div>
    </div>
  {/if}
  {#if weight.quantization}
    <div class="border-t border-ink-800 px-3 py-1.5 text-[11px] text-ink-400">
      {weight.quantization.dtype}: scale {number(weight.quantization.scales[0], 3)}{weight.quantization.count > 1 ? ` … (${weight.quantization.count} scales, axis ${weight.quantization.axis})` : ''}, zero point {weight.quantization.zero_points[0]}
      · shown as float values
    </div>
  {/if}
  {#if opened}
    <div class="border-t border-ink-800 px-3 py-2">
      {#if loading}
        <p class="flex items-center gap-2 text-xs text-ink-400"><LoaderCircle class="size-3.5 animate-spin" />Loading the values…</p>
      {:else if problem}
        <p class="text-xs text-rose-400">{problem}</p>
      {:else if values && oneD}
        <svg viewBox={`0 0 ${Math.max(bars.length, 1)} 100`} preserveAspectRatio="none" class="h-24 w-full">
          <line x1="0" x2={bars.length} y1="50" y2="50" class="stroke-ink-700" stroke-width="1" vector-effect="non-scaling-stroke" />
          {#each bars as bar (bar.i)}
            <rect x={bar.i + 0.1} width="0.8" y={bar.v >= 0 ? 50 - bar.h : 50} height={Math.max(0.3, bar.h)} class={bar.v >= 0 ? 'fill-rose-400' : 'fill-sky-400'}>
              <title>[{bar.i}] {number(bar.v, 6)}</title>
            </rect>
          {/each}
        </svg>
        <div class="flex justify-between font-mono text-[9px] text-ink-500"><span>0</span><span>{bars.length - 1}</span></div>
      {:else if values}
        {#if kernel}
          <div class="mb-2 flex gap-1 rounded-md border border-ink-800 p-0.5 text-[11px]">
            <button class={['flex-1 rounded px-2 py-0.5', mode === 'filters' ? 'bg-ink-700 text-ink-50' : 'text-ink-400']} onclick={() => (mode = 'filters')}>Filters</button>
            <button class={['flex-1 rounded px-2 py-0.5', mode === 'matrix' ? 'bg-ink-700 text-ink-50' : 'text-ink-400']} onclick={() => (mode = 'matrix')}>Matrix</button>
          </div>
          <p class="mb-1.5 text-[10px] text-ink-500">
            {mode === 'filters' ? `${kernel.kh} × ${kernel.kw} filters: a column per output (${kernel.cout}), a row per input channel (${kernel.cin})` : 'rows: all axes but the last; columns: the last axis'}
          </p>
        {/if}
        <div class="relative max-h-96 overflow-auto rounded border border-ink-800 bg-ink-950">
          <canvas bind:this={canvas} class="block w-full [image-rendering:pixelated]" onmousemove={onmove} onmouseleave={() => (hover = null)}></canvas>
          {#if hover}
            <div class="pointer-events-none absolute z-10 rounded bg-ink-800 px-1.5 py-0.5 font-mono text-[10px] whitespace-nowrap text-ink-100 shadow" style={`left:${Math.min(hover.x + 10, 220)}px; top:${hover.y + 12}px`}>{hover.text}</div>
          {/if}
        </div>
        <div class="mt-1 flex items-center gap-2 font-mono text-[9px] text-ink-500">
          <span class="h-2 w-16 rounded-sm" style="background: linear-gradient(90deg, rgb(59,130,246), var(--color-ink-900), rgb(239,68,68))"></span>
          −{number(colourScale, 3)} … 0 … +{number(colourScale, 3)}
          <span class="ml-auto">larger values: full colour</span>
        </div>
      {/if}
    </div>
  {:else}
    <button class="w-full border-t border-ink-800 px-3 py-1.5 text-left text-[11px] text-accent-400 hover:underline" onclick={() => { opened = true; load(); }}>
      Show the values
    </button>
  {/if}
</div>
