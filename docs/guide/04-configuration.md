# Configuration

**Config** edits the three openNVE configuration files in forms: **Agents** (`agents.json`), **Frames** (`frames.json`) and **Cameras** (`cameras.json`). Choose the file at the top, an entry on the left (**+** adds one), and edit it on the right.

![Configuration of an agent](../configuration.png)

## How the forms work

- The forms come from openNVE itself: every field with its default, its allowed values and its description. New openNVE options appear without a NeuroFlow update.
- Fields that are not set use their default (shown in grey). The arrow next to a field resets it. Only fields that are set are written to the file.
- openNVE checks the entry while you type: *Valid for openNVE* or the problem. An entry openNVE does not accept is not saved.
- **Save** or `Ctrl+S` writes the file.
- The buttons at the top right: **{ }** edits the entry as JSON (**Apply JSON** takes it over), the copy button duplicates it, the bin removes it.

## Agents

An agent runs a model on the frames or tiles of a frame configuration and reads its outputs (classification, or segmentation with target classes). The most important fields:

| Field | Meaning |
|---|---|
| **model** | the model file, relative to `agents.json` (`../models/unet.keras`); models in the project are suggested |
| **frame** | the frame configuration that builds the model's input (for instance `tiles80`) |
| **input** | `tiles`: one model input per tile; `frame`: the whole image |
| **device** | where it runs: `cpu`, `gpu`, `npu` or `auto`; a list such as `["gpu", "cpu"]` uses both in a workflow |
| **fallback** | if the device is missing: run on the CPU (default) or fail |
| **batch_size**, **threads** | inputs per model call, CPU threads |
| **safe_mode** | `false` for Keras models with Lambda layers |
| **prediction** | task (segmentation / classification) and the target classes |

**Test** loads the model and runs it once: device, input and output shapes, times. **Live** opens the agent in the [live view](live-view.md) (save first).

To put a quantized model into an agent, use **Add agent** or **Use in** after [Quantize](models.md#quantize).

## Frames

A frame configuration turns the events of a time window into an image: *time surface*, *binary*, *count*, optionally split into a **tile grid** (for instance 80 × 80 pixel tiles, the input of a U-Net). Agents name the frame configuration they need.

## Cameras

A camera entry names a camera (model, serial number) and its driver settings (biases, region of interest, …). The settings shown follow the chosen camera model. The [live view](live-view.md) and workflows use cameras by name.
