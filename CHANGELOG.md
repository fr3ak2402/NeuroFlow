# Changelog

## [1.1.0] - unreleased

### Tile thresholds

- New tool **Tile thresholds** (Models): how many tiles a higher `min_events` would save from
  the model and how many detections and blocks it would lose, with the suggested thresholds
  highlighted (needs openNVE with `tile-thresholds`).

### Offline package for Ubuntu ARM64

- The CI builds `neuroflow-deb-arm64`: a `.deb` with Python 3.14 (python-build-standalone),
  NeuroFlow, openNVE and every dependency in `/opt/neuroflow`, commands `neuroflow` and `opennve`;
  installing needs no internet connection (`sudo apt install ./neuroflow_…_arm64.deb`). Checked
  by installing and running it in Ubuntu 22.04 and 24.04 containers without network.
- Without a window toolkit NeuroFlow now opens the browser itself.

### Tile filter

- Live view: switch **Tile filter** with the filter file and an optional threshold; the dropped
  tiles are darkened with a dark red frame, the image says how many tiles go to the model. Can be
  switched while the view runs (`tile_filter`, `tile_filter_file`, `tile_filter_threshold`;
  `GET /api/live/tile-filters`).
- New tool **Tile filter** (Models): trains openNVE's small learned filter that drops the tiles
  in which the agent finds nothing, before the model; the report shows the model work left and the
  detections kept on held-out blocks, compared with `min_events`. The step `tile_filter` (icon
  funnel) goes before the agent in the editor. It learns from what the agent selects or from the
  labels of the recordings (no model), takes a folder or pattern with a random choice of files and
  blocks spread over each file (for large training data), and chooses the threshold on validation
  recordings not used in training. The internal steps of openNVE's analysis tools
  are no longer listed in the editor.

### openNVE embedded

- The CI builds **NeuroFlow wheels with openNVE embedded** (`neuroflow-with-opennve`), one per
  platform of openNVE, with its camera drivers: installing NeuroFlow is enough, `opennve` and
  `ndls` come with it, openNVE's extras are NeuroFlow's (`neuroflow[npu-apple]`, ...).
  `tools/embed_opennve.py` builds them from the NeuroFlow wheel and the openNVE wheels of the
  latest successful openNVE build; a test installs them on macOS, Windows and Linux.
- NeuroFlow warns if openNVE is embedded and installed separately as well; Settings shows
  "(embedded)" next to the openNVE version.

### Neural Engine

- Workflow benchmark: the setting **gpu+npu** (GPU and Neural Engine at the same time, openNVE
  2.0), also in the comparison of benchmarks.

### Dependencies

- The new benchmark, profile, rain and evaluation features need **openNVE 2.0** (the messages
  and guides said 1.3, the version openNVE was going to have).

- Frontend packages updated to their latest versions (Svelte 5.61, Vite 8.4.4, Svelte Flow 2.1,
  Lucide 1.94, svelte-check 4.8.1, ...). TypeScript stays at 6.0.3: svelte-check supports
  TypeScript 7 from 7.1 on, the latest release is 7.0.2.
- Tested with the latest Python packages (FastAPI 0.168, Starlette 1.7, Uvicorn 0.58, Pillow 13,
  pywebview, httpx 0.29).

### Models

- **Workflow benchmark → Profile the steps**: where each step spends its time (busy against
  waiting, the functions that ran most), per setting below the steps of the workflow; button
  **report.txt** with the whole report as text (needs openNVE 2.0 with `--profile`).
- **Workflow benchmark → Batch sizes**: try several batch sizes of the agents in one run
  (`8,32,64,128`: each setting once per batch size; needs openNVE 2.0 with `--batch-size`).
- **Workflow benchmark → GPU / NPU threads**: try several agent threads per accelerator
  (`2,3,4`; needs openNVE 2.0 with `--accelerator-threads`).
