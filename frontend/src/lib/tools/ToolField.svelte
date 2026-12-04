<script lang="ts">
  import { Check, Search } from '@lucide/svelte';
  import type { ModelFile, ToolField } from '../api';
  import Toggle from '../ui/Toggle.svelte';

  let {
    field,
    value = $bindable(),
    agents,
    workflows = [],
    frames,
    recordings,
    tables = [],
    models,
  }: {
    field: ToolField;
    value: any;
    agents: string[];
    workflows?: string[];
    frames: string[];
    recordings: { path: string; size: number }[];
    tables?: { path: string; size: number }[];
    models: ModelFile[];
  } = $props();

  let filter = $state('');
  const id = $derived(`tool-${field.name}`);
  const shown = $derived(
    recordings.filter((r) => !filter || r.path.toLowerCase().includes(filter.toLowerCase())),
  );
  const selected = $derived(new Set<string>(Array.isArray(value) ? value : []));
  // weights for the source of a transfer, models (.keras, .h5, SavedModel) for the rest
  const modelChoices = $derived(
    models.filter((m) => (field.weights ? true : !m.weights) && !m.project_path.endsWith('.tflite')),
  );

  function toggle(item: string) {
    const next = new Set(selected);
    if (next.has(item)) next.delete(item);
    else next.add(item);
    value = [...next];
  }

  function megabytes(size: number | null) {
    if (size == null) return '';
    return size >= 1e9 ? `${(size / 1e9).toFixed(1)} GB` : `${(size / 1e6).toFixed(1)} MB`;
  }

  function number(text: string, integer: boolean) {
    if (text.trim() === '') return null;
    const parsed = integer ? parseInt(text, 10) : parseFloat(text);
    return Number.isFinite(parsed) ? parsed : text;
  }
</script>

{#if field.type === 'bool'}
  <div class="flex flex-col gap-1">
    <Toggle bind:checked={value} label={field.label} />
    {#if field.help}<p class="pl-[46px] text-xs leading-snug text-ink-500">{field.help}</p>{/if}
  </div>
{:else}
  <div class="flex flex-col gap-1.5">
    <label for={id} class="flex items-baseline gap-1 text-sm text-ink-300">
      {field.label}
      {#if field.required}<span class="text-accent-400">*</span>{/if}
      {#if field.type === 'recordings' && selected.size}
        <span class="ml-auto font-mono text-xs text-ink-500">{selected.size} selected</span>
      {/if}
    </label>

    {#if field.type === 'agent' || field.type === 'frame' || field.type === 'workflow'}
      {@const options = field.type === 'agent' ? agents : field.type === 'workflow' ? workflows : frames}
      <select {id} class="field" bind:value>
        {#if !field.required}<option value="">{field.placeholder ?? '—'}</option>{/if}
        {#each options as option (option)}<option value={option}>{option}</option>{/each}
      </select>
    {:else if field.type === 'recording'}
      <select {id} class="field" bind:value>
        <option value="">{field.placeholder ?? '—'}</option>
        {#each recordings as r (r.path)}<option value={r.path}>{r.path}</option>{/each}
      </select>
    {:else if field.type === 'predictions'}
      {@const h5 = recordings.filter((r) => !r.path.toLowerCase().endsWith('.raw'))}
      <select {id} class="field" bind:value>
        <option value="" disabled>{tables.length || h5.length ? 'Choose a file' : 'No .csv files in the project folder'}</option>
        {#if tables.length}
          <optgroup label="CSV">
            {#each tables as r (r.path)}<option value={r.path}>{r.path}</option>{/each}
          </optgroup>
        {/if}
        {#if h5.length}
          <optgroup label="HDF5">
            {#each h5 as r (r.path)}<option value={r.path}>{r.path}</option>{/each}
          </optgroup>
        {/if}
      </select>
    {:else if field.type === 'recordings'}
      <div class="overflow-hidden rounded-lg border border-ink-700 bg-ink-900">
        {#if recordings.length > 6}
          <div class="flex items-center gap-2 border-b border-ink-800 px-3">
            <Search class="size-3.5 text-ink-500" />
            <input class="w-full bg-transparent py-1.5 text-sm text-ink-100 outline-none placeholder:text-ink-500" placeholder="Filter" bind:value={filter} />
          </div>
        {/if}
        <div class="max-h-44 overflow-y-auto py-1">
          {#each shown as r (r.path)}
            <button
              type="button"
              class="flex w-full items-center gap-2 px-3 py-1 text-left text-sm transition hover:bg-ink-800"
              onclick={() => toggle(r.path)}
            >
              <span
                class={[
                  'flex size-4 shrink-0 items-center justify-center rounded border transition',
                  selected.has(r.path) ? 'border-accent-500 bg-accent-600 text-white' : 'border-ink-600',
                ]}
              >
                {#if selected.has(r.path)}<Check class="size-3" strokeWidth={3} />{/if}
              </span>
              <span class="min-w-0 flex-1 truncate font-mono text-xs text-ink-200">{r.path}</span>
              <span class="shrink-0 text-[11px] text-ink-500">{megabytes(r.size)}</span>
            </button>
          {:else}
            <p class="px-3 py-2 text-xs text-ink-500">No recordings (.h5, .raw) in the project folder.</p>
          {/each}
        </div>
      </div>
    {:else if field.type === 'model'}
      <select {id} class="field" bind:value>
        {#if !field.required}<option value="">{field.placeholder ?? '—'}</option>{:else}<option value="" disabled>Choose a file</option>{/if}
        {#each modelChoices as m (m.project_path)}
          <option value={m.project_path}>{m.project_path}{m.weights ? '  (weights)' : ''}</option>
        {/each}
      </select>
    {:else if field.type === 'network'}
      <input {id} class="field font-mono" list={`${id}-list`} bind:value placeholder={field.placeholder ?? 'UNet or models/structure.keras'} />
      <datalist id={`${id}-list`}>
        <option value="UNet"></option>
        {#each models.filter((m) => m.project_path.endsWith('.keras')) as m (m.project_path)}<option value={m.project_path}></option>{/each}
      </datalist>
    {:else if field.type === 'choice'}
      <select {id} class="field" bind:value>
        {#each field.choices ?? [] as option (option)}<option value={option}>{field.labels?.[option] ?? option}</option>{/each}
      </select>
    {:else if field.type === 'choices'}
      <div class="flex flex-wrap gap-1 rounded-lg border border-ink-700 bg-ink-900 p-1">
        {#each field.choices ?? [] as option (option)}
          <button
            type="button"
            class={[
              'flex-1 rounded-md px-2 py-1.5 text-sm font-medium whitespace-nowrap transition',
              (field.choices ?? []).length > 3 ? 'basis-[30%]' : '',
              selected.has(option) ? 'bg-ink-700 text-ink-50 shadow' : 'text-ink-400 hover:text-ink-200',
            ]}
            onclick={() => toggle(option)}>{option}</button
          >
        {/each}
      </div>
    {:else if field.type === 'int' || field.type === 'float'}
      <input
        {id}
        class="field font-mono"
        type="number"
        min={field.min}
        max={field.max}
        step={field.step ?? (field.type === 'int' ? 1 : 'any')}
        placeholder={field.placeholder ?? ''}
        value={value ?? ''}
        oninput={(event) => (value = number(event.currentTarget.value, field.type === 'int'))}
      />
    {:else}
      <input {id} class="field font-mono" bind:value placeholder={field.placeholder ?? ''} />
    {/if}
    {#if field.help}<p class="text-xs leading-snug text-ink-500">{field.help}</p>{/if}
  </div>
{/if}
