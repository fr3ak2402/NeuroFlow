<script lang="ts">
  import SystemInfo from './SystemInfo.svelte';
  import { onMount } from 'svelte';
  import { Cpu, Info as InfoIcon, Microchip, Monitor, Moon, Palette, Puzzle, Sun, X } from '@lucide/svelte';
  import PluginsInfo from './PluginsInfo.svelte';
  import CompilersInfo from './CompilersInfo.svelte';
  import { api, type Info } from './api';
  import { setTheme, theme, type ThemeChoice } from './theme.svelte';

  let { info, onclose }: { info: Info | null; onclose: () => void } = $props();

  let path = $state('');
  // the menu on the left
  const sections = [
    { id: 'appearance', title: 'Appearance', icon: Palette },
    { id: 'about', title: 'About', icon: InfoIcon },
    { id: 'computer', title: 'Computer', icon: Cpu },
    { id: 'plugins', title: 'Plugins', icon: Puzzle },
    { id: 'compilers', title: 'Compilers', icon: Microchip },
  ] as const;
  let section = $state<(typeof sections)[number]['id']>('appearance');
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
  <div
    role="dialog"
    aria-modal="true"
    aria-labelledby="settings-title"
    class="card relative flex h-[min(36rem,calc(100vh-3rem))] w-full max-w-3xl overflow-hidden bg-ink-850 shadow-2xl shadow-black/30"
  >
    <!-- menu -->
    <nav class="flex w-48 shrink-0 flex-col gap-0.5 border-r border-ink-700/70 bg-ink-900/60 p-3">
      <h2 id="settings-title" class="px-2.5 pt-1 pb-3 text-base font-semibold">Settings</h2>
      {#each sections as item (item.id)}
        <button
          class={[
            'flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm transition',
            section === item.id ? 'bg-ink-700/70 font-medium text-ink-50' : 'text-ink-400 hover:bg-ink-800 hover:text-ink-100',
          ]}
          aria-current={section === item.id ? 'page' : undefined}
          onclick={() => (section = item.id)}
        >
          <item.icon class={['size-4', section === item.id ? 'text-accent-400' : '']} />{item.title}
        </button>
      {/each}
      <div class="mt-auto px-2.5 font-mono text-[11px] text-ink-500">NeuroFlow {info?.neuroflow ?? ''}</div>
    </nav>

    <div class="flex min-w-0 flex-1 flex-col">
      <header class="flex items-center px-6 pt-5 pb-3">
        <h3 class="text-sm font-semibold">{sections.find((item) => item.id === section)?.title}</h3>
        <button class="ml-auto rounded-md p-1 text-ink-400 transition hover:bg-ink-800 hover:text-ink-100" aria-label="Close" onclick={onclose}>
          <X class="size-4" />
        </button>
      </header>
      <div class="min-h-0 flex-1 overflow-y-auto px-6 pb-6">
        {#if section === 'appearance'}
          <p class="mb-4 text-sm text-ink-400">The look of NeuroFlow; stored for you, not for the project.</p>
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
        {:else if section === 'about'}
          <dl class="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
            <dt class="text-ink-400">NeuroFlow</dt><dd class="font-mono">{info?.neuroflow ?? '–'}</dd>
            <dt class="text-ink-400">openNVE</dt><dd class="font-mono">{info?.opennve ?? '–'}{#if info?.opennve_embedded}<span class="ml-1.5 font-sans text-ink-400">(embedded)</span>{/if}</dd>
            {#if info?.opennve_warning}<dd class="col-span-2 text-xs text-amber-400">{info.opennve_warning}</dd>{/if}
            <dt class="text-ink-400">Python</dt><dd class="font-mono">{info?.python ?? '–'}</dd>
            <dt class="text-ink-400">Platform</dt><dd class="truncate font-mono text-xs leading-5" title={info?.platform}>{info?.platform ?? '–'}</dd>
            <dt class="text-ink-400">Project</dt><dd class="truncate font-mono text-xs leading-5" title={info?.project.root}>{info?.project.root ?? '–'}</dd>
            <dt class="text-ink-400">Settings file</dt><dd class="truncate font-mono text-xs leading-5" title={path}>{path || '–'}</dd>
          </dl>
        {:else if section === 'plugins'}
          <PluginsInfo />
        {:else if section === 'compilers'}
          <CompilersInfo />
        {:else}
          <p class="mb-4 text-sm text-ink-400">The computer as openNVE sees it; the same as <span class="font-mono">opennve system</span>.</p>
          <SystemInfo />
        {/if}
      </div>
    </div>
  </div>
</div>
