<script lang="ts">
  // Mean usage of CPU, GPU and RAM while a device / setting ran (openNVE UsageMonitor)
  let { usage, compact = false }: { usage: Record<string, any> | null | undefined; compact?: boolean } = $props();

  const mean = (name: string) => (usage?.[name] ? (usage[name].mean as number) : null);
  const max = (name: string) => (usage?.[name] ? (usage[name].max as number) : null);
  const ramShare = $derived(
    usage?.ram_process_mb && usage?.ram_total_mb ? Math.min(100, (usage.ram_process_mb.mean / usage.ram_total_mb) * 100) : null,
  );
  const rows = $derived([
    {
      name: 'CPU',
      value: mean('cpu_process'),
      text: mean('cpu_process') == null ? '–' : `${Math.round(mean('cpu_process')!)} %`,
      title: usage?.cpu_process
        ? `CPU of openNVE: mean ${mean('cpu_process')} %, max ${max('cpu_process')} % of ${usage.cores} cores (${mean('cores_process')} cores busy)` +
          (usage.cpu_system ? `; whole computer: mean ${mean('cpu_system')} %` : '')
        : 'not measured',
      color: 'bg-accent-500',
    },
    {
      name: 'GPU',
      value: mean('gpu'),
      text: mean('gpu') == null ? '–' : `${Math.round(mean('gpu')!)} %`,
      title: usage?.gpu
        ? `GPU: mean ${mean('gpu')} %, max ${max('gpu')} %` + (usage.gpu_memory_mb ? `, memory ${Math.round(mean('gpu_memory_mb')!)} MB` : '') + ` (${usage.gpu_source})`
        : 'GPU load: not available on this computer (Apple silicon, NVIDIA and AMD on Linux are measured)',
      color: 'bg-amber-400',
    },
    {
      name: 'RAM',
      value: ramShare,
      text: usage?.ram_process_mb ? `${Math.round(usage.ram_process_mb.mean).toLocaleString()} MB` : '–',
      title: usage?.ram_process_mb
        ? `memory of openNVE: mean ${Math.round(usage.ram_process_mb.mean)} MB, max ${Math.round(usage.ram_process_mb.max)} MB` +
          (usage.ram_system ? `; whole computer: ${mean('ram_system')} % of ${Math.round(usage.ram_total_mb / 1024)} GB in use` : '') +
          (usage.psutil === false ? ' (without psutil: on macOS the peak; pip install psutil for more)' : '')
        : usage?.psutil === false
          ? 'not measured: install psutil (pip install psutil) in the environment of NeuroFlow'
          : 'not measured',
      color: 'bg-emerald-400',
    },
  ]);
</script>

{#if usage}
  <div class={['grid gap-y-0.5', compact ? 'min-w-36' : 'min-w-44']}>
    {#each rows as row (row.name)}
      <div class="flex items-center gap-1.5 text-[11px]" title={row.title}>
        <span class="w-7 text-ink-500">{row.name}</span>
        <div class="h-1.5 flex-1 overflow-hidden rounded-full bg-ink-800">
          {#if row.value != null}<div class={['h-full rounded-full', row.color]} style={`width: ${Math.max(2, Math.min(100, row.value))}%`}></div>{/if}
        </div>
        <span class="w-14 text-right font-mono text-ink-300">{row.text}</span>
      </div>
    {/each}
  </div>
{:else}
  <span class="text-ink-500">–</span>
{/if}
