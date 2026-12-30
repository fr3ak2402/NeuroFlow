// The NeuroFlow server API (see src/neuroflow/server.py).

export interface ProjectInfo {
  root: string;
  name: string;
  files: Record<'cameras' | 'frames' | 'agents' | 'workflows', string | null>;
  cameras: string[];
  frames: string[];
  agents: string[];
  workflows: string[];
  recordings: { path: string; size: number }[];
  tables?: { path: string; size: number }[];
  errors: Record<string, string>;
}

export interface Info {
  neuroflow: string;
  opennve: string | null;
  /** openNVE comes embedded in the NeuroFlow wheel (tools/embed_opennve.py) */
  opennve_embedded?: boolean;
  /** openNVE embedded and installed separately as well */
  opennve_warning?: string | null;
  python: string;
  platform: string;
  project: { root: string; name: string };
}

export interface ConnectedCamera {
  model: string;
  device_name: string;
  serial: string | null;
  connection: string;
  address: string;
  error: string | null;
  name: string | null;
}

export interface Cameras {
  connected: ConnectedCamera[];
  configured: { name: string; model: string; serial: string | null; role?: 'primary' | 'secondary' | null }[];
  error: string | null;
}

export interface LiveSettings {
  source:
    | { camera: string | { model: string; serial: string | null } }
    | { cameras: string[] }
    | { recording: string; loop?: boolean; speed?: number; start_s?: number };
  window_ms?: number | null;
  frame?: string | null;
  agent?: string | null;
  tiles?: boolean;
  detections?: boolean;
  pixels?: boolean;
  layout?: 'row' | 'column';
  rain?: boolean;
  rain_settings?: RainSettings | null;
  max_rate?: number | null;
  tile_filter?: boolean;
  tile_filter_file?: string | null;
  tile_filter_threshold?: number | null;
}

export interface RainSettings {
  min_rate: number | null;
  min_coverage: number | null;
  min_alignment: number | null;
  min_streaks: number | null;
  min_similarity: number | null;
  min_motion: number | null;
  max_angle: number | null;
  min_verticality: number | null;
  min_fall: number | null;
  on_windows: number;
  off_windows: number;
  block_ms: number;
  scope?: 'all' | 'camera';
}

export type LiveDisplay = Pick<
  LiveSettings,
  'tiles' | 'detections' | 'pixels' | 'layout' | 'rain' | 'max_rate' | 'tile_filter' | 'tile_filter_file' | 'tile_filter_threshold'
>;

export interface RecordingInfo {
  path: string;
  duration_s: number | null;
  seekable: boolean;
  width: number;
  height: number;
  size: number;
  format: string | null;
}

export interface LiveRecording {
  path: string;
  recording: boolean;
  writing: boolean;
  seconds: number;
  events: number;
  seen: number;
  targets: string | null;
  bytes: number;
  max_s: number | null;
  backlog: number;
  error: string | null;
  started: string;
  // several cameras: one file per camera
  files?: (LiveRecording & { camera: string })[];
}

export interface LiveStatus {
  recording?: LiveRecording | null;
  last_recording?: LiveRecording | null;
  running: boolean;
  source: string | null;
  error: string | null;
  finished?: boolean;
  frames?: number;
  synchronized?: boolean | null;
  max_rate?: number | null;
  rate_limited?: string[];
  statistics: Record<string, unknown>;
}

export interface StepParameter {
  name: string;
  default: unknown;
  kind: 'bool' | 'int' | 'float' | 'str' | 'json' | 'any';
  reference: 'frame' | 'agent' | 'cameras' | null;
  choices: string[] | null;
}

export interface StepType {
  type: string;
  kind: 'source' | 'process' | 'sink';
  summary: string;
  description: string;
  parameters: StepParameter[];
  max_threads: number | null;
  default_threads: number | string;
}

export type StepConfig = { type: string; [key: string]: unknown };

export interface WorkflowConfig {
  name: string;
  steps: StepConfig[];
  [key: string]: unknown;
}

export interface Layout {
  [workflow: string]: { positions: [number, number][] };
}

export interface StepStatistics {
  name: string;
  threads: number;
  items: number;
  dropped: number;
  seconds: number;
  mean_ms: number | null;
  [key: string]: unknown;
}

export interface RunStatus {
  name: string;
  running: boolean;
  error: string | null;
  started: number;
  finished: number | null;
  statistics: { workflow: string; seconds: number | null; steps: StepStatistics[] };
  log: string[];
}

export interface UserSettings {
  theme: 'system' | 'light' | 'dark';
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const response = await fetch(url, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const detail = data && typeof data.detail === 'string' ? data.detail : response.statusText;
    throw new Error(detail);
  }
  return data as T;
}

