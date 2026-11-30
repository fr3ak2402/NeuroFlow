<script lang="ts">
  import { RotateCcw } from '@lucide/svelte';
  import type { Schema, SchemaField } from '../api';
  import Toggle from '../ui/Toggle.svelte';
  import SchemaForm from './SchemaForm.svelte';

  // value holds only the fields that are set (the file stays short); the others show their default
  let {
    schema,
    value,
    onchange,
    hints = {},
    settingsDefaults = {},
    nested = false,
  }: {
    schema: Schema;
    value: Record<string, unknown>;
    onchange: (value: Record<string, unknown>) => void;
    hints?: Record<string, string[]>;
    settingsDefaults?: Record<string, unknown>;
    nested?: boolean;
  } = $props();

  const uid = Math.random().toString(36).slice(2, 8);

  function set(name: string, next: unknown) {
    const copy = { ...value };
    if (next === undefined) delete copy[name];
    else copy[name] = next;
    onchange(copy);
  }

  const shown = (v: unknown) =>
    v === undefined || v === null ? '' : typeof v === 'string' ? v : Array.isArray(v) ? v.join(', ') : JSON.stringify(v);
  const placeholder = (field: SchemaField) =>
    field.default === null || field.default === undefined
      ? field.nullable
        ? 'not set'
        : field.required
          ? 'required'
          : ''
      : `default: ${shown(field.default)}`;

  function parseList(field: SchemaField, text: string): unknown {
    const parts = text.split(',').map((s) => s.trim()).filter(Boolean);
    if (!parts.length) return undefined;
    if (field.item === 'int') return parts.map((p) => parseInt(p));
    if (field.item === 'float') return parts.map((p) => parseFloat(p));
    return parts;
  }

  function parseJson(text: string): unknown {
    const trimmed = text.trim();
    if (!trimmed) return undefined;
    try {
      return JSON.parse(trimmed);
    } catch {
      return trimmed;
    }
  }

  // a form for driver settings, from their default values
  function schemaFromValues(name: string, defaults: Record<string, unknown>): Schema {
    return {
      name,
      doc: '',
      fields: Object.entries(defaults).map(([key, v]) => {
        const kind: SchemaField['kind'] =
          typeof v === 'boolean' ? 'bool' : typeof v === 'number' ? (Number.isInteger(v) ? 'int' : 'float') : typeof v === 'string' ? 'str' : v && typeof v === 'object' && !Array.isArray(v) ? 'object' : 'json';
        return {
          name: key,
          kind,
          nullable: false,
          default: kind === 'object' ? null : v,
          choices: null,
          doc: '',
          enabled_by_default: true,
          schema: kind === 'object' ? schemaFromValues(key, v as Record<string, unknown>) : undefined,
        };
      }),
    };
  }

  function objectEnabled(field: SchemaField): boolean {
    const current = value[field.name];
    if (current === null) return false;
    if (current === undefined) return Boolean(field.enabled_by_default);
    return true;
  }

  function setObjectEnabled(field: SchemaField, enabled: boolean) {
    if (enabled) set(field.name, field.enabled_by_default ? undefined : {});
    else set(field.name, field.enabled_by_default ? null : undefined);
  }
</script>

