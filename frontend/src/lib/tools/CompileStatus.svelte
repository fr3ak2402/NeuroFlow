<script lang="ts">
  import { CircleAlert, CircleCheck, CircleX, LoaderCircle, RefreshCw } from '@lucide/svelte';
  import { onMount } from 'svelte';
  import { toolsApi, type CompileStatus } from '../api';

  // blocked: compiling is not possible here (not Linux x86_64, or an openNVE without compile)
  let { target, blocked = $bindable(false) }: { target: string; blocked?: boolean } = $props();

  let status = $state<CompileStatus | null>(null);
  let loading = $state(false);
  let problem = $state<string | null>(null);

  const kind = $derived(target === 'kria' ? 'vitis' : 'hailo');

  async function load() {
    loading = true;
    problem = null;
    try {
      status = await toolsApi.compileStatus();
      blocked = !status.available || !status.native;
    } catch (error) {
      problem = (error as Error).message;
    } finally {
      loading = false;
    }
  }

  onMount(load);
</script>

{#if loading && !status}
  <p class="flex items-center gap-2 text-xs text-ink-500"><LoaderCircle class="size-3.5 animate-spin" />Looking for the compilers …</p>
{:else if problem}
  <p class="text-xs text-rose-400">{problem}</p>
{:else if status && (!status.available || !status.native)}
  <div class="flex gap-2.5 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs leading-relaxed text-amber-200">
    <CircleAlert class="mt-0.5 size-4 shrink-0 text-amber-400" />
    <div>
      {(status.reason ?? '').charAt(0).toUpperCase() + (status.reason ?? '').slice(1)}.
      {#if status.available}
        Run NeuroFlow there, or copy the command line below to it.
      {/if}
    </div>
  </div>
{:else if status}
  <div class="flex flex-col gap-1.5 rounded-lg border border-ink-700/70 bg-ink-900/60 p-3 text-xs">
    <div class="flex items-center justify-between">
      <span class="label">Compilers on this computer</span>
      <button class="rounded p-1 text-ink-500 transition hover:bg-ink-800 hover:text-ink-200" title="Search again" onclick={load}>
        <RefreshCw class={['size-3.5', loading ? 'animate-spin' : '']} />
      </button>
    </div>
    {#each ['hailo', 'vitis'] as const as name (name)}
      {@const found = status[name]}
      {#if found}
        <div class={['flex items-start gap-2', name === kind ? '' : 'opacity-60']}>
          {#if found.python}
            <CircleCheck class="mt-0.5 size-3.5 shrink-0 text-emerald-400" />
            <div class="min-w-0">
              <div class="text-ink-200">{found.name} {found.version}</div>
              <div class="truncate font-mono text-[10px] text-ink-500" title={found.python}>{found.python}</div>
            </div>
          {:else}
            <CircleX class={['mt-0.5 size-3.5 shrink-0', name === kind ? 'text-rose-400' : 'text-ink-500']} />
            <div class="min-w-0">
              <div class="text-ink-200">{found.name}: not found</div>
              {#if name === kind}
                <div class="text-[11px] text-ink-500">
                  Install it in a Python of its own and enter that Python below
                  ({name === 'hailo' ? 'OPENNVE_HAILO_PYTHON' : 'OPENNVE_VITIS_PYTHON'} works too).
                </div>
              {/if}
            </div>
          {/if}
        </div>
      {/if}
    {/each}
  </div>
{/if}