export interface SystemSummary {
  ready: boolean;
  error?: string | null;
  headline?: string | null;
  rows?: [string, string][];
  short?: string | null;
  text?: string | null;
}

export const api = {
  system: (refresh = false, wait = 10) => request<SystemSummary>('GET', `/api/system?wait=${wait}${refresh ? '&refresh=true' : ''}`),
  info: () => request<Info>('GET', '/api/info'),
  project: () => request<ProjectInfo>('GET', '/api/project'),
  cameras: () => request<Cameras>('GET', '/api/cameras'),
  liveStart: (settings: LiveSettings) => request<LiveStatus>('POST', '/api/live/start', settings),
  liveStop: () => request<LiveStatus>('POST', '/api/live/stop'),
  liveStatus: () => request<LiveStatus>('GET', '/api/live/status'),
  liveDisplay: (display: LiveDisplay) => request<LiveStatus>('POST', '/api/live/display', display),
  liveTileFilters: () => request<{ available: boolean; files: string[] }>('GET', '/api/live/tile-filters'),
  liveRain: () => request<{ available: boolean; defaults: Partial<RainSettings> }>('GET', '/api/live/rain'),
  liveSeek: (position_s: number) => request<LiveStatus>('POST', '/api/live/seek', { position_s }),
  liveRecord: (path?: string, max_s?: number | null, only_targets = false) =>
    request<LiveStatus>('POST', '/api/live/record', { path: path || null, max_s: max_s || null, only_targets }),
  liveRecordStop: () => request<LiveStatus>('POST', '/api/live/record/stop'),
  recordingInfo: (path: string) => request<RecordingInfo>('GET', `/api/recordings/info?path=${encodeURIComponent(path)}`),
  steps: () => request<StepType[]>('GET', '/api/steps'),
  workflows: () => request<{ path: string; workflows: WorkflowConfig[]; layout: Layout }>('GET', '/api/workflows'),
  saveWorkflows: (workflows: WorkflowConfig[], layout: Layout) =>
    request<{ path: string; saved: number }>('PUT', '/api/workflows', { workflows, layout }),
  runStart: (name: string) => request<RunStatus>('POST', `/api/workflows/${encodeURIComponent(name)}/start`),
  runStop: (name: string) => request<RunStatus>('POST', `/api/workflows/${encodeURIComponent(name)}/stop`),
  runs: () => request<RunStatus[]>('GET', '/api/runs'),
  settings: () => request<{ settings: UserSettings; path: string }>('GET', '/api/settings'),
  saveSettings: (changes: Partial<UserSettings>) =>
    request<{ settings: UserSettings; path: string }>('PUT', '/api/settings', changes),
};

/** Live images: 4 bytes header length (big endian), JSON header, JPEG. Reconnects on its own. */
export function liveStream(onImage: (header: Record<string, any>, image: Blob) => void): () => void {
  let socket: WebSocket | null = null;
  let closed = false;
  let retry: ReturnType<typeof setTimeout> | undefined;

  const connect = () => {
    const protocol = location.protocol === 'https:' ? 'wss' : 'ws';
    socket = new WebSocket(`${protocol}://${location.host}/api/live/stream`);
    socket.binaryType = 'arraybuffer';
    socket.onmessage = (event) => {
      const data = event.data as ArrayBuffer;
      const length = new DataView(data).getUint32(0);
      const header = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 4, length)));
      onImage(header, new Blob([new Uint8Array(data, 4 + length)], { type: 'image/jpeg' }));
    };
    socket.onclose = () => {
      if (!closed) retry = setTimeout(connect, 1000);
    };
  };
  connect();
  return () => {
    closed = true;
    clearTimeout(retry);
    socket?.close();
  };
}

// ------------------------------------------------------------------ configurations

export type ConfigKind = 'agents' | 'frames' | 'cameras';

export interface SchemaField {
  name: string;
  kind: 'bool' | 'int' | 'float' | 'str' | 'list' | 'object' | 'json' | 'settings';
  nullable: boolean;
  required?: boolean;
  numeric?: boolean;
  default: unknown;
  choices: (string | number)[] | null;
  doc: string;
  item?: string;
  length?: number;
  schema?: Schema;
  enabled_by_default?: boolean;
}

export interface Schema {
  name: string;
  doc: string;
  fields: SchemaField[];
}

export type ConfigItem = Record<string, unknown>;

export interface AgentTest {
  name: string;
  device: string;
  input: { shape: (number | null)[]; dtype: string; name: string };
  outputs: { shape: number[]; dtype: string }[];
  load_ms: number;
  predict_ms: number;
  tested_shape: number[];
}

