<script lang="ts">
  import { useSvelteFlow } from '@xyflow/svelte';

  // moves the view: to the first layers when a network opens, to a layer when it is chosen
  let { target, start }: { target: { id: string; x: number; y: number } | null; start: { key: string; x: number; y: number } | null } = $props();

  const flow = useSvelteFlow();
  let lastStart = '';

  $effect(() => {
    if (start && start.key !== lastStart) {
      lastStart = start.key;
      flow.setViewport({ x: start.x, y: start.y, zoom: 0.9 });
    }
  });

  $effect(() => {
    if (target) flow.setCenter(target.x, target.y, { zoom: Math.max(flow.getZoom(), 0.8), duration: 350 });
  });
</script>
