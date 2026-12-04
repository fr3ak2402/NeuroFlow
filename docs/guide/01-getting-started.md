# Getting started

NeuroFlow is the user interface of [openNVE](https://github.com/fr3ak2402/openNVE): it shows event cameras and recordings, edits the openNVE configuration, builds workflows and prepares models — without writing JSON or typing commands.

## The project folder

NeuroFlow always works on one **project folder**. It holds the openNVE configuration files, directly or in a `config/` subfolder, and your recordings and models:

```text
my-project/
  config/
    cameras.json      cameras and their driver settings
    frames.json       frame configurations (how events become images and tiles)
    agents.json       agents (a model and how it is run)
    workflows.json    workflows (chains of steps)
  data/               recordings (.h5, .raw), in any subfolder
  models/             models (.keras, .h5, .tflite, .weights.h5)
```

Lists and drop-downs only offer files **inside** the project folder. Put recordings, models and weights there (or link them, for instance with a symbolic link to a data drive).

Missing configuration files are created in `config/` (or the project folder) when you save the first entry.

## Starting NeuroFlow

```sh
neuroflow                          # window, the current folder is the project
neuroflow path/to/project          # another project folder
neuroflow --web                    # in the browser: http://localhost:8765
neuroflow --web --host 0.0.0.0     # reachable from other computers (Raspberry Pi, Kria board)
```

In PyCharm: open the terminal of the project, run `neuroflow` in the project folder.

## The pages

| Page | What it is for |
|---|---|
| [Live](live-view.md) | Show a camera or a recording with frames, tiles and the results of an agent |
| [Workflows](workflows.md) | Build openNVE workflows from nodes and run them |
| [Config](configuration.md) | Agents, frame configurations and cameras in forms |
| [Models](models.md) | Tabs **Tools** (quantize, transfer weights, benchmark, evaluate, check the configuration), **Compare** ([benchmarks side by side](models.md#compare-benchmarks)) and **Networks** ([layers, weights, biases](networks.md)) |
| [Files](files.md) | Tabs **Browse** (all files of the project, upload) and **Project** ([configuration files and recordings](project-and-settings.md)) |
| [Settings](project-and-settings.md#settings) | Theme, versions and the computer (gear at the bottom left) |

Every page has the same head: its name with a **?** that opens its part of this guide, a line about it, tabs where a page has several parts, and its actions on the right.

## A typical first session

1. **Files → Project:** check that your configuration files and recordings are found.
2. **Config → Frames:** a frame configuration for your model's input, for instance a tile grid of 80 × 80 pixels.
3. **Config → Agents:** an agent with your model and that frame configuration; **Test** loads it once.
4. **Live:** choose a recording and the agent, press **Start**, and look at the detected tiles and target pixels.
5. **Models → Quantize:** an int8 model for the NPU or for faster CPU inference; **Add agent** puts it into `agents.json`.
6. **Models → Benchmark:** compare CPU, GPU and NPU on your computer.
7. **Workflows:** process whole recordings or a camera and write the results to files.