export const configApi = {
  schemas: () => request<Record<ConfigKind, Schema>>('GET', '/api/schemas'),
  cameraModels: () => request<{ id: string; name: string; settings: Record<string, unknown> }[]>('GET', '/api/camera-models'),
  models: () => request<{ path: string; project_path: string; size: number | null }[]>('GET', '/api/models'),
  list: (kind: ConfigKind) => request<{ path: string; exists: boolean; items: ConfigItem[] }>('GET', `/api/config/${kind}`),
  save: (kind: ConfigKind, items: ConfigItem[]) => request<{ path: string; saved: number }>('PUT', `/api/config/${kind}`, { items }),
  check: (kind: ConfigKind, item: ConfigItem) =>
    request<{ ok: boolean; error: string | null; normalized: ConfigItem | null }>('POST', `/api/config/${kind}/check`, { item }),
  testAgent: (item: ConfigItem) => request<AgentTest>('POST', '/api/agents/test', { item }),
};

// ------------------------------------------------------------------ model tools

export interface ToolField {
  name: string;
  label: string;
  type: 'agent' | 'workflow' | 'frame' | 'recordings' | 'recording' | 'predictions' | 'model' | 'network' | 'text' | 'int' | 'float' | 'bool' | 'choice' | 'choices';
  default?: unknown;
  help?: string;
  required?: boolean;
  advanced?: boolean;
  show_if?: Record<string, unknown>;
  placeholder?: string;
  choices?: string[];
  labels?: Record<string, string>;
  weights?: boolean;
  multiple?: boolean;
  min?: number;
  max?: number;
  step?: number;
}

export interface CompilerInfo {
  kind: string;
  name: string;
  python: string | null;
  version: string | null;
  error: string | null;
  tried?: string[];
}

export interface CompileStatus {
  available: boolean;
  native: boolean;
  reason: string;
  targets?: { name: string; kind: string; label: string; suffix: string; boards: string }[];
  hailo?: CompilerInfo;
  vitis?: CompilerInfo;
}

export interface Tool {
  id: string;
  title: string;
  summary: string;
  command: string;
  fields: ToolField[];
}

export type JobState = 'queued' | 'running' | 'done' | 'failed' | 'cancelled';

export interface Job {
  id: string;
  tool: string;
  params: Record<string, unknown>;
  state: JobState;
  command: string;
  created: string;
  seconds: number | null;
  progress: number | null;
  stage: string | null;
  exit_code: number | null;
  report: Record<string, any> | null;
  lines: number;
}

export interface JobData extends Job {
  since: number;
  log: string[];
}

export interface ModelFile {
  path: string;
  project_path: string;
  size: number | null;
  weights?: boolean;
}

export const toolsApi = {
  tools: () => request<Tool[]>('GET', '/api/tools'),
  compileStatus: () => request<CompileStatus>('GET', '/api/tools/compile/status'),
  command: (tool: string, params: Record<string, unknown>) =>
    request<{ command: string | null; error: string | null }>('POST', '/api/tools/command', { tool, params }),
  jobs: () => request<Job[]>('GET', '/api/jobs'),
  start: (tool: string, params: Record<string, unknown>) => request<Job>('POST', '/api/jobs', { tool, params }),
  job: (id: string, since = 0) => request<JobData>('GET', `/api/jobs/${id}?since=${since}`),
  cancel: (id: string) => request<Job>('POST', `/api/jobs/${id}/cancel`),
  remove: (id: string) => request<{ removed: string }>('DELETE', `/api/jobs/${id}`),
  models: (weights = true) => request<ModelFile[]>('GET', `/api/models?weights=${weights}`),
  useModel: (agent: string, model: string, new_name?: string) =>
    request<Record<string, unknown>>('POST', '/api/agents/use-model', { agent, model, new_name }),
};

// ------------------------------------------------------------------ networks

export const networksApi = {
  agents: () => request<{ agent: string; model: string; exists: boolean; safe_mode: boolean }[]>('GET', '/api/networks/agents'),
  inspect: (path: string, safe = true) =>
    request<any>('GET', `/api/networks/inspect?path=${encodeURIComponent(path)}&safe=${safe}`),
};

/** The values of a weight (float32) and its shape. */
export async function networkValues(path: string, layer: string, weight: number | string, safe = true) {
  const response = await fetch(
    `/api/networks/values?path=${encodeURIComponent(path)}&layer=${encodeURIComponent(layer)}&weight=${encodeURIComponent(String(weight))}&safe=${safe}`,
  );
  if (!response.ok) {
    let message = response.statusText;
    try {
      message = (await response.json()).detail ?? message;
    } catch {
      /* not JSON */
    }
    throw new Error(message);
  }
  const shape = (response.headers.get('X-Shape') ?? '').split(',').filter(Boolean).map(Number);
  return { values: new Float32Array(await response.arrayBuffer()), shape };
}

// ------------------------------------------------------------------ files

