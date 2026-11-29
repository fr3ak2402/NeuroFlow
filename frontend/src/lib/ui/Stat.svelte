<script lang="ts">
  let { title, value, hint, highlight = false }: { title: string; value: string; hint?: string; highlight?: boolean } = $props();
</script>

<div class="bg-ink-900 px-5 py-3">
  <div class="label truncate">{title}</div>
  <div class={['mt-1 truncate whitespace-nowrap font-mono text-lg tabular-nums', highlight ? 'text-amber-300' : 'text-ink-100']}>
    {value}{#if hint}<span class="ml-1.5 font-sans text-xs text-ink-400">{hint}</span>{/if}
  </div>
</div>
