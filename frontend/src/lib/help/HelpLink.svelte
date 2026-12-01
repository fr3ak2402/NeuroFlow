<script lang="ts">
  import { CircleHelp } from '@lucide/svelte';

  let { topic, section = '', label = '' }: { topic: string; section?: string; label?: string } = $props();
</script>

<a
  href={`#/help/${topic}${section ? '/' + section : ''}`}
  class="inline-flex items-center gap-1 rounded-md p-1 align-middle text-ink-500 transition hover:bg-ink-800 hover:text-accent-400"
  title="Help for this page"
>
  <CircleHelp class="size-4" />{#if label}<span class="text-xs">{label}</span>{/if}
</a>