export interface FileEntry {
  name: string;
  path: string;
  kind: string;
  link: boolean;
  size: number | null;
  modified: string | null;
  hidden: boolean;
  items?: number | null;
}

export interface TrashEntry extends FileEntry {
  id: string;
  origin: string;
  deleted: string | null;
}

export const filesApi = {
  list: (path = '', hidden = false, search = '') =>
    request<{ path: string; entries: FileEntry[]; places: { path: string; title: string }[]; search?: string }>(
      'GET',
      `/api/files?path=${encodeURIComponent(path)}&hidden=${hidden}&search=${encodeURIComponent(search)}`,
    ),
  preview: (path: string) => request<any>('GET', `/api/files/preview?path=${encodeURIComponent(path)}`),
  mkdir: (folder: string, name: string) => request<FileEntry>('POST', '/api/files/folder', { folder, name }),
  rename: (path: string, name: string) => request<FileEntry>('POST', '/api/files/rename', { path, name }),
  move: (paths: string[], folder: string) => request<FileEntry[]>('POST', '/api/files/move', { paths, folder }),
  remove: (paths: string[]) => request<{ deleted: string[] }>('POST', '/api/files/delete', { paths }),
  trash: () => request<TrashEntry[]>('GET', '/api/files/trash'),
  restore: (ids: string[]) => request<FileEntry[]>('POST', '/api/files/trash/restore', { ids }),
  empty: (ids: string[] = []) => request<{ removed: number }>('POST', '/api/files/trash/empty', { ids }),
};

export const rawUrl = (path: string, download = false) =>
  `/api/files/raw?path=${encodeURIComponent(path)}${download ? '&download=true' : ''}`;

/** Uploads a file (streamed); progress(0..1). abort() stops it. */
export function uploadFile(file: File, folder: string, name: string, overwrite: boolean, progress: (fraction: number) => void) {
  const request = new XMLHttpRequest();
  const done = new Promise<FileEntry>((resolve, reject) => {
    request.open('PUT', `/api/files/upload?folder=${encodeURIComponent(folder)}&name=${encodeURIComponent(name)}&overwrite=${overwrite}`);
    request.upload.onprogress = (event) => event.lengthComputable && progress(event.loaded / event.total);
    request.onload = () => {
      if (request.status >= 200 && request.status < 300) resolve(JSON.parse(request.responseText));
      else {
        let message = request.statusText;
        try {
          message = JSON.parse(request.responseText).detail ?? message;
        } catch {
          /* not JSON */
        }
        reject(Object.assign(new Error(message), { status: request.status }));
      }
    };
    request.onerror = () => reject(new Error('the connection to NeuroFlow was lost'));
    request.onabort = () => reject(Object.assign(new Error('cancelled'), { status: 0 }));
    request.send(file);
  });
  return { done, abort: () => request.abort() };
}

// Saved benchmarks, compared (src/neuroflow/benchmarks.py)
export interface BenchmarkRow {
  key: string;
  runs_on: string | null;
  error: string | null;
  fell_back?: boolean;
  [metric: string]: number | string | boolean | null | undefined;
}

export interface Benchmark {
  id: string;
  source: 'job' | 'file';
  job?: string;
  path?: string;
  error?: string;
  kind?: 'model' | 'workflow';
  name?: string;
  detail?: string | null;
  created?: string | null;
  label?: string;
  precision?: string | null;
  machine?: { label: string; short: string; headline: string; rows: [string, string][]; processor?: string | null; gpu?: string | null };
  rows?: BenchmarkRow[];
}

export interface BenchmarkMetric {
  key: string;
  label: string;
  unit: string;
  higher: boolean | null;
}

export const benchmarksApi = {
  list: () => request<{ benchmarks: Benchmark[]; metrics: Record<'model' | 'workflow', BenchmarkMetric[]> }>('GET', '/api/benchmarks'),
  keep: (id: string, label?: string) => request<{ path: string }>('POST', '/api/benchmarks/keep', { id, label }),
  label: (id: string, label: string) => request<{ ok: boolean }>('POST', '/api/benchmarks/label', { id, label }),
  downloadUrl: (id: string) => `/api/benchmarks/download?id=${encodeURIComponent(id)}`,
};

// openNVE plugins (GET /api/plugins)
export interface PluginInfo {
  name: string;
  description: string;
  installed: boolean;
  version: string | null;
  distribution: string | null;
  error: string | null;
  supported: boolean;
  platforms: string[];
  repository: string | null;
  backends: string[];
  suffixes: string[];
  commands: string[];
  notes: string;
  install: string | null;
  in_catalog: boolean;
}

export const pluginsApi = {
  list: () => request<{ available: boolean; plugins: PluginInfo[]; platform?: string }>('GET', '/api/plugins'),
};
