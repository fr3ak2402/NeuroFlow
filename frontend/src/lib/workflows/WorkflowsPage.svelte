<script lang="ts">
  import HelpLink from '../help/HelpLink.svelte';
  import { onMount, tick } from 'svelte';
  import { SvelteFlowProvider, type Edge } from '@xyflow/svelte';
  import { CircleStop, Maximize2, Play, Plus, Save, Trash2, TriangleAlert, Workflow } from '@lucide/svelte';
  import { api, type Layout, type ProjectInfo, type RunStatus, type StepType, type WorkflowConfig } from '../api';
  import Canvas from './Canvas.svelte';
  import Inspector from './Inspector.svelte';
  import Palette from './Palette.svelte';
  import {
    NODE_SPACING,
    chainOrder,
    edgeBetween,
    graphToWorkflow,
    stepNode,
    workflowSettings,
    workflowToGraph,
    type Graph,
    type StepData,
    type StepNode,
  } from './chain';

  let { project, onsaved }: { project: ProjectInfo | null; onsaved: () => void } = $props();

  let catalog = $state<StepType[]>([]);
  let workflows = $state<WorkflowConfig[]>([]);
  let layout = $state<Layout>({});
  let path = $state('workflows.json');
  let current = $state<string | null>(null);
  let nodes = $state.raw<StepNode[]>([]);
  let edges = $state.raw<Edge[]>([]);
  let selectedId = $state<string | null>(null);
  let dirty = $state(false);
  let saving = $state(false);
  let error = $state<string | null>(null);
  let notice = $state<string | null>(null);
  let runs = $state<RunStatus[]>([]);
  let showLog = $state(true);
  let canvas: Canvas | undefined = $state();
  const graphs = new Map<string, Graph>();

  const workflow = $derived(workflows.find((w) => w.name === current) ?? null);
  const selected = $derived(nodes.find((node) => node.id === selectedId) ?? null);
  const run = $derived(runs.find((r) => r.name === current) ?? null);
  const running = $derived(run?.running ?? false);
  const chainProblem = $derived.by(() => {
    try {
      chainOrder({ nodes, edges });
      return null;
    } catch (problem) {
      return (problem as Error).message;
    }
  });

  async function load() {
    try {
      const [steps, data] = await Promise.all([api.steps(), api.workflows()]);
      catalog = steps;
      workflows = data.workflows;
      layout = data.layout ?? {};
      path = data.path;
      graphs.clear();
      const first = workflows.find((w) => w.default) ?? workflows[0];
      await select(first?.name ?? null, false);
      dirty = false;
    } catch (problem) {
      error = (problem as Error).message;
    }
  }

  function stash() {
    if (current) graphs.set(current, { nodes, edges });
  }

  async function select(name: string | null, keep = true) {
    if (keep) stash();
    current = name;
    selectedId = null;
    const found = workflows.find((w) => w.name === name);
    const graph = name ? (graphs.get(name) ?? (found ? workflowToGraph(found, layout, catalog) : null)) : null;
    nodes = graph?.nodes ?? [];
    edges = graph?.edges ?? [];
    await tick();
    setTimeout(() => canvas?.fit(), 50);
  }

  function changed() {
    dirty = true;
    notice = null;
  }

  // ------------------------------------------------------------------ steps

  function addStep(type: string, position?: { x: number; y: number }) {
    const kind = catalog.find((s) => s.type === type)?.kind ?? 'process';
    let from: StepNode | undefined;
    if (!position && kind === 'process') {
      // the chain ends with an output: insert the step before it
      const outgoing = new Set(edges.map((e) => e.source));
      const sink = nodes.find((n) => n.data.kind === 'sink' && !outgoing.has(n.id) && edges.some((e) => e.target === n.id));
      const before = sink && edges.find((e) => e.target === sink.id);
      if (sink && before) {
        const node = stepNode({ type }, catalog, { ...sink.position });
        nodes = [...nodes.map((n) => (n.id === sink.id ? { ...n, position: { x: n.position.x + NODE_SPACING, y: n.position.y } } : n)), node];
        edges = [...edges.filter((e) => e.id !== before.id), edgeBetween(before.source, node.id), edgeBetween(node.id, sink.id)];
        selectedId = node.id;
        changed();
        return;
      }
    }
    if (!position) {
      // append: after the end of the chain, connected to it
      const outgoing = new Set(edges.map((e) => e.source));
      const ends = nodes.filter((n) => !outgoing.has(n.id) && n.data.kind !== 'sink');
      from = ends.sort((a, b) => b.position.x - a.position.x)[0];
      const right = Math.max(-NODE_SPACING, ...nodes.map((n) => n.position.x));
      position = { x: (from?.position.x ?? right) + NODE_SPACING, y: from?.position.y ?? 0 };
    }
    const node = stepNode({ type }, catalog, position);
    nodes = [...nodes, node];
    if (from && kind !== 'source') edges = [...edges, edgeBetween(from.id, node.id)];
    selectedId = node.id;
    changed();
  }

  function updateStep(id: string, patch: Partial<StepData>) {
    nodes = nodes.map((node) => (node.id === id ? { ...node, data: { ...node.data, ...patch } } : node));
    changed();
  }

  function removeStep(id: string) {
    nodes = nodes.filter((node) => node.id !== id);
    edges = edges.filter((edge) => edge.source !== id && edge.target !== id);
    selectedId = null;
    changed();
  }

  // ------------------------------------------------------------------ workflows

  function uniqueName(base: string) {
    let name = base;
    for (let index = 2; workflows.some((w) => w.name === name); index++) name = `${base} ${index}`;
    return name;
  }

  async function newWorkflow() {
    stash();
    const name = uniqueName('workflow');
    const recording = project?.recordings[0]?.path;
    workflows = [...workflows, { name, steps: [recording ? { type: 'recording', path: recording } : { type: 'recording' }] }];
    changed();
    await select(name, false);
  }

  async function deleteWorkflow() {
    if (!current || !confirm(`Delete the workflow "${current}"? It is removed from ${path} when you save.`)) return;
    graphs.delete(current);
    workflows = workflows.filter((w) => w.name !== current);
    changed();
    await select(workflows[0]?.name ?? null, false);
  }

  function rename(name: string) {
    if (!current || name === current) return;
    if (workflows.some((w) => w.name === name)) {
      error = `a workflow named "${name}" exists already`;
      return;
    }
    stash();
    const graph = graphs.get(current);
    graphs.delete(current);
    if (graph) graphs.set(name, graph);
    if (layout[current]) {
      layout = { ...layout, [name]: layout[current] };
    }
    workflows = workflows.map((w) => (w.name === current ? { ...w, name } : w));
    current = name;
    changed();
  }

  function updateSettings(settings: Record<string, unknown>) {
    workflows = workflows.map((w) => (w.name === current ? { name: w.name, steps: w.steps, ...settings } : w));
    changed();
  }

  async function save(): Promise<boolean> {
    stash();
    const result: WorkflowConfig[] = [];
    const positions: Layout = {};
    for (const w of workflows) {
      const graph = graphs.get(w.name);
      if (!graph) {
        result.push(w);
        if (layout[w.name]) positions[w.name] = layout[w.name];
        continue;
      }
      try {
        const converted = graphToWorkflow(graph);
        result.push({ ...workflowSettings(w), name: w.name, steps: converted.steps });
        positions[w.name] = { positions: converted.positions };
      } catch (problem) {
        error = `${w.name}: ${(problem as Error).message}`;
        if (w.name !== current) await select(w.name);
        return false;
      }
    }
    saving = true;
    try {
      const answer = await api.saveWorkflows(result, positions);
      workflows = result;
      layout = positions;
      dirty = false;
      error = null;
      notice = `Saved to ${answer.path}`;
      onsaved();
      return true;
    } catch (problem) {
      error = (problem as Error).message;
      return false;
    } finally {
      saving = false;
    }
  }

  async function start() {
    if (!current) return;
    if (dirty && !(await save())) return;
    try {
      const status = await api.runStart(current);
      runs = [...runs.filter((r) => r.name !== status.name), status];
      showLog = true;
      error = null;
    } catch (problem) {
      error = (problem as Error).message;
    }
  }

  async function stop() {
    if (current) await api.runStop(current).catch((problem) => (error = (problem as Error).message));
  }

  // statistics of the run on the nodes (the steps of a run are in chain order)
  function applyRun() {
    let order: StepNode[] = [];
    try {
      order = chainOrder({ nodes, edges });
    } catch {
      return;
    }
    const stats = run?.statistics.steps ?? [];
    const byId = new Map(order.map((node, index) => [node.id, stats[index] ?? null]));
    nodes = nodes.map((node) => ({ ...node, data: { ...node.data, stats: byId.get(node.id) ?? null, running } }));
    edges = edges.map((edge) => (edge.animated === running ? edge : { ...edge, animated: running }));
  }

  onMount(() => {
    load();
    const poll = setInterval(async () => {
      try {
        const next = await api.runs();
        const changedRun = JSON.stringify(next) !== JSON.stringify(runs);
        runs = next;
        if (changedRun) applyRun();
      } catch {
        /* server restarting */
      }
    }, 1000);
    const keys = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key === 's') {
        event.preventDefault();
        save();
      }
    };
    window.addEventListener('keydown', keys);
    return () => {
      clearInterval(poll);
      window.removeEventListener('keydown', keys);
    };
  });
