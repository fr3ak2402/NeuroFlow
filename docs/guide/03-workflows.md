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
| Processing | windows, frames, agent, require, stereo, label_events, log | turn events into images, run agents, keep only detections, compare two cameras, label events |
| Outputs | write, preview | write results to files (`jsonl`, …), show them in the live view |

Each step in the list has a short description; plugins of openNVE add their own steps.

### Two cameras

A **camera** step with two cameras (*Cameras*: `left, right`) processes both, each on its own: one output file per camera with `{camera}` in the path of **write**. Add the optional step **stereo** after **agent** to compare them (needs openNVE 1.3):

- it pairs the blocks of both cameras with the same time (with the sync cable: exactly the same);
- **confirm** keeps only the insects both cameras saw — the others are left out by **require** and **label_events** after it;
- with **max_dy** (cameras side by side, rectified) it pairs the insects of both images and gives their disparity, with **focal_px** and **baseline_mm** their distance (in the JSON lines of **write**, format `jsonl`).

Without the stereo step nothing changes: both cameras are processed independently.

## Running

**Run** saves and starts the workflow; **Stop** ends it. While it runs:

- each node shows its items and the time per item,
- a dot next to the workflow in the list shows that it runs (red: it failed),
- the log appears below the canvas (*show log*). Add a `log` step to get one line per block.

A **preview** step shows the running workflow in the [live view](live-view.md). It only exists in NeuroFlow; `opennve workflow run` does not know it.

Node positions are kept in `.neuroflow/layout.json`, so `workflows.json` stays a plain openNVE file.
