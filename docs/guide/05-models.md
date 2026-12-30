# Models

**Models** has three tabs: **Tools** (this page), [Compare](#compare-benchmarks) and [Networks](networks.md). **Tools** runs openNVE's model tools from forms. Choose a tool at the top left, fill in the form and press **Start**. Each run is a **job**: it runs in the background with a live log, a progress bar and a report, and stays in the list on the right — also after a restart.

![Quantization with QAT](../models.png)

Drop-downs offer the files of the project folder only: put models, weights and recordings into it (for instance `models/` and `data/`).

## Quantize

Makes an **int8 TensorFlow Lite model** (`.tflite`) of an agent's model: four times smaller, faster on the CPU, and needed for most NPUs.

| Field | What to enter |
|---|---|
| **Agent** | the agent whose model is quantized; it must be a float model (`.keras`, `.h5`, SavedModel) |
| **Recordings** | typical recordings, ideally the training data; tick several |
| **Frame** | empty: the agent's frame configuration |
| **Output** | empty: `<model>_int8.tflite` next to the model |
| **Quantization aware training (QAT)** | **on** is recommended: the network is trained further with the int8 rounding and stays as accurate as the float model; off is faster but often less accurate |
| **Inputs / Comparison inputs** | empty: 500 / 200, with QAT 20000 / 1000 |
| **Epochs** (QAT) | training passes; 5 is a good start |
| **Share of target tiles** (QAT) | share of training inputs that contain your target classes; 0.5 balances rare targets (insects) against background |
| **Target weight** (QAT) | how much target pixels count in the training; higher finds more targets but also more false ones |

*Advanced* holds the sampling of the recordings, the time window, int8 inputs and outputs, the random seed and the sensor size.

**The report:**

- **Agreement:** share of pixels or inputs with the same class as the float model — close to 100 % is the goal.
- **Target class:** IoU and the share of the original target pixels the int8 model also finds.
- **Size**, method and time; with QAT a chart of the training per epoch.
- A warning if the int8 model clearly differs: then use QAT, more recordings, more inputs or more epochs.

**Add agent “…”** adds a copy of the agent with the new model to `agents.json`; **Use in “…”** replaces the model of the agent. **Try it in the live view** compares it with the original right away.

## Compile

Makes a model for an **accelerator board**: a `.hef` for **Hailo** (Raspberry Pi AI Kit and AI HAT+) or an `.xmodel` for the **DPU of AMD Kria boards** (KV260, KR260). The vendor's compiler quantizes the agent's float model to 8 bit with inputs of your recordings and compiles it for the chip; NeuroFlow then compares the quantized model with the float model, as for *Quantize*.

![Compile for Hailo](../compile.png)

**Only on Linux x86_64.** The compilers exist only for Linux on an Intel / AMD PC, not for macOS or Windows. On a Mac the form says so and *Start* stays off: run NeuroFlow on a Linux PC, or copy the command line at the bottom of the form and run it there. Each compiler needs a Python of its own (not the Python of NeuroFlow):

- **Hailo:** the Hailo Dataflow Compiler (free account at the Hailo Developer Zone) in its own virtual environment, for instance `~/hailo-dfc`. Version 3.x compiles for Hailo-8 / 8L, 5.x for Hailo-10H / 15.
- **Kria:** Vitis AI 3.5 with TensorFlow 2 (the `vitis-ai-tensorflow2` conda environment); NeuroFlow finds it in `/opt/vitis_ai` by itself.

The box above the form shows which compilers NeuroFlow found and where (the arrows search again); so does [Settings → Compilers](project-and-settings.md#settings).

| Field | What to enter |
|---|---|
| **Agent** | the agent whose model is compiled; a float model (`.keras`, `.h5`, SavedModel or a float `.tflite`) |
| **Target** | the chip: Hailo-8L (AI Kit, AI HAT+ 13 TOPS), Hailo-8 (AI HAT+ 26 TOPS), Hailo-10H (AI HAT+ 2), Hailo-15, or the Kria DPU |
| **Recordings** | typical recordings, ideally the training data, for the calibration |
| **Frame** | empty: the agent's frame configuration |
| **Output** | empty: `<model>_<target>.hef` / `.xmodel` next to the model |
| **Python of the compiler** | empty: found by itself (the box above); else the Python of the Dataflow Compiler or of Vitis AI, for instance `~/hailo-dfc/bin/python` |
| **Inputs / Comparison inputs** | empty: 500 / 200 |

*Advanced* holds the optimization and compression level of the Hailo compiler (levels above 1 want a GPU), the `arch.json` of another DPU (default: the KV260's, also right for the KR260), a folder to keep the intermediate files, and the sampling of the recordings.

**The report** shows the agreement with the float model, the target classes, the size, the chip and compiler, and notes. For the **Kria DPU** read the notes: the final softmax is left out of the model (set `"activation": "softmax"` in the agent's *Prediction*), and LeakyReLU layers with a slope other than 0.1 run on the CPU and split the model; the plugin runs models with exactly one DPU part (*DPU subgraphs* in the report).

**Add agent “…”** adds a copy of the agent with the compiled model (without its device and backend: the plugin chooses them). Copy the model and the agent to the board, where the openNVE plugin **hailo** or **vitis** runs it ([Settings → Plugins](project-and-settings.md#settings)).

## Transfer weights

Copies **trained weights** into a network of the same layers and saves a complete model. Use it when you only have weights (for instance `unet_tiled.weights.h5`) or a model that loads only with an old Keras or Python version.

| Field | What to enter |
|---|---|
| **Trained weights** | `.weights.h5` (Keras 3), `.h5` (Keras 2) or `.keras` |
| **Destination** | `UNet` (openNVE builds it to match the weights), or a `.keras` file whose structure is used |
| **Output** | where the result is saved, for instance `models/unet.keras` |
| **Reference** | optional: a model that already contains the weights; the outputs are compared |
| **Pair layers** | `auto`; `name` or `order` if auto does not find the pairs |
| *Advanced* → **Input size** | `80x80` (height × width) for `UNet` without a reference |
| *Advanced* → **Network options** | `key=value` options of the destination network, for instance `final_activation=softmax` |

The report shows the transferred layers, the largest difference and the share of equal classes compared with the reference (0 and 100 % for a perfect transfer). Put the output into an agent under [Configuration](configuration.md#agents).

## Benchmark

Compares the devices for an agent: time per input, inputs per second, and whether the results agree with the first device.

| Field | What to enter |
|---|---|
| **Agent** | the agent to measure |
| **Devices** | `cpu`, `gpu`, `npu`: each one alone |
| **CPU + GPU at the same time** | also both together: the inputs are shared, as in a workflow with `"device": ["gpu", "cpu"]` |
| **Recording** | empty: random inputs; or windows of a recording (more realistic) |
| **Windows**, **Window (ms)** | how many windows of the recording, and their length |

**Runs on** shows where the model really ran: without a GPU or NPU, or if the device cannot run the model, openNVE uses the CPU and says why. Models need the right format for each device:

- **GPU:** `.keras` with TensorFlow's GPU support (macOS: `tensorflow-metal`), or `.tflite`.
- **NPU:** `.tflite` only — quantize first.

With **Measure CPU, GPU and RAM usage** (off by default, so that the times are measured without it), the column **Usage** shows how busy the computer was while each device ran (means; hover for the maxima and the whole computer):

- **CPU:** load of all CPU cores by openNVE (100 % = every core busy).
- **GPU:** load of the whole GPU — on Apple silicon, NVIDIA and AMD (Linux); `–` where the system does not tell it.
- **RAM:** memory of openNVE (the bar: share of the computer's memory).

A GPU near 100 % with a nearly idle CPU says that *CPU + GPU* or `gpu+cpu` in a workflow may help. With the measurement each device runs at least 2 seconds for enough samples.

Below the table, **Measured on** names the computer of the measurement (processor, CPUs, RAM, system); open it for the details. It is kept with the job, so old results still say where they come from.

For *CPU + GPU* the report shows how the inputs were shared and whether the combination beats the best single device. With `.tflite` models it rarely does: LiteRT blocks Python while the GPU computes, so the CPU waits.

## Workflow benchmark

Answers *which device setting is the fastest for my workflow on this computer?* It runs the whole workflow once per setting and compares time and results. The model alone does not tell: frames, the other steps and the threads count too.

| Field | What to enter |
|---|---|
| **Workflow** | a workflow of `workflows.json` with an agent step, for instance *recording → windows → frames → agent → label_events → write* |
| **Settings** | `cpu`: all CPU cores; `gpu`: the GPU; `gpu+cpu`: the GPU and the remaining CPU cores at the same time; `npu`, `npu+cpu` likewise. `cpu` always runs first as the reference |
| **Recording** | empty: the path of the workflow's first step; or another recording |
| **GPU precision** | `fp16` (faster) or `fp32` (the same results as the CPU) |
| **Quick run** | only the first 10 blocks, to try the settings quickly |
| *Advanced* | skip the frame and model measurements, limit the CPU cores, the output folder |

**The report:**

- **Fastest** setting and how much faster it is than the CPU.
- **Table per setting:** time, tiles per second, speed compared with the CPU, **same events** (share of equal rows of the CSV written by the `write` step, compared with the CPU), **usage** (with *Measure CPU, GPU and RAM usage*: mean CPU, GPU and RAM while the workflow ran, as in [Benchmark](#benchmark)) and **tiles per device** (for `gpu+cpu` how the tiles were shared). *device not available* means the GPU or NPU was missing and the CPU did the work.
- **Frames:** time to build a frame and its tiles. **Model alone:** the model on each device, as in [Benchmark](#benchmark).
- **Steps of the workflow:** threads, items and time per step for each setting. With **Profile the steps** also where each step spends its time: how busy it was (against waiting for items from the step before) and the functions that ran most, with their share of its busy time. Time in the model, numpy or OpenCV counts for the Python function that called it. This shows which part would gain from faster code and which is the model itself.
- **Batch sizes:** for instance `8,32,64,128` runs each setting once per batch size (`gpu b8`, `gpu b32`, ...): how many tiles go to the model in one call. On a GPU, larger batches need fewer calls per frame; the table shows which one is fastest on this computer. Then set it as `batch_size` of the agent.
- **GPU / NPU threads:** for instance `2,3,4` runs each GPU / NPU setting once per number of agent threads (`gpu t3`, ...). More threads prepare the next frames while the GPU computes. Then set the fastest as `accelerator_threads` of the agent step.
  ![Profile of a workflow benchmark](../benchmark-profile.png)
- **report.txt** (button below the report): everything as text, with the system, the time per step of each setting and the whole profiles. Send this file when you ask for help with the speed.
- **Measured on:** the computer and the recording.

The outputs of each setting, `benchmark.json` and `report.txt` with everything are in `output/benchmark_<date>_<time>/` (with *Profile the steps* also `profile.txt` per setting). Fewer *same events* than 100 % with the GPU is normal with `fp16`: the GPU rounds differently. The same as `opennve benchmark-workflow` in a terminal; needs openNVE 2.0.

## Compare benchmarks

The tab **Compare** (Models → Compare) shows saved benchmarks side by side — to compare computers, but also devices, models or settings.

![Compare benchmarks](../compare-benchmarks.png)

1. Choose **Model (agent)** (Benchmark) or **Workflow** (Workflow benchmark), and optionally an agent or workflow.
2. Tick the benchmarks to compare. Each gets a colour.
3. Choose the number: inputs or tiles per second, time, speed compared with the CPU, same events, the model alone, and — where measured — CPU, GPU and RAM usage.

The chart has one group per device or setting and one bar per benchmark; a star marks the best value. Below: **All numbers** and **The computers** (model, processor, cores, RAM, GPU) side by side.

**Where the benchmarks come from:**

- The benchmark jobs of the Models page (*job*). Jobs are removed after 50 others: **Keep** (pin) saves one as `benchmarks/<computer>_<name>_<date>.json` in the project (*kept*).
- The `benchmark.json` of `opennve benchmark-workflow` in `output/` (*command line*), and the JSON of `opennve benchmark --json` copied into `benchmarks/`.
- **Other computers:** run the benchmark there (NeuroFlow or the openNVE command line), **Download** it there, and **Import** the file here — it is stored in `benchmarks/`. Use the same workflow and recording on every computer, so that the numbers compare.

The pencil gives a benchmark an own name (for instance *Lab PC*); the computer's model or processor is the default.

## Tile thresholds

A tile goes to the model only if it has at least `min_events` events (frames.json, `"tiles": {"size": 80, "min_events": 1}`). A higher threshold sends fewer tiles to the model — less time — but detections in the dropped tiles are lost. **Tile thresholds** shows both for every threshold:

1. Choose the **Workflow** and, optionally, another **Recording** (or only the first **Blocks** for a quick look).
2. Start. The workflow runs once up to its agent; every tile's event count and what the agent found in it are noted, and every threshold is computed from that.

The table has one row per threshold: the **tiles** left, the **model work** compared with now (the agent step takes about as much less time), the **detections lost** (tiles in which the agent found something), their **target pixels**, the **blocks lost** (blocks the workflow's require step kept and would drop) and the **empty windows** (no tile left, no model call). The highlighted rows are the suggestions: the highest threshold that loses nothing, no block, or at most 1 % of the detections.

The numbers compare with what the model found, not with the truth: set a threshold in frames.json and check it with **Evaluate** and a labeled recording before you rely on it. Thresholds below the configured one cannot be computed — the model never saw those tiles; set `"min_events": 1` to see all.

## Tile filter

A threshold on the event count cannot tell a small insect with few events from a tile of scattered noise. The **tile filter** can: a tiny network that looks at how the events of a tile are arranged (how many, how concentrated, how clustered, how spread out) and drops the tiles in which the agent would find nothing — before the model, so the model gets less work. It costs well under a millisecond per frame.

**Learn from** decides what the filter learns to keep:

- **what the agent selects**: the workflow runs with its agent on the recordings, and the filter learns which tiles the agent selects.
- **the labels of the recordings**: a tile is a target if it has labeled insect events (label 2; 0 = void and 1 = noise are not targets, *Advanced* changes that). The model does not run at all, so this is much quicker on large training data, and the filter learns the truth instead of the agent's mistakes. The recordings need the label column `l`.

For large training data you don't need every file: the filter has only about 180 parameters, so a sample that is spread widely (many files, few blocks each) is enough. Enter the folder or a pattern under **Folder or pattern** (for instance `data/train/**/*.h5`, `**` = any subfolder), choose **Files** (a random choice, the same every time) and **Blocks per file** (spread over each recording; HDF5 files jump there directly).

Under **Validation recordings** choose recordings that were **not** used in training, for instance the validation recordings of the U-Net. The workflow runs there with its agent, and the threshold is chosen there so that **Keep of the detections** (0.995 = 99.5 %) of the targets are kept: the labeled insect tiles when learning from labels, otherwise the tiles the agent selects. Without validation recordings the last 20 % of the blocks of each training recording are used. If the validation recordings code their labels differently from the training data (for instance 1 = insect in a foreground segmentation set, 2 = insect in the validation recording), enter theirs under *Advanced* → **Target labels of the validation recordings**.

The report shows the **model work** left with the filter (the share of the tiles that still go to the model), the targets kept, and what share of the tiles `min_events` would keep for the same recall. When learning from labels it also shows how many of the agent's detections the filter keeps; the others are mostly the agent's false alarms. The filter is saved (by default `models/tile_filter.json`); add the step **tile_filter** before the agent in the workflow editor, with this file as **filter**. Then compare with **Workflow benchmark** and check the detections with **Evaluate** and a labeled recording. A lower **threshold** in the step keeps more tiles.

## Evaluate

Answers *how good is the model on my data?* — like the evaluation of the old program: the events a workflow found are compared with a **labeled recording**, event by event, and counted as true positives, false positives, false negatives and true negatives.

**Before:** run a workflow over a labeled recording (an `.h5` file with a label column `l`, for instance 2 = insect), with the steps `label_events` and `write` (CSV). The CSV then holds the events the model found.

| Field | What to enter |
|---|---|
| **Found events** | the CSV the workflow wrote (or an `.h5` from `write` with `"format": "hdf5"`); with a label column only rows with a label other than 0 count as found |
| **Labeled recording** | the same recording with the true labels: the ground truth |
| **Target labels** | labels of the recording that are targets, for instance `2` (insect) or `1,2`; empty: every label other than 0 |
| **Time bins** | the resolution of the course over time |
| **From / To** | only a part of the recording, for instance if the workflow processed only the first blocks (`max_blocks`) |
| *Advanced* | labels of the CSV that count as found, a time offset (automatic: also the time base from 0), matching without polarity, sorting, saving the report as JSON |

![Evaluation report](../evaluation.png)

**The report:**

- **Precision** (found events that are targets), **recall** (target events found), **F1** and **IoU**.
- **TP / FN / FP / TN:** the counts with their share of the targets and of the other events, the accuracy.
- **Per label of the recording:** how many events of each label were found — recall for targets, false positives for the others.
- **Over time:** true positives, false negatives and false positives per time bin; hover a bar for its recall and precision. Here you see *when* the model misses insects.
- **Where on the sensor:** the pixels of the true positives, false positives and false negatives. A spot in the false positives is, for instance, a hot pixel or a flickering light the model takes for an insect.

![Where on the sensor](../evaluation-maps.png)

Events the workflow left out (filters, `require`, blocks without a detection) count as *not found*. If many found events are not in the recording, the report warns: then the CSV belongs to another recording or has another time base. The same as `opennve evaluate found.csv labeled.h5 --labels 2` in a terminal; needs openNVE 2.0.

## Check configuration

Validates the configuration files of the project and, with *Load the agent models*, loads every agent's model once. Use it after editing files by hand or moving models.

## Jobs

- The list on the right holds the last 50 jobs (in `.neuroflow/jobs/` of the project). Click one to see its log and report; the bin removes it.
- **Cancel** stops a running job.
- **Settings** loads the parameters of a job back into the form, to run it again with changes.
- *TensorFlow messages* shows the internal TensorFlow lines that are hidden by default.
- Under every form, **Command line** shows the same job as an `opennve` command, to run it in a terminal or on another computer.
