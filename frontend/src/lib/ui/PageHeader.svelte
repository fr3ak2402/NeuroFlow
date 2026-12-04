<script lang="ts">
  // The head of every page: title (with help), one line below it, tabs, actions on the right.
  import type { Snippet } from 'svelte';
  import HelpLink from '../help/HelpLink.svelte';

  let {
    title,
    subtitle = '',
    mono = false,
    help = '',
    section = '',
    tabs,
    actions,
  }: {
    title: string;
    subtitle?: string;
    mono?: boolean; // the line below is a path
    help?: string;
    section?: string;
    tabs?: Snippet;
    actions?: Snippet;
  } = $props();
</script>

<header class="flex h-[72px] shrink-0 items-center gap-6 border-b border-ink-800 px-6">
  <div class="min-w-0 shrink">
    <h1 class="flex items-center gap-1 text-lg leading-tight font-semibold tracking-tight whitespace-nowrap">
      {title}{#if help}<HelpLink topic={help} {section} />{/if}
    </h1>
    {#if subtitle}
      <p class={['max-w-[38rem] truncate text-ink-400', mono ? 'font-mono text-xs' : 'text-sm']} title={subtitle}>{subtitle}</p>
    {/if}
  </div>
  <!-- the tabs never shrink: actions that do not fit are cut on the left, not drawn over them -->
  {#if tabs}<div class="flex shrink-0 items-center">{@render tabs()}</div>{/if}
  {#if actions}<div class="ml-auto flex min-w-0 items-center justify-end gap-2 overflow-hidden">{@render actions()}</div>{/if}
</header>
