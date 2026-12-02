import { Archive, Box, Braces, File, FileText, FileVideo, Folder, FolderSymlink, Image, Network, Sheet, Weight } from '@lucide/svelte';
import type { FileEntry } from '../api';

// kinds of files (neuroflow.files.kind_of) with colours and icons
export const fileKinds: Record<string, { title: string; color: string; icon: typeof File }> = {
  folder: { title: 'Folder', color: '#94a3b8', icon: Folder },
  recording: { title: 'Recording', color: '#34d399', icon: FileVideo },
  model: { title: 'Model', color: '#818cf8', icon: Network },
  weights: { title: 'Weights', color: '#a78bfa', icon: Weight },
  table: { title: 'Table (CSV)', color: '#fb923c', icon: Sheet },
  json: { title: 'JSON', color: '#facc15', icon: Braces },
  image: { title: 'Image', color: '#f472b6', icon: Image },
  video: { title: 'Video', color: '#f472b6', icon: FileVideo },
  text: { title: 'Text', color: '#cbd5e1', icon: FileText },
  archive: { title: 'Archive', color: '#a3a3a3', icon: Archive },
  file: { title: 'File', color: '#a3a3a3', icon: Box },
};

export function fileIcon(entry: FileEntry) {
  if (entry.kind === 'folder' && entry.link) return FolderSymlink;
  return (fileKinds[entry.kind] ?? fileKinds.file).icon;
}

export function humanSize(bytes: number | null | undefined): string {
  if (bytes == null) return '–';
  if (bytes < 1024) return `${bytes} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit++;
  }
  return `${value.toFixed(value >= 100 ? 0 : 1)} ${units[unit]}`;
}

export function when(iso: string | null | undefined, full = false): string {
  if (!iso) return '–';
  const date = new Date(iso);
  const today = new Date().toDateString() === date.toDateString();
  if (full) return date.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
  return today
    ? date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    : date.toLocaleDateString([], { day: 'numeric', month: 'short', year: date.getFullYear() === new Date().getFullYear() ? undefined : 'numeric' });
}
