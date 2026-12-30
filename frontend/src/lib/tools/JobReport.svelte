<script lang="ts">
  import { ChevronDown, CircleAlert, CircleCheck, Cpu, Download, Plus, Radio, Replace } from '@lucide/svelte';
  import { rawUrl, toolsApi, type Job } from '../api';
  import EvaluationReport from './EvaluationReport.svelte';
  import UsageBars from './UsageBars.svelte';

  let { job, agents, onagents }: { job: Job; agents: string[]; onagents?: () => void } = $props();

  const report = $derived(job.report ?? {});
  // CPU, GPU and RAM usage: optional, the columns only when measured
  const workflowUsage = $derived(((report.workflows ?? []) as any[]).some((r) => r.usage));
  const modelUsage = $derived(((report.model ?? []) as any[]).some((m) => m.usage));
  let busy = $state(false);
  let applied = $state<{ text: string; agent: string } | null>(null);
  let problem = $state<string | null>(null);

  const percent = (value: number | null | undefined, digits = 1) =>
    value == null ? '–' : `${(value * 100).toFixed(digits)} %`;
  const megabytes = (bytes: number | null | undefined) => (bytes == null ? '–' : `${(bytes / 1e6).toFixed(2)} MB`);

  // the new agent: <agent>_int8, or _int8_2, … if it exists
  const newName = $derived.by(() => {
    const base = `${report.agent ?? 'agent'}_${job.tool === 'compile' ? (report.target ?? 'compiled') : report.method === 'qat' ? 'qat' : 'int8'}`;
    let name = base;
    for (let n = 2; agents.includes(name); n++) name = `${base}_${n}`;
    return name;
  });

  async function useModel(asNew: boolean) {
    busy = true;
    problem = null;
    try {
      const name = asNew ? newName : report.agent;
      await toolsApi.useModel(report.agent, report.agent_model, asNew ? newName : undefined);
      applied = {
        text: asNew ? `Agent “${name}” added with ${report.agent_model}.` : `Agent “${name}” now uses ${report.agent_model}.`,
        agent: name,
      };
      onagents?.();
    } catch (error) {
      problem = (error as Error).message;
    } finally {
      busy = false;
    }
  }

  // QAT history: agreement and IoU of the first target class per epoch
  const history = $derived<any[]>(Array.isArray(report.history) ? report.history : []);
  const firstClass = $derived(history.length ? Object.keys(history[0].classes ?? {})[0] : undefined);
  // the range of the values with some space, in steps of 5 %
  function range(series: (number | null)[][]) {
    const all = series.flat().filter((v): v is number => v != null);
    if (!all.length) return [0, 1];
    const low = Math.max(0, Math.floor((Math.min(...all) - 0.02) * 20) / 20);
    const high = Math.min(1, Math.ceil((Math.max(...all) + 0.02) * 20) / 20);
    return [low, Math.max(high, low + 0.05)];
  }
  function line(values: (number | null)[], width: number, height: number, [low, high]: number[]) {
    const points = values
      .map((v, i) => (v == null ? null : [(i / Math.max(1, values.length - 1)) * width, height - ((v - low) / (high - low)) * height]))
      .filter((p): p is number[] => p !== null);
    return points.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
  }
</script>

