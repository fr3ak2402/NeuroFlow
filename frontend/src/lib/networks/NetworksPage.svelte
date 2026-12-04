<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import PageHeader from '../ui/PageHeader.svelte';
  import Tabs from '../ui/Tabs.svelte';
  import { MODEL_TABS } from '../ui/sections';
  import dagre from '@dagrejs/dagre';
  import {
    Background,
    BackgroundVariant,
    Controls,
    MiniMap,
    SvelteFlow,
    type Edge,
    type Node,
    type NodeTypes,
  } from '@xyflow/svelte';
  import {
    ArrowDown,
    ArrowRight,
    Brain,
    CircleAlert,
    FileBox,
    LoaderCircle,
    Network,
    Search,
    X,
  } from '@lucide/svelte';
  import { networksApi, toolsApi, type ModelFile, type ProjectInfo } from '../api';
  import Focus from './Focus.svelte';
  import LayerNode from './LayerNode.svelte';
  import WeightView from './WeightView.svelte';
  import { categoryOf, count, shapeText } from './style';

  let { project }: { project: ProjectInfo | null } = $props();

  const nodeTypes: NodeTypes = { layer: LayerNode };

  let models = $state<ModelFile[]>([]);
  let agents = $state<{ agent: string; model: string; exists: boolean; safe_mode: boolean }[]>([]);
  let filter = $state('');
  let path = $state<string | null>(null);
  let safe = $state(true);
  let summary = $state<any | null>(null);
  let loading = $state(false);
  let problem = $state<string | null>(null);
  let selectedId = $state<string | null>(null);
  let search = $state('');
  let direction = $state<'TB' | 'LR'>('TB');
  let nodes = $state.raw<Node[]>([]);
  let edges = $state.raw<Edge[]>([]);

  const layers = $derived<any[]>(summary?.layers ?? []);
  const byId = $derived(new Map(layers.map((layer) => [layer.id, layer])));
  const selected = $derived(selectedId ? byId.get(selectedId) : null);
  const consumers = $derived(selected ? layers.filter((layer) => layer.inputs.includes(selected.id)) : []);
  const plain = (text: string) => text.toLowerCase().replace(/[^a-z0-9]/g, '');
  const matches = $derived(
    search.trim() ? new Set(layers.filter((l) => plain(`${l.name} ${l.type}`).includes(plain(search))).map((l) => l.id)) : null,
  );
  let start = $state<{ key: string; x: number; y: number } | null>(null);
  let target = $state<{ id: string; x: number; y: number } | null>(null);
  let canvasWidth = $state(800);
  const usedCategories = $derived([...new Set(layers.map((l) => l.category))]);
  const viewable = $derived(models.filter((m) => /\.(keras|h5|hdf5|tflite)$/i.test(m.project_path) || m.weights));
  const shownModels = $derived(viewable.filter((m) => !filter || m.project_path.toLowerCase().includes(filter.toLowerCase())));
  const shownAgents = $derived(agents.filter((a) => !filter || `${a.agent} ${a.model}`.toLowerCase().includes(filter.toLowerCase())));

  // #/networks?model=models/unet.keras or ?agent=insects
  function fromHash() {
    const query = new URLSearchParams(location.hash.split('?')[1] ?? '');
    return { model: query.get('model'), agent: query.get('agent') };
  }

  async function open(value: string, safeMode = true) {
    if (path === value && safe === safeMode && summary) return;
    path = value;
    safe = safeMode;
    summary = null;
    selectedId = null;
    problem = null;
    loading = true;
    try {
      summary = await networksApi.inspect(value, safeMode);
      layout();
    } catch (error) {
      problem = (error as Error).message;
    } finally {
      loading = false;
    }
  }

  function layout() {
    if (!summary) return;
    const graph = new dagre.graphlib.Graph();
    graph.setGraph({ rankdir: direction, nodesep: 28, ranksep: 44, marginx: 20, marginy: 20 });
    graph.setDefaultEdgeLabel(() => ({}));
    for (const layer of layers) graph.setNode(layer.id, { width: 224, height: 58 });
    const links: Edge[] = [];
    if (summary.graph) {
      for (const layer of layers) {
        for (const source of layer.inputs) {
          if (!byId.has(source)) continue;
          graph.setEdge(source, layer.id);
          links.push({ id: `${source}->${layer.id}`, source, target: layer.id, type: 'smoothstep' });
        }
      }
    }
    if (!summary.graph) {
      // weight files: the layers in order, in a column
      layers.forEach((layer, index) => graph.setNode(layer.id, { width: 224, height: 58, x: 112, y: 29 + index * 80 }));
    } else dagre.layout(graph);
    nodes = layers.map((layer) => {
      const position = graph.node(layer.id);
      return {
        id: layer.id,
        type: 'layer',
        position: { x: (position?.x ?? 0) - 112, y: (position?.y ?? 0) - 29 },
        data: { layer, direction },
        selectable: true,
        draggable: false,
      };
    });
    edges = links;
    decorate();
    const first = nodes[0];
    if (first) {
      const zoom = 0.9;
      start = direction === 'TB'
        ? { key: `${summary.path}-${direction}`, x: canvasWidth / 2 - (first.position.x + 112) * zoom, y: 30 - first.position.y * zoom }
        : { key: `${summary.path}-${direction}`, x: 30 - first.position.x * zoom, y: 200 - (first.position.y + 29) * zoom };
    }
  }

  // the selected layer, its connections and the search
  function decorate() {
    const neighbours = new Set<string>();
    if (selectedId) {
      neighbours.add(selectedId);
      for (const id of byId.get(selectedId)?.inputs ?? []) neighbours.add(id);
      for (const layer of layers) if (layer.inputs.includes(selectedId)) neighbours.add(layer.id);
    }
    nodes = nodes.map((node) => ({
      ...node,
      selected: node.id === selectedId,
      data: { ...node.data, direction, match: matches?.has(node.id) ?? false, dimmed: matches ? !matches.has(node.id) : false },
    }));
    edges = edges.map((edge) => {
      const active = selectedId != null && (edge.source === selectedId || edge.target === selectedId);
      return { ...edge, animated: active, class: active ? 'active' : '', zIndex: active ? 1 : 0 };
    });
  }

  $effect(() => {
    void matches;
    void selectedId;
    untrack(() => {
      if (nodes.length) decorate();
    });
  });

  function select(id: string | null, center = false) {
    selectedId = id;
    const node = id ? nodes.find((n) => n.id === id) : null;
    if (node && center) target = { id: node.id, x: node.position.x + 112, y: node.position.y + 29 };
  }

  function next() {
    if (!matches?.size) return;
    const ids = layers.map((l) => l.id).filter((id) => matches!.has(id));
    const position = selectedId ? ids.indexOf(selectedId) : -1;
    select(ids[(position + 1) % ids.length], true);
  }

  function toggleDirection() {
    direction = direction === 'TB' ? 'LR' : 'TB';
    layout();
  }

  function onhash() {
    const target = fromHash();
    if (target.model) open(target.model);
    else if (target.agent) {
      const agent = agents.find((a) => a.agent === target.agent);
      if (agent) open(agent.model, agent.safe_mode);
    }
  }

  onMount(() => {
    (async () => {
      const [files, list] = await Promise.all([toolsApi.models(true).catch(() => []), networksApi.agents().catch(() => [])]);
      models = files;
      agents = list;
      onhash();
      if (!path) {
        const first = agents.find((a) => a.exists);
        if (first) open(first.model, first.safe_mode);
      }
    })();
    window.addEventListener('hashchange', onhash);
    return () => window.removeEventListener('hashchange', onhash);
  });

  const megabytes = (bytes: number | null | undefined) => (bytes == null ? '' : `${(bytes / 1e6).toFixed(bytes >= 1e7 ? 0 : 1)} MB`);
