<script lang="ts">
  import PageHeader from '../ui/PageHeader.svelte';
  import Tabs from '../ui/Tabs.svelte';
  import { MODEL_TABS } from '../ui/sections';
  import { onMount, tick } from 'svelte';
  import {
    ArrowRightLeft,
    Ban,
    Binary,
    Check,
    ChevronDown,
    CircleCheck,
    CircleX,
    Copy,
    Gauge,
    Timer,
    Target,
    ListChecks,
    LoaderCircle,
    Microchip,
    Play,
    RotateCcw,
    Square,
    Terminal,
    Trash2,
    Filter,
    Funnel,
  } from '@lucide/svelte';
  import { toolsApi, type Job, type JobData, type ModelFile, type ProjectInfo, type Tool } from '../api';
  import ToolField from './ToolField.svelte';
  import JobReport from './JobReport.svelte';
  import CompileStatus from './CompileStatus.svelte';
  import Toggle from '../ui/Toggle.svelte';

  let { project, onsaved }: { project: ProjectInfo | null; onsaved?: () => void } = $props();

  const icons: Record<string, typeof Binary> = { quantize: Binary, compile: Microchip, transfer: ArrowRightLeft, benchmark: Gauge, 'workflow-benchmark': Timer, 'tile-thresholds': Filter, 'tile-filter': Funnel, evaluate: Target, check: ListChecks };
  const STORE = 'neuroflow.tools';

  let tools = $state<Tool[]>([]);
  let toolId = $state('quantize');
  let values = $state<Record<string, Record<string, any>>>({});
  let models = $state<ModelFile[]>([]);
  let advanced = $state(false);
  let command = $state<{ command: string | null; error: string | null }>({ command: null, error: null });
  let copied = $state(false);
  let starting = $state(false);
  let compileBlocked = $state(false);
  let problem = $state<string | null>(null);

  let jobs = $state<Job[]>([]);
  let selectedId = $state<string | null>(null);
  let current = $state<JobData | null>(null);
  let log = $state<string[]>([]);
  let showSystem = $state(false);
  let follow = $state(true);
  let console_: HTMLDivElement | undefined = $state();

  const tool = $derived(tools.find((t) => t.id === toolId));
  // the part of the guide for the chosen tool
  const helpSection = $derived(({ quantize: 'quantize', compile: 'compile', transfer: 'transfer-weights', benchmark: 'benchmark', 'workflow-benchmark': 'workflow-benchmark', 'tile-thresholds': 'tile-thresholds', 'tile-filter': 'tile-filter', evaluate: 'evaluate', check: 'check-configuration' } as Record<string, string>)[toolId] ?? '');
  const params = $derived(values[toolId] ?? {});
  const fields = $derived(tool?.fields.filter((f) => visible(f.show_if, params)) ?? []);
  const basic = $derived(fields.filter((f) => !f.advanced));
  const extra = $derived(fields.filter((f) => f.advanced));
  const running = $derived(jobs.filter((j) => j.state === 'running').length);

  // TensorFlow / absl messages: dimmed and hidden by default
  const SYSTEM = /^(WARNING: All log messages|[IWE]\d{4} |=== Source Location|external\/|WARNING:absl|WARNING:tensorflow|INFO: Created TensorFlow|fully_quantize:|\s*\/.*site-packages\/.*Warning|\s+warnings\.warn|W\d{4})/;
  const shownLog = $derived(showSystem ? log : log.filter((line) => !SYSTEM.test(line)));
  const hidden = $derived(log.length - shownLog.length);

  function visible(condition: Record<string, unknown> | undefined, p: Record<string, any>) {
    for (const [name, wanted] of Object.entries(condition ?? {})) {
      const value = p[name] ?? tool?.fields.find((f) => f.name === name)?.default;
      if (wanted === '*') {
        if (value == null || value === '' || (Array.isArray(value) && !value.length)) return false;
      } else if (Array.isArray(wanted)) {
        if (!wanted.includes(value)) return false;
      } else if (value !== wanted) return false;
    }
    return true;
  }

  function defaults(t: Tool) {
    const result: Record<string, any> = {};
    for (const f of t.fields) {
      if (f.default !== undefined) result[f.name] = Array.isArray(f.default) ? [...f.default] : f.default;
      else if (f.type === 'recordings') result[f.name] = [];
      else result[f.name] = f.type === 'int' || f.type === 'float' ? null : '';
    }
    if (project) {
      if ('agent' in result && !result.agent) result.agent = project.agents[0] ?? '';
      if ('workflow' in result && !result.workflow) result.workflow = project.workflows[0] ?? '';
    }
    return result;
  }

  function stored(): Record<string, Record<string, any>> {
    try {
      return JSON.parse(localStorage.getItem(STORE) ?? '{}');
    } catch {
      return {};
    }
  }

  // the values of the form are kept per tool in the browser
  $effect(() => {
    const snapshot = JSON.stringify(values);
    try {
      localStorage.setItem(STORE, snapshot);
    } catch {
      /* private mode */
    }
  });

  // the project arrives after the form: an agent that is missing or gone gets the first one
  $effect(() => {
    const agents = project?.agents ?? [];
    for (const [id, v] of Object.entries(values)) {
      if ('agent' in v && agents.length && !agents.includes(v.agent)) values[id].agent = agents[0];
      const workflows = project?.workflows ?? [];
      if ('workflow' in v && workflows.length && !workflows.includes(v.workflow)) values[id].workflow = workflows[0];
    }
  });

  // the openNVE command of the form, after a short pause
  $effect(() => {
    const id = toolId;
    const p = $state.snapshot(params);
    if (!tool) return;
    const timer = setTimeout(async () => {
      try {
        command = await toolsApi.command(id, p);
      } catch (error) {
        command = { command: null, error: (error as Error).message };
      }
    }, 250);
    return () => clearTimeout(timer);
  });

  async function loadJobs() {
    try {
      jobs = await toolsApi.jobs();
    } catch {
      /* shown by the app */
    }
  }

  async function loadModels() {
    try {
      models = await toolsApi.models(true);
    } catch {
      models = [];
    }
  }

  async function start() {
    if (!tool) return;
    starting = true;
    problem = null;
    try {
      const job = await toolsApi.start(tool.id, $state.snapshot(params));
      await loadJobs();
      select(job.id);
    } catch (error) {
      problem = (error as Error).message;
    } finally {
      starting = false;
    }
  }

  function select(id: string) {
    if (selectedId === id) return;
    selectedId = id;
    current = null;
    log = [];
    follow = true;
    poll();
  }

  let polling: ReturnType<typeof setTimeout> | undefined;
  async function poll() {
    clearTimeout(polling);
    const id = selectedId;
    if (!id) return;
    try {
      const data = await toolsApi.job(id, current?.id === id ? log.length : 0);
      if (id !== selectedId) return;
      const wasRunning = current?.state === 'running';
      log = current?.id === id ? [...log, ...data.log] : data.log;
      current = data;
      jobs = jobs.map((j) => (j.id === id ? { ...j, ...data } : j));
      if (follow) {
        await tick();
        console_?.scrollTo({ top: console_.scrollHeight });
      }
      if (data.state === 'running') polling = setTimeout(poll, 600);
      else if (wasRunning) {
        loadJobs();
        loadModels();
      }
    } catch {
      polling = setTimeout(poll, 2000);
    }
  }

  async function cancel() {
    if (!current) return;
    await toolsApi.cancel(current.id);
  }

  async function remove(id: string) {
    try {
      await toolsApi.remove(id);
      if (selectedId === id) {
        selectedId = null;
        current = null;
        log = [];
      }
      await loadJobs();
    } catch (error) {
      problem = (error as Error).message;
    }
  }

  function again(job: Job) {
    const t = tools.find((item) => item.id === job.tool);
    if (!t) return;
    toolId = job.tool;
    values[job.tool] = { ...defaults(t), ...job.params };
    advanced = t.fields.some((f) => f.advanced && job.params[f.name] !== undefined && job.params[f.name] !== f.default);
  }

  async function copy() {
    if (!command.command) return;
    try {
      await navigator.clipboard.writeText(command.command);
      copied = true;
      setTimeout(() => (copied = false), 1500);
    } catch {
      /* no clipboard (http) */
    }
  }

  function onscroll() {
    if (!console_) return;
    follow = console_.scrollHeight - console_.scrollTop - console_.clientHeight < 40;
  }

  const duration = (seconds: number | null) =>
    seconds == null ? '' : seconds < 60 ? `${seconds.toFixed(0)} s` : `${Math.floor(seconds / 60)}:${String(Math.round(seconds % 60)).padStart(2, '0')} min`;
  const when = (iso: string) => {
    const date = new Date(iso);
    const today = new Date().toDateString() === date.toDateString();
    return today ? date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : date.toLocaleDateString([], { day: 'numeric', month: 'short' });
  };
  const subject = (job: Job) =>
    String(job.params.agent ?? job.params.workflow ?? job.params.source ?? (Array.isArray(job.params.files) ? job.params.files.join(', ') : ''));
  const title = (id: string) => tools.find((t) => t.id === id)?.title ?? id;

  onMount(() => {
    (async () => {
      tools = await toolsApi.tools();
      const saved = stored();
      const filled: Record<string, Record<string, any>> = {};
      for (const t of tools) {
        const base = defaults(t);
        filled[t.id] = { ...base, ...(saved[t.id] ?? {}) };
        // an agent or recording that is gone from the project
        if (project && filled[t.id].agent && !project.agents.includes(filled[t.id].agent)) filled[t.id].agent = base.agent;
        if (Array.isArray(filled[t.id].data) && project)
          filled[t.id].data = filled[t.id].data.filter((p: string) => project!.recordings.some((r) => r.path === p) || p.includes('*'));
      }
      values = filled;
      await loadJobs();
      const active = jobs.find((j) => j.state === 'running') ?? jobs[0];
      if (active) select(active.id);
    })();
    loadModels();
    const timer = setInterval(() => running && loadJobs(), 3000);
    return () => {
      clearInterval(timer);
      clearTimeout(polling);
    };
  });
