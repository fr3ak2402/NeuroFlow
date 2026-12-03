<script lang="ts">
  import { onMount } from 'svelte';
  import { Activity, ChartColumn, CircleHelp, Cpu, FolderOpen, FolderTree, Network, Settings, SlidersHorizontal, Workflow } from '@lucide/svelte';
  import { api, type Info, type ProjectInfo } from './lib/api';
  import LivePage from './lib/live/LivePage.svelte';
  import WorkflowsPage from './lib/workflows/WorkflowsPage.svelte';
  import ProjectPage from './lib/ProjectPage.svelte';
  import ConfigPage from './lib/config/ConfigPage.svelte';
  import ModelsPage from './lib/tools/ModelsPage.svelte';
  import NetworksPage from './lib/networks/NetworksPage.svelte';
  import ComparePage from './lib/benchmarks/ComparePage.svelte';
  import FilesPage from './lib/files/FilesPage.svelte';
  import SettingsDialog from './lib/SettingsDialog.svelte';
  import HelpPage from './lib/help/HelpPage.svelte';
  import { initTheme } from './lib/theme.svelte';

  type Page = 'live' | 'workflows' | 'config' | 'models' | 'compare' | 'networks' | 'files' | 'project' | 'help';
  const pages: { id: Page; title: string; short: string; icon: typeof Activity }[] = [
    { id: 'live', title: 'Live view', short: 'Live', icon: Activity },
    { id: 'workflows', title: 'Workflows', short: 'Workflows', icon: Workflow },
    { id: 'config', title: 'Agents, frames and cameras', short: 'Config', icon: SlidersHorizontal },
    { id: 'models', title: 'Quantize, transfer, benchmark and evaluate models', short: 'Models', icon: Cpu },
    { id: 'compare', title: 'Compare saved benchmarks: computers, devices, settings', short: 'Compare', icon: ChartColumn },
    { id: 'networks', title: 'Layers, weights and biases of a model', short: 'Networks', icon: Network },
    { id: 'files', title: 'Recordings, configuration, models and outputs: browse and upload', short: 'Files', icon: FolderTree },
    { id: 'project', title: 'Project', short: 'Project', icon: FolderOpen },
  ];

  const fromHash = (): Page => {
    const page = location.hash.replace('#/', '').split('?')[0].split('/')[0] as Page;
    return pages.some((p) => p.id === page) || page === 'help' ? page : 'live';
  };

  let page = $state<Page>(fromHash());
  let info = $state<Info | null>(null);
  let project = $state<ProjectInfo | null>(null);
  let problem = $state<string | null>(null);
  let settingsOpen = $state(false);

  async function reload() {
    try {
      [info, project] = await Promise.all([api.info(), api.project()]);
      problem = null;
    } catch (error) {
      problem = `The NeuroFlow server does not answer: ${(error as Error).message}`;
    }
  }

  onMount(() => {
    initTheme();
    reload();
    const onHash = () => (page = fromHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  });
</script>

<div class="flex h-full">
  <!-- navigation rail -->
  <nav class="flex w-[76px] shrink-0 flex-col items-center border-r border-ink-800 bg-ink-950/60 py-4">
    <img src="/favicon.svg" alt="NeuroFlow" title={`NeuroFlow ${info?.neuroflow ?? ''} · openNVE ${info?.opennve ?? ''}`} class="mb-6 size-9" />
    <div class="flex flex-col gap-1.5">
      {#each pages as item (item.id)}
        <a
          href={`#/${item.id}`}
          title={item.title}
          class={[
            'flex w-16 flex-col items-center gap-1 rounded-xl px-1 py-2 text-[10px] font-medium transition',
            page === item.id
              ? 'bg-ink-800 text-ink-50 shadow-inner shadow-black/10'
              : 'text-ink-400 hover:bg-ink-800/60 hover:text-ink-100',
          ]}
        >
          <item.icon class={['size-5', page === item.id ? 'text-accent-400' : '']} />
          {item.short}
        </a>
      {/each}
    </div>
    <a
      href="#/help"
      title="Help: how to use NeuroFlow"
      class={[
        'mt-auto flex w-16 flex-col items-center gap-1 rounded-xl px-1 py-2 text-[10px] font-medium transition',
        page === 'help' ? 'bg-ink-800 text-ink-50 shadow-inner shadow-black/10' : 'text-ink-400 hover:bg-ink-800/60 hover:text-ink-100',
      ]}
    >
      <CircleHelp class={['size-5', page === 'help' ? 'text-accent-400' : '']} />Help
    </a>
    <button
      class="mt-1.5 mb-4 flex w-16 flex-col items-center gap-1 rounded-xl px-1 py-2 text-[10px] font-medium text-ink-400 transition hover:bg-ink-800/60 hover:text-ink-100"
      title="Settings"
      onclick={() => (settingsOpen = true)}
    >
      <Settings class="size-5" />Settings
    </button>
    <div class="flex w-full flex-col items-center gap-0.5 px-1 text-center" title={project?.root}>
      <span class="label text-[9px]">Project</span>
      <span class="w-full truncate text-[11px] text-ink-200">{project?.name ?? '…'}</span>
    </div>
  </nav>

  <!-- page -->
  <main class="relative min-w-0 flex-1">
    {#if problem}
      <div class="absolute inset-x-6 top-6 z-50 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
        {problem}
      </div>
    {/if}
    {#key page}
      <svelte:boundary>
        {#if page === 'live'}
          <LivePage {project} />
        {:else if page === 'workflows'}
          <WorkflowsPage {project} onsaved={reload} />
        {:else if page === 'config'}
          <ConfigPage {project} onsaved={reload} />
        {:else if page === 'models'}
          <ModelsPage {project} onsaved={reload} />
        {:else if page === 'compare'}
          <ComparePage />
        {:else if page === 'networks'}
          <NetworksPage {project} />
        {:else if page === 'files'}
          <FilesPage onchanged={reload} />
        {:else if page === 'help'}
          <HelpPage />
        {:else}
          <ProjectPage {info} {project} onreload={reload} />
        {/if}
        {#snippet failed(error, reset)}
          <div class="mx-auto mt-16 max-w-xl rounded-xl border border-rose-500/40 bg-rose-500/10 px-5 py-4 text-sm text-rose-200 light:text-rose-800">
            <p class="font-medium">This page failed to open.</p>
            <p class="mt-1 font-mono text-xs break-all">{(error as Error)?.message ?? String(error)}</p>
            <button class="btn-ghost mt-3" onclick={reset}>Try again</button>
          </div>
        {/snippet}
      </svelte:boundary>
    {/key}
  </main>
</div>

{#if settingsOpen}
  <SettingsDialog {info} onclose={() => (settingsOpen = false)} />
{/if}