</script>

<div class="flex h-full flex-col">
  <header class="flex items-center gap-3 border-b border-ink-800 px-6 py-3">
    <div class="mr-2">
      <h1 class="flex items-center gap-1.5 text-lg font-semibold tracking-tight">Workflows <HelpLink topic="workflows" /></h1>
      <p class="font-mono text-xs text-ink-400">{path}</p>
    </div>

    <div class="ml-auto flex items-center gap-2">
      {#if notice}<span class="text-xs text-emerald-300">{notice}</span>{/if}
      {#if dirty}<span class="chip border-amber-500/30 text-amber-300">unsaved</span>{/if}
      <button class="btn-ghost" disabled={saving || !dirty} onclick={save} title="Ctrl+S"><Save class="size-4" />Save</button>
      {#if running}
        <button class="btn-danger" onclick={stop}><CircleStop class="size-4" />Stop</button>
      {:else}
        <button class="btn-primary" disabled={!current || Boolean(chainProblem)} onclick={start} title={chainProblem ?? 'Save and run'}>
          <Play class="size-4" />Run
        </button>
      {/if}
    </div>
  </header>

  <div class="flex min-h-0 flex-1">
    <!-- workflows and steps -->
    <aside class="flex w-64 shrink-0 flex-col border-r border-ink-800 bg-ink-950/40">
      <div class="flex items-center justify-between px-4 pt-4">
        <span class="label">Workflows</span>
        <button class="rounded-md p-1 text-ink-400 transition hover:bg-ink-800 hover:text-ink-100" title="New workflow" onclick={newWorkflow}>
          <Plus class="size-4" />
        </button>
      </div>
      <div class="flex max-h-56 flex-col gap-0.5 overflow-y-auto px-2 py-2">
        {#each workflows as item (item.name)}
          {@const itemRun = runs.find((r) => r.name === item.name)}
          <button
            class={[
              'group flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm transition',
              item.name === current ? 'bg-ink-800 text-ink-50' : 'text-ink-300 hover:bg-ink-800/60',
            ]}
            onclick={() => select(item.name)}
          >
            <Workflow class={['size-3.5 shrink-0', item.name === current ? 'text-accent-400' : 'text-ink-500']} />
            <span class="min-w-0 flex-1 truncate">{item.name}</span>
            {#if itemRun?.running}<span class="size-2 animate-pulse rounded-full bg-emerald-400"></span>
            {:else if itemRun?.error}<span class="size-2 rounded-full bg-rose-400"></span>{/if}
            {#if item.default}<span class="text-[10px] text-ink-500">default</span>{/if}
          </button>
        {:else}
          <p class="px-2.5 py-2 text-xs text-ink-500">No workflows yet.</p>
        {/each}
      </div>
      <div class="min-h-0 flex-1 border-t border-ink-800">
        <Palette {catalog} onadd={(type) => addStep(type)} />
      </div>
    </aside>

    <!-- editor -->
    <section class="relative flex min-w-0 flex-1 flex-col">
      {#if current}
        <div class="relative min-h-0 flex-1">
          <SvelteFlowProvider>
            <Canvas
              bind:this={canvas}
              bind:nodes
              bind:edges
              ondropstep={(type, position) => addStep(type, position)}
              onselect={(id) => (selectedId = id)}
              onchanged={changed}
            />
          </SvelteFlowProvider>

          <div class="pointer-events-none absolute inset-x-4 top-4 flex flex-col items-start gap-2">
            {#if error}
              <div class="pointer-events-auto flex max-w-2xl items-start gap-2 rounded-lg border border-rose-500/40 bg-ink-900/95 px-3 py-2 text-sm text-rose-200 shadow-xl">
                <TriangleAlert class="mt-0.5 size-4 shrink-0" />
                <span class="flex-1">{error}</span>
                <button class="text-rose-300/70 hover:text-rose-100" onclick={() => (error = null)}>✕</button>
              </div>
            {:else if chainProblem && nodes.length}
              <div class="rounded-lg border border-amber-500/30 bg-ink-900/90 px-3 py-1.5 text-xs text-amber-200 shadow-lg">
                {chainProblem}
              </div>
            {/if}
          </div>

          <div class="absolute right-4 top-4 flex gap-2">
            <button class="btn-ghost px-2.5 py-1.5" title="Fit to view" onclick={() => canvas?.fit()}><Maximize2 class="size-4" /></button>
            <button class="btn-ghost px-2.5 py-1.5 text-rose-300" title="Delete workflow" onclick={deleteWorkflow}><Trash2 class="size-4" /></button>
          </div>
        </div>

        {#if run}
          <div class="border-t border-ink-800 bg-ink-950/70">
            <button class="flex w-full items-center gap-3 px-4 py-2 text-left text-xs" onclick={() => (showLog = !showLog)}>
              <span class={['size-2 rounded-full', run.running ? 'animate-pulse bg-emerald-400' : run.error ? 'bg-rose-400' : 'bg-ink-500']}></span>
              <span class="font-medium text-ink-200">
                {run.running ? 'Running' : run.error ? 'Failed' : 'Finished'}
              </span>
              <span class="font-mono text-ink-400">
                {run.statistics.seconds != null ? `${run.statistics.seconds.toFixed(1)} s` : ''}
              </span>
              {#if run.error}<span class="truncate text-rose-300">{run.error}</span>{/if}
              <span class="ml-auto text-ink-500">{showLog ? 'hide' : 'show'} log</span>
            </button>
            {#if showLog}
              <pre class="max-h-40 overflow-auto px-4 pb-3 font-mono text-[11px] leading-relaxed text-ink-300">{run.log.length ? run.log.join('\n') : 'No messages (add a "log" step to see one line per block).'}</pre>
            {/if}
          </div>
        {/if}
      {:else}
        <div class="flex flex-1 flex-col items-center justify-center gap-4 text-ink-400">
          <Workflow class="size-10 text-ink-600" />
          <p class="text-sm">No workflow selected.</p>
          <button class="btn-primary" onclick={newWorkflow}><Plus class="size-4" />New workflow</button>
        </div>
      {/if}
    </section>

    {#if current}
      <Inspector
        node={selected}
        stepType={catalog.find((s) => s.type === selected?.data.type)}
        {project}
        workflowName={current}
        settings={workflow ? workflowSettings(workflow) : {}}
        onstep={updateStep}
        onremove={removeStep}
        onworkflow={updateSettings}
        onrename={rename}
      />
    {/if}
  </div>
</div>
