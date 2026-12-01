<script lang="ts">
  import {
    Background,
    BackgroundVariant,
    Controls,
    MiniMap,
    SvelteFlow,
    useSvelteFlow,
    type Connection,
    type Edge,
    type NodeTypes,
  } from '@xyflow/svelte';
  import { canConnect, type StepNode } from './chain';
  import StepNodeView from './StepNode.svelte';

  let {
    nodes = $bindable(),
    edges = $bindable(),
    ondropstep,
    onselect,
    onchanged,
  }: {
    nodes: StepNode[];
    edges: Edge[];
    ondropstep: (type: string, position: { x: number; y: number }) => void;
    onselect: (id: string | null) => void;
    onchanged: () => void;
  } = $props();

  const nodeTypes: NodeTypes = { step: StepNodeView };
  const { screenToFlowPosition, fitView } = useSvelteFlow();

  export function fit() {
    fitView({ padding: 0.35, duration: 300 });
  }
</script>

<div
  class="h-full w-full"
  role="application"
  ondragover={(event) => {
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move';
  }}
  ondrop={(event) => {
    event.preventDefault();
    const type = event.dataTransfer?.getData('application/neuroflow-step');
    if (!type) return;
    const position = screenToFlowPosition({ x: event.clientX, y: event.clientY });
    ondropstep(type, { x: position.x - 120, y: position.y - 30 });
  }}
>
  <SvelteFlow
    bind:nodes
    bind:edges
    {nodeTypes}
    fitView
    fitViewOptions={{ padding: 0.35 }}
    minZoom={0.2}
    maxZoom={1.75}
    snapGrid={[20, 20]}
    deleteKey={['Backspace', 'Delete']}
    defaultEdgeOptions={{ type: 'smoothstep' }}
    isValidConnection={(connection: Connection | Edge) => canConnect(connection, { nodes, edges })}
    onbeforeconnect={(connection: Connection) =>
      canConnect(connection, { nodes, edges })
        ? { ...connection, id: `e-${connection.source}-${connection.target}` }
        : undefined}
    onconnect={() => onchanged()}
    ondelete={({ nodes: removed }) => {
      if (removed.length) onselect(null);
      onchanged();
    }}
    onnodeclick={({ node }) => onselect(node.id)}
    onpaneclick={() => onselect(null)}
    onnodedragstop={() => onchanged()}
    proOptions={{ hideAttribution: true }}
  >
    <Background variant={BackgroundVariant.Dots} gap={20} size={1.5} />
    <Controls showLock={false} />
    {#if nodes.length > 8}
    <MiniMap
      pannable
      zoomable
      width={160}
      height={110}
      nodeColor={(node) => {
        const kind = (node.data as { kind?: string }).kind;
        return kind === 'source' ? '#34d399' : kind === 'sink' ? '#fb923c' : '#818cf8';
      }}
      maskColor="var(--neuroflow-mask)"
    />
    {/if}
  </SvelteFlow>
</div>
