// Pages that share one entry of the navigation, shown as tabs in their head.
import { ChartColumn, FolderOpen, FolderTree, Network, Wrench } from '@lucide/svelte';

export const MODEL_TABS = [
  { id: 'models', title: 'Tools', icon: Wrench, href: '#/models' },
  { id: 'compare', title: 'Compare', icon: ChartColumn, href: '#/compare' },
  { id: 'networks', title: 'Networks', icon: Network, href: '#/networks' },
] as const;

export const FILE_TABS = [
  { id: 'files', title: 'Browse', icon: FolderTree, href: '#/files' },
  { id: 'project', title: 'Project', icon: FolderOpen, href: '#/project' },
] as const;
