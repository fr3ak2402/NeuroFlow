<script lang="ts">
  import HelpLink from './help/HelpLink.svelte';
  import SystemInfo from './SystemInfo.svelte';
  import { FileJson, FileVideo, RefreshCw, TriangleAlert } from '@lucide/svelte';
  import type { Info, ProjectInfo } from './api';

  let { info, project, onreload }: { info: Info | null; project: ProjectInfo | null; onreload: () => void } = $props();

  const files = $derived(
    project
      ? ([
          ['cameras', 'Cameras', project.cameras],
          ['frames', 'Frame configurations', project.frames],
          ['agents', 'Agents', project.agents],
          ['workflows', 'Workflows', project.workflows],
        ] as const)
      : [],
  );

  const size = (bytes: number) => {
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    let value = bytes;
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
      value /= 1024;
      unit++;
    }
    return `${value.toFixed(unit ? 1 : 0)} ${units[unit]}`;
  };
</script>

<div class="h-full overflow-y-auto">
  <header class="flex items-center gap-4 border-b border-ink-800 px-6 py-4">
    <div>
      <h1 class="flex items-center gap-1.5 text-lg font-semibold tracking-tight">Project <HelpLink topic="project-and-settings" section="project" /></h1>
      <p class="font-mono text-sm text-ink-400">{project?.root ?? ''}</p>
    </div>
    <button class="btn-ghost ml-auto" onclick={onreload}><RefreshCw class="size-4" />Reload</button>
  </header>

  <div class="grid max-w-6xl gap-6 p-6 xl:grid-cols-2">
    <section class="card p-5">
      <div class="label mb-4">Configuration files</div>
      <div class="flex flex-col gap-3">
        {#each files as [key, title, names] (key)}
          <div class="flex items-start gap-3 rounded-lg border border-ink-700/70 bg-ink-900/60 p-3">
            <FileJson class="mt-0.5 size-4 shrink-0 text-accent-400" />
            <div class="min-w-0 flex-1">
              <div class="flex items-baseline justify-between gap-3">
                <span class="text-sm font-medium">{title}</span>
                <span class="truncate font-mono text-xs text-ink-400">{project?.files[key] ?? 'not found'}</span>
              </div>
              {#if project?.errors[key]}
                <p class="mt-1 flex items-center gap-1.5 text-xs text-rose-300">
                  <TriangleAlert class="size-3.5" />{project.errors[key]}
                </p>
              {:else if names.length}
                <div class="mt-2 flex flex-wrap gap-1.5">
                  {#each names as name}<span class="chip">{name}</span>{/each}
                </div>
              {:else}
                <p class="mt-1 text-xs text-ink-500">none</p>
              {/if}
            </div>
          </div>
        {/each}
      </div>
    </section>

    <section class="card p-5">
      <div class="label mb-4">Recordings</div>
      {#if project?.recordings.length}
        <div class="flex flex-col divide-y divide-ink-800">
          {#each project.recordings as file (file.path)}
            <div class="flex items-center gap-3 py-2">
              <FileVideo class="size-4 shrink-0 text-ink-400" />
              <span class="min-w-0 flex-1 truncate font-mono text-sm">{file.path}</span>
              <span class="text-xs tabular-nums text-ink-400">{size(file.size)}</span>
            </div>
          {/each}
        </div>
      {:else}
        <p class="text-sm text-ink-500">No .raw or .h5 files in the project folder.</p>
      {/if}
    </section>

    <section class="card p-5 xl:col-span-2">
      <div class="label mb-4">System</div>
      <dl class="grid grid-cols-2 gap-4 text-sm md:grid-cols-4">
        <div><dt class="text-ink-400">NeuroFlow</dt><dd class="font-mono">{info?.neuroflow ?? '–'}</dd></div>
        <div><dt class="text-ink-400">openNVE</dt><dd class="font-mono">{info?.opennve ?? '–'}</dd></div>
        <div><dt class="text-ink-400">Python</dt><dd class="font-mono">{info?.python ?? '–'}</dd></div>
        <div><dt class="text-ink-400">Platform</dt><dd class="truncate font-mono" title={info?.platform}>{info?.platform ?? '–'}</dd></div>
      </dl>
      <div class="mt-5 border-t border-ink-800 pt-4">
        <SystemInfo />
      </div>
    </section>
  </div>
</div>
