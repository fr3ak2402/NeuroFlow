# Workflows

A workflow is a chain of openNVE steps, for instance *recording → windows → frames → agent → write*. NeuroFlow shows it as nodes, like Blueprints in Unreal Engine, and saves it to `workflows.json`, which `opennve workflow run` can also run.

![Workflow editor](../workflow-editor.png)

## Building a workflow

1. **+** next to *Workflows* creates a new workflow; click a workflow in the list to open it.
2. **Add steps:** click a step in the list on the left to append it to the chain, or drag it onto the canvas. *Search steps* filters the list.
3. **Connect:** drag from the output of a step (dot on the right) to the input of the next step (dot on the left). openNVE runs a chain: every step has at most one input and one output, and the chain starts with a **source** (camera, recording, hdf5, raw).
4. **Parameters:** select a step to edit its parameters on the right. Values equal to the default are not written; the arrow next to a value resets it.
5. **Save** (`Ctrl+S`) writes `workflows.json`.

Select nothing to edit the workflow itself on the right: its name, description, the configuration files it uses (relative to the folder of `workflows.json`), the CPU cores, whether items stay *ordered*, the *default workflow*, and *debug* output.

To delete a step or a connection, select it and press `Delete` or `Backspace`. Above the canvas, the bin deletes the whole workflow and the other button fits the chain into the view.

## Step kinds

| Kind | Examples | Role |
|---|---|---|
| Sources | camera, recording, hdf5, raw | where the events come from |
| Processing | rain, windows, frames, agent, require, stereo, label_events, log | skip rain, turn events into images, run agents, keep only detections, compare two cameras, label events |
| Outputs | write, preview | write results to files (`jsonl`, …), show them in the live view |

Each step in the list has a short description; plugins of openNVE add their own steps.

### Two cameras

A **camera** step with two cameras (*Cameras*: `left, right`) processes both, each on its own: one output file per camera with `{camera}` in the path of **write**. Add the optional step **stereo** after **agent** to compare them (needs openNVE 1.3):

- it pairs the blocks of both cameras with the same time (with the sync cable: exactly the same);
- **confirm** keeps only the insects both cameras saw — the others are left out by **require** and **label_events** after it;
- with **max_dy** (cameras side by side, rectified) it pairs the insects of both images and gives their disparity, with **focal_px** and **baseline_mm** their distance (in the JSON lines of **write**, format `jsonl`).

Without the stereo step nothing changes: both cameras are processed independently.

### Rain

Add the step **rain** right after the source, and blocks with rain are dropped: no agent runs and nothing is written while it rains (needs openNVE 1.3). It needs no trained model. On an event camera a falling drop is a thin streak, and rain is many similar streaks everywhere in the image with one common direction (vertical, or slanted in the wind) that move together along it; insects, grass or noise are not. The step measures this:

| Setting | Default | Meaning |
|---|---|---|
| **min_rate** | 20 | events per ms and megapixel (almost empty periods are never rain) |
| **min_coverage** | 0.4 | share of the image with activity: rain is everywhere, insects only in a few places |
| **min_alignment** | 0.3 | how strongly one common direction dominates (0 – 1) |
| **min_streaks** | 20 | similar streaks along that direction (per slice and megapixel) |
| **min_similarity** | 0.3 | share of all objects that are such streaks (0 – 1) |
| **min_motion** | 0.4 | motion along the streaks, falling (-1 – 1) |
| **max_angle** | 45 | largest angle of the streaks from vertical |
| **period_ms** | 1000 | the step collects the blocks into periods of this length and judges each period (short blocks such as 40 ms are fine) |
| **on_windows / off_windows** | 2 / 3 | rainy periods in a row before rain counts, dry periods before it stops (no flickering) |
| **scope** | all | *all*: rain seen by one camera stops both; *camera*: each camera on its own |

A period counts as rainy when every threshold is reached; until the next period the blocks follow its state. The log of the run says when rain started and stopped, and the statistics show how many blocks were dropped for rain.

**Calibrate the thresholds** with your own recordings, because the values depend on the camera, the lens and how far away the drops are. In a terminal with the Python of NeuroFlow:

```sh
opennve rain --rain "data/rain/*.h5" --dry "data/dry/*.h5" --block-ms 1000
```

It shows the values of both kinds of recording and suggests thresholds that separate them, as a step to copy into the settings of **rain**. Use `--block-ms` with the `period_ms` of the step (1000).

## Running

**Run** saves and starts the workflow; **Stop** ends it. While it runs:

- each node shows its items and the time per item,
- a dot next to the workflow in the list shows that it runs (red: it failed),
- the log appears below the canvas (*show log*). Add a `log` step to get one line per block.

A **preview** step shows the running workflow in the [live view](live-view.md). It only exists in NeuroFlow; `opennve workflow run` does not know it.

Node positions are kept in `.neuroflow/layout.json`, so `workflows.json` stays a plain openNVE file.
