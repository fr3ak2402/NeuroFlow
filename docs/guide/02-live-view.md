# Live view

Shows the events of a camera or a recording as images, with the tile grid and the results of an agent.

![Live view with an agent](../live-view.png)

## Source

- **Recording:** choose a `.h5` or `.raw` file of the project in the list, or type its path below. **Loop** starts it again at the end, **Speed** plays it slower or faster than real time.
- **Camera:** connected cameras and the cameras of `cameras.json`. The arrows search again after you plug a camera in. A camera of `cameras.json` uses its driver settings from there (see [Configuration](configuration.md#cameras)).

## Display

| Field | Meaning |
|---|---|
| **Time window (ms)** | how many milliseconds of events make one image (40 ms: 25 images per second) |
| **Frame** | how the events are drawn: *Events* (ON green, OFF red) or one of your frame configurations (time surface, binary, count, tile grid) |
| **Agent** | an agent whose results are drawn; it runs on the tiles of its own frame configuration |

**Overlays:** *Tile grid* shows the tiles of a tile frame configuration, *Detected tiles* the tiles where the agent found a target class, *Target pixels* the pixels of the target classes (segmentation). The last two need an agent.

Settings can be changed while the view runs.

## Start, stop and the position in a recording

**Start** begins, **Stop** ends. For recordings a slider below the image shows the position:

- **Before Start:** drag it to the place where playback should begin ("starts at 0:04.0").
- **While running:** drag it to jump; playback goes on from there. The button on the left jumps to the beginning.

For `.raw` files NeuroFlow reads the whole file once to know its length ("measuring the length…"); a jump reads the file up to the new position, which can take a moment for large files. In `.h5` files jumps are immediate.

> The slider needs an openNVE that can seek in recordings. With an older openNVE it is hidden.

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
