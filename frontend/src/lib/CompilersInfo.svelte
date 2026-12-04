<script lang="ts">
  // The compilers for Hailo and Kria models (settings → Compilers): installed or not, and where
  import { onMount } from 'svelte';
  import { Check, CircleAlert, Microchip, RefreshCw, X } from '@lucide/svelte';
  import { toolsApi, type CompileStatus } from './api';

  let status = $state<CompileStatus | null>(null);
  let loading = $state(false);
  let problem = $state<string | null>(null);

  const COMPILERS = {
    hailo: {
      title: 'Hailo Dataflow Compiler',
      chips: 'Hailo-8L, Hailo-8 (version 3.x) · Hailo-10H, Hailo-15 (version 5.x)',
      model: '.hef',
      variable: 'OPENNVE_HAILO_PYTHON',
      install: 'Download the wheel from the Hailo Developer Zone (free account) and install it into a Python of its own, for instance ~/hailo-dfc.',
    },
    vitis: {
      title: 'Vitis AI 3.5 (TensorFlow 2)',
      chips: 'DPU of Kria boards: KV260, KR260, K26 / K24',
      model: '.xmodel',
      variable: 'OPENNVE_VITIS_PYTHON',
      install: 'The vitis-ai-tensorflow2 environment of Vitis AI 3.5; /opt/vitis_ai/conda/envs/vitis-ai-tensorflow2 is found by itself.',
    },
  } as const;

  const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

  async function load() {
    loading = true;
    try {
      status = await toolsApi.compileStatus();
      problem = null;
    } catch (error) {
      problem = (error as Error).message;
    } finally {
      loading = false;
    }
  }

  onMount(load);
</script>

<div class="flex flex-col gap-5">
  <div class="flex items-start gap-3">
    <p class="text-sm text-ink-400">
      The compilers make models for Hailo and Kria boards (Models → Compile). They run on a Linux PC (x86_64), each in a Python of
      its own; the boards only need the openNVE plugin.
    </p>
    <button class="ml-auto rounded-md p-1 text-ink-400 transition hover:bg-ink-800 hover:text-ink-100" title="search again" aria-label="search again" onclick={load}>
      <RefreshCw class={['size-4', loading && 'animate-spin']} />
    </button>
  </div>
  {#if problem}<p class="text-sm text-rose-300">{problem}</p>{/if}
  {#if !status}
    <p class="text-sm text-ink-500">{loading ? 'Searching…' : ''}</p>
  {:else}
    {#if !status.available || !status.native}
      <div class="flex gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/5 px-4 py-3 text-sm leading-relaxed text-amber-200 light:text-amber-800">
        <CircleAlert class="mt-0.5 size-4 shrink-0 text-amber-400" />
        <span>{capital(status.reason ?? '')}.</span>
      </div>
    {/if}
    <div class="flex flex-col gap-2">
      {#each ['hailo', 'vitis'] as const as kind (kind)}
        {@const info = COMPILERS[kind]}
        {@const found = status[kind]}
        <div class={['rounded-xl border px-4 py-3', found?.python ? 'border-ink-700' : 'border-dashed border-ink-700']}>
          <div class="flex items-center gap-2">
            <Microchip class="size-4 text-accent-400" />
            <span class="font-medium">{info.title}</span>
            {#if found?.version}<span class="font-mono text-xs text-ink-400">{found.version}</span>{/if}
            {#if found?.python}
              <span class="chip ml-auto border-emerald-500/30 text-emerald-300 light:text-emerald-700"><Check class="size-3.5" />installed</span>
            {:else if found}
              <span class="chip ml-auto text-ink-400"><X class="size-3.5" />not found</span>
            {:else}
              <span class="chip ml-auto text-ink-500">not on this computer</span>
            {/if}
          </div>
          <p class="mt-1 text-xs leading-snug text-ink-400">{info.chips} · models <span class="font-mono">{info.model}</span></p>
          {#if found?.python}
            <p class="mt-1.5 truncate font-mono text-[11px] text-ink-500" title={found.python}>{found.python}</p>
          {:else if found}
            <p class="mt-1.5 text-xs leading-snug text-ink-400">
              {info.install} Give that Python in the form, or set <span class="font-mono">{info.variable}</span> before starting NeuroFlow.
            </p>
            {#if found.tried?.length}
              <p class="mt-1 text-[11px] text-ink-500">Searched: <span class="font-mono">{found.tried.join(', ')}</span></p>
            {/if}
          {/if}
        </div>
      {/each}
    </div>
  {/if}
</div>
