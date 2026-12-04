# Networks

**Networks** (Models → Networks) shows what is inside a model: its layers as a graph, like a workflow, and for each layer its configuration, weights and biases.

![A convolution of the U-Net with its filters](../networks.png)

## Opening a model

On the left: the **agents** of the project (their model) and the **model files** in the project folder. Click one to open it.

| Format | What you see |
|---|---|
| `.keras`, `.h5` (model) | the layers with their configuration. Layers connected in Python code (like openNVE's `UNet`) are traced: the network runs once on zeros, so the skip connections appear too |
| `.tflite` | the operators (`CONV_2D`, `CONCATENATION`, `QUANTIZE`, …); int8 weights with their scale and zero point, shown as float values |
| `.weights.h5` | the layers with weights in order, without connections (a weight file has no structure) |

Keras models load TensorFlow first: the first one takes a few seconds. An agent with `safe_mode: false` opens its model the same way.

## The graph

- Each node is a layer: type, name, output shape and number of parameters. The colour shows the kind (convolution, normalization, activation, pooling, merge, resize, …), the legend below the graph names them.
- **Find a layer** dims the others; `Enter` jumps to the next match.
- **Top to bottom / Left to right** changes the direction.
- Scroll and drag to move, the buttons at the bottom left zoom and fit everything.

The chips at the top show the format, the number of layers and parameters, the size of the weights, and the input and output shapes.

## A layer

Click a layer. On the right:

- **Output**, **parameters**, **kind**, and the group it belongs to (for instance `u_net/u_net_conv_block_1`).
- **Inputs** and **Goes to**: the connected layers; click one to go there.
- **Configuration**: filters, kernel size, strides, padding, activation, …
- **Weights and biases**: for each weight its shape, type, min, max, mean, standard deviation and a histogram (the dashed line is zero). **Show the values**:
  - a bias or other vector: a bar per value (red positive, blue negative),
  - a convolution kernel: **Filters** shows each small filter (for instance 3 × 3) as a tile, a column per output channel and a row per input channel; **Matrix** shows all values as rows and columns,
  - colours: red positive, blue negative; the scale is the 99th percentile, larger values are fully coloured. Point at a value to read it.

Without a selection, the right side shows the parameters per kind and the largest layers.

The same in a terminal: `opennve network models/unet.keras` (needs openNVE 1.3).
