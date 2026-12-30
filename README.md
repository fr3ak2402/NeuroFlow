# NeuroFlow

Neuromorphic processing workflows: a user interface for [openNVE](https://github.com/fr3ak2402/openNVE), as a desktop window or in the browser.

- **Live view:** show an event camera or a recording (`.raw`, `.h5`), start and stop it, and choose the time window, the frame configuration (time surface, binary, count, tile grid) and an agent whose results are drawn (selected tiles, target pixels). The view shows frames per second, events per second and model time. For recordings a slider shows the position: drag it before starting to choose where playback begins, or while it runs to jump (needs openNVE with `RecordingReader.seek`). **Two cameras** at once (for instance connected with the sync cable: sync primary and secondary from `cameras.json`), their windows of the same time side by side or stacked. With a camera, **Record** writes its events to an `.h5` file (name, optional maximum length, REC indicator, then Play or open in Files) — all events, or **only those at the target pixels** of the view's agent (the insect pixels).
- **Workflow editor:** build openNVE workflows from nodes, as in Unreal Blueprints. Every openNVE step type is a node, including steps of plugins, with its parameters and defaults. Steps are connected into a chain, saved to `workflows.json` and run from the editor. While a workflow runs, each node shows its items and time per item, and the log appears below the canvas. A `preview` step shows a running workflow in the live view.
- **Configuration:** create and edit agents (`agents.json`), frame configurations (`frames.json`) and cameras (`cameras.json`) in forms.
  - The forms come from the openNVE configuration classes, with every field, its default, its allowed values and its description. New openNVE options appear without a NeuroFlow update.
  - Each configuration is checked with openNVE while you edit.
  - Models in the project are suggested for agents.
  - Camera driver settings follow the chosen camera model.
  - Agents can be tested (load the model and run it once: device, input and output shapes, times) and opened in the live view.
  - Any configuration can also be edited as JSON.
- **Models** (tabs Tools, Compare, Networks): run openNVE's model tools from forms, as background jobs with a live log, a progress bar and a report.
  - **Quantize:** int8 TensorFlow Lite model of an agent, calibrated with recordings or trained with the int8 rounding (QAT, with target share and weight). The report shows the agreement with the float model, the IoU per target class, the size and, for QAT, the training per epoch. The quantized model can be added as a new agent or replace the agent's model with one click.
  - **Compile:** model for Hailo (`.hef`: Hailo-8L, 8, 10H, 15) or the DPU of Kria boards (`.xmodel`: KV260, KR260), quantized with recordings by the vendor's compiler (Hailo Dataflow Compiler, Vitis AI 3.5; on Linux x86_64, each with its own Python). Shows which compilers were found, compares the compiled model with the float model and adds it as a new agent.
  - **Transfer weights:** copy trained weights (`.weights.h5`, `.h5`, `.keras`) into another network such as `UNet` and compare the outputs.
  - **Benchmark:** CPU, GPU and NPU of an agent: time per input and equal results. *CPU + GPU at the same time* shares the inputs between both, as a workflow with `"device": ["gpu", "cpu"]` does; the report shows the split and whether it beats the best single device (needs openNVE with combined benchmarks).
  - **Workflow benchmark:** a workflow once per device setting (`cpu`, `gpu`, `gpu+cpu`, `npu`, `npu+cpu`): time, tiles per second, same events as the CPU, tiles per device, the fastest setting; frames and the model alone (`opennve benchmark-workflow`, needs openNVE 2.0).
  - **Compare benchmarks** (tab Compare): saved benchmarks of several computers side by side — chart per device or setting, all numbers, the computers; keep, download and import benchmarks.
  - **Evaluate:** the events a workflow found (CSV) against a labeled recording (`.h5` with labels), event by event: true / false positives, false negatives, true negatives, precision, recall, F1, IoU, per label, over time and where on the sensor (`opennve evaluate`, needs openNVE 2.0).
  - **Check configuration:** validate the configuration files and load the agents' models.
  - Each form shows the equivalent `opennve` command. Jobs run in their own process (cancel stops them) and are kept in `.neuroflow/jobs/` of the project.
- **Networks** (Models → Networks): the layers of a model as a graph (Keras, also subclassed models such as `UNet` with their skip connections; TensorFlow Lite with int8 quantization; weight files): configuration, inputs and outputs of each layer, weights and biases with statistics, histogram, bars and filter heatmaps (needs openNVE with `inspect_network`).
- **Files** (tabs Browse, Project): the files of the project folder (recordings, configuration, models, outputs): browse, search, upload files and folders (drag and drop, streamed, with progress), download, rename, move, delete into a trash with restore; preview of recordings (length, sensor), CSV tables, JSON, text, images, with links to the live view, Networks and Config.
- **Project** (Files → Project): the configuration files and the recordings of the project folder.
- **Help** (bottom left): a guide to every page, field and tool, with search (`Ctrl+K`). The **?** next to each page title opens its part. The guide is [`docs/guide/`](docs/guide/01-getting-started.md) of this repository, built into the app.
- **Settings** (gear at the bottom left): appearance (light, dark or system theme), versions, the computer, the openNVE plugins (installed with version and state, installable with their command) and the compilers for Hailo and Kria (installed or not, version, Python). Settings belong to the user, not the project. They are stored in `settings.json` in the configuration folder of the user (macOS `~/Library/Application Support/NeuroFlow`, Windows `%APPDATA%\NeuroFlow`, Linux `~/.config/neuroflow`).

![Live view with an agent](docs/live-view.png)
![Workflow editor](docs/workflow-editor.png)
![Configuration of an agent](docs/configuration.png)
![Live view in the light theme](docs/live-view-light.png)

![Recording slider](docs/live-slider.png)

![Models: quantization with QAT](docs/models.png)

![Help](docs/help.png)

![Networks](docs/networks.png)

![Files](docs/files.png)

![Compare benchmarks](docs/compare-benchmarks.png)

![Settings](docs/settings.png)

## Installation

NeuroFlow needs Python 3.14. **openNVE comes with it**: the wheels `neuroflow-with-opennve` of the CI contain openNVE with its camera drivers, one wheel per platform (macOS Apple silicon and Intel, Windows x64, Linux x86_64 and ARM64). Download the artifact, unpack it, and let pip pick the wheel of your computer:

```sh
pip install --find-links neuroflow-with-opennve --only-binary neuroflow neuroflow
neuroflow --version
opennve version                    # openNVE's command line comes with it
```

or install the file of your platform directly (`pip install neuroflow-1.1.0-cp314-cp314-macosx_11_0_arm64.whl`). The extras of openNVE are extras of NeuroFlow: `pip install "neuroflow-...whl[npu-apple]"` for the Apple Neural Engine, `[tensorflow]`, `[pytorch]`, `[pandas]`, `[hdf5]`, `[npu-intel]`, `[npu-qualcomm]`.

Do not install openNVE separately as well: both would use the same files, and `pip uninstall opennve` would remove NeuroFlow's openNVE too. NeuroFlow warns at the start if it finds both (and Settings shows "openNVE … (embedded)"). If openNVE is installed already: `pip uninstall opennve`, then install NeuroFlow.

**Offline on Ubuntu ARM64** (Raspberry Pi, Jetson, Kria; Ubuntu 22.04 or newer): the CI artifact `neuroflow-deb-arm64` is a `.deb` with Python 3.14, NeuroFlow, openNVE and every dependency, so installing needs no internet connection and no Python on the computer:

```sh
sudo apt install ./neuroflow_1.1.0-1_arm64.deb    # installs to /opt/neuroflow
neuroflow --version
opennve version
cd my-project && neuroflow                         # opens the browser; on a computer without display: neuroflow --web --host 0.0.0.0
sudo apt remove neuroflow                          # removes it again
```

The package has OpenCV without its GUI part (no libGL needed) and no window: NeuroFlow opens the browser (a window needs GTK or Qt for the system's Python). Extras (TensorFlow, PyTorch) are not in it. `tools/build_deb.sh` builds the package.

**From source** (development), NeuroFlow needs openNVE installed separately, as described in its [installation guide](https://github.com/fr3ak2402/openNVE/wiki/Installation):

```sh
pip install "neuroflow @ git+https://github.com/fr3ak2402/NeuroFlow"
```

A source install builds the user interface and needs [Node.js](https://nodejs.org) 20 or newer (`npm`). `tools/embed_opennve.py` builds the wheels with openNVE from the NeuroFlow wheel (`neuroflow-wheel`) and openNVE wheels; the CI takes them from the latest successful openNVE build of `main` (or of another branch or build when started by hand).

**The window** uses the web view of the operating system through [pywebview](https://pywebview.flowrl.com):

- macOS: WebKit, nothing to install.
- Windows: Edge WebView2, part of Windows 10 and 11.
- Linux: Qt (`pip install "pywebview[qt]"`), or GTK (`pip install "pywebview[gtk]"` plus WebKitGTK, for instance `sudo apt install gir1.2-webkit2-4.1`).

Without them, use `--web`.

## Usage

```sh
neuroflow                          # window, the current folder is the project
neuroflow path/to/project          # another project folder
neuroflow --web                    # in the browser: http://localhost:8765
neuroflow --web --host 0.0.0.0     # reachable from other computers, for instance on a Raspberry Pi or Kria board
```

The project folder holds the openNVE configuration files, directly or in `config/`. Other files can be chosen with `--cameras`, `--frames`, `--agents` and `--workflows`. Recordings are found in the project folder and its subfolders.

**Configuration.** Choose Agents, Frames or Cameras at the top, a configuration on the left, and edit it on the right. Fields that are not set use their default (shown in grey), and the arrow next to a field resets it. Files are written only with the fields that are set. `Ctrl+S` saves; a configuration that openNVE does not accept is not saved, and the message names it. A new `agents.json`, `frames.json` or `cameras.json` is created in `config/` (or the project folder).

**Workflow editor.** Click a step in the list on the left to append it, or drag it onto the canvas and connect its output (right) to the input (left) of the next step. openNVE runs a workflow as a chain, so every step has at most one input and one output, and the chain starts with a source (camera, recording). Select a step to edit its parameters on the right. Values are written to `workflows.json` only if they differ from the default, and the arrow next to a value resets it. `Ctrl+S` saves, and **Run** saves and starts the workflow. Node positions are kept in `.neuroflow/layout.json`, so `workflows.json` stays a plain openNVE file that `opennve workflow run` can run (except for `preview` steps, which only exist in NeuroFlow).

## Development

```sh
pip install -e ".[test]"           # builds the user interface once (npm)
neuroflow --web --no-browser       # the server on port 8765
cd frontend && npm run dev         # the user interface with hot reload on http://localhost:5173
```

- `frontend/`: Svelte 5, TypeScript, Tailwind CSS 4, [Svelte Flow](https://svelteflow.dev). `npm run build` writes to `src/neuroflow/static`, and `npm run check` checks the types.
- `src/neuroflow/`: FastAPI server (`server.py`), live view (`live.py`), workflows and the `preview` step (`workflows.py`), configuration forms (`configs.py`), project files (`project.py`), command line (`cli.py`).
- `python -m pytest`: tests of the API with a synthetic recording.

### API

| | |
|---|---|
| `GET /api/files?path=&search=&hidden=` | the files of a folder (or found by name) and the usual folders |
| `PUT /api/files/upload?folder=&name=&overwrite=` | upload a file (the request body, streamed to disk; `name` may contain folders) |
| `GET /api/files/preview`, `GET /api/files/raw?download=` | preview (text, JSON, CSV rows); the file itself |
| `POST /api/files/folder`, `/rename`, `/move`, `/delete` | new folder, rename, move, delete (into `.neuroflow/trash`) |
| `GET /api/files/trash`, `POST /api/files/trash/restore`, `/trash/empty` | the trash |
| `GET /api/networks/agents`, `GET /api/networks/inspect?path=` | the agents and their models; layers, connections and weight statistics of a model |
| `GET /api/networks/values?path=&layer=&weight=` | the values of a weight (float32 bytes, shape in `X-Shape`) |
| `GET /api/system` | the computer: processor, cores, RAM, GPUs, NPUs, LiteRT (`?refresh=true` searches again) |
| `GET /api/project` | names of the cameras, frame configurations, agents and workflows; recordings |
| `GET /api/cameras` | connected and configured cameras |
| `POST /api/live/start` | `{"source": {"recording": "data/x.h5", "loop": true, "speed": 1, "start_s": 2.5} \| {"camera": "left"} \| {"cameras": ["left", "right"]}, "layout": "row", "window_ms": 40, "frame": "tiles80", "agent": "insects", "tiles": true}` |
| `POST /api/live/stop`, `GET /api/live/status` | stop, state and statistics |
| `WS /api/live/stream` | images: 4 bytes header length (big endian), JSON header (statistics), JPEG |
| `GET /api/steps` | step types for the editor: kind, parameters with defaults, documentation |
| `GET`, `PUT /api/workflows` | `workflows.json` and the node positions |
| `POST /api/workflows/{name}/start`, `.../stop`, `GET /api/runs` | run workflows, statistics per step, log |
| `GET /api/schemas` | forms of agents, frames and cameras, from the openNVE classes |
| `GET`, `PUT /api/config/{agents\|frames\|cameras}` | the configurations as in the file; check and save them |
| `POST /api/config/{kind}/check` | check one configuration with openNVE |
| `GET /api/models?weights=`, `GET /api/camera-models` | model files in the project (with `weights=true` also `.weights.h5`); camera models with their driver settings |
| `POST /api/agents/test` | load an agent and run it once |
| `POST /api/agents/use-model` | `{"agent", "model", "new_name"}`: set the model of an agent, or add a copy of it with that model |
| `GET /api/tools`, `POST /api/tools/command` | the model tools and their fields; the `opennve` command of `{"tool", "params"}` |
| `GET /api/tools/compile/status` | Linux x86_64? and the Hailo / Vitis AI compilers openNVE finds |
| `GET /api/jobs`, `POST /api/jobs` | the jobs; start `{"tool": "quantize", "params": {"agent": "insects", "data": ["data/x.h5"], "qat": true}}` |
| `GET /api/jobs/{id}?since=n`, `POST /api/jobs/{id}/cancel`, `DELETE /api/jobs/{id}` | state, progress, report and the log from line n on; cancel; remove |
| `POST /api/live/record`, `POST /api/live/record/stop` | record the running camera to an HDF5 file (`{"path": "data/recordings/x.h5", "max_s": 60, "only_targets": true}`, all optional; `only_targets`: only the events at the target pixels of the view's agent); the status has `recording` and `last_recording` |
| `POST /api/live/seek` | `{"position_s": 2.5}`: jump in the running recording |
| `GET /api/recordings/info?path=` | duration, size, format and whether the recording can seek |
| `POST /api/live/display` | show or hide tile grid, detected tiles and target pixels while the view runs |
| `GET /api/plugins` | openNVE plugins: installed (version, loaded or not) and installable (catalog) |
| `GET`, `PUT /api/settings` | settings of the user (theme) |

Interactive documentation: `/docs` on the running server.

## Changelog

What changed in each version: [CHANGELOG.md](CHANGELOG.md).
