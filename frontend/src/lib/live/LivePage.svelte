<script lang="ts">
  import PageHeader from '../ui/PageHeader.svelte';
  import { onMount } from 'svelte';
  import { Camera, Circle, CircleAlert, CircleStop, CloudRain, Funnel, Columns2, FileVideo, FolderOpen, Link2, Play, RefreshCw, Radio, Rows2, SkipBack, Square } from '@lucide/svelte';
  import { api, liveStream, type Cameras, type LiveDisplay, type LiveSettings, type LiveStatus, type ProjectInfo, type RainSettings, type RecordingInfo } from '../api';
  import Stat from '../ui/Stat.svelte';
  import Toggle from '../ui/Toggle.svelte';

  let { project }: { project: ProjectInfo | null } = $props();

  let kind = $state<'camera' | 'recording'>('recording');
  let cameras = $state<Cameras | null>(null);
  let camera = $state('');
  // a second camera of cameras.json, shown beside the first (for instance connected with the sync cable)
  let second = $state('');
  let layout = $state<'row' | 'column'>('row');
  // #/live?recording=data/x.h5 (from the Files page)
  let recording = $state(new URLSearchParams(location.hash.split('?')[1] ?? '').get('recording') ?? '');
  let loop = $state(true);
  let speed = $state(1);
  let windowMs = $state<number | null>(40);
  // cameras: the most events per second (millions) each camera sends (Event Rate Controller of the sensor)
  let maxRate = $state<number | null>(null);
  let frame = $state('');
  // #/live?agent=name (from the configuration page)
  const linked = new URLSearchParams(location.hash.split('?')[1] ?? '');
  let agent = $state(linked.get('agent') ?? '');
  let tiles = $state(true);
  let detections = $state(true);
  let pixels = $state(true);
  // tile filter (openNVE tile-filter train): drops tiles before the agent
  let filterOn = $state(false);
  let filterAvailable = $state(false);
  let filterFiles = $state<string[]>([]);
  let filterFile = $state('');
  let filterThreshold = $state<number | null>(null);

  // rain detection (openNVE 2.0): while it rains the agent pauses
  let rainOn = $state(false);
  let rainAvailable = $state(false);
  let rainSettings = $state<RainSettings>({
    min_rate: 20, min_coverage: 0.4, min_alignment: 0.3, min_streaks: 20, min_similarity: 0.3, min_motion: 0.4, max_angle: 45,
    min_verticality: null, min_fall: null, on_windows: 2, off_windows: 3, block_ms: 1000, scope: 'all',
  });
  // the thresholds of the rain detection; max: the value must stay below (angle)
  const RAIN_FEATURES = [
    { key: 'min_rate', feature: 'rate', short: 'rate', label: 'Event rate', hint: 'events per ms and megapixel', step: 1, digits: 0, max: false },
    { key: 'min_coverage', feature: 'coverage', short: 'cover', label: 'Coverage', hint: 'share of the image with activity, 0 – 1', step: 0.05, digits: 2, max: false },
    { key: 'min_alignment', feature: 'alignment', short: 'align', label: 'Common direction', hint: 'how strongly one direction dominates, 0 – 1', step: 0.05, digits: 2, max: false },
    { key: 'min_streaks', feature: 'streaks', short: 'streaks', label: 'Similar streaks', hint: 'streaks along the common direction per slice and megapixel', step: 5, digits: 0, max: false },
    { key: 'min_similarity', feature: 'similarity', short: 'similar', label: 'Similarity', hint: 'share of the objects that are similar streaks, 0 – 1', step: 0.05, digits: 2, max: false },
    { key: 'min_motion', feature: 'motion', short: 'motion', label: 'Falling along', hint: 'motion along the streaks, -1 – 1', step: 0.05, digits: 2, max: false },
    { key: 'max_angle', feature: 'angle', short: 'angle', label: 'Max. angle (°)', hint: 'largest angle of the streaks from vertical', step: 5, digits: 0, max: true },
  ] as const;

  let status = $state<LiveStatus | null>(null);

  // the recording slider: before Start the start position, while playing the position
  let info = $state<RecordingInfo | null>(null);
  let measuring = $state(false);
  let startPosition = $state(0);
  let dragging = $state<number | null>(null);
  let playing = $state<string | null>(null); // the recording the running view plays
  let header = $state<Record<string, any>>({});
  const tileFilter = $derived((header.tile_filter ?? null) as null | { file: string; tiles: number; kept: number; threshold: number; ms: number });
  const rain = $derived((header.rain ?? null) as null | {
    raining: boolean;
    features: Record<string, Record<string, number>>;
    thresholds: Record<string, number | null>;
    blocks: number;
    rainy_blocks: number;
    since_s: number | null;
    block_ms: number;
  });
  // the features of the last block (the first camera that has one)
  const rainFeatures = $derived(rain ? (Object.values(rain.features ?? {})[0] ?? null) : null);
  let busy = $state(false);
  let message = $state<string | null>(null);
  let canvas: HTMLCanvasElement | undefined = $state();
  let viewport: HTMLDivElement | undefined = $state();
  let box = $state({ width: 0, height: 0 });
  let imageSize = $state({ width: 0, height: 0 });
  // the image as large as fits, with its aspect ratio
  const displaySize = $derived.by(() => {
    if (!imageSize.width || !box.width) return { width: 0, height: 0 };
    const scale = Math.min(box.width / imageSize.width, box.height / imageSize.height);
    return { width: Math.floor(imageSize.width * scale), height: Math.floor(imageSize.height * scale) };
  });
  let lastImage = $state(0);
  let now = $state(Date.now());

  // cameras: configured ones by name, connected ones without configuration by model and serial
  const cameraOptions = $derived.by(() => {
    const options: { value: string; label: string; detail: string }[] = [];
    for (const c of cameras?.configured ?? []) {
      const connected = cameras?.connected.some((info) => info.name === c.name);
      options.push({ value: `name:${c.name}`, label: c.name, detail: `${c.model}${connected ? ' · connected' : ''}` });
    }
    for (const info of cameras?.connected ?? []) {
      if (info.name) continue;
      options.push({
        value: `device:${info.model}:${info.serial ?? ''}`,
        label: info.device_name || info.model,
        detail: info.error ?? `${info.serial ?? 'unknown serial'} · ${info.connection}`,
      });
    }
    return options;
  });

  // the second camera: only configured ones (their sync role is set in cameras.json)
  const firstName = $derived(camera.startsWith('name:') ? camera.slice(5) : null);
  const secondOptions = $derived((cameras?.configured ?? []).filter((c) => c.name !== firstName));
  const pair = $derived(firstName && second ? [firstName, second] : null);
  const roleOf = (name: string) => cameras?.configured.find((c) => c.name === name)?.role ?? null;
  const pairSynced = $derived(
    pair ? [roleOf(pair[0]), roleOf(pair[1])].sort().join(',') === 'primary,secondary' : false,
  );
  $effect(() => {
    if (second && (second === firstName || !secondOptions.some((c) => c.name === second))) second = '';
  });
  const roleText = (role: string | null | undefined) =>
    role === 'primary' ? 'sync primary (sends the clock)' : role === 'secondary' ? 'sync secondary (takes the clock)' : 'own clock';
  // the cameras of the running view, with their place in the image
  const parts = $derived((Array.isArray(header.cameras) ? header.cameras : []) as any[]);

  const running = $derived(status?.running ?? false);
  const playingThis = $derived(running && playing === recording && kind === 'recording');
  const sliderValue = $derived(
    dragging ?? (playingThis && typeof header.position_s === 'number' ? header.position_s : startPosition),
  );

  // length of the chosen recording (.raw files are decoded once for it)
  let infoTimer: ReturnType<typeof setTimeout> | undefined;
  $effect(() => {
    const path = recording;
    clearTimeout(infoTimer);
    info = null;
    startPosition = 0;
    if (kind !== 'recording' || !path) return;
    infoTimer = setTimeout(async () => {
      measuring = true;
      try {
        const answer = await api.recordingInfo(path);
        if (path === recording) info = answer;
      } catch {
        info = null;
      } finally {
        measuring = false;
      }
    }, 300);
  });

  function clock(seconds: number) {
    const minutes = Math.floor(seconds / 60);
    const rest = seconds - minutes * 60;
    return `${minutes}:${rest.toFixed(1).padStart(4, '0')}`;
  }

  async function jump(position: number) {
    dragging = null;
    if (playingThis) {
      try {
        await api.liveSeek(position);
      } catch (error) {
        message = (error as Error).message;
      }
    } else {
      startPosition = position;
    }
  }
  const stale = $derived(running && lastImage > 0 && now - lastImage > 3000);

  $effect(() => {
    if (!recording && project?.recordings.length) recording = project.recordings[0].path;
  });
  $effect(() => {
    if (!camera && cameraOptions.length) camera = cameraOptions[0].value;
  });

  async function loadCameras() {
    try {
      cameras = await api.cameras();
    } catch (error) {
      message = (error as Error).message;
    }
  }

  function settings(): LiveSettings {
    let source: LiveSettings['source'];
    if (kind === 'recording') {
      source = { recording, loop, speed, start_s: startPosition };
    } else if (pair) {
      source = { cameras: pair };
    } else if (camera.startsWith('name:')) {
      source = { camera: camera.slice(5) };
    } else {
      const [, model, serial] = camera.split(':');
      source = { camera: { model, serial: serial || null } };
    }
    const rainPart = rainAvailable
      ? { rain: rainOn, rain_settings: { ...rainSettings, scope: rainSettings.scope ?? 'all' } }
      : {};
    const ratePart = kind === 'camera' ? { max_rate: maxRate || null } : {};
    const filterPart = filterAvailable
      ? { tile_filter: filterOn && Boolean(frame), tile_filter_file: filterFile || null, tile_filter_threshold: filterThreshold ?? null }
      : {};
    return { source, window_ms: windowMs || null, frame: frame || null, agent: agent || null, tiles, detections, pixels, layout, ...rainPart, ...ratePart, ...filterPart };
  }

  async function start() {
    busy = true;
    message = null;
    header = {};
    try {
      status = await api.liveStart(settings());
      playing = kind === 'recording' ? recording : null;
    } catch (error) {
      message = (error as Error).message;
    } finally {
      busy = false;
    }
  }

  // overlays change at once, without restarting the view
  async function display(change: LiveDisplay) {
    if (!running) return;
    try {
      await api.liveDisplay(change);
      message = null;
    } catch (error) {
      message = (error as Error).message;
      if (change.tile_filter) filterOn = false;
    }
  }

  function loadTileFilters() {
    api
      .liveTileFilters()
      .then((answer) => {
        filterAvailable = answer.available;
        filterFiles = answer.files;
        if (!filterFiles.includes(filterFile)) filterFile = filterFiles[0] ?? '';
      })
      .catch(() => (filterAvailable = false));
  }

  // recording the camera to an HDF5 file
  let recordName = $state('');
  let recordMax = $state<number | null>(null);
  let recordTargets = $state(false);
  // the agent of the running view (target pixels need it)
  const runningAgent = $derived((status as any)?.settings?.agent ?? null);
  let recordBusy = $state(false);
  const recordingNow = $derived(status?.recording ?? null);
  const lastRecording = $derived(status?.last_recording ?? null);
  // the default file name as the server makes it: the camera name, or its serial number
  const recordStem = $derived.by(() => {
    const [type, ...rest] = String(camera || '').split(':');
    const name = type === 'name' ? rest.join(':') : rest[1] || rest[0] || 'camera';
    return name.replace(/[^A-Za-z0-9_.-]+/g, '_').replace(/^_+|_+$/g, '') || 'camera';
  });
  const cameraRunning = $derived(running && kind === 'camera' && !!status?.source?.startsWith('camera'));
  // the cameras of a running view with several cameras
  const runningPair = $derived(
    running && status?.source?.startsWith('cameras ') ? status.source.slice(8).split(' + ') : null,
  );

  async function record() {
    recordBusy = true;
    message = null;
    try {
      let path = recordName.trim();
      if (path && !path.includes('/')) path = `data/recordings/${path}`;
      status = await api.liveRecord(path || undefined, recordMax, recordTargets);
      recordName = '';
    } catch (error) {
      message = (error as Error).message;
    } finally {
      recordBusy = false;
    }
  }

  async function stopRecording() {
    recordBusy = true;
    try {
      status = await api.liveRecordStop();
    } catch (error) {
      message = (error as Error).message;
    } finally {
      recordBusy = false;
    }
  }

  function playRecording(path: string) {
    kind = 'recording';
    recording = path;
  }

  const clockText = (seconds: number) => {
    const m = Math.floor(seconds / 60);
    const s = seconds - m * 60;
    return `${String(m).padStart(2, '0')}:${s.toFixed(1).padStart(4, '0')}`;
  };
  const sizeText = (bytes: number) => (bytes >= 1e9 ? `${(bytes / 1e9).toFixed(2)} GB` : `${(bytes / 1e6).toFixed(1)} MB`);
  const eventsText = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(2)} M` : n >= 1e3 ? `${(n / 1e3).toFixed(1)} k` : String(n));

  async function stop() {
    busy = true;
    try {
      status = await api.liveStop();
    } finally {
      busy = false;
    }
  }

  let decoding = false;
  async function show(h: Record<string, any>, image: Blob) {
    header = h;
    lastImage = Date.now();
    if (decoding || !canvas) return; // drop images while the previous one is drawn
    decoding = true;
    try {
      const bitmap = await createImageBitmap(image);
      if (canvas.width !== bitmap.width || canvas.height !== bitmap.height) {
        canvas.width = bitmap.width;
        canvas.height = bitmap.height;
        imageSize = { width: bitmap.width, height: bitmap.height };
      }
      canvas.getContext('2d')?.drawImage(bitmap, 0, 0);
      bitmap.close();
    } finally {
      decoding = false;
    }
  }

  onMount(() => {
    loadCameras();
    loadTileFilters();
    api
      .liveRain()
      .then((answer) => {
        rainAvailable = answer.available;
        if (answer.available) rainSettings = { ...rainSettings, ...answer.defaults } as RainSettings;
      })
      .catch(() => (rainAvailable = false));
    const observer = new ResizeObserver(([entry]) => {
      box = { width: entry.contentRect.width, height: entry.contentRect.height };
    });
    if (viewport) observer.observe(viewport);
    const close = liveStream(show);
    const poll = setInterval(async () => {
      now = Date.now();
      try {
        status = await api.liveStatus();
      } catch {
        /* the server restarts */
      }
    }, 1000);
    api.liveStatus().then((s) => (status = s));
    return () => {
      close();
      clearInterval(poll);
      observer.disconnect();
    };
  });

  const number = (value: unknown, digits = 0) =>
    typeof value === 'number' ? value.toLocaleString('en-US', { maximumFractionDigits: digits }) : '–';
</script>

<div class="flex h-full flex-col">
  <PageHeader title="Live view" help="live-view" subtitle="Events of a camera, two cameras or a recording, as frames with tiles and agent results.">
    {#snippet actions()}
      {#if running}
        <span class="chip border-emerald-500/30 bg-emerald-500/10 text-emerald-300">
          <span class="size-2 animate-pulse rounded-full bg-emerald-400"></span>
          {status?.source}
        </span>
        {#if parts.length > 1}
          {#if header.synchronized && header.same_time}
            <span class="chip border-emerald-500/30 text-emerald-300 light:text-emerald-700" title="the windows of the cameras have the same time"><Link2 class="size-3.5" />synchronized</span>
          {:else}
            <span class="chip border-amber-500/30 text-amber-300 light:text-amber-700" title={header.same_time ? 'the windows have the same time stamps, but the clocks are not configured as sync primary and secondary' : 'the clocks of the cameras differ by more than a second'}><CircleAlert class="size-3.5" />own clocks</span>
          {/if}
        {/if}
      {:else}
        <span class="chip text-ink-400"><span class="size-2 rounded-full bg-ink-500"></span>stopped</span>
      {/if}
    {/snippet}
  </PageHeader>

  <div class="flex min-h-0 flex-1">
    <!-- settings -->
    <aside class="flex w-80 shrink-0 flex-col gap-5 overflow-y-auto border-r border-ink-800 p-5">
      <section class="flex flex-col gap-3">
        <div class="label">Source</div>
        <div class="grid grid-cols-2 gap-1 rounded-lg border border-ink-700 bg-ink-900 p-1">
          {#each [['recording', 'Recording', FileVideo], ['camera', 'Camera', Camera]] as const as [value, title, Icon]}
            <button
              class={[
                'flex items-center justify-center gap-2 rounded-md py-1.5 text-sm transition',
                kind === value ? 'bg-ink-700 text-ink-50 shadow' : 'text-ink-400 hover:text-ink-200',
              ]}
              onclick={() => (kind = value)}
            >
              <Icon class="size-4" />{title}
            </button>
          {/each}
        </div>

        {#if kind === 'recording'}
          <select class="field" bind:value={recording}>
            {#each project?.recordings ?? [] as file (file.path)}
              <option value={file.path}>{file.path}</option>
            {/each}
          </select>
          <input class="field font-mono text-xs" placeholder="or a path: data/recording.h5" bind:value={recording} />
          <div class="flex items-center justify-between">
            <Toggle bind:checked={loop} label="Loop" />
            <label class="flex items-center gap-2 text-sm text-ink-300">
              Speed
              <select class="field w-20 py-1" bind:value={speed}>
                {#each [0.1, 0.25, 0.5, 1, 2, 4, 8] as value}<option {value}>{value}×</option>{/each}
              </select>
            </label>
          </div>
        {:else}
          <div class="flex gap-2">
            <select class="field" bind:value={camera}>
              {#each cameraOptions as option (option.value)}
                <option value={option.value}>{option.label} — {option.detail}</option>
              {:else}
                <option value="">No camera found</option>
              {/each}
            </select>
            <button class="btn-ghost px-2.5" title="Search again" onclick={loadCameras}><RefreshCw class="size-4" /></button>
          </div>
          {#if cameras?.error}
            <p class="text-xs text-amber-300/90">{cameras.error}</p>
          {/if}
          <label class="flex flex-col gap-1.5 text-sm text-ink-300">
            Second camera
            <select class="field" bind:value={second} disabled={!firstName || !secondOptions.length}>
              <option value="">{firstName ? (secondOptions.length ? 'None' : 'No other camera in cameras.json') : 'Choose a camera of cameras.json first'}</option>
              {#each secondOptions as c (c.name)}<option value={c.name}>{c.name} — {c.model}</option>{/each}
            </select>
          </label>
          {#if pair}
            <div class={['rounded-lg border px-3 py-2 text-xs leading-snug', pairSynced ? 'border-emerald-500/30 bg-emerald-500/5' : 'border-amber-500/30 bg-amber-500/5']}>
              <div class={['flex items-center gap-1.5 font-medium', pairSynced ? 'text-emerald-400' : 'text-amber-300 light:text-amber-700']}>
                {#if pairSynced}<Link2 class="size-3.5" />Synchronized clocks{:else}<CircleAlert class="size-3.5" />Not synchronized{/if}
              </div>
              {#each pair as name (name)}
                <div class="mt-1 text-ink-400"><span class="font-mono text-ink-200">{name}</span>: {roleText(roleOf(name))}</div>
              {/each}
              {#if !pairSynced}
                <p class="mt-1.5 text-ink-400">
                  With the sync cable, set <span class="font-mono">"clock"</span> in cameras.json: <span class="font-mono">internal_with_output_enabled</span> for one camera,
                  <span class="font-mono">external</span> for the other (<a class="text-accent-400 hover:underline" href="#/help/live-view/two-cameras">how</a>). Without it the images are shown side by side, with their own clocks.
                </p>
              {/if}
            </div>
            <div class="grid grid-cols-2 gap-1 rounded-lg border border-ink-700 bg-ink-900 p-1 text-xs">
              {#each [['row', 'Side by side', Columns2], ['column', 'Stacked', Rows2]] as const as [value, title, Icon]}
                <button
                  class={['flex items-center justify-center gap-1.5 rounded-md py-1.5 font-medium transition', layout === value ? 'bg-ink-700 text-ink-50 shadow' : 'text-ink-400 hover:text-ink-200']}
                  onclick={() => {
                    layout = value;
                    display({ layout: value });
                  }}><Icon class="size-3.5" />{title}</button
                >
              {/each}
            </div>
          {/if}
          <label class="flex flex-col gap-1.5 text-sm text-ink-300" title="Event Rate Controller of the sensor: above this rate the camera drops events itself, before USB">
            <span class="flex items-baseline justify-between">Max. event rate <span class="text-[11px] text-ink-500">million events / s</span></span>
            <input
              class="field"
              type="number"
              min="0.01"
              step="0.5"
              placeholder="as in cameras.json"
              bind:value={maxRate}
              onchange={() => display({ max_rate: maxRate || null })}
            />
            {#if cameraRunning && status?.max_rate != null && (status?.rate_limited?.length ?? 0) === 0}
              <span class="text-[11px] text-amber-400">This camera model has no rate limiter.</span>
            {:else}
              <span class="text-[11px] leading-snug text-ink-500">Per camera, in the sensor: above it events are dropped. Changes apply at once; empty: as in cameras.json.</span>
            {/if}
          </label>
        {/if}
      </section>

      <section class="flex flex-col gap-3">
        <div class="label">Display</div>
        <label class="flex flex-col gap-1.5 text-sm text-ink-300">
          Time window (ms)
          <input class="field" type="number" min="1" placeholder="from the camera configuration" bind:value={windowMs} />
        </label>
        <label class="flex flex-col gap-1.5 text-sm text-ink-300">
          Frame
          <select class="field" bind:value={frame}>
            <option value="">{agent ? "The agent's frame configuration" : 'Events (ON green, OFF red)'}</option>
            {#each project?.frames ?? [] as name}<option value={name}>{name}</option>{/each}
          </select>
        </label>
        <label class="flex flex-col gap-1.5 text-sm text-ink-300">
          Agent
          <select class="field" bind:value={agent}>
            <option value="">None</option>
            {#each project?.agents ?? [] as name}<option value={name}>{name}</option>{/each}
          </select>
        </label>
        <div class="flex flex-col gap-2.5 rounded-lg border border-ink-700/70 bg-ink-900/50 p-3">
          <div class="label">Overlays</div>
          <Toggle bind:checked={tiles} label="Tile grid" onchange={(on) => display({ tiles: on })} />
          <div class={['flex flex-col gap-2.5', !agent && 'pointer-events-none opacity-40']} title={agent ? '' : 'Choose an agent'}>
            <Toggle bind:checked={detections} onchange={(on) => display({ detections: on })}>
              <span class="flex items-center gap-2"><span class="size-2.5 rounded-sm ring-2 ring-amber-400"></span>Detected tiles</span>
            </Toggle>
            <Toggle bind:checked={pixels} onchange={(on) => display({ pixels: on })}>
              <span class="flex items-center gap-2"><span class="size-2.5 rounded-sm bg-pink-500"></span>Target pixels</span>
            </Toggle>
          </div>
        </div>
        <div
          class={['flex flex-col gap-2.5 rounded-lg border border-ink-700/70 bg-ink-900/50 p-3', !rainAvailable && 'opacity-50']}
          title={rainAvailable ? '' : 'Needs openNVE 2.0 or newer (the step rain)'}
        >
          <Toggle bind:checked={rainOn} disabled={!rainAvailable} onchange={(on) => display({ rain: on })}>
            <span class="flex items-center gap-2"><CloudRain class="size-3.5 text-sky-400" />Rain detection</span>
          </Toggle>
          <p class="text-[11px] leading-snug text-ink-500">
            {rainAvailable
              ? `Judges blocks of ${rainSettings.block_ms / 1000} s; while it rains the agent pauses.`
              : 'Needs openNVE 2.0 or newer (the step rain).'}
          </p>
          {#if rainAvailable}
            <details class="group text-xs text-ink-300">
              <summary class="cursor-pointer select-none text-ink-400 hover:text-ink-200">Thresholds</summary>
              <div class="mt-2 flex flex-col gap-2">
                {#each RAIN_FEATURES as item (item.key)}
                  <label class="flex items-center justify-between gap-2" title={item.hint}>
                    <span>{item.label}</span>
                    <input
                      class="field w-20 py-1 text-right font-mono text-xs"
                      type="number"
                      step={item.step}
                      placeholder="off"
                      bind:value={rainSettings[item.key]}
                    />
                  </label>
                {/each}
                <label class="flex items-center justify-between gap-2" title="Rainy blocks in a row before rain counts">
                  <span>Blocks until rain</span>
                  <input class="field w-20 py-1 text-right font-mono text-xs" type="number" min="1" bind:value={rainSettings.on_windows} />
                </label>
                <label class="flex items-center justify-between gap-2" title="Dry blocks in a row before rain stops">
                  <span>Blocks until dry</span>
                  <input class="field w-20 py-1 text-right font-mono text-xs" type="number" min="1" bind:value={rainSettings.off_windows} />
                </label>
                <label class="flex items-center justify-between gap-2">
                  <span>Block (ms)</span>
                  <input class="field w-20 py-1 text-right font-mono text-xs" type="number" min="100" step="100" bind:value={rainSettings.block_ms} />
                </label>
                <p class="text-[11px] leading-snug text-ink-500">
                  Empty: not used. A block is rainy when every value is reached. Calibrate with
                  <span class="font-mono">opennve rain --rain … --dry …</span>; changes apply with Start / Apply settings.
                </p>
              </div>
            </details>
          {/if}
        </div>
        <div
          class={['flex flex-col gap-2.5 rounded-lg border border-ink-700/70 bg-ink-900/50 p-3', (!filterAvailable || !filterFiles.length) && 'opacity-60']}
        >
          <Toggle
            bind:checked={filterOn}
            disabled={!filterAvailable || !filterFiles.length || !frame}
            onchange={(on) => display({ tile_filter: on, tile_filter_file: filterFile || null })}
          >
            <span class="flex items-center gap-2"><Funnel class="size-3.5 text-rose-400" />Tile filter</span>
          </Toggle>
          <p class="text-[11px] leading-snug text-ink-500">
            {#if !filterAvailable}
              Needs openNVE with tile-filter.
            {:else if !filterFiles.length}
              No tile filter in the project yet: train one under Models → Tile filter.
            {:else if !frame}
              Needs a frame with tiles.
            {:else}
              Drops tiles before the model; dropped tiles are dark with a red frame.
            {/if}
          </p>
          {#if filterAvailable && filterFiles.length}
            <label class="flex flex-col gap-1 text-xs text-ink-300">
              <span>Filter</span>
              <select
                class="field py-1 font-mono text-xs"
                bind:value={filterFile}
                onchange={() => filterOn && display({ tile_filter_file: filterFile || null })}
              >
                {#each filterFiles as file (file)}<option value={file}>{file}</option>{/each}
              </select>
            </label>
            <label class="flex items-center justify-between gap-2 text-xs text-ink-300" title="Lower keeps more tiles; empty: the filter's own threshold">
              <span>Threshold</span>
              <input
                class="field w-20 py-1 text-right font-mono text-xs"
                type="number"
                min="0"
                max="1"
                step="0.01"
                placeholder={tileFilter ? String(tileFilter.threshold) : 'own'}
                bind:value={filterThreshold}
                onchange={() => filterOn && display({ tile_filter_threshold: filterThreshold ?? null })}
              />
            </label>
          {/if}
        </div>
      </section>

      {#if kind === 'camera'}
        <section class="flex flex-col gap-2.5">
          <div class="label flex items-center gap-1.5">Record</div>
          {#if recordingNow}
            <div class="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2.5">
              <div class="flex items-center gap-2">
                <span class="relative flex size-2.5"><span class="absolute inline-flex size-full animate-ping rounded-full bg-rose-500 opacity-60"></span><span class="relative inline-flex size-2.5 rounded-full bg-rose-500"></span></span>
                <span class="font-mono text-sm font-medium text-rose-200 light:text-rose-700">REC {clockText(recordingNow.seconds)}</span>
                {#if recordingNow.max_s}<span class="ml-auto text-[11px] text-ink-400">of {clockText(recordingNow.max_s)}</span>{/if}
              </div>
              {#each recordingNow.files ?? [recordingNow] as file (file.path)}
                <div class="mt-1 truncate font-mono text-[11px] text-ink-300" title={file.path}>{file.path}</div>
              {/each}
              <div class="mt-1 flex gap-3 font-mono text-[11px] text-ink-400">
                <span>{eventsText(recordingNow.events)}{recordingNow.targets ? ` of ${eventsText(recordingNow.seen)}` : ''} events</span><span>{sizeText(recordingNow.bytes)}</span>
              </div>
              {#if recordingNow.targets}<div class="mt-0.5 text-[11px] text-ink-400">target pixels of “{recordingNow.targets}”</div>{/if}
              {#if recordingNow.backlog > 20}
                <div class="mt-1 text-[11px] text-amber-300 light:text-amber-700">writing is behind ({recordingNow.backlog} windows waiting)</div>
              {/if}
              {#if recordingNow.max_s}
                <div class="mt-2 h-1 overflow-hidden rounded-full bg-ink-800"><div class="h-full bg-rose-500" style={`width:${Math.min(100, (recordingNow.seconds / recordingNow.max_s) * 100)}%`}></div></div>
              {/if}
            </div>
            <button class="btn-danger w-full" disabled={recordBusy} onclick={stopRecording}><Square class="size-3.5 fill-current" />Stop recording</button>
          {:else}
            <input
              class="field w-full font-mono text-xs"
              placeholder={runningPair
                ? `data/recordings/<camera>_<date>_<time>${recordTargets ? '_targets' : ''}.h5`
                : `data/recordings/${recordStem}_<date>_<time>${recordTargets ? '_targets' : ''}.h5`}
              bind:value={recordName}
              disabled={!cameraRunning}
              title={runningPair ? 'one file per camera: <name>_<camera>.h5 (empty: the names shown)' : 'file name or path in the project (empty: the name shown)'}
            />
            {#if runningPair}<p class="-mt-1 text-[11px] text-ink-500">One file per camera: {runningPair.join(', ')}.</p>{/if}
            <div class="grid grid-cols-2 gap-1 rounded-lg border border-ink-700 bg-ink-900 p-1 text-xs">
              <button
                class={['rounded-md px-2 py-1.5 font-medium transition', !recordTargets ? 'bg-ink-700 text-ink-50 shadow' : 'text-ink-400 hover:text-ink-200']}
                disabled={!cameraRunning}
                onclick={() => (recordTargets = false)}>All events</button
              >
              <button
                class={['rounded-md px-2 py-1.5 font-medium transition', recordTargets ? 'bg-ink-700 text-ink-50 shadow' : 'text-ink-400 hover:text-ink-200']}
                disabled={!cameraRunning}
                title="Only the events at the pixels where the agent sees a target class (an insect)"
                onclick={() => (recordTargets = true)}>Target pixels only</button
              >
            </div>
            {#if recordTargets}
              <p class={['text-[11px] leading-snug', cameraRunning && !runningAgent ? 'text-amber-300 light:text-amber-700' : 'text-ink-500']}>
                {cameraRunning && !runningAgent
                  ? 'Choose an agent and press Apply settings: its target pixels decide which events are kept.'
                  : `Only events at the pixels where ${runningAgent ? `“${runningAgent}”` : 'the agent'} sees a target class (as Target pixels shows them).`}
              </p>
            {/if}
            <div class="flex items-center gap-2">
              <label class="flex items-center gap-2 text-xs text-ink-400">
                Stop after
                <input class="field w-20 py-1 font-mono text-xs" type="number" min="1" step="1" placeholder="–" bind:value={recordMax} disabled={!cameraRunning} />
                s
              </label>
              <button
                class="btn-ghost ml-auto border-rose-500/40 text-rose-300 hover:bg-rose-500/10 light:text-rose-700"
                disabled={!cameraRunning || recordBusy || (recordTargets && !runningAgent)}
                title={cameraRunning ? 'Write the events of the camera to an HDF5 file' : 'Start the camera first'}
                onclick={record}
              >
                <Circle class="size-3.5 fill-rose-500 text-rose-500" />Record
              </button>
            </div>
            {#if !cameraRunning}<p class="text-[11px] text-ink-500">Start the camera to record its events to an .h5 file.</p>{/if}
          {/if}
          {#if lastRecording && !recordingNow}
            <div class="rounded-lg border border-ink-800 bg-ink-900/50 px-3 py-2 text-xs">
              <div class={lastRecording.error ? 'text-rose-400' : lastRecording.writing ? 'text-ink-300' : 'text-emerald-400'}>
                {lastRecording.error ? `Failed: ${lastRecording.error}` : lastRecording.writing ? 'Writing the rest…' : 'Saved'}
              </div>
              {#each lastRecording.files ?? [lastRecording] as file (file.path)}
                <div class="mt-0.5 flex items-center gap-2">
                  <span class="min-w-0 flex-1 truncate font-mono text-[11px] text-ink-200" title={file.path}>{file.path}</span>
                  {#if lastRecording.files && !lastRecording.writing && !file.error}
                    <button class="flex shrink-0 items-center gap-1 text-[11px] text-accent-400 hover:underline" title={`Play ${(file as any).camera ?? file.path}`} onclick={() => playRecording(file.path)}><Play class="size-3" />Play</button>
                  {/if}
                </div>
              {/each}
              <div class="mt-0.5 font-mono text-[11px] text-ink-500">
                {clockText(lastRecording.seconds)} · {eventsText(lastRecording.events)}{lastRecording.targets ? ` of ${eventsText(lastRecording.seen)}` : ''} events · {sizeText(lastRecording.bytes)}
              </div>
              {#if lastRecording.targets}<div class="mt-0.5 text-[11px] text-ink-500">only target pixels of “{lastRecording.targets}”</div>{/if}
              {#if !lastRecording.writing && !lastRecording.error}
                <div class="mt-1.5 flex gap-3">
                  {#if !lastRecording.files}
                    <button class="flex items-center gap-1 text-accent-400 hover:underline" onclick={() => playRecording(lastRecording!.path)}><Play class="size-3" />Play</button>
                  {/if}
                  <a class="flex items-center gap-1 text-accent-400 hover:underline" href={`#/files?path=${encodeURIComponent(lastRecording.path.split('/').slice(0, -1).join('/'))}`}><FolderOpen class="size-3" />Files</a>
                </div>
              {/if}
            </div>
          {/if}
        </section>
      {/if}

      <div class="mt-auto flex flex-col gap-3">
        {#if message || status?.error}
          <div class="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
            {message ?? status?.error}
          </div>
        {/if}
        {#if running}
          <button class="btn-danger w-full py-2.5" disabled={busy} onclick={stop}>
            <CircleStop class="size-4" />Stop
          </button>
        {:else}
          <button
            class="btn-primary w-full py-2.5"
            disabled={busy || (kind === 'recording' ? !recording : !camera)}
            onclick={start}
          >
            <Play class="size-4" />Start
          </button>
        {/if}
        {#if running}
          <button class="btn-ghost w-full" disabled={busy} onclick={start}>Apply settings</button>
        {/if}
      </div>
    </aside>

    <!-- image -->
    <section class="relative flex min-w-0 flex-1 flex-col">
      <div class="relative flex min-h-0 flex-1 overflow-hidden bg-ink-950 p-6">
        <div
          class="pointer-events-none absolute inset-0 opacity-40"
          style="background-image: radial-gradient(var(--color-ink-800) 1px, transparent 1px); background-size: 20px 20px"
        ></div>
        {#if recordingNow}
          <div class="absolute top-4 left-4 z-10 flex items-center gap-2 rounded-full bg-black/60 px-3 py-1 font-mono text-xs text-white backdrop-blur">
            <span class="size-2 animate-pulse rounded-full bg-rose-500"></span>REC {clockText(recordingNow.seconds)}
          </div>
        {/if}
        {#if tileFilter}
          <div class="absolute bottom-4 left-4 z-10 flex items-center gap-1.5 rounded-full bg-black/60 px-3 py-1 font-mono text-xs text-white backdrop-blur">
            <Funnel class="size-3.5 text-rose-300" />
            {tileFilter.kept} / {tileFilter.tiles} tiles to the model ({tileFilter.tiles ? Math.round((100 * tileFilter.kept) / tileFilter.tiles) : 100} %)
            · {number(tileFilter.ms, 2)} ms
          </div>
        {/if}
        {#if rain}
          <div
            class={[
              'absolute top-4 right-4 z-10 flex flex-col items-end gap-1 rounded-xl px-3 py-2 text-xs backdrop-blur',
              rain.raining ? 'bg-sky-500/25 text-sky-50 ring-1 ring-sky-400/60' : 'bg-black/55 text-white/80',
            ]}
          >
            <div class="flex items-center gap-1.5 font-medium">
              <CloudRain class={['size-4', rain.raining ? 'text-sky-300' : 'text-white/50']} />
              {#if rain.raining}
                Rain{rain.since_s != null && header.position_s != null ? ` since ${clock(rain.since_s)}` : ''} · agent paused
              {:else}
                {rain.blocks ? 'No rain' : 'Rain detection: first block…'}
              {/if}
            </div>
            {#if rainFeatures}
              <div class="grid grid-cols-4 gap-x-2.5 gap-y-0.5 font-mono text-[10px] tabular-nums">
                {#each RAIN_FEATURES as item (item.key)}
                  {@const value = rainFeatures[item.feature] ?? 0}
                  {@const limit = rain.thresholds[item.feature]}
                  {@const reached = limit != null && (item.max ? Math.abs(value) <= limit : value >= limit)}
                  <span class={limit == null ? 'text-white/40' : reached ? 'text-sky-200' : 'text-white/60'} title={`${item.label}: threshold ${limit ?? 'off'}`}>
                    {item.short} {value.toFixed(item.digits)}{item.max ? '°' : ''}
                  </span>
                {/each}
              </div>
            {/if}
          </div>
        {/if}
        <div bind:this={viewport} class="relative flex min-h-0 min-w-0 flex-1 items-center justify-center">
        <div class="relative" style:width={`${displaySize.width}px`} style:height={`${displaySize.height}px`}>
        <canvas
          bind:this={canvas}
          class={[
            'relative rounded-lg shadow-2xl shadow-black/60 ring-1 ring-ink-700 transition-opacity',
            lastImage ? 'opacity-100' : 'opacity-0',
            stale && 'opacity-60',
          ]}
          style:image-rendering="pixelated"
          style:width={`${displaySize.width}px`}
          style:height={`${displaySize.height}px`}
        ></canvas>
        {#if parts.length > 1 && lastImage && header.width}
          {#each parts as part (part.name)}
            <div
              class="pointer-events-none absolute flex items-center gap-1.5 rounded-md bg-black/60 px-2 py-0.5 font-mono text-[11px] text-white backdrop-blur"
              style:left={`calc(${(part.x / header.width) * 100}% + 8px)`}
              style:top={`calc(${(part.y / header.height) * 100}% + 8px)`}
            >
              {part.name}
              {#if part.role}<span class="text-white/60">{part.role}</span>{/if}
              <span class="text-white/60">{part.empty ? 'no events' : `${eventsText(part.events)} ev`}</span>
            </div>
          {/each}
        {/if}
        </div>
        </div>
        {#if !lastImage}
          <div class="absolute flex flex-col items-center gap-3 text-ink-500">
            <Radio class="size-10" />
            <p class="text-sm">{running ? 'Waiting for the first window…' : 'Choose a source and press Start.'}</p>
          </div>
        {/if}
      </div>

      {#if kind === 'recording' && (info?.seekable || measuring)}
        <div class="flex items-center gap-3 border-t border-ink-800 bg-ink-900 px-5 py-2.5">
          <button
            class="rounded-md p-1.5 text-ink-400 transition hover:bg-ink-800 hover:text-ink-100"
            title="To the start"
            disabled={!info}
            onclick={() => jump(0)}
          >
            <SkipBack class="size-4" />
          </button>
          {#if info?.duration_s}
            <input
              type="range"
              class="slider h-1.5 min-w-0 flex-1 cursor-pointer appearance-none rounded-full"
              min="0"
              max={info.duration_s}
              step="0.01"
              value={sliderValue}
              style={`--progress: ${(sliderValue / info.duration_s) * 100}%`}
              aria-label="Position in the recording"
              oninput={(e) => (dragging = Number(e.currentTarget.value))}
              onchange={(e) => jump(Number(e.currentTarget.value))}
            />
            <span class="w-36 shrink-0 text-right font-mono text-xs tabular-nums text-ink-300">
              {clock(sliderValue)} / {clock(info.duration_s)}
            </span>
            {#if !playingThis && startPosition > 0}
              <span class="chip shrink-0 text-[11px]">starts at {clock(startPosition)}</span>
            {/if}
          {:else}
            <div class="h-1.5 flex-1 animate-pulse rounded-full bg-ink-700"></div>
            <span class="shrink-0 text-xs text-ink-400">measuring the length…</span>
          {/if}
        </div>
      {/if}

      <footer class="grid grid-cols-3 gap-px border-t border-ink-800 bg-ink-800 lg:grid-cols-6">
        <Stat title="Frames / s" value={number(header.fps, 1)} />
        <Stat title="Events / s" value={number(header.events_per_s)} />
        <Stat title="Events in window" value={number(header.events)} />
        <Stat title="Window" value={header.window_ms ? `${number(header.window_ms, 1)} ms` : '–'} />
        <Stat
          title={header.agent ? `Model ${header.agent}` : 'Processing / window'}
          value={header.inference_ms != null ? `${number(header.inference_ms, 1)} ms` : header.process_ms != null ? `${number(header.process_ms, 1)} ms` : '–'}
        />
        <Stat
          title="Detections"
          value={header.agent || header.selected_tiles != null ? `${number(header.selected_tiles)} tiles` : '–'}
          hint={header.target_pixels ? `${number(header.target_pixels)} px` : undefined}
          highlight={Boolean(header.selected_tiles)}
        />
      </footer>
    </section>
  </div>
</div>
