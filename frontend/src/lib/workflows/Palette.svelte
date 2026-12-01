<script lang="ts">
  import { Search } from '@lucide/svelte';
  import type { StepType } from '../api';
  import { kindStyle, stepIcon } from './style';

  let { catalog, onadd }: { catalog: StepType[]; onadd: (type: string) => void } = $props();
  let filter = $state('');
  const groupTitle = { source: 'Sources', process: 'Processing', sink: 'Outputs' } as const;

  const groups = $derived(
    (['source', 'process', 'sink'] as const).map((kind) => ({
      kind,
      steps: catalog.filter(
        (step) =>
          step.kind === kind &&
          (!filter || step.type.includes(filter.toLowerCase()) || step.summary.toLowerCase().includes(filter.toLowerCase())),
      ),
    })),
  );
</script>

<div class="flex h-full flex-col">
  <div class="relative px-3 pt-3">
    <Search class="pointer-events-none absolute left-6 top-1/2 mt-1.5 size-3.5 -translate-y-1/2 text-ink-500" />
    <input class="field py-1.5 pl-8 text-xs" placeholder="Search steps" bind:value={filter} />
  </div>
  <div class="flex flex-1 flex-col gap-4 overflow-y-auto p-3">
    {#each groups as group (group.kind)}
      {#if group.steps.length}
        <div class="flex flex-col gap-1">
          <div class="label px-1" style={`color:${kindStyle[group.kind].color}`}>{groupTitle[group.kind]}</div>
          {#each group.steps as step (step.type)}
            {@const Icon = stepIcon(step.type, step.kind)}
            <button
              class="group flex items-start gap-2.5 rounded-lg border border-transparent px-2 py-1.5 text-left transition hover:border-ink-700 hover:bg-ink-800"
              draggable="true"
              title={step.summary}
              ondragstart={(event) => {
                event.dataTransfer?.setData('application/neuroflow-step', step.type);
                if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
              }}
              onclick={() => onadd(step.type)}
            >
              <span
                class="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-md"
                style={`background:color-mix(in srgb, ${kindStyle[step.kind].color} 12%, transparent); color:${kindStyle[step.kind].color}`}
              >
                <Icon class="size-3.5" />
              </span>
              <span class="min-w-0">
                <span class="block text-sm text-ink-100">{step.type}</span>
                <span class="line-clamp-2 block text-[11px] leading-snug text-ink-500">{step.summary}</span>
              </span>
            </button>
          {/each}
        </div>
      {/if}
    {/each}
  </div>
  <p class="border-t border-ink-800 px-4 py-3 text-[11px] leading-relaxed text-ink-500">
    Click to append a step, or drag it onto the canvas and connect it.
  </p>
</div>
