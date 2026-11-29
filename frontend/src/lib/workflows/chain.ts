// Workflows (openNVE: a chain of steps) <-> the graph of the node editor.

import type { Connection, Edge, Node } from '@xyflow/svelte';
import type { Layout, StepConfig, StepStatistics, StepType, WorkflowConfig } from '../api';

export interface StepData extends Record<string, unknown> {
  type: string;
  kind: 'source' | 'process' | 'sink';
  name?: string;
  threads?: number | 'auto';
  params: Record<string, unknown>;
  stats?: StepStatistics | null;
  running?: boolean;
}

export type StepNode = Node<StepData, 'step'>;

export interface Graph {
  nodes: StepNode[];
  edges: Edge[];
}

export const NODE_SPACING = 300;
export const ROW_SPACING = 200;
export const PER_ROW = 3;
let counter = 0;
export const newId = () => `n${Date.now().toString(36)}${(counter++).toString(36)}`;

export function kindOf(type: string, catalog: StepType[]): StepData['kind'] {
  return catalog.find((step) => step.type === type)?.kind ?? 'process';
}

export function stepNode(step: StepConfig, catalog: StepType[], position: { x: number; y: number }): StepNode {
  const { type, name, threads, ...params } = step;
  return {
    id: newId(),
    type: 'step',
    position,
    data: {
      type,
      kind: kindOf(type, catalog),
      name: typeof name === 'string' ? name : undefined,
      threads: threads as StepData['threads'],
      params,
    },
  };
}

export function edgeBetween(source: string, target: string): Edge {
  return { id: `e-${source}-${target}`, source, target };
}

/** The graph of a workflow: one node per step, connected in order; positions from the layout. */
export function workflowToGraph(workflow: WorkflowConfig, layout: Layout, catalog: StepType[]): Graph {
  const positions = layout[workflow.name]?.positions ?? [];
  const nodes = workflow.steps.map((step, index) => {
    const [x, y] = positions[index] ?? [(index % PER_ROW) * NODE_SPACING, Math.floor(index / PER_ROW) * ROW_SPACING];
    return stepNode(step, catalog, { x, y });
  });
  const edges = nodes.slice(1).map((node, index) => edgeBetween(nodes[index].id, node.id));
  return { nodes, edges };
}

/** The steps in chain order; an Error that names the problem if the nodes do not form one chain. */
export function chainOrder(graph: Graph): StepNode[] {
  const { nodes, edges } = graph;
  if (!nodes.length) throw new Error('the workflow has no steps');
  const incoming = new Map<string, number>();
  const next = new Map<string, string>();
  for (const edge of edges) {
    incoming.set(edge.target, (incoming.get(edge.target) ?? 0) + 1);
    if (next.has(edge.source)) throw new Error(`${label(nodes, edge.source)} has two outgoing connections`);
    next.set(edge.source, edge.target);
  }
  for (const [id, count] of incoming) {
    if (count > 1) throw new Error(`${label(nodes, id)} has two incoming connections`);
  }
  const starts = nodes.filter((node) => !incoming.has(node.id));
  if (starts.length !== 1) {
    const loose = starts.filter((node) => !next.has(node.id));
    const names = (loose.length ? loose : starts).map((node) => title(node)).join(', ');
    throw new Error(`connect all steps into one chain (not connected: ${names})`);
  }
  const order: StepNode[] = [];
  const byId = new Map(nodes.map((node) => [node.id, node]));
  let current: string | undefined = starts[0].id;
  while (current && order.length <= nodes.length) {
    order.push(byId.get(current)!);
    current = next.get(current);
  }
  if (order.length !== nodes.length) throw new Error('the connections form a loop');
  if (order[0].data.kind !== 'source') throw new Error(`the chain must start with a source, not ${title(order[0])}`);
  return order;
}

export function nodeToStep(node: StepNode): StepConfig {
  const step: StepConfig = { type: node.data.type };
  if (node.data.name) step.name = node.data.name;
  for (const [key, value] of Object.entries(node.data.params)) {
    if (value !== undefined) step[key] = value;
  }
  if (node.data.threads !== undefined && node.data.threads !== null) step.threads = node.data.threads;
  return step;
}

/** Steps and node positions of a graph (throws if it is not one chain). */
export function graphToWorkflow(graph: Graph): { steps: StepConfig[]; positions: [number, number][] } {
  const order = chainOrder(graph);
  return {
    steps: order.map(nodeToStep),
    positions: order.map((node) => [Math.round(node.position.x), Math.round(node.position.y)]),
  };
}

/** A connection is allowed if it keeps a single chain: one input and one output per node, no
 *  input into sources, no output from sinks, no loop. */
export function canConnect(connection: Connection | Edge, graph: Graph): boolean {
  const { source, target } = connection;
  if (!source || !target || source === target) return false;
  const nodes = new Map(graph.nodes.map((node) => [node.id, node]));
  if (nodes.get(source)?.data.kind === 'sink' || nodes.get(target)?.data.kind === 'source') return false;
  if (graph.edges.some((edge) => edge.source === source || edge.target === target)) return false;
  // no loop: target must not lead back to source
  const next = new Map(graph.edges.map((edge) => [edge.source, edge.target]));
  for (let current: string | undefined = target; current; current = next.get(current)) {
    if (current === source) return false;
  }
  return true;
}

export function title(node: StepNode): string {
  return node.data.name || node.data.type;
}

function label(nodes: StepNode[], id: string): string {
  const node = nodes.find((n) => n.id === id);
  return node ? `step ${title(node)}` : 'a step';
}

/** The workflow settings without name and steps (cameras, frames, agents, ordered, ...). */
export function workflowSettings(workflow: WorkflowConfig): Record<string, unknown> {
  const { name: _name, steps: _steps, ...settings } = workflow;
  return settings;
}
