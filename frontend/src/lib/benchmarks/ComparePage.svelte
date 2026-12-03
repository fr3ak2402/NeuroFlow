<script lang="ts">
  import { onMount } from 'svelte';
  import { Download, FileUp, Pencil, Pin, RefreshCw, Star, TriangleAlert, X } from '@lucide/svelte';
  import { benchmarksApi, uploadFile, type Benchmark, type BenchmarkMetric } from '../api';
  import HelpLink from '../help/HelpLink.svelte';

  const COLORS = ['#7c83f7', '#f59e0b', '#10b981', '#ef4444', '#06b6d4', '#a855f7', '#84cc16', '#ec4899'];
  const ORDER = ['cpu', 'gpu', 'npu', 'cpu+gpu', 'gpu+cpu', 'npu+cpu', 'cpu+npu'];
  const STORE = 'neuroflow.compare';

  let all = $state<Benchmark[]>([]);
  let metrics = $state<Record<string, BenchmarkMetric[]>>({ model: [], workflow: [] });
  let kind = $state<'model' | 'workflow'>('model');
  let name = $state('');
  let selected = $state<string[]>([]);
  let metric = $state('');
  let loading = $state(false);
  let problem = $state<string | null>(null);
  let message = $state<string | null>(null);
  let editing = $state<string | null>(null);
  let editText = $state('');
  let fileInput = $state<HTMLInputElement>();

  const valid = $derived(all.filter((b) => !b.error && b.kind));
  const broken = $derived(all.filter((b) => b.error));
  const ofKind = $derived(valid.filter((b) => b.kind === kind));
  const names = $derived([...new Set(ofKind.map((b) => b.name ?? ''))].sort());
  const shown = $derived(ofKind.filter((b) => !name || b.name === name));
  const chosen = $derived(selected.map((id) => valid.find((b) => b.id === id)).filter((b): b is Benchmark => !!b && b.kind === kind));
  const kindMetrics = $derived(metrics[kind] ?? []);
  const current = $derived(kindMetrics.find((m) => m.key === metric) ?? kindMetrics[0]);
  // colors in the order of the chosen benchmarks of this kind
  const colorOf = (id: string) => COLORS[Math.max(0, chosen.findIndex((b) => b.id === id)) % COLORS.length];

  const title = (b: Benchmark) => b.label || b.machine?.label || 'unknown computer';
  const date = (value?: string | null) => {
    if (!value) return '';
    const d = new Date(value);
    return isNaN(d.getTime()) ? value : d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  };
  const sourceText = (b: Benchmark) =>
    b.source === 'job' ? 'job' : b.path?.startsWith('benchmarks/') ? 'kept' : 'command line';

  // the devices / settings of the chosen benchmarks, in a fixed order
  const keys = $derived.by(() => {
    const found = new Set<string>();
    for (const b of chosen) for (const row of b.rows ?? []) found.add(row.key);
    return [...found].sort((a, b) => {
      const ia = ORDER.indexOf(a), ib = ORDER.indexOf(b);
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
    });
  });
  const value = (b: Benchmark, key: string, m = current?.key) => {
    const row = b.rows?.find((r) => r.key === key);
    const v = row && m ? row[m] : null;
    return typeof v === 'number' && isFinite(v) ? v : null;
  };
  const peak = $derived(Math.max(1e-9, ...chosen.flatMap((b) => keys.map((k) => value(b, k) ?? 0))));
  const best = $derived.by(() => {
    // the best value per device / setting (higher or lower is better)
    const result: Record<string, number | null> = {};
    for (const key of keys) {
      const values = chosen.map((b) => value(b, key)).filter((v): v is number => v != null);
      result[key] = !values.length || current?.higher == null || chosen.length < 2 ? null : current.higher ? Math.max(...values) : Math.min(...values);
    }
    return result;
  });
  const format = (v: number | null, unit = current?.unit ?? '') => {
    if (v == null) return '–';
    const digits = Math.abs(v) >= 100 ? 0 : Math.abs(v) >= 10 ? 1 : 2;
    const text = v.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: unit === '×' ? 2 : 0 });
    return unit === '/s' ? `${text}/s` : unit === '×' ? `${text}×` : `${text} ${unit}`;
  };

  // the computers side by side
  const machineRows = $derived.by(() => {
    const labels: string[] = [];
    for (const b of chosen) for (const [label] of b.machine?.rows ?? []) if (!labels.includes(label)) labels.push(label);
    return labels.map((label) => ({
      label,
      values: chosen.map((b) => (b.machine?.rows ?? []).filter(([l]) => l === label).map(([, v]) => v).join('; ') || '–'),
    }));
  });

  async function load() {
    loading = true;
    try {
      const data = await benchmarksApi.list();
      all = data.benchmarks;
      metrics = data.metrics;
      problem = null;
      if (!selected.length) {
        // the newest benchmarks of the newest name
        const newest = valid.find((b) => b.kind === kind) ?? valid[0];
        if (newest) {
          kind = newest.kind!;
          selected = valid.filter((b) => b.kind === kind && b.name === newest.name).slice(0, 3).map((b) => b.id);
        }
      }
      selected = selected.filter((id) => all.some((b) => b.id === id));
    } catch (error) {
      problem = (error as Error).message;
    } finally {
      loading = false;
    }
  }

  function toggle(id: string) {
    selected = selected.includes(id) ? selected.filter((s) => s !== id) : [...selected, id];
  }

  async function keep(b: Benchmark) {
    try {
      const { path } = await benchmarksApi.keep(b.id);
      message = `Kept as ${path}`;
      const at = selected.indexOf(b.id);
      await load();
      if (at >= 0) selected[at] = `file:${path}`;
    } catch (error) {
      problem = (error as Error).message;
    }
  }

  async function saveLabel(b: Benchmark) {
    try {
      if (b.source === 'job') {
        const { path } = await benchmarksApi.keep(b.id, editText);
        const at = selected.indexOf(b.id);
        await load();
        if (at >= 0) selected[at] = `file:${path}`;
      } else {
        await benchmarksApi.label(b.id, editText);
        await load();
      }
      editing = null;
    } catch (error) {
      problem = (error as Error).message;
    }
  }

  async function importFiles(files: FileList | null) {
    if (!files?.length) return;
    try {
      for (const file of Array.from(files)) {
        await uploadFile(file, 'benchmarks', file.name, false, () => {});
      }
      message = `Imported ${files.length === 1 ? files[0].name : `${files.length} files`} into benchmarks/`;
      await load();
    } catch (error) {
      problem = (error as Error).message;
    }
    if (fileInput) fileInput.value = '';
  }

  onMount(() => {
    try {
      const stored = JSON.parse(localStorage.getItem(STORE) ?? 'null');
      if (stored) ({ kind = 'model', name = '', selected = [], metric = '' } = stored);
    } catch {
      /* no storage */
    }
    load();
  });
  $effect(() => {
    const state = { kind, name, selected, metric };
    try {
      localStorage.setItem(STORE, JSON.stringify(state));
    } catch {
      /* no storage */
    }
  });

  // chart geometry
  const BAR = 18;
  const GAP = 4;
  const GROUP_GAP = 18;