{#if (job.tool === 'quantize' || job.tool === 'compile') && job.report}
  {@const compiled = job.tool === 'compile'}
  {@const classes = Object.entries(report.classes ?? {}) as [string, any][]}
  {@const good = report.agreement != null && report.agreement >= 0.995 && classes.every(([, c]) => c.iou == null || c.iou >= 0.9)}
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-2 ">
      <span class="chip">{report.project_output ?? report.output}</span>
      {#if report.agent_model}
        <div class="ml-auto flex gap-2">
          <button class="btn-ghost" disabled={busy || !!applied} onclick={() => useModel(true)}>
            <Plus class="size-4" />Add agent “{newName}”
          </button>
          {#if job.tool !== 'compile'}
            <button class="btn-ghost" disabled={busy || !!applied} onclick={() => useModel(false)}>
              <Replace class="size-4" />Use in “{report.agent}”
            </button>
          {/if}
        </div>
      {/if}
    </div>
    {#if applied}
      <p class="flex items-center gap-2 text-sm text-emerald-400">
        <CircleCheck class="size-4" />{applied.text}
        {#if job.tool !== 'compile'}<a class="ml-auto inline-flex items-center gap-1.5 text-accent-400 hover:underline" href={`#/live?agent=${encodeURIComponent(applied.agent)}`}>
          <Radio class="size-3.5" />Try it in the live view
        </a>{/if}
      </p>
    {/if}
    {#if problem}<p class="text-sm text-rose-400">{problem}</p>{/if}
    <div class="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
        <div class="label">Agreement</div>
        <div class={['mt-1 font-mono text-xl', report.agreement == null ? 'text-ink-400' : good ? 'text-emerald-400' : 'text-amber-400']}>
          {percent(report.agreement, 2)}
        </div>
        <div class="text-[11px] text-ink-500">same class as the float model</div>
      </div>
      <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
        <div class="label">Size</div>
        <div class="mt-1 font-mono text-xl text-ink-100">{megabytes(report.output_bytes)}</div>
        <div class="text-[11px] text-ink-500">
          from {megabytes(report.model_bytes)}{report.model_bytes && report.output_bytes ? ` · ${(report.model_bytes / report.output_bytes).toFixed(1)}× smaller` : ''}
        </div>
      </div>
      {#if compiled}
        <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
          <div class="label">Target</div>
          <div class="mt-1 truncate text-xl text-ink-100" title={report.target_label}>{report.target_label}</div>
          <div class="truncate text-[11px] text-ink-500" title={report.compiler_python}>{report.compiler} {report.compiler_version ?? ''}</div>
        </div>
      {:else}
        <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
          <div class="label">Method</div>
          <div class="mt-1 text-xl text-ink-100">{report.method === 'qat' ? 'QAT' : 'Post-training'}</div>
          <div class="text-[11px] text-ink-500">
            {report.calibration} inputs{report.target_inputs != null ? ` (${report.target_inputs} with targets)` : ''} · {report.validation} compared
          </div>
        </div>
      {/if}
      <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
        <div class="label">Time</div>
        <div class="mt-1 font-mono text-xl text-ink-100">{report.seconds} s</div>
        <div class="text-[11px] text-ink-500">
          {#if compiled}
            {report.calibration} inputs · {report.validation} compared{report.dpu_subgraphs != null ? ` · ${report.dpu_subgraphs} DPU subgraph${report.dpu_subgraphs === 1 ? '' : 's'}` : ''}
          {:else}
            {report.int8_io ? 'int8' : 'float32'} inputs / outputs
          {/if}
        </div>
      </div>
    </div>

    {#if classes.length}
      <table class="w-full text-sm">
        <thead>
          <tr class="text-left text-[11px] uppercase tracking-wider text-ink-500">
            <th class="pb-1.5 font-medium">Target class</th>
            <th class="pb-1.5 font-medium">IoU</th>
            <th class="pb-1.5 font-medium">Found of the original</th>
            <th class="pb-1.5 text-right font-medium">Pixels</th>
          </tr>
        </thead>
        <tbody>
          {#each classes as [name, c] (name)}
            <tr class="border-t border-ink-800">
              <td class="py-1.5 font-mono text-ink-200">class {name}</td>
              <td class="py-1.5">
                <div class="flex items-center gap-2">
                  <div class="h-1.5 w-24 overflow-hidden rounded-full bg-ink-800">
                    <div class="h-full rounded-full bg-accent-500" style={`width: ${(c.iou ?? 0) * 100}%`}></div>
                  </div>
                  <span class="font-mono text-ink-200">{percent(c.iou)}</span>
                </div>
              </td>
              <td class="py-1.5 font-mono text-ink-200">{percent(c.recall)}</td>
              <td class="py-1.5 text-right font-mono text-ink-400">{c.pixels?.toLocaleString()}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}

    {#if history.length > 1}
      {@const agreement = history.map((h) => h.agreement ?? null)}
      {@const iou = history.map((h) => (firstClass ? (h.classes?.[firstClass]?.iou ?? null) : null))}
      {@const span = range([agreement, iou])}
      <div>
        <div class="mb-2 flex items-center gap-4 text-xs text-ink-400">
          <span class="label">Training</span>
          <span class="flex items-center gap-1.5"><span class="h-0.5 w-3 rounded bg-accent-400"></span>same class</span>
          {#if firstClass}<span class="flex items-center gap-1.5"><span class="h-0.5 w-3 rounded bg-amber-400"></span>IoU class {firstClass}</span>{/if}
          <span class="ml-auto">simulated int8, per epoch</span>
        </div>
        <div class="flex gap-2">
          <div class="flex h-24 flex-col justify-between py-0 text-right font-mono text-[10px] leading-none text-ink-500">
            <span>{Math.round(span[1] * 100)} %</span><span>{Math.round(((span[0] + span[1]) / 2) * 100)} %</span><span>{Math.round(span[0] * 100)} %</span>
          </div>
          <div class="min-w-0 flex-1">
            <svg viewBox="0 0 400 90" class="h-24 w-full overflow-visible" preserveAspectRatio="none">
              {#each [0, 0.5, 1] as y (y)}
                <line x1="0" x2="400" y1={90 - y * 90} y2={90 - y * 90} class="stroke-ink-800" stroke-width="1" vector-effect="non-scaling-stroke" />
              {/each}
              <path d={line(agreement, 400, 90, span)} fill="none" class="stroke-accent-400" stroke-width="2" vector-effect="non-scaling-stroke" />
              <path d={line(iou, 400, 90, span)} fill="none" class="stroke-amber-400" stroke-width="2" vector-effect="non-scaling-stroke" />
            </svg>
            <div class="mt-1 flex justify-between font-mono text-[10px] text-ink-500">
              {#each history as h (h.epoch)}<span>{h.epoch === 0 ? 'start' : `epoch ${h.epoch}`}</span>{/each}
            </div>
          </div>
        </div>
      </div>
    {/if}

    {#if !good && report.agreement != null}
      <p class="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-200 light:text-amber-800">
        <CircleAlert class="mt-0.5 size-4 shrink-0" />
        {compiled
          ? 'The compiled model differs clearly from the float model: more calibration inputs or a higher optimization level help.'
          : report.method === 'qat'
            ? 'The int8 model still differs from the float model: more recordings, inputs or epochs help.'
            : 'The int8 model differs clearly from the float model: try quantization aware training (QAT).'}
      </p>
    {/if}

    {#if compiled && (report.notes ?? []).length}
      <ul class="flex flex-col gap-1.5">
        {#each report.notes as note (note)}
          <li class="flex items-start gap-2 text-sm text-ink-300"><CircleAlert class="mt-0.5 size-4 shrink-0 text-amber-400" />{note}</li>
        {/each}
      </ul>
    {/if}
    {#if compiled && report.agent_model}
      <p class="text-xs text-ink-500">
        Runs on the board with the openNVE plugin {report.target === 'kria' ? 'vitis' : 'hailo'}: copy the model and the agent there.
      </p>
    {/if}

  </div>
{:else if job.tool === 'transfer' && job.report}
  <div class="flex flex-col gap-4">
    <div class={['flex items-center gap-2 text-base font-medium', report.ok ? 'text-emerald-400' : 'text-rose-400']}>
      {#if report.ok}<CircleCheck class="size-5" />Weights transferred{:else}<CircleAlert class="size-5" />Check the result{/if}
    </div>
    <div class="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
        <div class="label">Layers</div>
        <div class="mt-1 font-mono text-xl text-ink-100">{report.layers}</div>
        <div class="text-[11px] text-ink-500">{report.arrays} weight arrays, paired by {report.match}</div>
      </div>
      <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
        <div class="label">Largest difference</div>
        <div class="mt-1 font-mono text-xl text-ink-100">{report.max_difference == null ? '–' : report.max_difference.toExponential(2)}</div>
        <div class="text-[11px] text-ink-500">{report.reference ? `to ${report.reference}` : 'no reference'}</div>
      </div>
      <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
        <div class="label">Same class</div>
        <div class="mt-1 font-mono text-xl text-ink-100">{percent(report.same_class, 3)}</div>
        <div class="text-[11px] text-ink-500">as the reference</div>
      </div>
      <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
        <div class="label">Lambda layers</div>
        <div class="mt-1 font-mono text-xl text-ink-100">{report.replaced_lambdas?.length ?? 0}</div>
        <div class="truncate text-[11px] text-ink-500">{report.replaced_lambdas?.join(', ') || 'none replaced'}</div>
      </div>
    </div>
    {#each report.warnings ?? [] as warning, index (index)}
      <p class="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-200 light:text-amber-800">
        <CircleAlert class="mt-0.5 size-4 shrink-0" />{warning}
      </p>
    {/each}
    {#if report.project_output ?? report.output}<div><span class="chip">{report.project_output ?? report.output}</span></div>{/if}
  </div>
{:else if job.tool === 'benchmark' && job.report}
  {@const results = (report.results ?? []) as any[]}
  {@const fastest = Math.min(...results.filter((r) => r.ms_per_input != null).map((r) => r.ms_per_input))}
  <table class="w-full text-sm [&_td]:pr-4 [&_th]:pr-4 [&_th]:whitespace-nowrap [&_td:last-child]:pr-0 [&_th:last-child]:pr-0">
    <thead>
      <tr class="text-left text-[11px] uppercase tracking-wider text-ink-500">
        <th class="pb-1.5 font-medium">Device</th>
        <th class="pb-1.5 font-medium">Runs on</th>
        <th class="pb-1.5 text-right font-medium">ms / input</th>
        <th class="pb-1.5 text-right font-medium">inputs / s</th>
        <th class="pb-1.5 text-right font-medium">Agreement</th>
        <th class="pb-1.5 text-right font-medium">Load</th>
        {#if results.some((r) => r.usage)}<th class="pb-1.5 font-medium" title="mean usage while the inputs ran">Usage</th>{/if}
      </tr>
    </thead>
    <tbody>
      {#each results as r, index (`${r.requested}:${index}`)}
        <tr class={['border-t border-ink-800 align-top', r.shares ? 'bg-ink-900/40' : '']}>
          <td class="py-2 font-mono whitespace-nowrap uppercase text-ink-200">{r.requested}</td>
          {#if r.error}
            <td colspan={results.some((x) => x.usage) ? 6 : 5} class="py-2 text-rose-400">{r.error}</td>
          {:else}
            <td class="py-2 text-ink-300">
              <span class="whitespace-nowrap">{r.device}</span>
              {#if r.shares}
                {@const parts = Object.entries(r.shares) as [string, number][]}
                <div class="mt-1.5 flex h-1.5 w-40 overflow-hidden rounded-full bg-ink-800" title="share of the inputs per device">
                  {#each parts as [part, share], index (part)}
                    <div class={index === 0 ? 'bg-accent-500' : index === 1 ? 'bg-amber-400' : 'bg-emerald-400'} style={`width: ${share * 100}%`}></div>
                  {/each}
                </div>
                <div class="mt-1 flex gap-3 text-[11px] text-ink-400">
                  {#each parts as [part, share], index (part)}
                    <span class="flex items-center gap-1">
                      <span class={['size-1.5 rounded-full', index === 0 ? 'bg-accent-500' : index === 1 ? 'bg-amber-400' : 'bg-emerald-400']}></span>
                      {Math.round(share * 100)} % {part}
                    </span>
                  {/each}
                </div>
              {/if}
              {#if r.note}<div class="mt-1 max-w-md text-[11px] leading-snug text-ink-500">{r.note}</div>{/if}
            </td>
            <td class={['py-2 whitespace-nowrap text-right font-mono', r.ms_per_input === fastest ? 'text-emerald-400' : 'text-ink-200']}>{r.ms_per_input.toFixed(2)}</td>
            <td class="py-2 whitespace-nowrap text-right font-mono text-ink-200">{Math.round(r.inputs_per_second).toLocaleString()}</td>
            <td class="py-2 whitespace-nowrap text-right font-mono text-ink-200">{percent(r.agreement, 2)}</td>
            <td class="py-2 whitespace-nowrap text-right font-mono text-ink-400">{Math.round(r.load_ms)} ms</td>
            {#if results.some((x) => x.usage)}<td class="py-2"><UsageBars usage={r.usage} /></td>{/if}
          {/if}
        </tr>
      {/each}
    </tbody>
  </table>
  <p class="mt-2 text-xs text-ink-500">
    {results[0]?.inputs} inputs; agreement: equal classes compared with {results[0]?.requested?.toUpperCase()}.
    {#if results.some((r) => r.usage)}Usage: mean load of all CPU cores by openNVE, of the GPU, and the memory of openNVE (hover for maxima and the whole computer).{/if}
  </p>
  {#if report.system?.short}
    <details class="group mt-3 rounded-lg border border-ink-800 bg-ink-900/40 px-3 py-2 text-xs">
      <summary class="flex cursor-pointer list-none items-center gap-2 text-ink-400">
        <Cpu class="size-3.5 shrink-0" /><span class="truncate">Measured on <span class="text-ink-200">{report.system.short}</span></span>
        <ChevronDown class="ml-auto size-3.5 shrink-0 transition group-open:rotate-180" />
      </summary>
      <pre class="mt-2 overflow-x-auto font-mono text-[11px] leading-relaxed text-ink-300">{report.system.text}</pre>
    </details>
  {/if}
  {#if results.some((r) => r.shares && r.ms_per_input != null)}
    {@const single = results.filter((r) => !r.shares && r.ms_per_input != null)}
    {@const best = single.length ? single.reduce((a, b) => (a.ms_per_input <= b.ms_per_input ? a : b)) : null}
    {#each results.filter((r) => r.shares && r.ms_per_input != null) as r, index (`${r.requested}:${index}`)}
      {@const ran = String(r.device ?? '').split('+')}
      {@const missing = [...new Set(String(r.requested).split('+').filter((d, i) => d !== ran[i]))]}
      {#if missing.length}
        <p class="mt-2 flex items-center gap-2 text-sm text-amber-400 light:text-amber-700">
          <CircleAlert class="size-4" />
          {r.requested.toUpperCase()}: {missing.map((d) => d.toUpperCase()).join(', ')} not available (ran on {[...new Set(ran)].map((d) => d.toUpperCase()).join(' + ')}), so this is no real combination.
        </p>
      {:else if best}
        {@const gain = best.ms_per_input / r.ms_per_input}
        <p class={['mt-2 flex items-center gap-2 text-sm', gain > 1.05 ? 'text-emerald-400' : 'text-amber-400 light:text-amber-700']}>
          {#if gain > 1.05}<CircleCheck class="size-4" />{:else}<CircleAlert class="size-4" />{/if}
          {r.requested.toUpperCase()} together is {gain > 1.05 ? `${gain.toFixed(2)}× faster than` : gain < 0.95 ? `${(1 / gain).toFixed(2)}× slower than` : 'about as fast as'}
          {best.requested.toUpperCase()} alone{gain > 1.05 ? ': worth it' : ': not worth it here'}.
        </p>
      {/if}
    {/each}
  {/if}
{:else if job.tool === 'workflow-benchmark' && job.report}
  {@const runs = (report.workflows ?? []) as any[]}
  {@const comparison = report.comparison ?? {}}
  {@const slowest = Math.max(...runs.map((r) => r.seconds ?? 0), 0.001)}
  {@const fastestRun = runs.find((r) => r.setting === comparison.fastest)}
  <div class="flex flex-col gap-5">
    {#if fastestRun}
      <div class="flex items-center gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3">
        <CircleCheck class="size-5 shrink-0 text-emerald-400" />
        <div class="min-w-0">
          <div class="font-medium text-ink-50">Fastest: <span class="font-mono uppercase">{comparison.fastest}</span></div>
          <div class="text-sm text-ink-300">
            {comparison.fastest_speedup?.toFixed(2)}× compared with {String(comparison.reference).toUpperCase()} · {fastestRun.seconds.toFixed(1)} s ·
            {Math.round(fastestRun.tiles_per_second ?? 0).toLocaleString()} tiles/s
          </div>
        </div>
      </div>
    {/if}

    <div>
      <div class="label mb-2">Workflow {report.workflow}{comparison.events != null ? ` · ${comparison.events.toLocaleString()} events with ${String(comparison.reference).toUpperCase()}` : ''}</div>
      <table class="w-full text-sm [&_td]:pr-4 [&_th]:pr-4 [&_th]:whitespace-nowrap [&_td:last-child]:pr-0 [&_th:last-child]:pr-0">
        <thead>
          <tr class="text-left text-[11px] uppercase tracking-wider text-ink-500">
            <th class="pb-1.5 font-medium">Setting</th>
            <th class="pb-1.5 font-medium">Time</th>
            <th class="pb-1.5 text-right font-medium">Tiles / s</th>
            <th class="pb-1.5 text-right font-medium">Speed</th>
            <th class="pb-1.5 text-right font-medium">Same events</th>
            {#if workflowUsage}<th class="pb-1.5 font-medium" title="mean usage while the workflow ran">Usage</th>{/if}
            <th class="pb-1.5 font-medium">Tiles per device</th>
          </tr>
        </thead>
        <tbody>
          {#each runs as r (r.setting)}
            {@const devices = Object.entries(r.inputs_per_device ?? {}) as [string, number][]}
            {@const total = devices.reduce((sum, [, n]) => sum + n, 0) || 1}
            <tr class={['border-t border-ink-800 align-top', r.setting === comparison.fastest ? 'bg-emerald-500/5' : '']}>
              <td class="py-2 font-mono whitespace-nowrap uppercase text-ink-100">{r.setting}</td>
              <td class="py-2">
                <div class="flex items-center gap-2">
                  <div class="h-1.5 w-24 overflow-hidden rounded-full bg-ink-800">
                    <div class={['h-full rounded-full', r.setting === comparison.fastest ? 'bg-emerald-500' : 'bg-accent-500']} style={`width: ${(r.seconds / slowest) * 100}%`}></div>
                  </div>
                  <span class="font-mono whitespace-nowrap text-ink-200">{r.seconds.toFixed(1)} s</span>
                </div>
              </td>
              <td class="py-2 text-right font-mono whitespace-nowrap text-ink-200">{Math.round(r.tiles_per_second ?? 0).toLocaleString()}</td>
              <td class={['py-2 text-right font-mono whitespace-nowrap', (r.speedup ?? 0) > 1.05 ? 'text-emerald-400' : (r.speedup ?? 1) < 0.95 ? 'text-rose-400' : 'text-ink-200']}>{(r.speedup ?? 0).toFixed(2)}×</td>
              <td class="py-2 text-right font-mono whitespace-nowrap text-ink-200">{r.same_events == null ? '–' : `${(r.same_events * 100).toFixed(2)} %`}</td>
              {#if workflowUsage}<td class="py-2"><UsageBars usage={r.usage} compact /></td>{/if}
              <td class="py-2 text-ink-300">
                <div class="flex h-1.5 w-40 overflow-hidden rounded-full bg-ink-800">
                  {#each devices as [name, count], index (name)}
                    <div class={index === 0 ? 'bg-accent-500' : index === 1 ? 'bg-amber-400' : 'bg-emerald-400'} style={`width: ${(count / total) * 100}%`}></div>
                  {/each}
                </div>
                <div class="mt-1 flex flex-wrap gap-x-3 text-[11px] text-ink-400">
                  {#each devices as [name, count], index (name)}
                    <span class="flex items-center gap-1">
                      <span class={['size-1.5 rounded-full', index === 0 ? 'bg-accent-500' : index === 1 ? 'bg-amber-400' : 'bg-emerald-400']}></span>
                      {name} {count.toLocaleString()}
                    </span>
                  {/each}
                </div>
                {#if r.fell_back}<div class="mt-1 text-[11px] text-amber-400 light:text-amber-700">device not available: ran on the CPU</div>{/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
      {#if runs.some((r) => r.same_events != null && r.same_events < 1)}
        <p class="mt-2 text-xs text-ink-500">
          Different events: the GPU / NPU computes with lower precision (fp16, int8); GPU precision fp32 gives the results of the CPU.
        </p>
      {/if}
    </div>

    {#if report.frames || report.model}
      <div class="grid gap-4 xl:grid-cols-[1fr_2fr]">
        {#if report.frames}
          <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
            <div class="label">Frames</div>
            <div class="mt-1 font-mono text-xl text-ink-100">{report.frames.ms_per_window.toFixed(2)} ms</div>
            <div class="text-[11px] text-ink-500">
              per window · {report.frames.ms_per_tile.toFixed(3)} ms per tile · {report.frames.width} × {report.frames.height}, {report.frames.frame}
            </div>
          </div>
        {/if}
        {#if report.model}
          <div class="rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
            <div class="label mb-1.5">Model alone</div>
            <table class="w-full text-xs [&_td]:pr-3 [&_th]:pr-3">
              <thead>
                <tr class="text-left text-[10px] uppercase tracking-wider text-ink-500">
                  <th class="font-medium">Device</th><th class="font-medium">Runs on</th>
                  <th class="text-right font-medium">Batch</th>
                  <th class="text-right font-medium">ms / input</th><th class="text-right font-medium">inputs / s</th>
                  <th class="text-right font-medium">Agreement</th>
                  {#if modelUsage}<th class="font-medium">Usage</th>{/if}
                </tr>
              </thead>
              <tbody>
                <!-- one row per device and batch size (benchmark with several batch sizes) -->
                {#each report.model as m, index (`${m.requested}:${m.batch_size ?? ''}:${index}`)}
                  <tr class="border-t border-ink-800">
                    <td class="py-1 font-mono uppercase text-ink-200">{m.requested}</td>
                    {#if m.error}
                      <td colspan={modelUsage ? 6 : 5} class="py-1 text-rose-400">{m.error}</td>
                    {:else}
                      <td class="py-1 text-ink-300">{m.device}</td>
                      <td class="py-1 text-right font-mono text-ink-200">{m.batch_size ?? '–'}</td>
                      <td class="py-1 text-right font-mono text-ink-200">{m.ms_per_input.toFixed(2)}</td>
                      <td class="py-1 text-right font-mono text-ink-200">{Math.round(m.inputs_per_second).toLocaleString()}</td>
                      <td class="py-1 text-right font-mono text-ink-200">{percent(m.agreement, 2)}</td>
                      {#if modelUsage}<td class="py-1"><UsageBars usage={m.usage} compact /></td>{/if}
                    {/if}
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {/if}
      </div>
    {/if}

    <div class="flex flex-col gap-2">
      {#each runs as r (r.setting)}
        <details class="group rounded-lg border border-ink-800 bg-ink-900/40 px-3 py-2 text-xs">
          <summary class="flex cursor-pointer list-none items-center gap-2 text-ink-400">
            <span class="font-mono uppercase text-ink-200">{r.setting}</span><span>steps of the workflow</span>
            <ChevronDown class="ml-auto size-3.5 transition group-open:rotate-180" />
          </summary>
          <table class="mt-2 w-full [&_td]:pr-3 [&_th]:pr-3">
            <thead>
              <tr class="text-left text-[10px] uppercase tracking-wider text-ink-500">
                <th class="font-medium">Step</th><th class="text-right font-medium">Threads</th><th class="text-right font-medium">Items</th>
                <th class="text-right font-medium">Dropped</th><th class="text-right font-medium">ms / item</th>
              </tr>
            </thead>
            <tbody>
              {#each r.steps ?? [] as step, index (index)}
                <tr class="border-t border-ink-800">
                  <td class="py-1 font-mono text-ink-200">{step.name}</td>
                  <td class="py-1 text-right font-mono text-ink-300">×{step.threads}</td>
                  <td class="py-1 text-right font-mono text-ink-300">{step.items.toLocaleString()}</td>
                  <td class="py-1 text-right font-mono text-ink-500">{step.dropped || ''}</td>
                  <td class="py-1 text-right font-mono text-ink-200">{step.mean_ms.toFixed(1)}</td>
                </tr>
              {/each}
            </tbody>
          </table>
          {#if r.profile?.groups}
            <div class="mt-3 text-[10px] uppercase tracking-wider text-ink-500">Profile: where each step spends its time</div>
            <div class="mt-1.5 flex flex-col gap-2.5">
              {#each (r.steps ?? []).filter((step: any) => r.profile.groups[step.name]) as step (step.name)}
                {@const group = r.profile.groups[step.name]}
                <div>
                  <div class="flex items-center gap-2">
                    <span class="w-28 shrink-0 truncate font-mono text-ink-200">{step.name}</span>
                    {#if group.samples}
                      <div class="h-1.5 w-32 overflow-hidden rounded-full bg-ink-800" title="busy against waiting for items">
                        <div class="h-full rounded-full bg-accent-500" style={`width: ${group.busy * 100}%`}></div>
                      </div>
                      <span class="text-ink-400">busy {Math.round(group.busy * 100)} %</span>
                    {:else}
                      <span class="text-ink-500">too short to be sampled</span>
                    {/if}
                  </div>
                  {#each group.self.slice(0, 4) as row (row.file + row.function)}
                    <div class="ml-30 flex gap-2 font-mono text-[11px]">
                      <span class="w-12 shrink-0 text-right text-ink-300">{(row.share * 100).toFixed(1)} %</span>
                      <span class="text-ink-200">{row.function}</span>
                      <span class="truncate text-ink-500" title={row.file}>{row.file}</span>
                    </div>
                  {/each}
                </div>
              {/each}
            </div>
            <p class="mt-1.5 text-[11px] text-ink-500">Share of the busy time each function ran itself; the whole profile is in report.txt.</p>
          {/if}
          {#if r.csv}<div class="mt-2 font-mono text-[11px] text-ink-500">{r.csv}</div>{/if}
        </details>
      {/each}
    </div>

    {#if report.system?.short}
      <details class="group rounded-lg border border-ink-800 bg-ink-900/40 px-3 py-2 text-xs">
        <summary class="flex cursor-pointer list-none items-center gap-2 text-ink-400">
          <Cpu class="size-3.5 shrink-0" /><span class="truncate">Measured on <span class="text-ink-200">{report.system.short}</span>
          {#if report.recording}<span> · {String(report.recording).split('/').pop()}</span>{/if}</span>
          <ChevronDown class="ml-auto size-3.5 shrink-0 transition group-open:rotate-180" />
        </summary>
        <pre class="mt-2 overflow-x-auto font-mono text-[11px] leading-relaxed text-ink-300">{report.system.text}{report.recording ? `\n  recording   ${report.recording}` : ''}{`\n\nSettings: ${(report.settings ?? []).join(', ')} (GPU ${report.precision})`}</pre>
      </details>
    {/if}
    <div class="flex flex-wrap items-center gap-2">
      {#if report.report}
        <a class="btn-ghost" href={rawUrl(report.report, true)} download title="the whole report as text: system, times per step and the profiles">
          <Download class="size-4" />report.txt
        </a>
      {/if}
      {#if report.path}<span class="chip">{report.path}</span>{/if}
    </div>
  </div>
{:else if job.tool === 'tile-thresholds' && job.report}
  {@const suggestions = report.suggestions ?? {}}
  {@const suggested = new Set(Object.values(suggestions).filter((value) => value != null))}
  <div class="flex flex-col gap-3">
    <div class="text-sm text-ink-300">
      {report.tiles} tiles in {report.windows} windows of {report.blocks} blocks, {report.selected_tiles} with a detection;
      configured <span class="font-mono">min_events {report.configured}</span>{#if report.selected_events}; events in tiles with a detection: at least {report.selected_events.min}, median {report.selected_events.p50}{/if}
    </div>
    <div class="flex flex-wrap gap-2 text-sm">
      {#each [['nothing_lost', 'nothing lost'], ['no_block_lost', 'no block lost'], ['at_most_1_percent', '≤ 1 % of the detections lost']] as [key, label] (key)}
        {#if suggestions[key] != null}
          {@const row = report.thresholds.find((item: any) => item.min_events === suggestions[key])}
          <span class="chip">{label}: <span class="ml-1 font-mono">min_events {suggestions[key]}</span>, model work {(row.tiles_share * 100).toFixed(1)} %</span>
        {/if}
      {/each}
    </div>
    <div class="overflow-x-auto">
      <table class="w-full text-sm">
        <thead class="text-left text-ink-400">
          <tr>
            <th class="font-medium">min_events</th>
            <th class="text-right font-medium">Tiles</th>
            <th class="text-right font-medium">Model work</th>
            <th class="text-right font-medium">Detections lost</th>
            <th class="text-right font-medium">Target pixels lost</th>
            <th class="text-right font-medium">Blocks lost</th>
            <th class="text-right font-medium">Empty windows</th>
          </tr>
        </thead>
        <tbody>
          {#each report.thresholds as row (row.min_events)}
            <tr class={['border-t border-ink-800', suggested.has(row.min_events) && 'bg-accent-500/10']}>
              <td class="py-1 font-mono">{row.min_events}{#if row.min_events === report.configured}<span class="ml-1.5 font-sans text-ink-400">(now)</span>{/if}</td>
              <td class="py-1 text-right font-mono">{row.tiles}</td>
              <td class="py-1 text-right font-mono">{(row.tiles_share * 100).toFixed(1)} %</td>
              <td class={['py-1 text-right font-mono', row.selected_lost > 0 && 'text-amber-400']}>{row.selected_lost} ({(row.selected_lost_share * 100).toFixed(2)} %)</td>
              <td class="py-1 text-right font-mono">{(row.pixels_lost_share * 100).toFixed(2)} %</td>
              <td class={['py-1 text-right font-mono', row.blocks_lost > 0 && 'text-rose-400']}>{row.blocks_lost}</td>
              <td class="py-1 text-right font-mono">{row.windows_without_tiles}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <p class="text-xs text-ink-400">
      Model work: tiles that go to the model compared with the configured threshold; the agent step takes about as much less time.
      Detections lost: tiles in which the agent found something, below the threshold. Blocks lost: blocks the require step kept and
      would drop. Set the threshold in frames.json (<span class="font-mono">"tiles": {'{'}"min_events": N{'}'}</span>) and check it with
      a labeled recording (Evaluate): these numbers compare with what the model found, not with the truth.
    </p>
    {#if report.folder}<span class="chip self-start">{report.folder}</span>{/if}
  </div>
{:else if job.tool === 'tile-filter' && job.report}
  {@const held = report.validation}
  <div class="flex flex-col gap-3">
    <div class="flex flex-wrap gap-3">
      <div class="rounded-lg border border-ink-800 px-4 py-3">
        <div class="text-xs text-ink-400">Model work with the filter</div>
        <div class="font-mono text-2xl text-ink-100">{(held.kept * 100).toFixed(1)} %</div>
        <div class="text-xs text-ink-400">of the tiles</div>
      </div>
      <div class="rounded-lg border border-ink-800 px-4 py-3">
        <div class="text-xs text-ink-400">{report.validation_basis === 'labels' ? 'Labeled insect tiles kept' : 'Detections kept'}</div>
        <div class={['font-mono text-2xl', held.recall < report.recall_target ? 'text-amber-400' : 'text-ink-100']}>{(held.recall * 100).toFixed(2)} %</div>
        <div class="text-xs text-ink-400">{held.dropped_selected} of {held.selected} dropped (target {(report.recall_target * 100).toFixed(1)} %)</div>
      </div>
      {#if report.validation_basis === 'labels' && report.validation_agent}
        <div class="rounded-lg border border-ink-800 px-4 py-3">
          <div class="text-xs text-ink-400">Agent's detections kept</div>
          <div class="font-mono text-2xl text-ink-300">{(report.validation_agent.recall * 100).toFixed(2)} %</div>
          <div class="text-xs text-ink-400">the others are mostly false alarms</div>
        </div>
      {/if}
      <div class="rounded-lg border border-ink-800 px-4 py-3">
        <div class="text-xs text-ink-400">min_events for the same recall</div>
        <div class="font-mono text-2xl text-ink-300">{(held.kept_by_min_events * 100).toFixed(1)} %</div>
        <div class="text-xs text-ink-400">of the tiles (<span class="font-mono">min_events {held.min_events_same_recall}</span>)</div>
      </div>
    </div>
    <div class="text-sm text-ink-300">
      {report.validation_recordings ? `Validation recordings (${report.validation_recordings.map((path: string) => path.split(/[\\/]/).pop()).join(', ')})` : 'Held-out blocks'}:
      {held.tiles} tiles, {held.selected} {report.validation_basis === 'labels' ? 'with insect labels' : 'selected by the agent'};
      training: {report.train.tiles} tiles, learned from {report.target === 'labels' ? 'the labels' : 'the agent'}. Threshold
      <span class="font-mono">{report.threshold.toFixed(3)}</span>.
    </div>
    {#if report.warning}
      <div class="flex items-center gap-2 text-sm text-amber-400"><CircleAlert class="size-4" />{report.warning}</div>
    {/if}
    {#if report.filter}
      <div class="flex flex-wrap items-center gap-2 text-sm">
        <span class="chip">{report.filter}</span>
        <span class="text-ink-400">add the step</span>
        <span class="font-mono text-ink-200">tile_filter</span>
        <span class="text-ink-400">before the agent with filter</span>
        <span class="font-mono text-ink-200">{report.step_filter ?? report.filter}</span>
      </div>
    {/if}
    <p class="text-xs text-ink-400">
      The filter learns what the model finds, not the truth: compare with Workflow benchmark and check the detections with Evaluate
      and a labeled recording. A lower threshold in the step keeps more tiles.
    </p>
  </div>
{:else if job.tool === 'evaluate' && job.report}
  <EvaluationReport {report} />
{:else if job.tool === 'check' && job.report}
  <div class={['flex items-center gap-2 text-base font-medium', report.ok ? 'text-emerald-400' : 'text-rose-400']}>
    {#if report.ok}<CircleCheck class="size-5" />All configurations are valid{:else}<CircleAlert class="size-5" />A configuration has an error, see the log{/if}
  </div>
{/if}
