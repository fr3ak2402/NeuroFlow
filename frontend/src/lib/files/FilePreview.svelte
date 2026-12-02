<script lang="ts">
  import { Download, LoaderCircle, Network, Pencil, Play, SlidersHorizontal, Trash2, Workflow } from '@lucide/svelte';
  import { api, filesApi, rawUrl, type FileEntry } from '../api';
  import { fileIcon, fileKinds, humanSize, when } from './kinds';

  let { entry, onrename, ondelete, onopen }: {
    entry: FileEntry;
    onrename: (entry: FileEntry) => void;
    ondelete: (entries: FileEntry[]) => void;
    onopen: (path: string) => void;
  } = $props();

  let preview = $state<any | null>(null);
  let recording = $state<any | null>(null);
  let loading = $state(false);
  let problem = $state<string | null>(null);

  const Icon = $derived(fileIcon(entry));
  const style = $derived(fileKinds[entry.kind] ?? fileKinds.file);
  const configName = $derived(/(^|\/)(cameras|frames|agents)\.json$/.exec(entry.path)?.[2] ?? null);
  const isWorkflows = $derived(/(^|\/)workflows\.json$/.test(entry.path));

  $effect(() => {
    const path = entry.path;
    preview = null;
    recording = null;
    problem = null;
    loading = true;
    (async () => {
      try {
        const data = await filesApi.preview(path);
        if (path !== entry.path) return;
        preview = data;
        if (entry.kind === 'recording') {
          try {
            recording = await api.recordingInfo(path);
          } catch (error) {
            recording = { error: (error as Error).message };
          }
        }
      } catch (error) {
        problem = (error as Error).message;
      } finally {
        loading = false;
      }
    })();
  });

  const duration = (seconds: number | null | undefined) => {
    if (seconds == null) return '–';
    const m = Math.floor(seconds / 60);
    return m ? `${m}:${(seconds % 60).toFixed(1).padStart(4, '0')} min` : `${seconds.toFixed(1)} s`;
  };
</script>

