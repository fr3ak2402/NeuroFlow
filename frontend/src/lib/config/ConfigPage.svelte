<script lang="ts">
  import HelpLink from '../help/HelpLink.svelte';
  import { onMount } from 'svelte';
  import {
    Braces,
    Brain,
    Camera,
    CircleCheck,
    Copy,
    FlaskConical,
    Image,
    Play,
    Plus,
    Save,
    Trash2,
    TriangleAlert,
  } from '@lucide/svelte';
  import { configApi, type AgentTest, type ConfigItem, type ConfigKind, type ProjectInfo, type Schema } from '../api';
  import SchemaForm from './SchemaForm.svelte';

  let { project, onsaved }: { project: ProjectInfo | null; onsaved: () => void } = $props();

  const tabs: { id: ConfigKind; title: string; single: string; icon: typeof Brain }[] = [
    { id: 'agents', title: 'Agents', single: 'agent', icon: Brain },
    { id: 'frames', title: 'Frames', single: 'frame configuration', icon: Image },
    { id: 'cameras', title: 'Cameras', single: 'camera', icon: Camera },
  ];

  const initialTab = (): ConfigKind => {
    const tab = new URLSearchParams(location.hash.split('?')[1] ?? '').get('tab');
    return tab === 'frames' || tab === 'cameras' ? tab : 'agents';
  };

  let kind = $state<ConfigKind>(initialTab());
  let schemas = $state<Record<ConfigKind, Schema> | null>(null);
  let files = $state<Record<ConfigKind, { path: string; exists: boolean; items: ConfigItem[] } | null>>({
    agents: null,
    frames: null,
    cameras: null,
  });
  let dirty = $state<Record<ConfigKind, boolean>>({ agents: false, frames: false, cameras: false });
  let selected = $state<Record<ConfigKind, number>>({ agents: 0, frames: 0, cameras: 0 });
  let models = $state<string[]>([]);
  let cameraModels = $state<{ id: string; name: string; settings: Record<string, unknown> }[]>([]);
  let check = $state<{ ok: boolean; error: string | null } | null>(null);
  let raw = $state(false);
  let rawText = $state('');
  let rawError = $state<string | null>(null);
  let message = $state<{ ok: boolean; text: string } | null>(null);
  let saving = $state(false);
  let testing = $state(false);
  let test = $state<AgentTest | null>(null);
  let testError = $state<string | null>(null);

  const tab = $derived(tabs.find((t) => t.id === kind)!);
  const file = $derived(files[kind]);
  const items = $derived(file?.items ?? []);
  const index = $derived(Math.min(selected[kind], Math.max(items.length - 1, 0)));
  const item = $derived(items[index] ?? null);

  const hints = $derived({
    model: models,
    frame: project?.frames ?? [],
  });
  const settingsDefaults = $derived(
    kind === 'cameras' && item ? (cameraModels.find((m) => m.id === item.model)?.settings ?? {}) : {},
  );

  const label = (entry: ConfigItem, i: number) => {
    if (typeof entry.name === 'string' && entry.name) return entry.name;
    if (kind === 'agents' && typeof entry.model === 'string' && entry.model) return entry.model.split('/').pop()!.replace(/\.[^.]+$/, '');
    if (kind === 'cameras' && typeof entry.model === 'string') return `${entry.model}${entry.serial ? `-${entry.serial}` : ''}`;
    return `#${i + 1}`;
  };

  const detail = (entry: ConfigItem) => {
    if (kind === 'agents') {
      const prediction = (entry.prediction ?? {}) as Record<string, unknown>;
      return [prediction.task ?? 'classification', entry.frame].filter(Boolean).join(' · ');
    }
    if (kind === 'frames') {
      const tiles = entry.tiles as Record<string, unknown> | null | undefined;
      return [entry.mode ?? 'time_surface', tiles ? `tiles ${tiles.size ?? 80}` : null].filter(Boolean).join(' · ');
    }
    return [entry.model, entry.serial].filter(Boolean).join(' · ');
  };

  async function loadKind(which: ConfigKind) {
    try {
      files[which] = await configApi.list(which);
      dirty[which] = false;
    } catch (error) {
      message = { ok: false, text: (error as Error).message };
    }
  }

  // check the selected configuration with openNVE while it is edited
  let checkTimer: ReturnType<typeof setTimeout> | undefined;
  $effect(() => {
    const current = item;
    const which = kind;
    clearTimeout(checkTimer);
    if (!current) {
      check = null;
      return;
    }
    const snapshot = $state.snapshot(current) as ConfigItem;
    checkTimer = setTimeout(async () => {
      try {
        const result = await configApi.check(which, snapshot);
        check = { ok: result.ok, error: result.error };
      } catch {
        check = null;
      }
    }, 250);
  });

  $effect(() => {
    // reset per item
    void index;
    void kind;
    test = null;
    testError = null;
    raw = false;
  });

  function update(next: ConfigItem) {
    if (!file) return;
    const copy = [...file.items];
    copy[index] = next;
    files[kind] = { ...file, items: copy };
    dirty[kind] = true;
    message = null;
  }

  function add() {
    if (!file) return;
    const names = new Set(items.map((entry, i) => label(entry, i)));
    const unique = (base: string) => {
      let name = base;
      for (let n = 2; names.has(name); n++) name = `${base}-${n}`;
      return name;
    };
    let entry: ConfigItem;
    if (kind === 'agents') {
      entry = { name: unique('agent'), model: models[0] ?? 'models/model.tflite', frame: project?.frames[0] ?? undefined };
    } else if (kind === 'frames') {
      entry = { name: unique('frame'), mode: 'time_surface', tiles: { size: 80 } };
    } else {
      entry = { name: unique('camera'), model: cameraModels[0]?.id ?? 'SE1-S4' };
    }
    files[kind] = { ...file, items: [...items, JSON.parse(JSON.stringify(entry))] };
    selected[kind] = items.length;
    dirty[kind] = true;
  }

  function duplicate() {
    if (!file || !item) return;
    const copy = JSON.parse(JSON.stringify(item)) as ConfigItem;
    copy.name = `${label(item, index)}-copy`;
    files[kind] = { ...file, items: [...items.slice(0, index + 1), copy, ...items.slice(index + 1)] };
    selected[kind] = index + 1;
    dirty[kind] = true;
  }

  function remove() {
    if (!file || !item || !confirm(`Remove "${label(item, index)}"? It is removed from ${file.path} when you save.`)) return;
    files[kind] = { ...file, items: items.filter((_, i) => i !== index) };
    selected[kind] = Math.max(0, index - 1);
    dirty[kind] = true;
  }

  async function save() {
    if (!file) return;
    saving = true;
    try {
      const result = await configApi.save(kind, $state.snapshot(file.items) as ConfigItem[]);
      dirty[kind] = false;
      files[kind] = { ...file, path: result.path, exists: true };
      message = { ok: true, text: `Saved ${result.saved} ${result.saved === 1 ? tab.single : tab.title.toLowerCase()} to ${result.path}` };
      onsaved();
    } catch (error) {
      message = { ok: false, text: (error as Error).message };
    } finally {
      saving = false;
    }
  }

  async function runTest() {
    if (!item) return;
    testing = true;
    test = null;
    testError = null;
    try {
      test = await configApi.testAgent($state.snapshot(item) as ConfigItem);
    } catch (error) {
      testError = (error as Error).message;
    } finally {
      testing = false;
    }
  }

  function openRaw() {
    rawText = JSON.stringify(item, null, 4);
    rawError = null;
    raw = !raw;
  }

  function applyRaw() {
    try {
      const parsed = JSON.parse(rawText);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('a configuration is a JSON object');
      update(parsed);
      rawError = null;
    } catch (error) {
      rawError = (error as Error).message;
    }
  }

  onMount(() => {
    configApi.schemas().then((s) => (schemas = s)).catch((e) => (message = { ok: false, text: e.message }));
    configApi.models().then((m) => (models = m.map((entry) => entry.path))).catch(() => {});
    configApi.cameraModels().then((m) => (cameraModels = m)).catch(() => {});
    for (const t of tabs) loadKind(t.id);
    const keys = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key === 's') {
        event.preventDefault();
        save();
      }
    };
    window.addEventListener('keydown', keys);
    return () => window.removeEventListener('keydown', keys);
  });
