<script lang="ts">
  import { onMount } from 'svelte';
  import {
    ChevronRight,
    CircleAlert,
    CircleCheck,
    Download,
    Eye,
    EyeOff,
    FolderInput,
    FolderOpen,
    FolderPlus,
    HardDrive,
    LoaderCircle,
    Pencil,
    RefreshCw,
    RotateCcw,
    Search,
    Trash2,
    Upload,
    X,
  } from '@lucide/svelte';
  import { filesApi, rawUrl, uploadFile, type FileEntry, type TrashEntry } from '../api';
  import HelpLink from '../help/HelpLink.svelte';
  import FilePreview from './FilePreview.svelte';
  import { fileIcon, fileKinds, humanSize, when } from './kinds';

  let { onchanged }: { onchanged?: () => void } = $props();

  let folder = $state(new URLSearchParams(location.hash.split('?')[1] ?? '').get('path') ?? '');
  let entries = $state<FileEntry[]>([]);
  let places = $state<{ path: string; title: string }[]>([]);
  let hidden = $state(false);
  let query = $state('');
  let searching = $state(false);
  let loading = $state(false);
  let problem = $state<string | null>(null);
  let selected = $state<Set<string>>(new Set());
  let focused = $state<FileEntry | null>(null);
  let view = $state<'files' | 'trash'>('files');
  let trash = $state<TrashEntry[]>([]);
  let dragging = $state(0);
  let sort = $state<{ key: 'name' | 'size' | 'modified' | 'kind'; up: boolean }>({ key: 'name', up: true });

  // dialogs (no window.prompt / confirm: they do not work in every window)
  let dialog = $state<
    | { kind: 'rename'; entry: FileEntry; value: string; error?: string }
    | { kind: 'folder'; value: string; error?: string }
    | { kind: 'delete'; entries: FileEntry[]; error?: string }
    | { kind: 'move'; entries: FileEntry[]; value: string; error?: string }
    | { kind: 'empty' }
    | null
  >(null);

  // uploads
  interface UploadItem {
    id: number;
    file: File;
    folder: string;
    name: string;
    progress: number;
    state: 'waiting' | 'uploading' | 'done' | 'failed' | 'exists' | 'cancelled';
    error?: string;
    abort?: () => void;
  }
  let uploads = $state<UploadItem[]>([]);
  let nextId = 0;
  const active = $derived(uploads.filter((u) => u.state === 'uploading' || u.state === 'waiting').length);

  const crumbs = $derived(folder ? folder.split('/').map((part, i, all) => ({ name: part, path: all.slice(0, i + 1).join('/') })) : []);
  const sorted = $derived.by(() => {
    const list = [...entries];
    const direction = sort.up ? 1 : -1;
    list.sort((a, b) => {
      if (!query && (a.kind === 'folder') !== (b.kind === 'folder')) return a.kind === 'folder' ? -1 : 1;
      const x = a[sort.key] ?? (sort.key === 'size' ? -1 : '');
      const y = b[sort.key] ?? (sort.key === 'size' ? -1 : '');
      return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true })) * direction;
    });
    return list;
  });
  const chosen = $derived(entries.filter((e) => selected.has(e.path)));
  const totalSize = $derived(entries.reduce((sum, e) => sum + (e.size ?? 0), 0));

  // #/files?path=data
  function fromHash() {
    return new URLSearchParams(location.hash.split('?')[1] ?? '').get('path') ?? '';
  }

  async function load(path = folder) {
    loading = true;
    problem = null;
    try {
      const answer = await filesApi.list(path, hidden, query.trim());
      entries = answer.entries;
      places = answer.places;
      folder = query.trim() ? folder : answer.path;
      selected = new Set([...selected].filter((p) => entries.some((e) => e.path === p)));
      if (focused && !entries.some((e) => e.path === focused!.path)) focused = null;
    } catch (error) {
      problem = (error as Error).message;
    } finally {
      loading = false;
    }
  }

  function open(path: string) {
    view = 'files';
    query = '';
    focused = null;
    selected = new Set();
    folder = path;
    history.replaceState(null, '', `#/files${path ? `?path=${encodeURIComponent(path)}` : ''}`);
    load(path);
  }

  async function loadTrash() {
    try {
      trash = await filesApi.trash();
    } catch (error) {
      problem = (error as Error).message;
    }
  }

  function click(entry: FileEntry, event: MouseEvent) {
    if (event.metaKey || event.ctrlKey) {
      toggle(entry.path);
      return;
    }
    focused = entry;
  }

  function toggle(path: string) {
    const next = new Set(selected);
    if (next.has(path)) next.delete(path);
    else next.add(path);
    selected = next;
  }

  function toggleAll() {
    selected = selected.size === entries.length ? new Set() : new Set(entries.map((e) => e.path));
  }

  function setSort(key: typeof sort.key) {
    sort = { key, up: sort.key === key ? !sort.up : key === 'name' || key === 'kind' };
  }

  // ------------------------------------------------------------------ changes

  async function confirm() {
    if (!dialog) return;
    try {
      if (dialog.kind === 'rename') {
        const entry = await filesApi.rename(dialog.entry.path, dialog.value);
        if (focused?.path === dialog.entry.path) focused = entry;
      } else if (dialog.kind === 'folder') {
        await filesApi.mkdir(folder, dialog.value);
      } else if (dialog.kind === 'delete') {
        await filesApi.remove(dialog.entries.map((e) => e.path));
        if (focused && dialog.entries.some((e) => e.path === focused!.path)) focused = null;
        selected = new Set();
      } else if (dialog.kind === 'move') {
        await filesApi.move(dialog.entries.map((e) => e.path), dialog.value.replace(/^\/+|\/+$/g, ''));
        selected = new Set();
        focused = null;
      } else if (dialog.kind === 'empty') {
        await filesApi.empty();
        await loadTrash();
      }
      dialog = null;
      await load();
      onchanged?.();
    } catch (error) {
      if (dialog) dialog = { ...dialog, error: (error as Error).message } as typeof dialog;
    }
  }

  async function restore(item: TrashEntry) {
    try {
      await filesApi.restore([item.id]);
      await loadTrash();
      onchanged?.();
    } catch (error) {
      problem = (error as Error).message;
    }
  }

  // ------------------------------------------------------------------ uploads

  function enqueue(items: { file: File; name: string }[]) {
    for (const item of items) {
      uploads = [...uploads, { id: nextId++, file: item.file, folder, name: item.name, progress: 0, state: 'waiting' }];
    }
    pump();
  }

  function pump() {
    const running = uploads.filter((u) => u.state === 'uploading').length;
    const waiting = uploads.filter((u) => u.state === 'waiting');
    for (const item of waiting.slice(0, Math.max(0, 2 - running))) start(item.id, false);
  }

  function update(id: number, change: Partial<UploadItem>) {
    uploads = uploads.map((u) => (u.id === id ? { ...u, ...change } : u));
  }

  function start(id: number, overwrite: boolean) {
    const item = uploads.find((u) => u.id === id);
    if (!item) return;
    const upload = uploadFile(item.file, item.folder, item.name, overwrite, (fraction) => update(id, { progress: fraction }));
    update(id, { state: 'uploading', progress: 0, error: undefined, abort: upload.abort });
    upload.done
      .then(() => {
        update(id, { state: 'done', progress: 1 });
        if (item.folder === folder || folder.startsWith(item.folder)) load();
        onchanged?.();
      })
      .catch((error: Error & { status?: number }) => {
        update(id, { state: error.status === 409 ? 'exists' : error.status === 0 ? 'cancelled' : 'failed', error: error.message });
      })
      .finally(pump);
  }

  function choose(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const files = [...(input.files ?? [])];
    enqueue(files.map((file) => ({ file, name: (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name })));
    input.value = '';
  }

  // dropped files and folders (folders with their content)
  async function walk(entry: any, prefix = ''): Promise<{ file: File; name: string }[]> {
    if (entry.isFile) {
      const file: File = await new Promise((resolve, reject) => entry.file(resolve, reject));
      return [{ file, name: prefix + file.name }];
    }
    if (entry.isDirectory) {
      const reader = entry.createReader();
      const children: any[] = [];
      for (;;) {
        const batch: any[] = await new Promise((resolve, reject) => reader.readEntries(resolve, reject));
        if (!batch.length) break;
        children.push(...batch);
      }
      const result = [];
      for (const child of children) result.push(...(await walk(child, `${prefix}${entry.name}/`)));
      return result;
    }
    return [];
  }

  async function drop(event: DragEvent) {
    event.preventDefault();
    dragging = 0;
    if (view !== 'files' || query) return;
    const items = [...(event.dataTransfer?.items ?? [])];
    const entriesDropped = items.map((item) => (item as any).webkitGetAsEntry?.()).filter(Boolean);
    if (entriesDropped.length) {
      const all = [];
      for (const entry of entriesDropped) all.push(...(await walk(entry)));
      enqueue(all);
    } else enqueue([...(event.dataTransfer?.files ?? [])].map((file) => ({ file, name: file.name })));
  }

  const hasFiles = (event: DragEvent) => [...(event.dataTransfer?.types ?? [])].includes('Files');

  // search after a pause
  $effect(() => {
    const value = query.trim();
    void hidden;
    const timer = setTimeout(() => {
      searching = !!value;
      load();
    }, value ? 300 : 0);
    return () => clearTimeout(timer);
  });

  onMount(() => {
    const onhash = () => {
      if (location.hash.startsWith('#/files')) {
        const path = fromHash();
        if (path !== folder) open(path);
      }
    };
    window.addEventListener('hashchange', onhash);
    return () => window.removeEventListener('hashchange', onhash);
  });
</script>

<div class="flex h-full flex-col">
  <header class="flex items-center gap-4 border-b border-ink-800 px-6 py-4">
    <div>
      <h1 class="flex items-center gap-1.5 text-lg font-semibold tracking-tight">Files <HelpLink topic="files" /></h1>
      <p class="text-sm text-ink-400">Recordings, configuration, models and outputs of the project.</p>
    </div>
    <div class="ml-auto flex items-center gap-2">
      <label class="btn-ghost cursor-pointer" title="Upload a folder with its content">
        <FolderInput class="size-4" />Upload folder
        <input type="file" class="hidden" multiple webkitdirectory onchange={choose} />
      </label>
      <label class="btn-primary cursor-pointer">
        <Upload class="size-4" />Upload files
        <input type="file" class="hidden" multiple onchange={choose} />
      </label>
    </div>
  </header>

  <div class="flex min-h-0 flex-1">
    <!-- places -->
    <nav class="flex w-56 shrink-0 flex-col gap-0.5 border-r border-ink-800 p-3">
      <button
        class={['flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm transition', view === 'files' && !folder && !query ? 'bg-ink-800 text-ink-50' : 'text-ink-300 hover:bg-ink-800/50']}
        onclick={() => open('')}
      >
        <HardDrive class="size-4 text-ink-400" />Project folder
      </button>
      {#each places as place (place.path)}
        <button
          class={['flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm transition', view === 'files' && folder === place.path && !query ? 'bg-ink-800 text-ink-50' : 'text-ink-300 hover:bg-ink-800/50']}
          onclick={() => open(place.path)}
        >
          <FolderOpen class="size-4 text-ink-400" />
          <span class="min-w-0"><span class="block truncate">{place.title}</span><span class="block truncate font-mono text-[10px] text-ink-500">{place.path}</span></span>
        </button>
      {/each}
      <button
        class={['mt-auto flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm transition', view === 'trash' ? 'bg-ink-800 text-ink-50' : 'text-ink-300 hover:bg-ink-800/50']}
        onclick={() => {
          view = 'trash';
          focused = null;
          loadTrash();
        }}
      >
        <Trash2 class="size-4 text-ink-400" />Trash
      </button>
    </nav>

    <!-- the folder -->
    <section
      class="relative flex min-w-0 flex-1 flex-col"
      aria-label="Files"
      ondragenter={(event) => hasFiles(event) && dragging++}
      ondragleave={(event) => hasFiles(event) && dragging--}
      ondragover={(event) => hasFiles(event) && event.preventDefault()}
      ondrop={drop}
    >
      {#if view === 'files'}
        <div class="flex items-center gap-2 border-b border-ink-800 px-4 py-2">
          <div class="flex min-w-0 flex-1 items-center gap-0.5 text-sm">
            <button class="rounded px-1.5 py-0.5 text-ink-300 hover:bg-ink-800 hover:text-ink-50" onclick={() => open('')}>project</button>
            {#each crumbs as crumb (crumb.path)}
              <ChevronRight class="size-3.5 shrink-0 text-ink-600" />
              <button class="truncate rounded px-1.5 py-0.5 text-ink-300 hover:bg-ink-800 hover:text-ink-50" onclick={() => open(crumb.path)}>{crumb.name}</button>
            {/each}
          </div>
          <label class="relative w-56">
            <Search class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-ink-500" />
            <input class="field w-full py-1 pl-8 text-sm" placeholder="Search the project" bind:value={query} />
          </label>
          <button class="rounded-md p-1.5 text-ink-400 hover:bg-ink-800 hover:text-ink-100" title={hidden ? 'Hide hidden files' : 'Show hidden files (.neuroflow, …)'} onclick={() => (hidden = !hidden)}>
            {#if hidden}<EyeOff class="size-4" />{:else}<Eye class="size-4" />{/if}
          </button>
          <button class="rounded-md p-1.5 text-ink-400 hover:bg-ink-800 hover:text-ink-100" title="New folder" onclick={() => (dialog = { kind: 'folder', value: '' })}>
            <FolderPlus class="size-4" />
          </button>
          <button class="rounded-md p-1.5 text-ink-400 hover:bg-ink-800 hover:text-ink-100" title="Reload" onclick={() => load()}>
            <RefreshCw class={['size-4', loading ? 'animate-spin' : '']} />
          </button>
        </div>

        {#if chosen.length}
          <div class="flex items-center gap-2 border-b border-ink-800 bg-accent-500/5 px-4 py-1.5 text-sm">
            <span class="text-ink-200">{chosen.length} selected</span>
            <span class="text-xs text-ink-500">{humanSize(chosen.reduce((s, e) => s + (e.size ?? 0), 0))}</span>
            <div class="ml-auto flex gap-1.5">
              {#if chosen.length === 1 && chosen[0].kind !== 'folder'}
                <a class="btn-ghost py-1 text-xs" href={rawUrl(chosen[0].path, true)} download><Download class="size-3.5" />Download</a>
              {/if}
              {#if chosen.length === 1}
                <button class="btn-ghost py-1 text-xs" onclick={() => (dialog = { kind: 'rename', entry: chosen[0], value: chosen[0].name })}><Pencil class="size-3.5" />Rename</button>
              {/if}
              <button class="btn-ghost py-1 text-xs" onclick={() => (dialog = { kind: 'move', entries: chosen, value: folder })}><FolderInput class="size-3.5" />Move</button>
              <button class="btn-ghost py-1 text-xs text-rose-400" onclick={() => (dialog = { kind: 'delete', entries: chosen })}><Trash2 class="size-3.5" />Delete</button>
              <button class="rounded p-1 text-ink-500 hover:text-ink-200" title="Clear the selection" onclick={() => (selected = new Set())}><X class="size-4" /></button>
            </div>
          </div>
        {/if}

        <div class="min-h-0 flex-1 overflow-y-auto">
          {#if problem}
            <p class="m-4 flex items-center gap-2 text-sm text-rose-400"><CircleAlert class="size-4" />{problem}</p>
          {/if}
          <table class="w-full text-sm">
            <thead class="sticky top-0 z-10 bg-ink-950/95 backdrop-blur">
              <tr class="text-left text-[11px] uppercase tracking-wider text-ink-500">
                <th class="w-10 py-2 pl-4">
                  <input type="checkbox" class="accent-[var(--color-accent-500)]" checked={entries.length > 0 && selected.size === entries.length} onchange={toggleAll} aria-label="Select all" />
                </th>
                {#each [['name', 'Name'], ['kind', 'Kind'], ['size', 'Size'], ['modified', 'Modified']] as [key, title] (key)}
                  <th class={['py-2 font-medium', key === 'size' ? 'pr-6 text-right' : 'pr-4']}>
                    <button class="uppercase hover:text-ink-200" onclick={() => setSort(key as typeof sort.key)}>
                      {title}{sort.key === key ? (sort.up ? ' ↑' : ' ↓') : ''}
                    </button>
                  </th>
                {/each}
              </tr>
            </thead>
            <tbody>
              {#each sorted as entry (entry.path)}
                {@const Icon = fileIcon(entry)}
                {@const style = fileKinds[entry.kind] ?? fileKinds.file}
                <tr
                  class={[
                    'cursor-pointer border-t border-ink-800/70 transition',
                    focused?.path === entry.path ? 'bg-ink-800' : selected.has(entry.path) ? 'bg-accent-500/10' : 'hover:bg-ink-800/40',
                    entry.hidden ? 'opacity-60' : '',
                  ]}
                  onclick={(event) => click(entry, event)}
                  ondblclick={() => entry.kind === 'folder' && open(entry.path)}
                >
                  <td class="py-1.5 pl-4" onclick={(event) => event.stopPropagation()}>
                    <input type="checkbox" class="accent-[var(--color-accent-500)]" checked={selected.has(entry.path)} onchange={() => toggle(entry.path)} aria-label={`Select ${entry.name}`} />
                  </td>
                  <td class="py-1.5 pr-4">
                    <div class="flex min-w-0 items-center gap-2.5">
                      <Icon class="size-4 shrink-0" style={`color:${style.color}`} />
                      {#if entry.kind === 'folder'}
                        <button class="truncate text-left text-ink-100 hover:underline" onclick={(event) => { event.stopPropagation(); open(entry.path); }}>{entry.name}</button>
                      {:else}
                        <span class="truncate text-ink-100">{entry.name}</span>
                      {/if}
                      {#if query}<span class="truncate font-mono text-[10px] text-ink-500">{entry.path.split('/').slice(0, -1).join('/')}</span>{/if}
                    </div>
                  </td>
                  <td class="py-1.5 pr-4 text-xs whitespace-nowrap text-ink-400">{style.title}</td>
                  <td class="py-1.5 pr-6 text-right font-mono text-xs whitespace-nowrap text-ink-300">
                    {entry.kind === 'folder' ? (entry.items != null ? `${entry.items} items` : '') : humanSize(entry.size)}
                  </td>
                  <td class="py-1.5 pr-4 text-xs whitespace-nowrap text-ink-400">{when(entry.modified)}</td>
                </tr>
              {/each}
            </tbody>
          </table>
          {#if !entries.length && !loading}
            <div class="flex flex-col items-center gap-2 py-16 text-center text-ink-500">
              <Upload class="size-8 text-ink-600" strokeWidth={1.5} />
              <p class="text-sm">{query ? `Nothing found for “${query}”.` : 'This folder is empty. Drop files here or upload them.'}</p>
            </div>
          {/if}
        </div>
        <div class="flex items-center gap-3 border-t border-ink-800 px-4 py-1.5 text-[11px] text-ink-500">
          <span>{entries.length} items{query ? ` found` : ''}</span><span>{humanSize(totalSize)} in files</span>
          <span class="ml-auto">Drop files or folders here to upload them into this folder</span>
        </div>
      {:else}
        <div class="flex items-center gap-2 border-b border-ink-800 px-4 py-2">
          <span class="text-sm text-ink-200">Trash</span>
          <span class="text-xs text-ink-500">deleted files stay here until you empty it (.neuroflow/trash)</span>
          <button class="btn-ghost ml-auto py-1 text-xs text-rose-400" disabled={!trash.length} onclick={() => (dialog = { kind: 'empty' })}>
            <Trash2 class="size-3.5" />Empty the trash
          </button>
        </div>
        <div class="min-h-0 flex-1 overflow-y-auto">
          {#each trash as item (item.id)}
            {@const Icon = fileIcon(item)}
            <div class="flex items-center gap-3 border-b border-ink-800/70 px-4 py-2 text-sm">
              <Icon class="size-4 shrink-0" style={`color:${(fileKinds[item.kind] ?? fileKinds.file).color}`} />
              <div class="min-w-0 flex-1">
                <div class="truncate text-ink-100">{item.name}</div>
                <div class="truncate font-mono text-[10px] text-ink-500">from {item.origin} · deleted {when(item.deleted, true)}</div>
              </div>
              <span class="font-mono text-xs text-ink-400">{humanSize(item.size)}</span>
              <button class="btn-ghost py-1 text-xs" onclick={() => restore(item)}><RotateCcw class="size-3.5" />Restore</button>
            </div>
          {:else}
            <p class="py-16 text-center text-sm text-ink-500">The trash is empty.</p>
          {/each}
        </div>
      {/if}

      {#if dragging > 0 && view === 'files' && !query}
        <div class="pointer-events-none absolute inset-2 z-20 flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-accent-400 bg-accent-500/10 backdrop-blur-sm">
          <Upload class="size-10 text-accent-400" />
          <p class="text-sm font-medium text-ink-50">Drop to upload into <span class="font-mono">{folder || 'the project folder'}</span></p>
        </div>
      {/if}

      {#if uploads.length}
        <div class="absolute right-4 bottom-10 z-20 w-96 overflow-hidden rounded-xl border border-ink-700 bg-ink-850 shadow-2xl shadow-black/40">
          <div class="flex items-center gap-2 border-b border-ink-700 px-3 py-2 text-sm">
            {#if active}<LoaderCircle class="size-4 animate-spin text-accent-400" />{:else}<CircleCheck class="size-4 text-emerald-400" />{/if}
            <span class="text-ink-100">{active ? `Uploading ${active} file${active === 1 ? '' : 's'}` : 'Uploads'}</span>
            <button class="ml-auto text-xs text-ink-400 hover:text-ink-100" onclick={() => (uploads = uploads.filter((u) => u.state === 'uploading' || u.state === 'waiting' || u.state === 'exists'))}>Clear</button>
          </div>
          <div class="max-h-64 overflow-y-auto">
            {#each uploads as item (item.id)}
              <div class="border-b border-ink-800 px-3 py-2 last:border-0">
                <div class="flex items-center gap-2 text-xs">
                  <span class="min-w-0 flex-1 truncate font-mono text-ink-200" title={`${item.folder ? item.folder + '/' : ''}${item.name}`}>{item.name}</span>
                  <span class="shrink-0 text-ink-500">{humanSize(item.file.size)}</span>
                  {#if item.state === 'uploading' || item.state === 'waiting'}
                    <button class="text-ink-500 hover:text-rose-400" title="Cancel" onclick={() => (item.abort ? item.abort() : update(item.id, { state: 'cancelled' }))}><X class="size-3.5" /></button>
                  {/if}
                </div>
                {#if item.state === 'uploading' || item.state === 'waiting'}
                  <div class="mt-1.5 h-1 overflow-hidden rounded-full bg-ink-700"><div class="h-full rounded-full bg-accent-500 transition-all" style={`width:${item.progress * 100}%`}></div></div>
                {:else if item.state === 'exists'}
                  <div class="mt-1 flex items-center gap-2 text-[11px] text-amber-300 light:text-amber-700">
                    exists already
                    <button class="ml-auto text-accent-400 hover:underline" onclick={() => start(item.id, true)}>Replace</button>
                    <button class="text-ink-400 hover:underline" onclick={() => update(item.id, { state: 'cancelled' })}>Skip</button>
                  </div>
                {:else if item.state === 'failed'}
                  <div class="mt-1 text-[11px] text-rose-400">{item.error}</div>
                {:else if item.state === 'cancelled'}
                  <div class="mt-1 text-[11px] text-ink-500">cancelled</div>
                {:else}
                  <div class="mt-1 text-[11px] text-emerald-400">uploaded</div>
                {/if}
              </div>
            {/each}
          </div>
        </div>
      {/if}
    </section>

    <!-- preview -->
    {#if focused && view === 'files'}
      <aside class="w-[26rem] shrink-0 border-l border-ink-800">
        <FilePreview
          entry={focused}
          onrename={(entry) => (dialog = { kind: 'rename', entry, value: entry.name })}
          ondelete={(list) => (dialog = { kind: 'delete', entries: list })}
          onopen={open}
        />
      </aside>
    {/if}
  </div>
</div>

{#if dialog}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm" role="presentation" onclick={() => (dialog = null)}>
    <div class="w-[28rem] rounded-xl border border-ink-700 bg-ink-850 p-5 shadow-2xl" role="dialog" aria-modal="true" tabindex="-1" onclick={(event) => event.stopPropagation()} onkeydown={(event) => event.key === 'Escape' && (dialog = null)}>
      {#if dialog.kind === 'rename'}
        <h2 class="mb-3 font-medium">Rename</h2>
        <!-- svelte-ignore a11y_autofocus -->
        <input class="field w-full font-mono" bind:value={dialog.value} autofocus onkeydown={(event) => event.key === 'Enter' && confirm()} />
      {:else if dialog.kind === 'folder'}
        <h2 class="mb-3 font-medium">New folder in <span class="font-mono">{folder || 'the project folder'}</span></h2>
        <!-- svelte-ignore a11y_autofocus -->
        <input class="field w-full font-mono" placeholder="name" bind:value={dialog.value} autofocus onkeydown={(event) => event.key === 'Enter' && confirm()} />
      {:else if dialog.kind === 'move'}
        <h2 class="mb-3 font-medium">Move {dialog.entries.length} item{dialog.entries.length === 1 ? '' : 's'} to</h2>
        <!-- svelte-ignore a11y_autofocus -->
        <input class="field w-full font-mono" placeholder="folder, relative to the project (empty: the project folder)" bind:value={dialog.value} autofocus list="move-places" onkeydown={(event) => event.key === 'Enter' && confirm()} />
        <datalist id="move-places">{#each places as place (place.path)}<option value={place.path}></option>{/each}</datalist>
      {:else if dialog.kind === 'delete'}
        <h2 class="mb-2 font-medium">Delete {dialog.entries.length === 1 ? dialog.entries[0].name : `${dialog.entries.length} items`}?</h2>
        <p class="text-sm text-ink-400">It goes to the trash, from where you can restore it.</p>
        {#if dialog.entries.length > 1}
          <ul class="mt-2 max-h-40 overflow-y-auto font-mono text-xs text-ink-300">{#each dialog.entries as entry (entry.path)}<li class="truncate">{entry.path}</li>{/each}</ul>
        {/if}
      {:else if dialog.kind === 'empty'}
        <h2 class="mb-2 font-medium">Empty the trash?</h2>
        <p class="text-sm text-ink-400">{trash.length} item{trash.length === 1 ? '' : 's'}, {humanSize(trash.reduce((s, t) => s + (t.size ?? 0), 0))}. This cannot be undone.</p>
      {/if}
      {#if 'error' in dialog && dialog.error}<p class="mt-2 text-sm text-rose-400">{dialog.error}</p>{/if}
      <div class="mt-4 flex justify-end gap-2">
        <button class="btn-ghost" onclick={() => (dialog = null)}>Cancel</button>
        <button class={dialog.kind === 'delete' || dialog.kind === 'empty' ? 'btn-primary bg-rose-600 hover:bg-rose-500' : 'btn-primary'} onclick={confirm}>
          {dialog.kind === 'rename' ? 'Rename' : dialog.kind === 'folder' ? 'Create' : dialog.kind === 'move' ? 'Move' : dialog.kind === 'empty' ? 'Empty' : 'Delete'}
        </button>
      </div>
    </div>
  </div>
{/if}
