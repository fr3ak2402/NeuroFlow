<script lang="ts">
  import { Check, Copy, LoaderCircle, RefreshCw } from '@lucide/svelte';
  import { onMount } from 'svelte';
  import { api, type SystemSummary } from './api';

  // the computer NeuroFlow runs on (opennve.system_info()): processor, cores, RAM, GPUs, NPUs
  let { compact = false }: { compact?: boolean } = $props();

  let system = $state<SystemSummary | null>(null);
  let loading = $state(false);
  let copied = $state(false);

  async function load(refresh = false) {
    loading = true;
    try {
      system = await api.system(refresh, 15);
      // the search for GPUs and NPUs is still running: ask again
      if (!system.ready) setTimeout(() => load(), 1500);
    } catch (error) {
      system = { ready: true, error: (error as Error).message };
    } finally {
      loading = false;
    }
  }

  async function copy() {
    if (!system?.text) return;
    try {
      await navigator.clipboard.writeText(system.text);
      copied = true;
      setTimeout(() => (copied = false), 1500);
    } catch {
      /* no clipboard */
    }
  }

  onMount(() => {
    load();
  });
</script>

{#if !system || !system.ready}
  <p class="flex items-center gap-2 text-sm text-ink-400"><LoaderCircle class="size-4 animate-spin" />Looking for the processor, GPUs and NPUs…</p>
{:else if system.error}
  <p class="text-sm text-rose-400">{system.error}</p>
{:else}
  <div class="flex flex-col gap-3">
    <div class="flex items-start gap-2">
      <p class={['min-w-0 flex-1 font-mono text-ink-100', compact ? 'text-xs' : 'text-sm']}>{system.headline}</p>
      <button class="rounded p-1 text-ink-500 transition hover:bg-ink-800 hover:text-ink-200" title="Copy all (for instance for a bug report)" onclick={copy}>
        {#if copied}<Check class="size-3.5 text-emerald-400" />{:else}<Copy class="size-3.5" />{/if}
      </button>
      <button class="rounded p-1 text-ink-500 transition hover:bg-ink-800 hover:text-ink-200" title="Search again (after connecting a device)" onclick={() => load(true)}>
        <RefreshCw class={['size-3.5', loading ? 'animate-spin' : '']} />
      </button>
    </div>
    <dl class={['grid gap-x-6 gap-y-1.5', compact ? 'grid-cols-[auto_1fr] text-xs' : 'grid-cols-[auto_1fr] text-sm']}>
      {#each system.rows ?? [] as [label, value], index (index)}
        {@const first = index === 0 || system.rows![index - 1][0] !== label}
        <dt class="text-ink-400">{first ? label : ''}</dt>
        <dd class={['font-mono', value === 'none found' || value === 'not installed' ? 'text-ink-500' : 'text-ink-200']}>{value}</dd>
      {/each}
    </dl>
  </div>
{/if}
