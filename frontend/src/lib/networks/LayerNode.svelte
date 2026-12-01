<script lang="ts">
  import { Handle, Position, type NodeProps } from '@xyflow/svelte';
  import { categoryOf, count, shapeText } from './style';

  let { data, selected }: NodeProps = $props();

  const layer = $derived(data.layer as any);
  const style = $derived(categoryOf(layer.category));
  const Icon = $derived(style.icon);
  const vertical = $derived(data.direction !== 'LR');
</script>

<div
  class={[
    'w-56 overflow-hidden rounded-xl border bg-ink-850/95 text-left shadow-lg shadow-black/30 transition',
    selected ? 'border-accent-400 ring-2 ring-accent-500/30' : data.dimmed ? 'border-ink-800 opacity-35' : 'border-ink-700 hover:border-ink-600',
    data.match ? 'ring-2 ring-amber-400/60' : '',
  ]}
>
  <div class="flex items-center gap-2 px-2.5 py-1.5" style={`background: linear-gradient(90deg, color-mix(in srgb, ${style.color} 22%, transparent), transparent 85%)`}>
    <span class="flex size-5 shrink-0 items-center justify-center rounded-md" style={`background:color-mix(in srgb, ${style.color} 16%, transparent); color:${style.color}`}>
      <Icon class="size-3" />
    </span>
    <div class="min-w-0 flex-1">
      <div class="truncate text-[12px] font-semibold leading-tight text-ink-50" title={layer.type}>{layer.type}</div>
      <div class="truncate font-mono text-[10px] leading-tight text-ink-400" title={layer.name}>{layer.name}</div>
    </div>
  </div>
  <div class="flex items-center gap-2 border-t border-ink-700/60 px-2.5 py-1 font-mono text-[10px] text-ink-300">
    <span class="truncate" title="output shape">{shapeText(layer.output_shape)}</span>
    {#if layer.params}<span class="ml-auto shrink-0 text-ink-400" title="parameters">{count(layer.params)}</span>{/if}
  </div>
  <Handle type="target" position={vertical ? Position.Top : Position.Left} isConnectable={false} style={`background:${style.color}`} />
  <Handle type="source" position={vertical ? Position.Bottom : Position.Right} isConnectable={false} style={`background:${style.color}`} />
</div>