</script>

<div class="flex h-full flex-col">
  <header class="flex items-center gap-4 border-b border-ink-800 px-6 py-3">
    <div>
      <h1 class="flex items-center gap-1.5 text-lg font-semibold tracking-tight">Configuration <HelpLink topic="configuration" section={kind} /></h1>
      <p class="font-mono text-xs text-ink-400">{file?.path ?? ''}{file && !file.exists ? ' (new)' : ''}</p>
    </div>
    <div class="ml-6 flex gap-1 rounded-lg border border-ink-700 bg-ink-900 p-1">
      {#each tabs as t (t.id)}
        <button
          class={[
            'flex items-center gap-2 rounded-md px-3 py-1.5 text-sm transition',
            kind === t.id ? 'bg-ink-700 text-ink-50 shadow' : 'text-ink-400 hover:text-ink-200',
          ]}
          onclick={() => (kind = t.id)}
        >
          <t.icon class="size-4" />{t.title}
          {#if dirty[t.id]}<span class="size-1.5 rounded-full bg-amber-400"></span>{/if}
        </button>
      {/each}
    </div>
    <div class="ml-auto flex items-center gap-2">
      {#if message}
        <span class={['max-w-md truncate text-xs', message.ok ? 'text-emerald-300' : 'text-rose-300']} title={message.text}>{message.text}</span>
      {/if}
      <button class="btn-primary" disabled={saving || !dirty[kind]} onclick={save} title="Ctrl+S"><Save class="size-4" />Save</button>
    </div>
  </header>

  <div class="flex min-h-0 flex-1">
    <!-- list -->
    <aside class="flex w-64 shrink-0 flex-col border-r border-ink-800 bg-ink-950/40">
      <div class="flex items-center justify-between px-4 pt-4">
        <span class="label">{tab.title}</span>
        <button class="rounded-md p-1 text-ink-400 transition hover:bg-ink-800 hover:text-ink-100" title={`New ${tab.single}`} onclick={add}>
          <Plus class="size-4" />
        </button>
      </div>
      <div class="flex flex-col gap-0.5 overflow-y-auto p-2">
        {#each items as entry, i}
          <button
            class={[
              'flex flex-col items-start rounded-lg px-3 py-2 text-left transition',
              i === index ? 'bg-ink-800 text-ink-50' : 'text-ink-300 hover:bg-ink-800/60',
            ]}
            onclick={() => (selected[kind] = i)}
          >
            <span class="w-full truncate text-sm">{label(entry, i)}</span>
            <span class="w-full truncate font-mono text-[11px] text-ink-500">{detail(entry)}</span>
          </button>
        {:else}
          <div class="flex flex-col items-start gap-3 px-2 py-3 text-xs text-ink-500">
            No {tab.title.toLowerCase()} yet.
            <button class="btn-ghost py-1.5" onclick={add}><Plus class="size-4" />New {tab.single}</button>
          </div>
        {/each}
      </div>
    </aside>

    <!-- form -->
    <section class="min-w-0 flex-1 overflow-y-auto">
      {#if item && schemas}
        <div class="mx-auto flex max-w-5xl flex-col gap-5 p-6">
          <div class="flex items-start gap-3">
            <div class="min-w-0 flex-1">
              <h2 class="truncate text-xl font-semibold tracking-tight">{label(item, index)}</h2>
              <p class="mt-1 text-sm text-ink-400">{schemas[kind].doc}</p>
            </div>
            <div class="flex shrink-0 gap-2">
              {#if kind === 'agents'}
                <button class="btn-ghost" disabled={testing || !check?.ok} onclick={runTest} title="Load the model and run it once">
                  <FlaskConical class="size-4" />{testing ? 'Testing…' : 'Test'}
                </button>
                <a
                  class={['btn-ghost', (!check?.ok || dirty.agents) && 'pointer-events-none opacity-40']}
                  href={`#/live?agent=${encodeURIComponent(label(item, index))}`}
                  title={dirty.agents ? 'Save first' : 'Show the agent in the live view'}
                >
                  <Play class="size-4" />Live
                </a>
              {/if}
              <button class={['btn-ghost px-2.5', raw && 'border-accent-500 text-accent-300']} title="Edit as JSON" onclick={openRaw}><Braces class="size-4" /></button>
              <button class="btn-ghost px-2.5" title="Duplicate" onclick={duplicate}><Copy class="size-4" /></button>
              <button class="btn-ghost px-2.5 text-rose-300" title="Remove" onclick={remove}><Trash2 class="size-4" /></button>
            </div>
          </div>

          {#if check}
            <div
              class={[
                'flex items-start gap-2 rounded-lg border px-3 py-2 text-sm',
                check.ok ? 'border-emerald-500/25 bg-emerald-500/5 text-emerald-200' : 'border-rose-500/30 bg-rose-500/10 text-rose-200',
              ]}
            >
              {#if check.ok}<CircleCheck class="mt-0.5 size-4 shrink-0" />Valid for openNVE.
              {:else}<TriangleAlert class="mt-0.5 size-4 shrink-0" />{check.error}{/if}
            </div>
          {/if}

          {#if test || testError}
            <div class="card p-4">
              <div class="label mb-3">Test</div>
              {#if testError}
                <p class="text-sm text-rose-300">{testError}</p>
              {:else if test}
                <dl class="grid grid-cols-2 gap-4 text-sm md:grid-cols-4">
                  <div><dt class="text-ink-400">Device</dt><dd class="font-mono">{test.device}</dd></div>
                  <div><dt class="text-ink-400">Input</dt><dd class="font-mono">[{test.input.shape.map((v) => v ?? '?').join(', ')}] {test.input.dtype}</dd></div>
                  <div><dt class="text-ink-400">Output</dt><dd class="font-mono">{test.outputs.map((o) => `[${o.shape.join(', ')}]`).join(' ')}</dd></div>
                  <div><dt class="text-ink-400">Load / run</dt><dd class="font-mono">{test.load_ms} ms / {test.predict_ms} ms</dd></div>
                </dl>
              {/if}
            </div>
          {/if}

          {#if raw}
            <div class="card flex flex-col gap-3 p-4">
              <textarea class="field min-h-80 font-mono text-xs leading-relaxed" spellcheck="false" bind:value={rawText}></textarea>
              <div class="flex items-center gap-3">
                <button class="btn-primary" onclick={applyRaw}>Apply JSON</button>
                {#if rawError}<span class="text-xs text-rose-300">{rawError}</span>{/if}
              </div>
            </div>
          {:else}
            <SchemaForm schema={schemas[kind]} value={item} onchange={update} {hints} {settingsDefaults} />
          {/if}
        </div>
      {:else if !items.length}
        <div class="flex h-full flex-col items-center justify-center gap-4 text-ink-400">
          <tab.icon class="size-10 text-ink-600" />
          <p class="text-sm">No {tab.title.toLowerCase()} in {file?.path ?? '…'}.</p>
          <button class="btn-primary" onclick={add}><Plus class="size-4" />New {tab.single}</button>
        </div>
      {/if}
    </section>
  </div>
</div>
