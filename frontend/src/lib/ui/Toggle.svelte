<script lang="ts">
  import type { Snippet } from 'svelte';

  let {
    checked = $bindable(false),
    label,
    onchange,
    children,
  }: { checked?: boolean; label?: string; onchange?: (checked: boolean) => void; children?: Snippet } = $props();
</script>

<label class="flex w-fit cursor-pointer select-none items-center gap-2.5 text-sm text-ink-300">
  <button
    type="button"
    role="switch"
    aria-checked={checked}
    aria-label={label}
    class={[
      'relative h-5 w-9 shrink-0 rounded-full border transition',
      checked ? 'border-accent-500 bg-accent-600' : 'border-ink-600 bg-ink-800',
    ]}
    onclick={() => {
      checked = !checked;
      onchange?.(checked);
    }}
  >
    <span
      class={['absolute top-0.5 size-3.5 rounded-full bg-white shadow transition-all', checked ? 'left-[18px]' : 'left-0.5']}
    ></span>
  </button>
  {#if children}{@render children()}{:else if label}{label}{/if}
</label>
