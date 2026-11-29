<script lang="ts">
  import { RotateCcw } from '@lucide/svelte';
  import type { StepParameter } from '../api';
  import Toggle from '../ui/Toggle.svelte';

  // value undefined: the step uses its default
  let {
    parameter,
    value,
    names = [],
    onchange,
  }: {
    parameter: StepParameter;
    value: unknown;
    names?: string[];
    onchange: (value: unknown) => void;
  } = $props();

  const set = $derived(value !== undefined);
  const shown = (v: unknown) => (v === undefined || v === null ? '' : typeof v === 'string' ? v : JSON.stringify(v));
  const placeholder = $derived(parameter.default === null ? 'not set' : `default: ${shown(parameter.default)}`);
  const listId = $derived(`names-${parameter.name}-${Math.random().toString(36).slice(2, 7)}`);

  // text input -> value: numbers, true / false, null, lists and objects as JSON, else the text
  function parse(text: string): unknown {
    const trimmed = text.trim();
    if (!trimmed) return undefined;
    if (parameter.reference === 'cameras') return trimmed.split(',').map((s) => s.trim()).filter(Boolean);
    if (parameter.kind === 'str' || parameter.reference) return text;
    try {
      return JSON.parse(trimmed);
    } catch {
      return text;
    }
  }
</script>

<div class="flex flex-col gap-1.5">
  <div class="flex items-center justify-between">
    <span class={['font-mono text-xs', set ? 'text-ink-100' : 'text-ink-400']}>{parameter.name}</span>
    {#if set}
      <button class="text-ink-500 transition hover:text-ink-200" title="Back to the default" onclick={() => onchange(undefined)}>
        <RotateCcw class="size-3.5" />
      </button>
    {/if}
  </div>

  {#if parameter.kind === 'bool'}
    <Toggle
      checked={Boolean(value ?? parameter.default)}
      label={value === undefined ? 'default' : ''}
      onchange={(checked) => onchange(checked)}
    />
  {:else if parameter.choices}
    <select class="field py-1.5" value={shown(value)} onchange={(e) => onchange(e.currentTarget.value || undefined)}>
      <option value="">{placeholder}</option>
      {#each parameter.choices as choice}<option value={choice}>{choice}</option>{/each}
    </select>
  {:else if parameter.kind === 'int' || parameter.kind === 'float'}
    <input
      class="field py-1.5 font-mono"
      type="number"
      step={parameter.kind === 'int' ? 1 : 'any'}
      {placeholder}
      value={shown(value)}
      onchange={(e) => {
        const text = e.currentTarget.value;
        onchange(text === '' ? undefined : parameter.kind === 'int' ? parseInt(text) : parseFloat(text));
      }}
    />
  {:else}
    <input
      class="field py-1.5 font-mono text-xs"
      list={parameter.reference && parameter.reference !== 'cameras' ? listId : undefined}
      placeholder={parameter.reference === 'cameras' ? `${placeholder} (names, comma separated)` : placeholder}
      value={Array.isArray(value) && parameter.reference === 'cameras' ? value.join(', ') : shown(value)}
      onchange={(e) => onchange(parse(e.currentTarget.value))}
    />
    {#if parameter.reference && parameter.reference !== 'cameras'}
      <datalist id={listId}>
        {#each names as name}<option value={name}></option>{/each}
      </datalist>
    {/if}
    {#if parameter.reference === 'cameras' && names.length}
      <p class="text-[11px] text-ink-500">configured: {names.join(', ')}</p>
    {/if}
  {/if}
</div>
