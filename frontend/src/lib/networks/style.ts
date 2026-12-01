import { Blend, Box, Combine, Grid3x3, Layers, LogIn, Maximize2, Minimize2, Shrink, Sigma, Sparkles, Zap } from '@lucide/svelte';

// colours and icons of the layer kinds (category of opennve.networks.inspect)
export const categories: Record<string, { title: string; color: string; icon: typeof Box }> = {
  input: { title: 'Input', color: '#34d399', icon: LogIn },
  conv: { title: 'Convolution', color: '#818cf8', icon: Grid3x3 },
  dense: { title: 'Dense', color: '#a78bfa', icon: Layers },
  norm: { title: 'Normalization', color: '#22d3ee', icon: Sigma },
  activation: { title: 'Activation', color: '#facc15', icon: Zap },
  pool: { title: 'Pooling', color: '#fb923c', icon: Minimize2 },
  merge: { title: 'Merge', color: '#f472b6', icon: Combine },
  resize: { title: 'Resize / reshape', color: '#60a5fa', icon: Maximize2 },
  quantize: { title: 'Quantize', color: '#94a3b8', icon: Shrink },
  dropout: { title: 'Dropout', color: '#64748b', icon: Sparkles },
  other: { title: 'Other', color: '#a3a3a3', icon: Blend },
};

export const categoryOf = (name: string) => categories[name] ?? categories.other;

export function shapeText(shape: unknown): string {
  if (!Array.isArray(shape)) return '–';
  if (shape.length && Array.isArray(shape[0])) return shape.map(shapeText).join(', ');
  return shape.map((d) => (d == null ? '?' : String(d))).join(' × ');
}

export function count(value: number): string {
  if (value >= 1e6) return `${(value / 1e6).toFixed(2)} M`;
  if (value >= 1e3) return `${(value / 1e3).toFixed(1)} k`;
  return String(value);
}

export function number(value: number | null | undefined, digits = 4): string {
  if (value == null) return '–';
  if (value === 0) return '0';
  const magnitude = Math.abs(value);
  return magnitude >= 1e4 || magnitude < 1e-3 ? value.toExponential(2) : value.toPrecision(digits);
}

// diverging colours for weights: blue (negative), dark / light (zero), red (positive)
export function diverging(value: number, scale: number, light: boolean): [number, number, number] {
  const t = Math.max(-1, Math.min(1, scale ? value / scale : 0));
  const base = light ? [245, 245, 247] : [24, 24, 32];
  const end = t < 0 ? [59, 130, 246] : [239, 68, 68];
  const a = Math.abs(t) ** 0.7;
  return [0, 1, 2].map((i) => Math.round(base[i] + (end[i] - base[i]) * a)) as [number, number, number];
}