- The report of a workflow benchmark with several batch sizes opened with "This page failed to
  open" (each_key_duplicate): "Model alone" has one row per device and batch size, keyed by the
  device only. It now has a Batch column and unique keys.

### Workflows

- The openNVE step **rain** in the workflow editor (icon, choices for *scope*) and a guide section
  *Rain*: rainy blocks are dropped before any processing; thresholds calibrated with `opennve rain`
  (needs openNVE 2.0).
- The optional openNVE step **stereo** (two cameras) in the workflow editor, with icon and a
  guide section *Two cameras* (needs openNVE 2.0).

### Live view

- **Max. event rate** for cameras (million events per second): the Event Rate Controller of the
  sensor drops events above it, before USB; changes apply while the view runs (with
  neuromorphic-drivers that can change the rate limiter of a running SE1-S4), empty: as in
  cameras.json.
- **Rain detection** (switch below the overlays, needs openNVE 2.0): the windows are judged in
  blocks of a second with the features of the workflow step rain (many similar streaks with one
  common direction moving along it, also slanted rain); while it rains the agent pauses.
  A box on the image shows the state and the values of the last block; thresholds, blocks until
  rain / dry and the block length can be set.
- Slower recording speed **0.1×** (slow motion). A window is shown when its start is due, so the
  first window after Start or a jump appears at once; the slider reacts at once at low speeds.

### Models

- New tool **Compile**: models for **Hailo** (`.hef`: Hailo-8L, 8, 10H, 15) and the **DPU of Kria
  boards** (`.xmodel`: KV260, KR260), quantized with recordings by the vendor's compiler (Hailo
  Dataflow Compiler, Vitis AI 3.5) on Linux x86_64 (needs openNVE 2.0: `opennve compile`). The
  form shows which compilers were found (on macOS / Windows: why it is not possible there); the
  report compares the compiled model with the float model, lists notes for the DPU and adds the
  model as a new agent (without device and backend: the plugin chooses them).
- **Settings → Compilers:** whether the Hailo Dataflow Compiler and Vitis AI are installed (version,
  Python, how to install them; on macOS / Windows: only on Linux x86_64).

### Benchmarks

- **CPU, GPU and RAM usage** per device and setting (column *Usage*), optional with the checkbox
  *Measure CPU, GPU and RAM usage* (needs openNVE 2.0; without psutil a hint).
- New page **Compare**: saved benchmarks of several computers side by side — chart per device or
  setting, all numbers, the computers; keep, rename, download and import benchmarks
  (`benchmarks/`).

### Interface

- The **Project** page without the system section; versions and computer are in the settings.
- **Settings** with a menu on the left: Appearance, About (now also Python and platform), Computer,
  **Plugins** (the installed openNVE plugins with version and state, the installable ones with their
  install command).
- **Tidier navigation:** five entries instead of eight — Live, Workflows, Config, Models (tabs Tools,
  Compare, Networks) and Files (tabs Browse, Project); the old addresses (`#/compare`,
  `#/networks`, `#/project`) still work.
- **The same head on every page:** name with help, one line about it, tabs, actions on the right,
  the same height everywhere.

### Fixes

- With FastAPI 0.165+ and opentelemetry-api 1.46 every request failed (500): the OpenTelemetry of
  FastAPI is switched off.

## [1.0.0] - unreleased

The first version: a web interface for openNVE (window or browser).

- **Live view** of a camera, two cameras (sync) or a recording, with frames, tiles and agent
  results; slider and jumping in recordings; recording a camera to `.h5` (all events or only the
  target pixels of the agent).
- **Workflows:** node editor, running with statistics and log.
- **Configuration** of cameras, frames, agents and workflows with checks.
- **Models:** quantize, transfer weights, benchmark devices and whole workflows, evaluate against a
  labeled recording, check the configuration.
- **Networks:** layers, weights and biases of a model.
- **Files:** data, configurations and outputs of the project; upload, preview, rename, trash.
- **Help:** a guide for every page; light, dark and system theme; system information.