</script>

<div class="flex h-full flex-col">
  <header class="flex items-center gap-4 border-b border-ink-800 px-6 py-4">
    <div>
      <h1 class="flex items-center gap-1.5 text-lg font-semibold tracking-tight">Compare benchmarks <HelpLink topic="models" section="compare-benchmarks" /></h1>
      <p class="text-sm text-ink-400">Saved benchmarks side by side: computers, devices, models and settings.</p>
    </div>
    <div class="ml-auto flex items-center gap-2">
      <input bind:this={fileInput} type="file" accept=".json,application/json" multiple class="hidden" onchange={(e) => importFiles((e.target as HTMLInputElement).files)} />
      <button class="btn-ghost" title="import benchmarks of another computer (JSON files) into benchmarks/" onclick={() => fileInput?.click()}><FileUp class="size-4" />Import</button>
      <button class="btn-ghost" title="reload" onclick={load}><RefreshCw class={['size-4', loading && 'animate-spin']} /></button>
    </div>
  </header>

  <div class="flex min-h-0 flex-1">
    <!-- the benchmarks to choose -->
    <aside class="flex w-[23rem] shrink-0 flex-col border-r border-ink-800">
      <div class="flex flex-col gap-3 border-b border-ink-800 p-4">
        <div class="grid grid-cols-2 gap-1 rounded-lg border border-ink-700 bg-ink-900 p-1 text-xs">
          {#each [['model', 'Model (agent)'], ['workflow', 'Workflow']] as const as [value, text] (value)}
            <button
              class={['rounded-md py-1.5 font-medium transition', kind === value ? 'bg-ink-700 text-ink-50 shadow' : 'text-ink-400 hover:text-ink-200']}
              onclick={() => {
                kind = value;
                name = '';
                metric = '';
              }}>{text} <span class="text-ink-500">{valid.filter((b) => b.kind === value).length}</span></button
            >
          {/each}
        </div>
        <select class="field" bind:value={name}>
          <option value="">All {kind === 'model' ? 'agents' : 'workflows'}</option>
          {#each names as n (n)}<option value={n}>{n}</option>{/each}
        </select>
      </div>
      <div class="min-h-0 flex-1 overflow-y-auto p-2">
        {#if !shown.length}
          <p class="p-3 text-sm text-ink-400">
            No {kind === 'model' ? 'benchmarks' : 'workflow benchmarks'} yet. Run one on the <a class="text-accent-400 hover:underline" href="#/models">Models</a> page, or
            import the JSON of another computer.
          </p>
        {/if}
        {#each shown as b (b.id)}
          {@const on = selected.includes(b.id)}
          <div class={['group mb-1 rounded-lg border px-3 py-2 transition', on ? 'border-ink-600 bg-ink-800/70' : 'border-transparent hover:bg-ink-800/40']}>
            <div class="flex items-start gap-2.5">
              <button class="mt-0.5 flex size-4 shrink-0 items-center justify-center rounded border border-ink-500" aria-label="compare" onclick={() => toggle(b.id)} style={on ? `background:${colorOf(b.id)};border-color:${colorOf(b.id)}` : ''}>
                {#if on}<span class="size-1.5 rounded-full bg-white"></span>{/if}
              </button>
              <button class="min-w-0 flex-1 text-left" onclick={() => toggle(b.id)}>
                {#if editing === b.id}
                  <!-- svelte-ignore a11y_autofocus -->
                  <input
                    class="field w-full py-0.5 text-sm"
                    bind:value={editText}
                    autofocus
                    placeholder={b.machine?.label}
                    onclick={(e) => e.stopPropagation()}
                    onkeydown={(e) => {
                      if (e.key === 'Enter') saveLabel(b);
                      if (e.key === 'Escape') editing = null;
                    }}
                  />
                {:else}
                  <div class="truncate text-sm font-medium text-ink-100" title={b.machine?.headline}>{title(b)}</div>
                {/if}
                <div class="truncate text-xs text-ink-400">{b.name}{b.detail ? ` · ${b.detail}` : ''}{b.precision ? ` · ${b.precision}` : ''}</div>
                <div class="mt-0.5 flex items-center gap-1.5 text-[11px] text-ink-500">
                  <span>{date(b.created)}</span>
                  <span class="rounded bg-ink-800 px-1 py-px text-[10px] uppercase tracking-wider">{sourceText(b)}</span>
                </div>
              </button>
              <div class="flex shrink-0 items-center gap-0.5 opacity-60 group-hover:opacity-100">
                <button class="rounded p-1 text-ink-400 hover:bg-ink-700 hover:text-ink-100" title="own name (for instance the computer)" onclick={() => { editing = b.id; editText = b.label ?? ''; }}><Pencil class="size-3.5" /></button>
                {#if b.source === 'job'}
                  <button class="rounded p-1 text-ink-400 hover:bg-ink-700 hover:text-ink-100" title="keep in benchmarks/ (jobs are removed after 50 others)" onclick={() => keep(b)}><Pin class="size-3.5" /></button>
                {/if}
                <a class="rounded p-1 text-ink-400 hover:bg-ink-700 hover:text-ink-100" title="download, to import it on another computer" href={benchmarksApi.downloadUrl(b.id)}><Download class="size-3.5" /></a>
              </div>
            </div>
          </div>
        {/each}
        {#if broken.length}
          <div class="mt-3 px-2 text-[11px] text-ink-500">
            {#each broken as b (b.id)}
              <div class="flex items-start gap-1.5 py-0.5" title={b.error}><TriangleAlert class="mt-0.5 size-3 shrink-0 text-amber-400" /><span class="truncate">{b.path}: {b.error}</span></div>
            {/each}
          </div>
        {/if}
      </div>
    </aside>

    <!-- the comparison -->
    <section class="min-w-0 flex-1 overflow-y-auto p-6">
      {#if problem}
        <p class="mb-4 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-300 light:text-rose-700">{problem}</p>
      {/if}
      {#if message}
        <p class="mb-4 flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-300 light:text-emerald-700">
          {message}<button class="ml-auto text-ink-400 hover:text-ink-100" aria-label="close" onclick={() => (message = null)}><X class="size-3.5" /></button>
        </p>
      {/if}

      {#if !chosen.length}
        <div class="mx-auto mt-16 max-w-md text-center text-sm text-ink-400">
          Choose benchmarks on the left to compare them. Benchmarks of other computers: <strong>Download</strong> there, <strong>Import</strong> here.
        </div>
      {:else}
        <!-- metric -->
        <div class="mb-4 flex flex-wrap gap-1.5">
          {#each kindMetrics as m (m.key)}
            <button
              class={['rounded-full border px-3 py-1 text-xs transition', current?.key === m.key ? 'border-accent-500/60 bg-accent-500/15 text-ink-50' : 'border-ink-700 text-ink-400 hover:text-ink-100']}
              onclick={() => (metric = m.key)}>{m.label}</button
            >
          {/each}
        </div>
        <p class="mb-3 text-xs text-ink-500">
          {current?.label}{current?.higher === true ? ' — higher is better' : current?.higher === false ? ' — lower is better' : ''}{current && ['cpu', 'gpu', 'ram_mb'].includes(current.key) ? ' (only where the usage was measured)' : ''}
        </p>

        <!-- chart: per device / setting one bar per benchmark -->
        {@const height = keys.length * (chosen.length * (BAR + GAP) + GROUP_GAP)}
        <div class="rounded-xl border border-ink-800 bg-ink-950/40 p-4">
          <div class="grid grid-cols-[6.5rem_1fr] gap-x-3">
            {#each keys as key (key)}
              <div class="flex items-center font-mono text-sm text-ink-200" style={`height:${chosen.length * (BAR + GAP) + GROUP_GAP}px`}>{key}</div>
              <div class="flex flex-col justify-center gap-1" style={`height:${chosen.length * (BAR + GAP) + GROUP_GAP}px`}>
                {#each chosen as b (b.id)}
                  {@const v = value(b, key)}
                  {@const row = b.rows?.find((r) => r.key === key)}
                  <div class="flex items-center gap-2" style={`height:${BAR}px`} title={`${title(b)} · ${b.name} · ${key}: ${format(v)}${row?.runs_on && row.runs_on !== key ? ` (ran on ${row.runs_on})` : ''}`}>
                    <div class="relative h-full flex-1">
                      {#if v != null}
                        <div class="h-full rounded-r-md" style={`width:${Math.max(0.5, (v / peak) * 100)}%;background:${colorOf(b.id)}`}></div>
                      {:else}
                        <div class="flex h-full items-center text-[11px] text-ink-500">{row?.error ? 'error' : row ? 'not measured' : 'not run'}</div>
                      {/if}
                    </div>
                    <span class="flex w-28 items-center justify-end gap-1 font-mono text-xs text-ink-200">
                      {#if v != null && best[key] === v}<Star class="size-3 fill-amber-400 text-amber-400" />{/if}
                      {format(v)}
                    </span>
                  </div>
                {/each}
              </div>
            {/each}
          </div>
          {#if !height}<p class="text-sm text-ink-400">No devices.</p>{/if}
        </div>

        <!-- legend -->
        <div class="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-xs">
          {#each chosen as b (b.id)}
            <span class="flex items-center gap-1.5" title={b.machine?.short}>
              <span class="size-2.5 rounded-sm" style={`background:${colorOf(b.id)}`}></span>
              <span class="text-ink-100">{title(b)}</span>
              <span class="text-ink-500">{b.name} · {date(b.created)}</span>
            </span>
          {/each}
        </div>

        <!-- all numbers -->
        <h2 class="label mt-8 mb-2">All numbers</h2>
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead>
              <tr class="text-left text-[11px] uppercase tracking-wider text-ink-500">
                <th class="pb-1.5 pr-4 font-medium">Benchmark</th>
                <th class="pb-1.5 pr-4 font-medium">{kind === 'model' ? 'Device' : 'Setting'}</th>
                {#each kindMetrics as m (m.key)}<th class="pb-1.5 pr-4 text-right font-medium whitespace-nowrap">{m.label}</th>{/each}
              </tr>
            </thead>
            <tbody>
              {#each chosen as b (b.id)}
                {#each keys as key, index (key)}
                  {@const row = b.rows?.find((r) => r.key === key)}
                  {#if row}
                    <tr class={index === 0 ? 'border-t border-ink-700' : 'border-t border-ink-800/60'}>
                      <td class="py-1.5 pr-4">
                        {#if index === 0 || !b.rows?.some((r) => keys.indexOf(r.key) < index)}
                          <span class="flex items-center gap-1.5"><span class="size-2 rounded-sm" style={`background:${colorOf(b.id)}`}></span><span class="truncate text-ink-100">{title(b)}</span></span>
                        {/if}
                      </td>
                      <td class="py-1.5 pr-4 font-mono text-ink-200">{key}{row.fell_back ? ' *' : ''}</td>
                      {#if row.error}
                        <td colspan={kindMetrics.length} class="py-1.5 text-rose-400">{row.error}</td>
                      {:else}
                        {#each kindMetrics as m (m.key)}<td class="py-1.5 pr-4 text-right font-mono whitespace-nowrap text-ink-300">{format(value(b, key, m.key), m.unit)}</td>{/each}
                      {/if}
                    </tr>
                  {/if}
                {/each}
              {/each}
            </tbody>
          </table>
        </div>
        {#if chosen.some((b) => b.rows?.some((r) => r.fell_back))}<p class="mt-1 text-[11px] text-ink-500">* device not available: ran on the CPU.</p>{/if}

        <!-- the computers -->
        {#if machineRows.length}
          <h2 class="label mt-8 mb-2">The computers</h2>
          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead>
                <tr class="text-left text-[11px] uppercase tracking-wider text-ink-500">
                  <th class="pb-1.5 pr-4 font-medium"></th>
                  {#each chosen as b (b.id)}
                    <th class="pb-1.5 pr-4 font-medium normal-case tracking-normal">
                      <span class="flex items-center gap-1.5 text-sm text-ink-100"><span class="size-2 rounded-sm" style={`background:${colorOf(b.id)}`}></span>{title(b)}</span>
                    </th>
                  {/each}
                </tr>
              </thead>
              <tbody>
                {#each machineRows as row (row.label)}
                  <tr class="border-t border-ink-800/60 align-top">
                    <td class="py-1.5 pr-4 text-xs text-ink-500">{row.label}</td>
                    {#each row.values as v, i (i)}<td class="py-1.5 pr-4 text-xs text-ink-300">{v}</td>{/each}
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {/if}
      {/if}
    </section>
  </div>
</div>
