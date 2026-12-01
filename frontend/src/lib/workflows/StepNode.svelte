<script lang="ts">
  import { Handle, Position, type NodeProps } from '@xyflow/svelte';
  import type { StepNode } from './chain';
  import { kindStyle, stepIcon, summarize } from './style';

  let { data, selected }: NodeProps<StepNode> = $props();

  const style = $derived(kindStyle[data.kind]);
  const Icon = $derived(stepIcon(data.type, data.kind));
  const rows = $derived(summarize(data.params));
  const stats = $derived(data.stats);
</script>

<div
  class={[
    'w-60 overflow-hidden rounded-xl border bg-ink-850/95 text-left shadow-xl shadow-black/40 backdrop-blur transition',
    selected ? 'border-accent-400 ring-2 ring-accent-500/30' : 'border-ink-700 hover:border-ink-600',
  ]}
>
  <!-- header: coloured by the kind of step, as in Blueprints -->
  <div class="flex items-center gap-2.5 px-3 py-2" style={`background: linear-gradient(90deg, color-mix(in srgb, ${style.color} 20%, transparent), transparent 85%)`}>
    <span class="flex size-6 items-center justify-center rounded-md" style={`background:color-mix(in srgb, ${style.color} 15%, transparent); color:${style.color}`}>
      <Icon class="size-3.5" />
    </span>
    <div class="min-w-0 flex-1">
      <div class="truncate text-[13px] font-semibold leading-tight text-ink-50">{data.name || data.type}</div>
      <div class="text-[10px] uppercase tracking-wider" style={`color:${style.color}`}>
        {data.name ? `${data.type} · ` : ''}{style.title}
      </div>
    </div>
    {#if data.threads !== undefined && data.threads !== 1}
      <span class="chip px-1.5 py-0.5 text-[10px]" title="threads">×{data.threads}</span>
    {/if}
  </div>

  {#if rows.length}
    <div class="flex flex-col gap-1 border-t border-ink-700/60 px-3 py-2">
      {#each rows as [key, value]}
        <div class="flex items-baseline justify-between gap-3 text-[11px]">
          <span class="shrink-0 text-ink-400">{key}</span>
          <span class="truncate font-mono text-ink-200" title={value}>{value}</span>
        </div>
      {/each}
    </div>
  {/if}

  {#if stats}
    <div class="flex items-center gap-3 border-t border-ink-700/60 bg-ink-900/70 px-3 py-1.5 font-mono text-[11px] text-ink-300">
      {#if data.running}<span class="size-1.5 animate-pulse rounded-full bg-emerald-400"></span>{/if}
      <span title="items">{stats.items.toLocaleString('en-US')} items</span>
      {#if stats.dropped}<span class="text-amber-300" title="dropped">−{stats.dropped}</span>{/if}
      {#if stats.mean_ms != null}<span class="ml-auto" title="mean time per item">{stats.mean_ms.toFixed(1)} ms</span>{/if}
    </div>
  {/if}

  {#if data.kind !== 'source'}
    <Handle type="target" position={Position.Left} style={`background:${style.color}`} />
  {/if}
  {#if data.kind !== 'sink'}
    <Handle type="source" position={Position.Right} style={`background:${style.color}`} />
  {/if}
</div>
