# NeuroFlow

Neuromorphic processing workflows: a user interface for [openNVE](https://github.com/fr3ak2402/openNVE), as a desktop window or in the browser.

- **Live view:** show an event camera or a recording (`.raw`, `.h5`), start and stop it, and choose the time window, the frame configuration (time surface, binary, count, tile grid) and an agent whose results are drawn (selected tiles, target pixels). The view shows frames per second, events per second and model time.
- **Workflow editor:** build openNVE workflows from nodes, as in Unreal Blueprints. Every openNVE step type is a node, including steps of plugins, with its parameters and defaults. Steps are connected into a chain, saved to `workflows.json` and run from the editor. While a workflow runs, each node shows its items and time per item, and the log appears below the canvas. A `preview` step shows a running workflow in the live view.
- **Project:** the configuration files (`cameras.json`, `frames.json`, `agents.json`, `workflows.json`) and the recordings of the project folder.

![Live view](docs/live-view.png)
![Workflow editor](docs/workflow-editor.png)

## Installation

NeuroFlow needs Python 3.14 and openNVE. Install openNVE first, as described in its [installation guide](https://github.com/fr3ak2402/openNVE/wiki/Installation) (it brings the camera drivers), then NeuroFlow:

```sh
pip install "neuroflow @ git+https://github.com/fr3ak2402/NeuroFlow"
```

A source install builds the user interface and needs [Node.js](https://nodejs.org) 20 or newer (`npm`). The wheels of the CI (`neuroflow-wheel`) contain the built user interface and need no Node.js.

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

**Workflow editor.** Click a step in the list on the left to append it, or drag it onto the canvas and connect its output (right) to the input (left) of the next step. openNVE runs a workflow as a chain, so every step has at most one input and one output, and the chain starts with a source (camera, recording). Select a step to edit its parameters on the right. Values are written to `workflows.json` only if they differ from the default, and the arrow next to a value resets it. `Ctrl+S` saves, and **Run** saves and starts the workflow. Node positions are kept in `.neuroflow/layout.json`, so `workflows.json` stays a plain openNVE file that `opennve workflow run` can run (except for `preview` steps, which only exist in NeuroFlow).

## Development

```sh
pip install -e ".[test]"           # builds the user interface once (npm)
neuroflow --web --no-browser       # the server on port 8765
cd frontend && npm run dev         # the user interface with hot reload on http://localhost:5173
```

- `frontend/`: Svelte 5, TypeScript, Tailwind CSS 4, [Svelte Flow](https://svelteflow.dev). `npm run build` writes to `src/neuroflow/static`, and `npm run check` checks the types.
- `src/neuroflow/`: FastAPI server (`server.py`), live view (`live.py`), workflows and the `preview` step (`workflows.py`), project files (`project.py`), command line (`cli.py`).
- `python -m pytest`: tests of the API with a synthetic recording.

### API

| | |
|---|---|
| `GET /api/project` | names of the cameras, frame configurations, agents and workflows; recordings |
| `GET /api/cameras` | connected and configured cameras |
| `POST /api/live/start` | `{"source": {"recording": "data/x.h5", "loop": true, "speed": 1} \| {"camera": "left"}, "window_ms": 40, "frame": "tiles80", "agent": "insects", "tiles": true}` |
| `POST /api/live/stop`, `GET /api/live/status` | stop, state and statistics |
| `WS /api/live/stream` | images: 4 bytes header length (big endian), JSON header (statistics), JPEG |
| `GET /api/steps` | step types for the editor: kind, parameters with defaults, documentation |
| `GET`, `PUT /api/workflows` | `workflows.json` and the node positions |
| `POST /api/workflows/{name}/start`, `.../stop`, `GET /api/runs` | run workflows, statistics per step, log |

Interactive documentation: `/docs` on the running server.
