<script lang="ts">
  import { Trash2 } from '@lucide/svelte';
  import type { ProjectInfo, StepType } from '../api';
  import Toggle from '../ui/Toggle.svelte';
  import type { StepData, StepNode } from './chain';
  import ParamField from './ParamField.svelte';
  import { kindStyle } from './style';

  let {
    node,
    stepType,
    project,
    workflowName,
    settings,
    onstep,
    onremove,
    onworkflow,
    onrename,
  }: {
    node: StepNode | null;
    stepType: StepType | undefined;
    project: ProjectInfo | null;
    workflowName: string;
    settings: Record<string, unknown>;
    onstep: (id: string, patch: Partial<StepData>) => void;
    onremove: (id: string) => void;
    onworkflow: (settings: Record<string, unknown>) => void;
    onrename: (name: string) => void;
  } = $props();

  const names = (reference: string | null): string[] =>
    reference === 'frame' ? (project?.frames ?? []) : reference === 'agent' ? (project?.agents ?? []) : reference === 'cameras' ? (project?.cameras ?? []) : [];

  function setParam(name: string, value: unknown) {
    if (!node) return;
    const params = { ...node.data.params };
    if (value === undefined) delete params[name];
    else params[name] = value;
    onstep(node.id, { params });
  }

  function setSetting(key: string, value: unknown) {
    const next = { ...settings };
    if (value === undefined || value === '') delete next[key];
    else next[key] = value;
    onworkflow(next);
  }

  const files = [
    ['cameras', 'Cameras file'],
    ['frames', 'Frames file'],
    ['agents', 'Agents file'],
  ] as const;

  // unknown parameters (not in the step class) are shown so that nothing is lost silently
  const extra = $derived(
    node && stepType ? Object.keys(node.data.params).filter((key) => !stepType.parameters.some((p) => p.name === key)) : [],
  );
</script>

<aside class="flex w-80 shrink-0 flex-col overflow-y-auto border-l border-ink-800 bg-ink-950/40">
  {#if node}
    <div class="border-b border-ink-800 p-5">
      <div class="label" style={`color:${kindStyle[node.data.kind].color}`}>{kindStyle[node.data.kind].title}</div>
      <div class="mt-1 text-base font-semibold">{node.data.type}</div>
      {#if stepType?.summary}
        <p class="mt-2 text-xs leading-relaxed text-ink-400">{stepType.summary}</p>
      {/if}
    </div>

    <div class="flex flex-col gap-4 p-5">
      <label class="flex flex-col gap-1.5">
        <span class="font-mono text-xs text-ink-400">name</span>
        <input
          class="field py-1.5"
          placeholder={node.data.type}
          value={node.data.name ?? ''}
          onchange={(e) => onstep(node.id, { name: e.currentTarget.value || undefined })}
        />
      </label>
      {#if node.data.kind !== 'source'}
        <label class="flex flex-col gap-1.5">
          <span class="font-mono text-xs text-ink-400">threads</span>
          <input
            class="field py-1.5 font-mono"
            placeholder={`default: ${stepType?.default_threads ?? 1}${stepType?.max_threads ? ` (at most ${stepType.max_threads})` : ''}`}
            value={node.data.threads ?? ''}
            onchange={(e) => {
              const text = e.currentTarget.value.trim();
              onstep(node.id, { threads: text === '' ? undefined : text === 'auto' ? 'auto' : Number(text) });
            }}
          />
        </label>
      {/if}

      {#if stepType?.parameters.length}
        <div class="label mt-2">Parameters</div>
        {#each stepType.parameters as parameter (parameter.name)}
          <ParamField
            {parameter}
            value={node.data.params[parameter.name]}
            names={names(parameter.reference)}
            onchange={(value) => setParam(parameter.name, value)}
          />
        {/each}
      {/if}

      {#each extra as key}
        <div class="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-xs text-amber-200">
          Unknown parameter <span class="font-mono">{key}</span> = {JSON.stringify(node.data.params[key])}
          <button class="ml-1 underline" onclick={() => setParam(key, undefined)}>remove</button>
        </div>
      {/each}

      {#if stepType?.description && stepType.description !== stepType.summary}
        <details class="mt-2 text-xs text-ink-400">
          <summary class="cursor-pointer text-ink-300">Documentation</summary>
          <pre class="mt-2 whitespace-pre-wrap font-sans leading-relaxed">{stepType.description}</pre>
        </details>
      {/if}

      <button class="btn-ghost mt-4 text-rose-300 hover:text-rose-200" onclick={() => onremove(node.id)}>
        <Trash2 class="size-4" />Remove step
      </button>
    </div>
  {:else}
    <div class="border-b border-ink-800 p-5">
      <div class="label">Workflow</div>
      <p class="mt-2 text-xs leading-relaxed text-ink-400">
        Select a step to edit it. Files are relative to the folder of workflows.json.
      </p>
    </div>
    <div class="flex flex-col gap-4 p-5">
      <label class="flex flex-col gap-1.5">
        <span class="font-mono text-xs text-ink-400">name</span>
        <input class="field py-1.5" value={workflowName} onchange={(e) => e.currentTarget.value && onrename(e.currentTarget.value)} />
      </label>
      <label class="flex flex-col gap-1.5">
        <span class="font-mono text-xs text-ink-400">description</span>
        <textarea
          class="field min-h-16 py-1.5"
          value={(settings.description as string) ?? ''}
          onchange={(e) => setSetting('description', e.currentTarget.value)}
        ></textarea>
      </label>
      {#each files as [key, title]}
        <label class="flex flex-col gap-1.5">
          <span class="font-mono text-xs text-ink-400">{key}</span>
          <input
            class="field py-1.5 font-mono text-xs"
            placeholder={`${title}, for instance ${key}.json`}
            value={(settings[key] as string) ?? ''}
            onchange={(e) => setSetting(key, e.currentTarget.value)}
          />
        </label>
      {/each}
      <label class="flex flex-col gap-1.5">
        <span class="font-mono text-xs text-ink-400">cpus</span>
        <input
          class="field py-1.5 font-mono"
          placeholder="all cores"
          value={(settings.cpus as string | number) ?? ''}
          onchange={(e) => {
            const text = e.currentTarget.value.trim();
            setSetting('cpus', text === '' ? undefined : text === 'auto' ? 'auto' : Number(text));
          }}
        />
      </label>
      <Toggle checked={(settings.ordered as boolean) ?? true} label="ordered" onchange={(c) => setSetting('ordered', c)} />
      <Toggle checked={(settings.default as boolean) ?? false} label="default workflow" onchange={(c) => setSetting('default', c)} />
      <Toggle checked={(settings.debug as boolean) ?? false} label="debug" onchange={(c) => setSetting('debug', c)} />
    </div>
  {/if}
</aside>
