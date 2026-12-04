<script lang="ts" generics="T extends string">
  // Segmented tabs in a page head: links (href) or buttons (onselect).
  import type { Component } from 'svelte';

  let {
    items,
    active,
    onselect,
  }: {
    items: { id: T; title: string; icon?: Component<any>; href?: string; dot?: boolean }[];
    active: T;
    onselect?: (id: T) => void;
  } = $props();
</script>

<div class="flex gap-1 rounded-lg border border-ink-700 bg-ink-900 p-1" role="tablist">
  {#each items as item (item.id)}
    {@const classes = [
      'flex items-center gap-2 rounded-md px-3 py-1.5 text-sm whitespace-nowrap transition',
      active === item.id ? 'bg-ink-700 text-ink-50 shadow' : 'text-ink-400 hover:text-ink-200',
    ]}
    {#if item.href}
      <a href={item.href} class={classes} role="tab" aria-selected={active === item.id}>
        {#if item.icon}<item.icon class="size-4" />{/if}{item.title}
      </a>
    {:else}
      <button class={classes} role="tab" aria-selected={active === item.id} onclick={() => onselect?.(item.id)}>
        {#if item.icon}<item.icon class="size-4" />{/if}{item.title}
        {#if item.dot}<span class="size-1.5 rounded-full bg-amber-400"></span>{/if}
      </button>
    {/if}
  {/each}
</div>
