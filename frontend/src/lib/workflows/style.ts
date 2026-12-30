import {
  Activity,
  Binoculars,
  Box,
  Brain,
  Camera,
  Clock,
  CloudRain,
  Eye,
  FileOutput,
  FileVideo,
  Filter,
  Funnel,
  Grid3x3,
  Image,
  Inbox,
  ScrollText,
  Tag,
} from '@lucide/svelte';
import type { StepData } from './chain';

export const kindStyle: Record<StepData['kind'], { title: string; color: string }> = {
  source: { title: 'Source', color: 'var(--color-source)' },
  process: { title: 'Process', color: 'var(--color-process)' },
  sink: { title: 'Output', color: 'var(--color-sink)' },
};

const icons: Record<string, typeof Box> = {
  camera: Camera,
  recording: FileVideo,
  raw: FileVideo,
  hdf5: FileVideo,
  windows: Clock,
  frames: Image,
  tiles: Grid3x3,
  agent: Brain,
  tile_filter: Funnel,
  require: Filter,
  rain: CloudRain,
  label_events: Tag,
  stereo: Binoculars,
  log: ScrollText,
  preview: Eye,
  write: FileOutput,
  collect: Inbox,
};

export function stepIcon(type: string, kind: StepData['kind']): typeof Box {
  return icons[type] ?? (kind === 'source' ? Activity : Box);
}

/** The set parameters of a step as short [name, value] rows for the node (at most 4). */
export function summarize(params: Record<string, unknown>): [string, string][] {
  return Object.entries(params)
    .filter(([, value]) => value !== undefined && value !== null)
    .slice(0, 4)
    .map(([key, value]) => [key, typeof value === 'string' ? value : JSON.stringify(value)]);
}
