# Live view

Shows the events of a camera or a recording as images, with the tile grid and the results of an agent.

![Live view with an agent](../live-view.png)

## Source

- **Recording:** choose a `.h5` or `.raw` file of the project in the list, or type its path below. **Loop** starts it again at the end, **Speed** plays it slower or faster than real time: from 0.1× (slow motion: one second of the recording takes 10 s, good for following single insects) to 8×. At low speeds a shorter **Time window** gives smoother motion, since the view shows one window at a time.
- **Camera:** connected cameras and the cameras of `cameras.json`. The arrows search again after you plug a camera in. A camera of `cameras.json` uses its driver settings from there (see [Configuration](configuration.md#cameras)).
- **Second camera:** another camera of `cameras.json`, shown beside the first, see [Two cameras](#two-cameras).

## Display

| Field | Meaning |
|---|---|
| **Time window (ms)** | how many milliseconds of events make one image (40 ms: 25 images per second) |
| **Frame** | how the events are drawn: *Events* (ON green, OFF red) or one of your frame configurations (time surface, binary, count, tile grid) |
| **Agent** | an agent whose results are drawn; it runs on the tiles of its own frame configuration |

**Overlays:** *Tile grid* shows the tiles of a tile frame configuration, *Detected tiles* the tiles where the agent found a target class, *Target pixels* the pixels of the target classes (segmentation). The last two need an agent.

Settings can be changed while the view runs.

## Maximum event rate

With a camera as the source, **Max. event rate** (million events per second) limits how many events each camera sends. The limit works in the sensor (its Event Rate Controller): above it the camera drops events itself, evenly over the image, before they go over USB. Use it when the scene is so busy (wind, rain, flickering light) that the computer falls behind, or to compare how an agent copes with fewer events. A change applies at once, also while the view runs; an empty field goes back to the `rate_limiter` of cameras.json (none by default). Models with a rate limiter: SE1-S4, EVK4, EVK3 HD; for other models the field says so. *Events / s* below the image shows the rate that arrives.

## Rain detection

The switch **Rain detection** (below the overlays) checks the events for rain, as the workflow step **rain** does (see [Workflows → Rain](workflows.md#rain); needs openNVE 2.0). **While it rains the agent pauses:** no detections and no target pixels, while the events are still shown. The box at the top right of the image says *Rain since … · agent paused* or *No rain*, with the values of the last block: **rate** (events per ms and megapixel), **cover** (share of the image with activity), **align** (how strongly one common direction dominates), **streaks** (similar streaks along it), **similar** (share of all objects that are such streaks), **motion** (falling along the streaks) and **angle** (of the streaks from vertical, slanted in the wind). A value reaching its threshold is shown brighter.

Rain is recognized as **many similar streaks with one common direction that move together along it**, so rain slanted in the wind counts too; swaying grass has a common direction but does not move along it, insects are few compact objects.

![Rain in the live view](../live-rain.png)

The live view shows short windows, so it collects them into **blocks of one second** and judges every full block; *Blocks until rain* (2) and *Blocks until dry* (3) keep the state from flickering. The switch works at once, also while the view runs. The **Thresholds** (open them below the switch) apply with *Start* or *Apply settings*; an empty field switches a value off. Find good thresholds for your camera with recordings with and without rain (`opennve rain --rain … --dry …`, see [Workflows → Rain](workflows.md#rain)); with a recording in the live view you see at once when the detection reacts.

When you record only the target pixels, nothing is recorded while it rains.

## Tile filter

The switch **Tile filter** (below the rain detection) puts a trained tile filter in front of the agent, as the workflow step **tile_filter** does: tiles the filter rejects do not go to the model. Train a filter first under **Models → Tile filter** (or `opennve tile-filter train`); the live view lists the filter files of the project (`models/tile_filter.json` first). It needs a frame with tiles.

The dropped tiles are **darkened with a dark red frame** (with the tile grid on); the box at the bottom left of the image says how many tiles go to the model (*12 / 69 tiles to the model (17 %)*) and how long the filter took. **Threshold** overrides the threshold of the filter: lower keeps more tiles, higher drops more; empty uses the filter's own. The switch, the filter and the threshold change at once, also while the view runs, so with a recording you see directly whether insects are dropped.

![Tile filter in the live view](../live-tile-filter.png)

## Start, stop and the position in a recording

**Start** begins, **Stop** ends. For recordings a slider below the image shows the position:

- **Before Start:** drag it to the place where playback should begin ("starts at 0:04.0").
- **While running:** drag it to jump; playback goes on from there. The button on the left jumps to the beginning.

For `.raw` files NeuroFlow reads the whole file once to know its length ("measuring the length…"); a jump reads the file up to the new position, which can take a moment for large files. In `.h5` files jumps are immediate.

> The slider needs an openNVE that can seek in recordings. With an older openNVE it is hidden.

## Recording a camera

While a camera runs, **Record** writes its events to an HDF5 file (`.h5`) that openNVE, the live view and workflows can read like any recording.

1. Choose the camera and press **Start**.
2. Optional: a file name (`bees_morning` becomes `data/recordings/bees_morning.h5`; a name with `/` is a path in the project) and **Stop after** a number of seconds. Without a name the file is `data/recordings/<camera>_<date>_<time>.h5`.
3. Optional: **Target pixels only** (see below).
4. **Record**. While it records, *REC* with the time is shown on the image and on the left with the number of events and the file size.
5. **Stop recording** (or the time is up, or **Stop** ends the view): the rest is written and the file closed. **Play** opens the recording here, **Files** shows its folder.

What is written:

- the events as the camera configuration delivers them (after its filters), with their camera time stamps, in `/events` (`x`, `y`, `t`, `p`), the sensor size, and attributes such as the camera and the date;
- compressed with LZF, which is fast enough for millions of events per second; the file is written by its own thread, so the view does not slow down. *writing is behind* appears if the disk cannot keep up.

### Only the target pixels

**Target pixels only** keeps just the events at the pixels where the agent of the view sees a target class, for instance an insect: the pixels that **Target pixels** colours. For a classification agent these are the events in its selected tiles. Choose the agent (and **Apply settings** while the camera runs) before you record.

- The agent decides per time window; events of a window without a detection are left out.
- The recording shows *kept of seen* events (for instance *41.8 k of 83.5 k*), the file name ends with `_targets`, and its attributes name the agent.
- The file is an ordinary recording: play it, label it or use it for training.

This is the same as the `label_events` step of a workflow with `only_labeled`, live.

An existing file is never overwritten. Only cameras are recorded; a recording is a file already.

![Recording a camera](../live-recording.png)

## Two cameras

Choose the first camera, then a **Second camera** (both from `cameras.json`) and press **Start**. The view opens both and shows their windows of the same time next to each other — **Side by side** or **Stacked** (changes at once). Each part is labelled with the camera, its sync role and its events; frame, agent and overlays apply to both.

![Two cameras](../live-two-cameras.png)

**Synchronized with the sync cable.** One camera sends its clock on the sync output (*primary*), the other takes it from the sync input (*secondary*). Set this in `cameras.json` with `"clock"`:

```json
{
    "cameras": [
        {"name": "left",  "model": "SE1-S4", "serial": "05110634", "settings": {"clock": "internal_with_output_enabled"}},
        {"name": "right", "model": "SE1-S4", "serial": "05110636", "settings": {"clock": "external"}}
    ]
}
```

The form shows the roles: **Synchronized clocks** if one is primary and the other secondary. The secondary is opened first and the primary a second later, so that the secondary listens when the clock starts. The images of both cameras then belong to exactly the same time window, and the chip **synchronized** appears at the top.

**Without sync:** each camera has its own clock. The images are still shown side by side (by the time of their windows, or as they arrive if the clocks are more than a second apart) and the chip says **own clocks**: they are not taken at exactly the same moment.

- A camera without events (covered, nothing moves) is shown black, the other one keeps running.
- **Record** writes one file per camera with the same time base: `data/recordings/left_<date>_<time>.h5` and `right_…`; a name you type gets the camera name appended (`stereo` → `stereo_left.h5`, `stereo_right.h5`). *Target pixels only* works per camera. The attributes of each file name the cameras and whether they were synchronized.
- The numbers at the bottom are for both cameras together (events, model time).

> Check the sync once: with a correct cable the windows stay paired over minutes. If the chip shows *own clocks* although the roles are set, the secondary gets no clock signal (cable, connector).

## The numbers at the bottom

| Value | Meaning |
|---|---|
| Frames / s | images per second shown |
| Events / s | events per second of the source |
| Events in window | events in the current image |
| Window | length of the time window |
| Model … / Processing | time of the agent (or of building the frame) per image |
| Detections | tiles with a target class in the current image |

## Opening an agent from elsewhere

**Config → Agents → Live** and **Models → Try it in the live view** open this page with the agent chosen.