<div class="flex h-full flex-col">
  <div class="flex items-start gap-3 border-b border-ink-800 px-5 py-4">
    <span class="flex size-9 shrink-0 items-center justify-center rounded-lg" style={`background:color-mix(in srgb, ${style.color} 16%, transparent); color:${style.color}`}>
      <Icon class="size-4.5" />
    </span>
    <div class="min-w-0 flex-1">
      <div class="font-medium break-all text-ink-50">{entry.name}</div>
      <div class="font-mono text-[11px] break-all text-ink-500">{entry.path || '.'}</div>
    </div>
  </div>

  <div class="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-5 py-4">
    <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
      <dt class="text-ink-400">Kind</dt><dd class="text-ink-200">{style.title}{entry.link ? ' (link)' : ''}</dd>
      <dt class="text-ink-400">Size</dt>
      <dd class="font-mono text-ink-200">{entry.kind === 'folder' ? (preview?.total != null ? humanSize(preview.total) : '…') : humanSize(entry.size)}{entry.kind === 'folder' && entry.items != null ? ` · ${entry.items} items` : ''}</dd>
      <dt class="text-ink-400">Modified</dt><dd class="text-ink-200">{when(entry.modified, true)}</dd>
    </dl>

    <div class="flex flex-wrap gap-2">
      {#if entry.kind === 'folder'}
        <button class="btn-ghost" onclick={() => onopen(entry.path)}>Open</button>
      {:else}
        <a class="btn-ghost" href={rawUrl(entry.path, true)} download><Download class="size-4" />Download</a>
      {/if}
      {#if entry.kind === 'recording'}
        <a class="btn-ghost" href={`#/live?recording=${encodeURIComponent(entry.path)}`}><Play class="size-4" />Live view</a>
      {/if}
      {#if entry.kind === 'model' || entry.kind === 'weights' || (entry.kind === 'file' && /\.h5$/i.test(entry.name))}
        <a class="btn-ghost" href={`#/networks?model=${encodeURIComponent(entry.path)}`}><Network class="size-4" />Network</a>
      {/if}
      {#if configName}
        <a class="btn-ghost" href="#/config"><SlidersHorizontal class="size-4" />Edit in Config</a>
      {/if}
      {#if isWorkflows}
        <a class="btn-ghost" href="#/workflows"><Workflow class="size-4" />Workflows</a>
      {/if}
      <button class="btn-ghost" onclick={() => onrename(entry)}><Pencil class="size-4" />Rename</button>
      <button class="btn-ghost text-rose-400 hover:text-rose-300" onclick={() => ondelete([entry])}><Trash2 class="size-4" />Delete</button>
    </div>

    {#if loading}
      <p class="flex items-center gap-2 text-sm text-ink-400"><LoaderCircle class="size-4 animate-spin" />Loading the preview…</p>
    {:else if problem}
      <p class="text-sm text-rose-400">{problem}</p>
    {:else if preview}
      {#if entry.kind === 'recording'}
        <div>
          <div class="label mb-1.5">Recording</div>
          {#if recording?.error}
            <p class="text-sm text-rose-400">{recording.error}</p>
          {:else if recording}
            <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
              <dt class="text-ink-400">Length</dt><dd class="font-mono text-ink-200">{duration(recording.duration_s)}</dd>
              <dt class="text-ink-400">Sensor</dt><dd class="font-mono text-ink-200">{recording.width ?? '?'} × {recording.height ?? '?'}</dd>
              <dt class="text-ink-400">Format</dt><dd class="text-ink-200">{recording.format ?? '–'}</dd>
              <dt class="text-ink-400">Seekable</dt><dd class="text-ink-200">{recording.seekable ? 'yes' : 'no'}</dd>
            </dl>
          {:else}
            <p class="flex items-center gap-2 text-xs text-ink-400"><LoaderCircle class="size-3.5 animate-spin" />Measuring the recording…</p>
          {/if}
        </div>
      {:else if preview.preview === 'table'}
        <div>
          <div class="label mb-1.5">{preview.total_rows.toLocaleString()} rows · {preview.columns.length} columns</div>
          <div class="max-h-[28rem] overflow-auto rounded-lg border border-ink-800">
            <table class="w-full font-mono text-[11px]">
              <thead class="sticky top-0 bg-ink-850">
                <tr>{#each preview.columns as column, index (index)}<th class="border-b border-ink-800 px-2 py-1 text-left font-medium whitespace-nowrap text-ink-300">{column}</th>{/each}</tr>
              </thead>
              <tbody>
                {#each preview.rows as row, index (index)}
                  <tr class="odd:bg-ink-900/40">{#each row as cell, column (column)}<td class="px-2 py-0.5 whitespace-nowrap text-ink-200">{cell}</td>{/each}</tr>
                {/each}
              </tbody>
            </table>
          </div>
          {#if preview.truncated}<p class="mt-1 text-[11px] text-ink-500">the first {preview.rows.length} rows</p>{/if}
        </div>
      {:else if preview.preview === 'json' || preview.preview === 'text'}
        <div>
          <pre class="max-h-[32rem] overflow-auto rounded-lg border border-ink-800 bg-ink-950 p-3 font-mono text-[11px] leading-relaxed text-ink-200">{preview.text}</pre>
          {#if preview.truncated}<p class="mt-1 text-[11px] text-ink-500">the first 256 KB</p>{/if}
        </div>
      {:else if entry.kind === 'image'}
        <img src={rawUrl(entry.path)} alt={entry.name} class="max-h-[28rem] rounded-lg border border-ink-800 object-contain" />
      {:else if entry.kind === 'video'}
        <!-- svelte-ignore a11y_media_has_caption -->
        <video src={rawUrl(entry.path)} controls class="max-h-[28rem] rounded-lg border border-ink-800"></video>
      {:else if entry.kind === 'model' || entry.kind === 'weights'}
        <p class="text-sm text-ink-400">Open <b>Network</b> to see its layers, weights and biases.</p>
      {:else if entry.kind !== 'folder'}
        <p class="text-sm text-ink-500">No preview for this kind of file.</p>
      {/if}
    {/if}
  </div>
</div>
