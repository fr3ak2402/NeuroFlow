<script lang="ts">
  // The openNVE plugins: installed ones and the ones openNVE can install (settings → Plugins)
  import { onMount } from 'svelte';
  import { Check, Copy, ExternalLink, Puzzle, RefreshCw, TriangleAlert } from '@lucide/svelte';
  import { pluginsApi, type PluginInfo } from './api';

  let plugins = $state<PluginInfo[]>([]);
  let available = $state(true);
  let loading = $state(false);
  let problem = $state<string | null>(null);
  let copied = $state<string | null>(null);

  const installed = $derived(plugins.filter((p) => p.installed));
  const more = $derived(plugins.filter((p) => !p.installed));
  const platformNames: Record<string, string> = { linux: 'Linux', darwin: 'macOS', win32: 'Windows' };

  async function load() {
    loading = true;
    try {
      const data = await pluginsApi.list();
      available = data.available;
      plugins = data.plugins;
      problem = null;
    } catch (error) {
      problem = (error as Error).message;
    } finally {
      loading = false;
    }
  }

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      copied = text;
      setTimeout(() => (copied = null), 1500);
    } catch {
      /* no clipboard */
    }
  }

  onMount(load);
</script>

<div class="flex flex-col gap-5">
  <div class="flex items-start gap-3">
    <p class="text-sm text-ink-400">Plugins add hardware and model formats to openNVE; NeuroFlow uses them as well (backends in the agents, model files, steps).</p>
    <button class="ml-auto rounded-md p-1 text-ink-400 transition hover:bg-ink-800 hover:text-ink-100" title="search again" aria-label="search again" onclick={load}>
      <RefreshCw class={['size-4', loading && 'animate-spin']} />
    </button>
  </div>
  {#if problem}<p class="text-sm text-rose-300">{problem}</p>{/if}
  {#if !available}
    <p class="text-sm text-ink-400">This openNVE has no plugins yet (openNVE 1.2 or newer).</p>
  {:else}
    <section>
      <div class="label mb-2">Installed</div>
      {#if !installed.length}
        <p class="text-sm text-ink-500">{loading ? 'Searching…' : 'No plugin installed.'}</p>
      {/if}
      <div class="flex flex-col gap-2">
        {#each installed as plugin (plugin.name)}
          <div class={['rounded-xl border px-4 py-3', plugin.error ? 'border-amber-500/40 bg-amber-500/5' : 'border-ink-700']}>
            <div class="flex items-center gap-2">
              <Puzzle class="size-4 text-accent-400" />
              <span class="font-medium">{plugin.name}</span>
              {#if plugin.version}<span class="font-mono text-xs text-ink-400">{plugin.version}</span>{/if}
              {#if plugin.error}
                <span class="chip ml-auto border-amber-500/40 text-amber-300 light:text-amber-700"><TriangleAlert class="size-3.5" />cannot be loaded</span>
              {:else}
                <span class="chip ml-auto border-emerald-500/30 text-emerald-300 light:text-emerald-700"><Check class="size-3.5" />active</span>
              {/if}
            </div>
            <p class="mt-1 text-xs leading-snug text-ink-400">{plugin.description}</p>
            {#if plugin.error}<p class="mt-1 font-mono text-[11px] text-amber-300 light:text-amber-700">{plugin.error}</p>{/if}
            <div class="mt-2 flex flex-wrap gap-1.5 text-[11px]">
              {#if plugin.distribution}<span class="chip font-mono">{plugin.distribution}</span>{/if}
              {#each plugin.backends as backend (backend)}<span class="chip">backend {backend}</span>{/each}
              {#each plugin.suffixes as suffix (suffix)}<span class="chip font-mono">{suffix}</span>{/each}
              {#each plugin.commands as command (command)}<span class="chip font-mono">opennve {command}</span>{/each}
            </div>
          </div>
        {/each}
      </div>
    </section>

    {#if more.length}
      <section>
        <div class="label mb-2">Available</div>
        <div class="flex flex-col gap-2">
          {#each more as plugin (plugin.name)}
            <div class="rounded-xl border border-dashed border-ink-700 px-4 py-3">
              <div class="flex items-center gap-2">
                <Puzzle class="size-4 text-ink-500" />
                <span class="font-medium text-ink-200">{plugin.name}</span>
                <span class="text-xs text-ink-500">not installed</span>
                {#if plugin.repository}
                  <a class="ml-auto flex items-center gap-1 text-xs text-accent-400 hover:underline" href={plugin.repository} target="_blank" rel="noreferrer">repository<ExternalLink class="size-3" /></a>
                {/if}
              </div>
              <p class="mt-1 text-xs leading-snug text-ink-400">{plugin.description}</p>
              {#if !plugin.supported}
                <p class="mt-2 text-xs text-ink-500">Only on {plugin.platforms.map((p) => platformNames[p] ?? p).join(', ')} — not on this computer.</p>
              {:else if plugin.install}
                <div class="mt-2 flex items-center gap-2">
                  <code class="flex-1 truncate rounded-md bg-ink-900 px-2 py-1 font-mono text-[11px] text-ink-200">{plugin.install}</code>
                  <button class="rounded-md p-1 text-ink-400 hover:bg-ink-800 hover:text-ink-100" title="copy" aria-label="copy" onclick={() => copy(plugin.install!)}>
                    {#if copied === plugin.install}<Check class="size-3.5 text-emerald-400" />{:else}<Copy class="size-3.5" />{/if}
                  </button>
                </div>
                {#if plugin.notes}<p class="mt-1.5 text-[11px] leading-snug text-ink-500">{plugin.notes}</p>{/if}
              {/if}
            </div>
          {/each}
        </div>
        <p class="mt-2 text-[11px] text-ink-500">Install in a terminal with the Python of NeuroFlow, then restart NeuroFlow.</p>
      </section>
    {/if}
  {/if}
</div>