</script>

<div class="flex h-full flex-col">
  <PageHeader title="Models" help="models" section={helpSection} subtitle="Quantize, compile, transfer, benchmark and evaluate the agents' networks.">
    {#snippet tabs()}<Tabs items={[...MODEL_TABS]} active="models" />{/snippet}
    {#snippet actions()}
      {#if running}
        <span class="chip border-accent-500/40 text-accent-400"><LoaderCircle class="size-3.5 animate-spin" />{running} running</span>
      {/if}
    {/snippet}
  </PageHeader>

  <div class="flex min-h-0 flex-1">
    <!-- the tool and its settings -->
    <aside class="flex w-[22rem] shrink-0 flex-col border-r border-ink-800">
      <div class="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-5">
        <div class="grid grid-cols-2 gap-2">
          {#each tools as t (t.id)}
            {@const Icon = icons[t.id] ?? Binary}
            <button
              class={[
                'flex flex-col items-start gap-1.5 rounded-xl border p-3 text-left transition',
                toolId === t.id
                  ? 'border-accent-500/60 bg-accent-500/10 shadow-inner shadow-accent-500/5'
                  : 'border-ink-700/80 bg-ink-900/50 hover:border-ink-600 hover:bg-ink-800/60',
              ]}
              onclick={() => (toolId = t.id)}
            >
              <Icon class={['size-4.5', toolId === t.id ? 'text-accent-400' : 'text-ink-400']} />
              <span class={['text-sm font-medium', toolId === t.id ? 'text-ink-50' : 'text-ink-200']}>{t.title}</span>
            </button>
          {/each}
        </div>

        {#if tool && values[toolId]}
          <p class="-mt-1 text-xs leading-relaxed text-ink-400">
            {tool.summary}. <a class="text-accent-400 hover:underline" href={`#/help/models/${helpSection}`}>What to enter</a>
          </p>
          {#if toolId === 'compile'}<CompileStatus target={params.target ?? 'hailo8l'} bind:blocked={compileBlocked} />{/if}
          <section class="flex flex-col gap-4">
            {#each basic as field (field.name)}
              <ToolField
                {field}
                bind:value={values[toolId][field.name]}
                agents={project?.agents ?? []}
                workflows={project?.workflows ?? []}
                frames={project?.frames ?? []}
                recordings={project?.recordings ?? []}
                tables={project?.tables ?? []}
                {models}
              />
            {/each}
          </section>

          {#if extra.length}
            <section class="flex flex-col gap-4">
              <button class="flex items-center gap-1.5 text-left label hover:text-ink-200" onclick={() => (advanced = !advanced)}>
                <ChevronDown class={['size-3.5 transition', advanced ? '' : '-rotate-90']} />Advanced
              </button>
              {#if advanced}
                {#each extra as field (field.name)}
                  <ToolField
                    {field}
                    bind:value={values[toolId][field.name]}
                    agents={project?.agents ?? []}
                    workflows={project?.workflows ?? []}
                    frames={project?.frames ?? []}
                    recordings={project?.recordings ?? []}
                    tables={project?.tables ?? []}
                    {models}
                  />
                {/each}
              {/if}
            </section>
          {/if}
        {/if}
      </div>

      <div class="flex flex-col gap-3 border-t border-ink-800 p-5">
        {#if command.command}
          <div class="group relative rounded-lg border border-ink-800 bg-ink-950/70 px-3 py-2 pr-9">
            <div class="mb-1 flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wider text-ink-500">
              <Terminal class="size-3" />Command line
            </div>
            <code class="block break-all font-mono text-[11px] leading-relaxed text-ink-300">{command.command}</code>
            <button class="absolute top-2 right-2 rounded p-1 text-ink-500 transition hover:bg-ink-800 hover:text-ink-200" title="Copy" onclick={copy}>
              {#if copied}<Check class="size-3.5 text-emerald-400" />{:else}<Copy class="size-3.5" />{/if}
            </button>
          </div>
        {:else if command.error}
          <p class="text-xs text-ink-500">{command.error}</p>
        {/if}
        {#if problem}<p class="text-sm text-rose-400">{problem}</p>{/if}
        <button class="btn-primary" disabled={starting || !command.command || (toolId === 'compile' && compileBlocked)} onclick={start}>
          {#if starting}<LoaderCircle class="size-4 animate-spin" />{:else}<Play class="size-4" />{/if}
          Start {tool?.title.toLowerCase() ?? ''}
        </button>
      </div>
    </aside>

    <!-- the selected job -->
    <section class="flex min-w-0 flex-1 flex-col">
      {#if current}
        {@const Icon = icons[current.tool] ?? Binary}
        <div class="flex flex-col gap-3 border-b border-ink-800 px-6 py-4">
          <div class="flex items-center gap-3">
            <div class="flex size-9 items-center justify-center rounded-lg border border-ink-700 bg-ink-850">
              <Icon class="size-4.5 text-accent-400" />
            </div>
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <span class="font-medium">{title(current.tool)}</span>
                <span class="text-ink-500">·</span>
                <span class="truncate text-ink-300">{subject(current)}</span>
              </div>
              <div class="text-xs text-ink-500">{when(current.created)} · {duration(current.seconds)}</div>
            </div>
            <div class="ml-auto flex items-center gap-2">
              {#if current.state === 'running'}
                <button class="btn-ghost" onclick={cancel}><Square class="size-3.5" />Cancel</button>
              {:else}
                <button class="btn-ghost" onclick={() => current && again(current)} title="Load these settings into the form">
                  <RotateCcw class="size-4" />Settings
                </button>
              {/if}
            </div>
          </div>
          <div class="flex items-center gap-3">
            <div class="relative h-1.5 flex-1 overflow-hidden rounded-full bg-ink-800">
              {#if current.state === 'running' && current.progress == null}
                <div class="absolute inset-y-0 w-1/3 animate-[indeterminate_1.4s_ease-in-out_infinite] rounded-full bg-accent-500"></div>
              {:else}
                <div
                  class={[
                    'h-full rounded-full transition-all duration-500',
                    current.state === 'failed' ? 'bg-rose-500' : current.state === 'cancelled' ? 'bg-ink-500' : current.state === 'done' ? 'bg-emerald-500' : 'bg-accent-500',
                  ]}
                  style={`width: ${(current.state === 'done' ? 1 : (current.progress ?? 0)) * 100}%`}
                ></div>
              {/if}
            </div>
            <span class="w-12 text-right font-mono text-xs text-ink-400">
              {current.state === 'running' && current.progress != null ? `${Math.round(current.progress * 100)} %` : ''}
            </span>
          </div>
          <p class="-mt-1 truncate text-xs text-ink-400">
            {#if current.state === 'running'}{current.stage ?? 'starting…'}
            {:else if current.state === 'done'}<span class="text-emerald-400">Done</span>
            {:else if current.state === 'cancelled'}Cancelled
            {:else}<span class="text-rose-400">Failed{current.exit_code != null ? ` (exit status ${current.exit_code})` : ''}</span>{/if}
          </p>
        </div>

        <div class="flex min-h-0 flex-1 flex-col">
          {#if current.report && current.state !== 'running'}
            <div class="max-h-[60%] shrink-0 overflow-y-auto border-b border-ink-800 px-6 py-5">
              <JobReport job={current} agents={project?.agents ?? []} onagents={onsaved} />
            </div>
          {/if}
          <div class="flex items-center gap-3 px-6 pt-3 pb-2">
            <span class="label">Log</span>
            {#if hidden || showSystem}
              <Toggle bind:checked={showSystem}><span class="text-xs">TensorFlow messages{hidden ? ` (${hidden})` : ''}</span></Toggle>
            {/if}
            {#if !follow && current.state === 'running'}
              <button class="ml-auto text-xs text-accent-400 hover:underline" onclick={() => { follow = true; console_?.scrollTo({ top: console_.scrollHeight }); }}>
                Follow the output
              </button>
            {/if}
          </div>
          <div
            bind:this={console_}
            {onscroll}
            class="mx-6 mb-5 min-h-24 flex-1 overflow-auto rounded-lg border border-ink-800 bg-ink-950 px-4 py-3 font-mono text-[12px] leading-[1.6]"
          >
            {#each shownLog as line, index (index)}
              <div
                class={[
                  'break-all whitespace-pre-wrap',
                  SYSTEM.test(line) ? 'text-ink-500' : /^(error|Traceback)|DIFFERENT|^warning/i.test(line.trim()) ? 'text-rose-400' : /^\s*epoch \d+/.test(line) ? 'text-accent-400' : 'text-ink-200',
                ]}
              >{line || ' '}</div>
            {:else}
              <span class="text-ink-500">{current.state === 'running' ? 'Waiting for output…' : 'No output.'}</span>
            {/each}
          </div>
        </div>
      {:else}
        <div class="flex flex-1 flex-col items-center justify-center gap-3 text-center text-ink-500">
          <Binary class="size-10 text-ink-600" strokeWidth={1.5} />
          <p class="max-w-sm text-sm">Choose a tool on the left and start it. Its output, progress and report appear here.</p>
        </div>
      {/if}
    </section>

    <!-- the jobs -->
    <aside class="flex w-72 shrink-0 flex-col border-l border-ink-800">
      <div class="label px-4 pt-4 pb-2">Jobs</div>
      <div class="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto px-2 pb-4">
        {#each jobs as job (job.id)}
          {@const Icon = icons[job.tool] ?? Binary}
          <div
            role="button"
            tabindex="0"
            class={[
              'group flex cursor-pointer items-start gap-2.5 rounded-lg px-2.5 py-2 transition',
              selectedId === job.id ? 'bg-ink-800' : 'hover:bg-ink-800/50',
            ]}
            onclick={() => select(job.id)}
            onkeydown={(event) => event.key === 'Enter' && select(job.id)}
          >
            <Icon class="mt-0.5 size-4 shrink-0 text-ink-400" />
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-1.5 text-sm text-ink-100">
                <span class="truncate">{title(job.tool)}</span>
                {#if job.tool === 'quantize' && job.params.qat}<span class="rounded bg-accent-500/15 px-1 text-[10px] font-medium text-accent-400">QAT</span>{/if}
                {#if job.tool === 'compile' && job.params.target}<span class="rounded bg-accent-500/15 px-1 text-[10px] font-medium text-accent-400">{job.params.target}</span>{/if}
              </div>
              <div class="truncate text-xs text-ink-500">{subject(job)}</div>
              {#if job.state === 'running'}
                <div class="mt-1.5 h-1 overflow-hidden rounded-full bg-ink-700">
                  <div class="h-full rounded-full bg-accent-500 transition-all" style={`width: ${(job.progress ?? 0.03) * 100}%`}></div>
                </div>
              {/if}
            </div>
            <div class="flex shrink-0 flex-col items-end gap-1">
              {#if job.state === 'running'}<LoaderCircle class="size-4 animate-spin text-accent-400" />
              {:else if job.state === 'done'}<CircleCheck class="size-4 text-emerald-400" />
              {:else if job.state === 'cancelled'}<Ban class="size-4 text-ink-500" />
              {:else}<CircleX class="size-4 text-rose-400" />{/if}
              <span class="text-[10px] text-ink-500">{when(job.created)}</span>
            </div>
            {#if job.state !== 'running'}
              <button
                class="invisible -mr-1 self-center rounded p-1 text-ink-500 hover:bg-ink-700 hover:text-rose-400 group-hover:visible"
                title="Remove"
                onclick={(event) => {
                  event.stopPropagation();
                  remove(job.id);
                }}
              >
                <Trash2 class="size-3.5" />
              </button>
            {/if}
          </div>
        {:else}
          <p class="px-2.5 text-xs text-ink-500">No jobs yet.</p>
        {/each}
      </div>
    </aside>
  </div>
</div>
