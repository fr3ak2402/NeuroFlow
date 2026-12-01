<script lang="ts">
  import SystemInfo from './SystemInfo.svelte';
  import { onMount } from 'svelte';
  import { Monitor, Moon, Sun, X } from '@lucide/svelte';
  import { api, type Info } from './api';
  import { setTheme, theme, type ThemeChoice } from './theme.svelte';

  let { info, onclose }: { info: Info | null; onclose: () => void } = $props();

  let path = $state('');
  let problem = $state<string | null>(null);

  const choices: { id: ThemeChoice; title: string; hint: string; icon: typeof Sun }[] = [
    { id: 'light', title: 'Light', hint: 'Bright surfaces', icon: Sun },
    { id: 'dark', title: 'Dark', hint: 'For dim rooms and long sessions', icon: Moon },
    { id: 'system', title: 'System', hint: 'Follows the operating system', icon: Monitor },
  ];

  async function choose(choice: ThemeChoice) {
    try {
      await setTheme(choice);
      problem = null;
    } catch (error) {
      problem = `Not saved: ${(error as Error).message}`;
    }
  }

  onMount(() => {
    api.settings().then((data) => (path = data.path)).catch(() => {});
    const keys = (event: KeyboardEvent) => event.key === 'Escape' && onclose();
    window.addEventListener('keydown', keys);
    return () => window.removeEventListener('keydown', keys);
  });
</script>

<div class="fixed inset-0 z-50 flex items-center justify-center p-6">
  <button class="absolute inset-0 bg-ink-950/70 backdrop-blur-sm" aria-label="Close" onclick={onclose}></button>
  <div role="dialog" aria-modal="true" aria-labelledby="settings-title" class="card relative w-full max-w-xl bg-ink-850 shadow-2xl shadow-black/30">
    <header class="flex items-center border-b border-ink-700/70 px-6 py-4">
      <h2 id="settings-title" class="text-base font-semibold">Settings</h2>
      <button class="ml-auto rounded-md p-1 text-ink-400 transition hover:bg-ink-800 hover:text-ink-100" aria-label="Close" onclick={onclose}>
        <X class="size-4" />
      </button>
    </header>

    <section class="px-6 py-5">
      <div class="label mb-3">Appearance</div>
      <div class="grid grid-cols-3 gap-3">
        {#each choices as choice (choice.id)}
          <button
            class={[
              'group flex flex-col gap-3 rounded-xl border p-3 text-left transition',
              theme.choice === choice.id
                ? 'border-accent-500 bg-accent-500/10 ring-2 ring-accent-500/25'
                : 'border-ink-700 hover:border-ink-600 hover:bg-ink-800/60',
            ]}
            aria-pressed={theme.choice === choice.id}
            onclick={() => choose(choice.id)}
          >
            <!-- a small picture of the theme -->
            <div class="flex h-16 overflow-hidden rounded-lg ring-1 ring-black/10">
              {#if choice.id === 'system'}
                <div class="flex w-1/2 gap-1 bg-[#f6f7fa] p-1.5"><div class="w-2 rounded bg-[#d9dee7]"></div><div class="flex-1 rounded bg-white"></div></div>
                <div class="flex w-1/2 gap-1 bg-[#0b0d12] p-1.5"><div class="w-2 rounded bg-[#1d2230]"></div><div class="flex-1 rounded bg-[#151922]"></div></div>
              {:else}
                {@const light = choice.id === 'light'}
                <div class={['flex w-full gap-1.5 p-1.5', light ? 'bg-[#f6f7fa]' : 'bg-[#0b0d12]']}>
                  <div class={['w-3 rounded', light ? 'bg-[#d9dee7]' : 'bg-[#1d2230]']}></div>
                  <div class={['flex flex-1 flex-col gap-1 rounded p-1.5', light ? 'bg-white' : 'bg-[#151922]']}>
                    <div class={['h-1.5 w-2/3 rounded', light ? 'bg-[#c3cad6]' : 'bg-[#3b4358]']}></div>
                    <div class="h-1.5 w-1/3 rounded bg-[#818cf8]"></div>
                  </div>
                </div>
              {/if}
            </div>
            <div class="flex items-center gap-2">
              <choice.icon class={['size-4', theme.choice === choice.id ? 'text-accent-400' : 'text-ink-400']} />
              <span class="text-sm font-medium">{choice.title}</span>
            </div>
            <span class="-mt-2 text-[11px] leading-snug text-ink-400">{choice.hint}</span>
          </button>
        {/each}
      </div>
      {#if problem}<p class="mt-3 text-xs text-rose-300">{problem}</p>{/if}
    </section>

    <section class="border-t border-ink-700/70 px-6 py-5">
      <div class="label mb-3">About</div>
      <dl class="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1.5 text-sm">
        <dt class="text-ink-400">NeuroFlow</dt><dd class="font-mono">{info?.neuroflow ?? '–'}</dd>
        <dt class="text-ink-400">openNVE</dt><dd class="font-mono">{info?.opennve ?? '–'}</dd>
        <dt class="text-ink-400">Project</dt><dd class="truncate font-mono text-xs leading-5" title={info?.project.root}>{info?.project.root ?? '–'}</dd>
        <dt class="text-ink-400">Settings file</dt><dd class="truncate font-mono text-xs leading-5" title={path}>{path || '–'}</dd>
      </dl>
      <div class="mt-4 border-t border-ink-800 pt-4">
        <div class="label mb-2">Computer</div>
        <SystemInfo compact />
      </div>
    </section>
  </div>
</div>