</script>

<div class="flex h-full flex-col">
  <PageHeader title="Models" help="networks" subtitle="The layers of a model, their connections, weights and biases.">
    {#snippet tabs()}<Tabs items={[...MODEL_TABS]} active="networks" />{/snippet}
  </PageHeader>

  <div class="flex min-h-0 flex-1">
    <!-- models of the project -->
    <aside class="flex w-64 shrink-0 flex-col border-r border-ink-800">
      <div class="p-3">
        <label class="relative block">
          <Search class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-ink-500" />
          <input class="field w-full py-1.5 pl-8 text-sm" placeholder="Filter" bind:value={filter} />
        </label>
      </div>
      <div class="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-2 pb-4">
        {#if shownAgents.length}
          <div>
            <div class="label px-2 pb-1">Agents</div>
            {#each shownAgents as agent (agent.agent)}
              <button
                class={[
                  'flex w-full items-start gap-2 rounded-lg px-2 py-1.5 text-left transition',
                  path === agent.model ? 'bg-ink-800 text-ink-50' : 'text-ink-300 hover:bg-ink-800/50',
                  agent.exists ? '' : 'opacity-50',
                ]}
                disabled={!agent.exists}
                title={agent.exists ? agent.model : `${agent.model} not found`}
                onclick={() => open(agent.model, agent.safe_mode)}
              >
                <Brain class="mt-0.5 size-4 shrink-0 text-ink-400" />
                <span class="min-w-0">
                  <span class="block truncate text-sm">{agent.agent}</span>
                  <span class="block truncate font-mono text-[10px] text-ink-500">{agent.model}</span>
                </span>
              </button>
            {/each}
          </div>
        {/if}
        <div>
          <div class="label px-2 pb-1">Model files</div>
          {#each shownModels as model (model.project_path)}
            <button
              class={[
                'flex w-full items-start gap-2 rounded-lg px-2 py-1.5 text-left transition',
                path === model.project_path ? 'bg-ink-800 text-ink-50' : 'text-ink-300 hover:bg-ink-800/50',
              ]}
              onclick={() => open(model.project_path)}
            >
              <FileBox class="mt-0.5 size-4 shrink-0 text-ink-400" />
              <span class="min-w-0 flex-1">
                <span class="block truncate font-mono text-xs">{model.project_path.split('/').pop()}</span>
                <span class="block truncate text-[10px] text-ink-500">
                  {model.project_path.split('/').slice(0, -1).join('/') || '.'}{model.weights ? ' · weights' : ''}{model.size ? ` · ${megabytes(model.size)}` : ''}
                </span>
              </span>
            </button>
          {:else}
            <p class="px-2 text-xs text-ink-500">No models (.keras, .h5, .tflite, .weights.h5) in the project folder.</p>
          {/each}
        </div>
      </div>
    </aside>

    <!-- the graph -->
    <section class="relative flex min-w-0 flex-1 flex-col">
      {#if summary}
        <div class="flex items-center gap-2 border-b border-ink-800 px-4 py-2">
          <label class="relative w-64">
            <Search class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-ink-500" />
            <input class="field w-full py-1 pl-8 text-sm" placeholder="Find a layer (Enter: next)" bind:value={search} onkeydown={(event) => event.key === 'Enter' && next()} />
          </label>
          {#if matches}<span class="text-xs text-ink-400">{matches.size} found</span>{/if}
          <button class="btn-ghost ml-auto shrink-0 py-1 text-xs" onclick={toggleDirection} title="Layout direction">
            {#if direction === 'TB'}<ArrowDown class="size-3.5" />Top to bottom{:else}<ArrowRight class="size-3.5" />Left to right{/if}
          </button>
        </div>
        <!-- what the model is: format, size, inputs and outputs -->
        <div class="flex flex-wrap items-center gap-1.5 border-b border-ink-800 px-4 py-1.5 text-xs">
          <span class="chip">{summary.format === 'tflite' ? 'TensorFlow Lite' : summary.format === 'weights' ? 'weights only' : 'Keras'}</span>
          <span class="chip">{layers.length} layers</span>
          <span class="chip">{count(summary.params)} parameters</span>
          <span class="chip">{megabytes(summary.weights_bytes)} weights</span>
          {#each summary.inputs as item (item.name)}<span class="chip" title={item.name}>in {shapeText(item.shape)}</span>{/each}
          {#each summary.outputs as item (item.name)}<span class="chip" title={item.name}>out {shapeText(item.shape)}</span>{/each}
        </div>
        {#if summary.notes?.length}
          <div class="flex flex-col gap-1 border-b border-ink-800 bg-ink-900/40 px-4 py-1.5 text-[11px] text-ink-400">
            {#each summary.notes as note (note)}<span class="flex items-center gap-1.5"><CircleAlert class="size-3 shrink-0" />{note}</span>{/each}
          </div>
        {/if}
        <div class="network-canvas min-h-0 flex-1" bind:clientWidth={canvasWidth}>
          <SvelteFlow
            bind:nodes
            bind:edges
            {nodeTypes}
            minZoom={0.05}
            maxZoom={2}
            nodesDraggable={false}
            nodesConnectable={false}
            elementsSelectable={true}
            onnodeclick={({ node }) => select(node.id)}
            onpaneclick={() => select(null)}
            proOptions={{ hideAttribution: true }}
          >
            <Background variant={BackgroundVariant.Dots} gap={20} size={1.5} />
            <Controls showLock={false} />
            <Focus {start} {target} />
            {#if layers.length > 12}
              <MiniMap pannable zoomable width={150} height={110} nodeColor={(node) => categoryOf((node.data as any).layer.category).color} maskColor="var(--neuroflow-mask)" />
            {/if}
          </SvelteFlow>
        </div>
        <div class="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-ink-800 px-4 py-1.5 text-[11px] text-ink-400">
          {#each usedCategories as name (name)}
            <span class="flex items-center gap-1.5"><span class="size-2 rounded-sm" style={`background:${categoryOf(name).color}`}></span>{categoryOf(name).title}</span>
          {/each}
        </div>
      {:else if loading}
        <div class="flex flex-1 flex-col items-center justify-center gap-3 text-ink-400">
          <LoaderCircle class="size-8 animate-spin text-accent-400" />
          <p class="text-sm">Opening {path}…</p>
          <p class="text-xs text-ink-500">Keras models load TensorFlow first: the first one takes a few seconds.</p>
        </div>
      {:else if problem}
        <div class="mx-auto mt-16 max-w-xl rounded-xl border border-rose-500/40 bg-rose-500/10 px-5 py-4 text-sm text-rose-200 light:text-rose-800">
          <p class="font-medium">{path} could not be opened.</p>
          <p class="mt-1 font-mono text-xs break-all">{problem}</p>
          {#if safe && /lambda|bytecode|unsafe|safe_mode/i.test(problem)}
            <button class="btn-ghost mt-3" onclick={() => path && open(path, false)}>Open without Lambda replacement</button>
          {/if}
        </div>
      {:else}
        <div class="flex flex-1 flex-col items-center justify-center gap-3 text-center text-ink-500">
          <Network class="size-10 text-ink-600" strokeWidth={1.5} />
          <p class="max-w-sm text-sm">Choose an agent or a model file on the left to see its layers, weights and biases.</p>
        </div>
      {/if}
    </section>

    <!-- the selected layer -->
    {#if summary}
      <aside class="flex w-[24rem] shrink-0 flex-col border-l border-ink-800">
        {#if selected}
          {@const style = categoryOf(selected.category)}
          {@const Icon = style.icon}
          <div class="flex items-start gap-3 border-b border-ink-800 px-5 py-4">
            <span class="flex size-9 shrink-0 items-center justify-center rounded-lg" style={`background:color-mix(in srgb, ${style.color} 16%, transparent); color:${style.color}`}>
              <Icon class="size-4.5" />
            </span>
            <div class="min-w-0 flex-1">
              <div class="font-semibold text-ink-50">{selected.type}</div>
              <div class="font-mono text-xs break-all text-ink-400">{selected.name}</div>
              {#if selected.group}<div class="mt-0.5 font-mono text-[10px] break-all text-ink-500">in {selected.group}</div>{/if}
            </div>
            <button class="rounded p-1 text-ink-500 hover:bg-ink-800 hover:text-ink-200" title="Close" onclick={() => select(null)}><X class="size-4" /></button>
          </div>
          <div class="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-5 py-4">
            <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
              <dt class="text-ink-400">Output</dt><dd class="font-mono text-ink-100">{shapeText(selected.output_shape)}</dd>
              <dt class="text-ink-400">Parameters</dt><dd class="font-mono text-ink-100">{selected.params.toLocaleString()}</dd>
              <dt class="text-ink-400">Kind</dt><dd class="text-ink-200">{style.title}</dd>
            </dl>

            {#if selected.inputs.length || consumers.length}
              <div class="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <div class="label mb-1">Inputs</div>
                  {#each selected.inputs as id (id)}
                    {@const layer = byId.get(id)}
                    <button class="block w-full truncate rounded px-1.5 py-0.5 text-left font-mono text-accent-400 hover:bg-ink-800" title={id} onclick={() => select(id, true)}>
                      {layer?.type ?? ''} <span class="text-ink-400">{layer?.name ?? id}</span>
                    </button>
                  {:else}<span class="text-ink-500">–</span>{/each}
                </div>
                <div>
                  <div class="label mb-1">Goes to</div>
                  {#each consumers as layer (layer.id)}
                    <button class="block w-full truncate rounded px-1.5 py-0.5 text-left font-mono text-accent-400 hover:bg-ink-800" title={layer.id} onclick={() => select(layer.id, true)}>
                      {layer.type} <span class="text-ink-400">{layer.name}</span>
                    </button>
                  {:else}<span class="text-ink-500">–</span>{/each}
                </div>
              </div>
            {/if}

            {#if Object.keys(selected.config ?? {}).length}
              <div>
                <div class="label mb-1.5">Configuration</div>
                <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
                  {#each Object.entries(selected.config) as [key, value] (key)}
                    <dt class="text-ink-400">{key}</dt>
                    <dd class="font-mono break-all text-ink-200">{Array.isArray(value) ? value.join(' × ') : typeof value === 'object' ? JSON.stringify(value) : String(value)}</dd>
                  {/each}
                </dl>
              </div>
            {/if}

            <div>
              <div class="label mb-1.5">Weights and biases</div>
              {#if selected.weights.length}
                <div class="flex flex-col gap-2">
                  {#each selected.weights as weight (selected.id + weight.index)}
                    <WeightView path={summary.path} layer={selected.id} {weight} format={summary.format} {safe} />
                  {/each}
                </div>
              {:else}
                <p class="text-xs text-ink-500">This layer has no weights{selected.type === 'Concatenate' || selected.category === 'activation' || selected.category === 'pool' ? ': it only combines or transforms its inputs' : ''}.</p>
              {/if}
            </div>
          </div>
        {:else}
          <div class="flex flex-col gap-4 overflow-y-auto px-5 py-4 text-sm">
            <p class="text-ink-400">Click a layer to see its configuration, weights and biases.</p>
            <div>
              <div class="label mb-2">Parameters per kind</div>
              {#each usedCategories.map((name) => ({ name, params: layers.filter((l) => l.category === name).reduce((s, l) => s + l.params, 0), n: layers.filter((l) => l.category === name).length })).sort((a, b) => b.params - a.params) as row (row.name)}
                <div class="mb-1.5">
                  <div class="flex items-center justify-between text-xs">
                    <span class="flex items-center gap-1.5 text-ink-300"><span class="size-2 rounded-sm" style={`background:${categoryOf(row.name).color}`}></span>{categoryOf(row.name).title} <span class="text-ink-500">×{row.n}</span></span>
                    <span class="font-mono text-ink-400">{count(row.params)}</span>
                  </div>
                  <div class="mt-0.5 h-1 overflow-hidden rounded-full bg-ink-800">
                    <div class="h-full rounded-full" style={`width:${summary.params ? (row.params / summary.params) * 100 : 0}%; background:${categoryOf(row.name).color}`}></div>
                  </div>
                </div>
              {/each}
            </div>
            <div>
              <div class="label mb-2">Largest layers</div>
              {#each [...layers].sort((a, b) => b.params - a.params).slice(0, 8).filter((l) => l.params) as layer (layer.id)}
                <button class="flex w-full items-center justify-between gap-2 rounded px-1.5 py-1 text-left text-xs hover:bg-ink-800" onclick={() => select(layer.id, true)}>
                  <span class="truncate"><span class="text-ink-200">{layer.type}</span> <span class="font-mono text-ink-500">{layer.name}</span></span>
                  <span class="shrink-0 font-mono text-ink-400">{count(layer.params)}</span>
                </button>
              {/each}
            </div>
          </div>
        {/if}
      </aside>
    {/if}
  </div>
</div>

<style>
  .network-canvas :global(.svelte-flow__edge.active .svelte-flow__edge-path) {
    stroke: var(--color-accent-400);
    stroke-width: 2;
  }
  .network-canvas :global(.svelte-flow__node-layer) {
    padding: 0;
    border: none;
    background: transparent;
    width: auto;
  }
</style>