<div class={['grid gap-x-6 gap-y-5', nested ? 'grid-cols-1 xl:grid-cols-2' : 'grid-cols-1 xl:grid-cols-2']}>
  {#each schema.fields as field (field.name)}
    {@const current = value[field.name]}
    {@const isSet = current !== undefined}
    {#if field.kind === 'object' || field.kind === 'settings'}
      {@const subSchema = field.kind === 'settings' ? schemaFromValues(field.name, settingsDefaults) : field.schema!}
      {@const enabled = field.kind === 'settings' ? true : objectEnabled(field)}
      <section class="col-span-full rounded-xl border border-ink-700/70 bg-ink-900/40">
        <header class="flex items-center gap-3 border-b border-ink-700/50 px-4 py-2.5">
          <div class="min-w-0 flex-1">
            <div class="font-mono text-sm text-ink-100">{field.name}</div>
            {#if field.doc}<div class="truncate text-[11px] text-ink-500" title={field.doc}>{field.doc}</div>{/if}
          </div>
          {#if field.kind === 'object' && (field.nullable || !field.enabled_by_default)}
            <Toggle checked={enabled} label={enabled ? 'on' : 'off'} onchange={(on) => setObjectEnabled(field, on)} />
          {/if}
        </header>
        {#if enabled}
          <div class="p-4">
            {#if subSchema.fields.length}
              <SchemaForm
                schema={subSchema}
                value={current && typeof current === 'object' ? (current as Record<string, unknown>) : {}}
                onchange={(next) => set(field.name, Object.keys(next).length ? next : field.enabled_by_default || field.kind === 'settings' ? undefined : {})}
                nested
              />
            {:else}
              <p class="text-xs text-ink-500">No settings.</p>
            {/if}
          </div>
        {/if}
      </section>
    {:else}
      <div class="flex min-w-0 flex-col gap-1.5">
        <div class="flex items-center justify-between gap-2">
          <span class={['font-mono text-xs', isSet ? 'text-ink-100' : 'text-ink-400']}>
            {field.name}{#if field.required}<span class="text-rose-400">*</span>{/if}
          </span>
          {#if isSet && !field.required}
            <button class="text-ink-500 transition hover:text-ink-200" title="Back to the default" onclick={() => set(field.name, undefined)}>
              <RotateCcw class="size-3.5" />
            </button>
          {/if}
        </div>

        {#if field.kind === 'bool'}
          <Toggle
            checked={Boolean(current ?? field.default)}
            label={isSet ? String(current) : `default (${String(field.default)})`}
            onchange={(on) => set(field.name, on)}
          />
        {:else if field.choices}
          <select class="field py-1.5" value={isSet ? String(current) : ''} onchange={(e) => set(field.name, e.currentTarget.value || undefined)}>
            <option value="">{placeholder(field) || 'not set'}</option>
            {#each field.choices as choice}<option value={String(choice)}>{choice}</option>{/each}
          </select>
        {:else if field.kind === 'int' || field.kind === 'float'}
          <input
            class="field py-1.5 font-mono"
            type="number"
            step={field.kind === 'int' ? 1 : 'any'}
            placeholder={placeholder(field)}
            value={shown(current)}
            onchange={(e) => {
              const text = e.currentTarget.value;
              set(field.name, text === '' ? undefined : field.kind === 'int' ? parseInt(text) : parseFloat(text));
            }}
          />
        {:else if field.kind === 'list'}
          <input
            class="field py-1.5 font-mono text-xs"
            placeholder={`${placeholder(field) || 'not set'}${field.length ? ` (${field.length} values)` : ''} · comma separated`}
            value={shown(current)}
            onchange={(e) => set(field.name, parseList(field, e.currentTarget.value))}
          />
        {:else if field.kind === 'json'}
          <input
            class="field py-1.5 font-mono text-xs"
            placeholder={placeholder(field) || 'JSON'}
            value={shown(current)}
            onchange={(e) => set(field.name, parseJson(e.currentTarget.value))}
          />
        {:else}
          <input
            class="field py-1.5 font-mono text-xs"
            list={hints[field.name]?.length ? `${uid}-${field.name}` : undefined}
            placeholder={placeholder(field)}
            value={shown(current)}
            onchange={(e) => {
              const text = e.currentTarget.value;
              set(field.name, text === '' ? undefined : field.numeric && /^\d+$/.test(text.trim()) ? parseInt(text) : text);
            }}
          />
          {#if hints[field.name]?.length}
            <datalist id={`${uid}-${field.name}`}>
              {#each hints[field.name] as hint}<option value={hint}></option>{/each}
            </datalist>
          {/if}
        {/if}

        {#if field.doc}
          <p class="line-clamp-2 text-[11px] leading-snug text-ink-500" title={field.doc}>{field.doc}</p>
        {/if}
      </div>
    {/if}
  {/each}
</div>
