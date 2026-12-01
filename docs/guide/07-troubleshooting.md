# Troubleshooting

## A file is missing in a drop-down

Drop-downs and lists only show files **inside the project folder** (and its subfolders). Copy or link the file there and press **Reload** on the [Project](project-and-settings.md) page. Weight files (`.weights.h5`) only appear where weights are expected (*Transfer weights*).

## "The NeuroFlow server does not answer"

The page lost its connection to NeuroFlow. Was the program closed or did it crash? Start it again; the terminal shows the error.

## The recording slider is missing

The slider needs an openNVE that can seek in recordings (`RecordingReader.seek`). Update openNVE. While NeuroFlow measures the length of a `.raw` file, *measuring the length…* is shown instead.

## The GPU or NPU is not used

**Runs on** in the [benchmark](models.md#benchmark) and **Test** in [Config → Agents](configuration.md#agents) show the device that was really used, and why another one was taken:

- *TensorFlow finds no GPU:* install the GPU support of TensorFlow (macOS: `pip install tensorflow-metal`).
- *TensorFlow models cannot run on an NPU:* quantize the model to `.tflite` ([Quantize](models.md#quantize)).
- *results … differ from the CPU:* the device computes the model wrongly; openNVE uses the CPU instead.

## CPU + GPU is left out of the benchmark

The log says *this openNVE cannot run CPU and GPU together*: the installed openNVE is too old. Update it; CPU, GPU and NPU alone still run.

## A job failed

Open it in the list on the right of [Models](models.md#jobs): the last red lines of the log name the problem. Common causes: no recordings chosen, the agent's model is already `.tflite` (quantize the float model), or a model with Lambda layers needs `safe_mode: false` in the agent.

## An agent is not valid

The message above the form names the field. **{ }** shows the entry as JSON; the arrow next to a field restores its default.

## Where are my files?

| What | Where |
|---|---|
| Configuration | `config/*.json` of the project (or the project folder) |
| Node positions of workflows | `.neuroflow/layout.json` |
| Jobs of the Models page | `.neuroflow/jobs/` |
| Theme | `settings.json` in your user folder |
