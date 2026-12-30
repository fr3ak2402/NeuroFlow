"""Model tools: openNVE commands (quantize, compile, transfer, benchmark, check) as background jobs.

A job runs in its own Python process (python -m neuroflow.toolrun), so that TensorFlow's memory is
freed when it ends and a job can be cancelled. The process prints the progress and the text report
like the openNVE command line and, as its last line, the report as JSON after REPORT_MARK. The jobs
are kept in .neuroflow/jobs/ of the project, so that their log and report stay after a restart.
"""

from __future__ import annotations

import datetime
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import threading
import time
import typing
import uuid

from .project import Project

REPORT_MARK = "@@neuroflow-report "
PROGRESS_MARK = "@@neuroflow-progress "
MAX_LINES = 5000
KEPT_JOBS = 50

# A field: name, label, type, default, help, required, advanced, show_if ({field: value}),
# placeholder, choices, labels ({choice: text}), flag (the option of the openNVE command; None:
# positional or not passed). show_if values: a value, a list of values, or "*" (not empty).
# Types: agent, frame, recordings (several), recording, model (model files and weights), text,
# int, float, bool, choice, choices (several), network (a .keras file or a network name).
TOOLS: list[dict[str, typing.Any]] = [
    {
        "id": "quantize",
        "title": "Quantize",
        "summary": "int8 TensorFlow Lite model of an agent, calibrated or trained (QAT) with recordings",
        "command": "quantize",
        "fields": [
            {"name": "agent", "label": "Agent", "type": "agent", "required": True,
             "help": "its model (.keras / .h5 / SavedModel) is quantized"},
            {"name": "data", "label": "Recordings", "type": "recordings", "required": True, "flag": "--data",
             "help": "typical data of the agent (training data)"},
            {"name": "frame", "label": "Frame", "type": "frame", "flag": "--frame",
             "placeholder": "the agent's frame", "help": "frame configuration of the inputs"},
            {"name": "output", "label": "Output", "type": "text", "flag": "--output",
             "placeholder": "<model>_int8.tflite next to the model"},
            {"name": "qat", "label": "Quantization aware training (QAT)", "type": "bool", "default": False, "flag": "--qat",
             "help": "trains the U-Net further with the int8 rounding: as accurate as the float network, takes longer"},
            {"name": "samples", "label": "Inputs", "type": "int", "flag": "--samples",
             "placeholder": "500, with QAT 20000", "help": "for the calibration, with QAT for the training"},
            {"name": "validation", "label": "Comparison inputs", "type": "int", "flag": "--validation",
             "placeholder": "200, with QAT 1000", "help": "compared with the float model (0: no comparison)"},
            {"name": "epochs", "label": "Epochs", "type": "int", "default": 5, "flag": "--epochs", "show_if": {"qat": True}},
            {"name": "target_share", "label": "Share of target tiles", "type": "float", "flag": "--target-share",
             "placeholder": "0.5", "show_if": {"qat": True}, "min": 0, "max": 1, "step": 0.05,
             "help": "share of the training inputs with the agent's target classes (0: all at random)"},
            {"name": "target_weight", "label": "Target weight", "type": "float", "default": 10.0, "flag": "--target-weight",
             "show_if": {"qat": True}, "help": "weight of the target pixels in the training"},
            {"name": "batch_size", "label": "Batch size", "type": "int", "default": 32, "flag": "--batch-size",
             "show_if": {"qat": True}, "advanced": True},
            {"name": "learning_rate", "label": "Learning rate", "type": "float", "default": 1e-4, "flag": "--learning-rate",
             "show_if": {"qat": True}, "advanced": True, "step": 0.00001},
            {"name": "sampling", "label": "Sampling", "type": "choice", "default": "auto", "flag": "--sampling",
             "choices": ["auto", "random", "sequential"], "advanced": True,
             "help": "random windows (HDF5) or every n-th window (.raw)"},
            {"name": "stride", "label": "Stride", "type": "int", "default": 5, "flag": "--stride", "advanced": True,
             "show_if": {"sampling": "sequential"}},
            {"name": "window_ms", "label": "Window (ms)", "type": "float", "default": 40.0, "flag": "--window-ms", "advanced": True},
            {"name": "max_windows", "label": "Max. windows", "type": "int", "flag": "--max-windows", "advanced": True,
             "placeholder": "all"},
            {"name": "int8_io", "label": "int8 inputs and outputs", "type": "bool", "default": False, "flag": "--int8-io",
             "advanced": True},
            {"name": "seed", "label": "Random seed", "type": "int", "default": 0, "flag": "--seed", "advanced": True},
            {"name": "width", "label": "Sensor width", "type": "int", "flag": "--width", "advanced": True,
             "placeholder": "from the file"},
            {"name": "height", "label": "Sensor height", "type": "int", "flag": "--height", "advanced": True,
             "placeholder": "from the file"},
        ],
    },
    {
        "id": "compile",
        "title": "Compile",
        "summary": "model for Hailo (.hef) or the DPU of Kria boards (.xmodel), quantized with recordings by the vendor's compiler",
        "command": "compile",
        "fields": [
            {"name": "agent", "label": "Agent", "type": "agent", "required": True,
             "help": "its float model (.keras / .h5 / SavedModel / float .tflite) is compiled"},
            {"name": "target", "label": "Target", "type": "choice", "default": "hailo8l", "flag": "--target",
             "choices": ["hailo8l", "hailo8", "hailo10h", "hailo15h", "hailo15m", "hailo15l", "kria"],
             "labels": {"hailo8l": "Hailo-8L (AI Kit, AI HAT+ 13 TOPS)", "hailo8": "Hailo-8 (AI HAT+ 26 TOPS)",
                        "hailo10h": "Hailo-10H (AI HAT+ 2)", "hailo15h": "Hailo-15H", "hailo15m": "Hailo-15M",
                        "hailo15l": "Hailo-15L", "kria": "Kria DPU (KV260, KR260)"},
             "help": "Hailo-8 / 8L: Dataflow Compiler 3.x, Hailo-10H / 15: 5.x, Kria: Vitis AI 3.5"},
            {"name": "data", "label": "Recordings", "type": "recordings", "required": True, "flag": "--data",
             "help": "typical data of the agent (training data), for the calibration"},
            {"name": "frame", "label": "Frame", "type": "frame", "flag": "--frame",
             "placeholder": "the agent's frame", "help": "frame configuration of the inputs"},
            {"name": "output", "label": "Output", "type": "text", "flag": "--output",
             "placeholder": "<model>_<target>.hef / .xmodel next to the model"},
            {"name": "compiler_python", "label": "Python of the compiler", "type": "text", "flag": "--compiler-python",
             "placeholder": "found automatically", "help": "the Python in which the Dataflow Compiler or Vitis AI is installed"},
            {"name": "samples", "label": "Inputs", "type": "int", "flag": "--samples", "placeholder": "500",
             "help": "for the calibration"},
            {"name": "validation", "label": "Comparison inputs", "type": "int", "flag": "--validation", "placeholder": "200",
             "help": "the quantized model compared with the float model (0: no comparison)"},
            {"name": "optimization_level", "label": "Optimization level", "type": "int", "flag": "--optimization-level",
             "placeholder": "the compiler's", "min": 0, "max": 4, "advanced": True,
             "show_if": {"target": ["hailo8l", "hailo8", "hailo10h", "hailo15h", "hailo15m", "hailo15l"]},
             "help": "0..4; above 1 the Dataflow Compiler wants a GPU"},
            {"name": "compression_level", "label": "Compression level", "type": "int", "flag": "--compression-level",
             "placeholder": "the compiler's", "min": 0, "max": 5, "advanced": True,
             "show_if": {"target": ["hailo8l", "hailo8", "hailo10h", "hailo15h", "hailo15m", "hailo15l"]},
             "help": "0..5: share of 4 bit weights"},
            {"name": "arch", "label": "DPU (arch.json)", "type": "text", "flag": "--arch", "advanced": True,
             "show_if": {"target": "kria"}, "placeholder": "the KV260's (DPUCZDX8G B4096)"},
            {"name": "keep", "label": "Keep intermediate files", "type": "text", "flag": "--keep", "advanced": True,
             "placeholder": "output/compile", "help": "float .tflite, graph, inputs, quantized model"},
            {"name": "sampling", "label": "Sampling", "type": "choice", "default": "auto", "flag": "--sampling",
             "choices": ["auto", "random", "sequential"], "advanced": True,
             "help": "random windows (HDF5) or every n-th window (.raw)"},
            {"name": "stride", "label": "Stride", "type": "int", "default": 5, "flag": "--stride", "advanced": True,
             "show_if": {"sampling": "sequential"}},
            {"name": "window_ms", "label": "Window (ms)", "type": "float", "default": 40.0, "flag": "--window-ms", "advanced": True},
            {"name": "max_windows", "label": "Max. windows", "type": "int", "flag": "--max-windows", "advanced": True,
             "placeholder": "all"},
            {"name": "seed", "label": "Random seed", "type": "int", "default": 0, "flag": "--seed", "advanced": True},
            {"name": "width", "label": "Sensor width", "type": "int", "flag": "--width", "advanced": True,
             "placeholder": "from the file"},
            {"name": "height", "label": "Sensor height", "type": "int", "flag": "--height", "advanced": True,
             "placeholder": "from the file"},
        ],
    },
    {
        "id": "transfer",
        "title": "Transfer weights",
        "summary": "copy trained weights into another network of the same layers and check them",
        "command": "transfer",
        "fields": [
            {"name": "source", "label": "Trained weights", "type": "model", "required": True, "weights": True,
             "help": ".weights.h5 (Keras 3), .h5 (Keras 2) or .keras"},
            {"name": "to", "label": "Destination", "type": "network", "required": True, "flag": "--to",
             "help": "a .keras file (its structure) or a network name such as UNet"},
            {"name": "output", "label": "Output", "type": "text", "flag": "--output", "placeholder": "models/unet.keras",
             "help": "saves the destination with the weights (.keras)"},
            {"name": "reference", "label": "Reference", "type": "model", "flag": "--reference",
             "placeholder": "the source if it is a model", "help": "model whose outputs are compared"},
            {"name": "match", "label": "Pair layers", "type": "choice", "default": "auto", "flag": "--match",
             "choices": ["auto", "name", "order"]},
            {"name": "input", "label": "Input size", "type": "text", "flag": "--input", "placeholder": "HEIGHTxWIDTH, e.g. 80x80",
             "advanced": True, "help": "for a destination network given by name"},
            {"name": "set", "label": "Network options", "type": "text", "flag": "--set", "multiple": True, "advanced": True,
             "placeholder": "final_activation=softmax", "help": "key=value, several separated by spaces"},
            {"name": "unsafe", "label": "Load Lambda layers without replacement", "type": "bool", "default": False,
             "flag": "--unsafe", "advanced": True, "help": "Python bytecode: only with the Python version that saved the file"},
        ],
    },
    {
        "id": "benchmark",
        "title": "Benchmark",
        "summary": "compare CPU, GPU and NPU for an agent: speed and equal results",
        "command": "benchmark",
        "fields": [
            {"name": "agent", "label": "Agent", "type": "agent", "required": True},
            {"name": "devices", "label": "Devices", "type": "choices", "default": ["cpu", "gpu", "npu"], "flag": "--devices",
             "choices": ["cpu", "gpu", "npu"], "empty": True, "help": "each one alone"},
            {"name": "together", "label": "CPU + GPU at the same time", "type": "bool", "default": False, "flag": "--devices",
             "help": "also both together: the inputs shared between CPU and GPU, as in a workflow with \"device\": [\"gpu\", \"cpu\"]"},
            {"name": "recording", "label": "Recording", "type": "recording", "flag": "--recording",
             "placeholder": "random inputs", "help": "takes the inputs from this recording"},
            {"name": "frame", "label": "Frame", "type": "frame", "flag": "--frame", "placeholder": "the agent's frame",
             "show_if": {"recording": "*"}},
            {"name": "windows", "label": "Windows", "type": "int", "default": 20, "flag": "--windows",
             "show_if": {"recording": "*"}},
            {"name": "window_ms", "label": "Window (ms)", "type": "float", "default": 40.0, "flag": "--window-ms",
             "show_if": {"recording": "*"}, "advanced": True},
            {"name": "inputs", "label": "Inputs", "type": "int", "flag": "--inputs", "placeholder": "all, or 64 random",
             "advanced": True},
            {"name": "usage", "label": "Measure CPU, GPU and RAM usage", "type": "bool", "default": False, "flag": "--usage",
             "help": "each device runs at least 2 s more for the measurement"},
        ],
    },
    {
        "id": "workflow-benchmark",
        "title": "Workflow benchmark",
        "summary": "run a workflow once per device setting (CPU, GPU, GPU + CPU, NPU) and compare time and results",
        "command": "benchmark-workflow",
        "fields": [
            {"name": "workflow", "label": "Workflow", "type": "workflow", "required": True,
             "help": "its agents run on the devices of each setting"},
            {"name": "settings", "label": "Settings", "type": "choices", "default": ["cpu", "gpu", "gpu+cpu"], "flag": "--settings",
             "choices": ["cpu", "gpu", "gpu+cpu", "npu", "npu+cpu", "gpu+npu"],
             "help": "cpu runs first as the reference; gpu+cpu: GPU and the other CPU cores at the same time; "
                     "gpu+npu: GPU and Neural Engine at the same time (openNVE 2.0)"},
            {"name": "recording", "label": "Recording", "type": "recording", "flag": "--recording",
             "placeholder": "the workflow's source", "help": "replaces the path of the first step"},
            {"name": "precision", "label": "GPU precision", "type": "choice", "default": "fp16", "flag": "--precision",
             "choices": ["fp16", "fp32"], "help": "fp16 is faster; fp32 gives the results of the CPU"},
            {"name": "quick", "label": "Quick run (first 10 blocks)", "type": "bool", "default": False, "flag": "--quick"},
            {"name": "skip_model", "label": "Skip the frame and model measurements", "type": "bool", "default": False,
             "flag": "--skip-model", "advanced": True},
            {"name": "usage", "label": "Measure CPU, GPU and RAM usage", "type": "bool", "default": False, "flag": "--usage",
             "help": "one sample per second while each setting runs"},
            {"name": "profile", "label": "Profile the steps", "type": "bool", "default": False, "flag": "--profile",
             "help": "where each step spends its time: the functions per step (needs openNVE 2.0)"},
            {"name": "batch_sizes", "label": "Batch sizes", "type": "text", "flag": "--batch-size",
             "placeholder": "as configured, or 8,32,64,128",
             "help": "inputs per model call to try, comma separated: each setting runs once per batch size "
                     "(gpu b32, ...)"},
            {"name": "accelerator_threads", "label": "GPU / NPU threads", "type": "text", "flag": "--accelerator-threads",
             "placeholder": "automatic, or 2,3,4",
             "help": "agent threads per GPU / NPU to try, comma separated: each setting with an accelerator runs "
                     "once per value (gpu t3, ...); empty: automatic (2 to 4 with LiteRT 2.5)"},
            {"name": "cpus", "label": "CPU cores", "type": "int", "flag": "--cpus", "placeholder": "all", "advanced": True},
            {"name": "output", "label": "Output folder", "type": "text", "default": "output", "flag": "--output", "advanced": True,
             "help": "benchmark_<date>_<time>/ with the files of each setting and benchmark.json"},
        ],
    },
    {
        "id": "tile-thresholds",
        "title": "Tile thresholds",
        "summary": "how many tiles a higher min_events would save from the model, and how many detections it would lose",
        "command": "tile-thresholds",
        "fields": [
            {"name": "workflow", "label": "Workflow", "type": "workflow", "required": True,
             "help": "runs once up to its agent; then every threshold is computed from the noted tiles"},
            {"name": "recording", "label": "Recording", "type": "recording", "flag": "--recording",
             "placeholder": "the workflow's source", "help": "replaces the path of the first step"},
            {"name": "thresholds", "label": "Thresholds", "type": "text", "flag": "--thresholds",
             "placeholder": "1 to the event counts that occur", "help": "min_events values to compare, for instance 2,5,10,20"},
            {"name": "blocks", "label": "Blocks", "type": "int", "flag": "--blocks", "placeholder": "all",
             "help": "only the first blocks of the recording (quicker)"},
            {"name": "output", "label": "Output folder", "type": "text", "flag": "--output", "advanced": True,
             "placeholder": "output", "help": "gets tile_thresholds_<date>_<time>/ with report.json and report.txt"},
        ],
    },
    {
        "id": "tile-filter",
        "title": "Tile filter",
        "summary": "train a small filter that drops the tiles in which the agent finds nothing, before the model",
        "command": "tile-filter train",
        "fields": [
            {"name": "workflow", "label": "Workflow", "type": "workflow", "required": True,
             "help": "runs up to its agent on the recordings; the filter learns which tiles the agent selects"},
            {"name": "target", "label": "Learn from", "type": "choice", "default": "agent", "flag": "--target",
             "choices": ["agent", "labels"],
             "labels": {"agent": "what the agent selects (runs the model)", "labels": "the labels of the recordings (no model)"},
             "help": "labels: tiles with labeled insect events; quick on large training data, needs the label column l"},
            {"name": "recordings", "label": "Recordings", "type": "recordings", "flag": "--recording",
             "placeholder": "the workflow's source",
             "help": "with insects and with what usually causes events without them (plants in the wind, noise)"},
            {"name": "pattern", "label": "Folder or pattern", "type": "text", "flag": "--recording",
             "placeholder": "data/train/**/*.h5",
             "help": "all recordings in a folder or matching a pattern (** = any subfolder), for large training data"},
            {"name": "files", "label": "Files", "type": "int", "flag": "--files", "placeholder": "all",
             "help": "a random choice of this many recordings (the same every time)"},
            {"name": "sample", "label": "Blocks per file", "type": "int", "flag": "--sample", "placeholder": "all",
             "help": "only this many blocks per recording, spread over its whole length (HDF5 files jump there directly)"},
            {"name": "validation", "label": "Validation recordings", "type": "recordings", "flag": "--validation-recording",
             "placeholder": "the last 20 % of the blocks",
             "help": "recordings not used in training: the workflow runs there with its agent and the threshold is chosen there"},
            {"name": "recall", "label": "Keep of the detections", "type": "float", "default": 0.995, "flag": "--recall",
             "help": "share of the targets the filter must keep (in the validation recordings)"},
            {"name": "labels", "label": "Target labels", "type": "text", "flag": "--labels", "placeholder": "2 (insect)",
             "show_if": {"target": "labels"}, "advanced": True, "help": "labels that are targets, for instance 2 or 2,3"},
            {"name": "validation_labels", "label": "Target labels of the validation recordings", "type": "text",
             "flag": "--validation-labels", "placeholder": "the same", "show_if": {"target": "labels"}, "advanced": True,
             "help": "if they are coded differently, for instance 2 when the training data has 1 = insect"},
            {"name": "min_label_events", "label": "Labeled events per tile", "type": "int", "default": 1,
             "flag": "--min-label-events", "show_if": {"target": "labels"}, "advanced": True,
             "help": "a tile counts as a target with at least this many target events"},
            {"name": "blocks", "label": "First blocks", "type": "int", "flag": "--blocks", "placeholder": "all",
             "advanced": True, "help": "only the first blocks of each recording"},
            {"name": "output", "label": "Filter file", "type": "text", "flag": "--output", "advanced": True,
             "placeholder": "models/tile_filter.json", "help": "relative to the project folder"},
        ],
    },
    {
        "id": "evaluate",
        "title": "Evaluate",
        "summary": "compare the events a workflow found (CSV) with a labeled recording: false positives, false negatives, precision, recall",
        "command": "evaluate",
        "fields": [
            {"name": "predictions", "label": "Found events", "type": "predictions", "required": True,
             "help": "CSV (or .h5) a workflow wrote, for instance with label_events and write"},
            {"name": "reference", "label": "Labeled recording", "type": "recording", "required": True, "labeled": True,
             "help": "the same recording with the true labels (HDF5, column l): the ground truth"},
            {"name": "labels", "label": "Target labels", "type": "text", "flag": "--labels", "placeholder": "all labels other than 0",
             "help": "labels of the recording that are targets, for instance 2 (insect) or 1,2"},
            {"name": "bin_ms", "label": "Time bins (ms)", "type": "float", "default": 1000.0, "flag": "--bin-ms",
             "help": "for the course over time"},
            {"name": "start", "label": "From (s)", "type": "float", "flag": "--start", "placeholder": "the beginning",
             "help": "only a part of the recording, for instance the part the workflow processed"},
            {"name": "end", "label": "To (s)", "type": "float", "flag": "--end", "placeholder": "the end"},
            {"name": "predicted_labels", "label": "Found labels", "type": "text", "flag": "--predicted-labels", "advanced": True,
             "placeholder": "all other than 0", "help": "labels of the CSV rows that count as found"},
            {"name": "time_offset", "label": "Time offset (µs)", "type": "text", "default": "auto", "flag": "--time-offset",
             "advanced": True, "help": "added to the time stamps of the found events; auto also tries the time base from 0"},
            {"name": "any_polarity", "label": "Match without polarity", "type": "bool", "default": False, "flag": "--any-polarity",
             "advanced": True},
            {"name": "sort", "label": "Sort the recording by time", "type": "bool", "default": False, "flag": "--sort",
             "advanced": True, "help": "for files whose events are not in time order (reads the whole file)"},
            {"name": "output", "label": "Save report", "type": "text", "flag": "--output", "advanced": True,
             "placeholder": "output/evaluation.json", "help": "also save the report as JSON"},
        ],
    },
    {
        "id": "check",
        "title": "Check configuration",
        "summary": "validate the configuration files and load the agents' models",
        "command": "check",
        "fields": [
            {"name": "files", "label": "Files", "type": "choices", "default": ["cameras", "frames", "agents", "workflows"],
             "choices": ["cameras", "frames", "agents", "workflows"]},
            {"name": "load", "label": "Load the agent models", "type": "bool", "default": True, "flag": "--load"},
        ],
    },
]


def tool(tool_id: str) -> dict:
    for item in TOOLS:
        if item["id"] == tool_id:
            return item
    raise ValueError(f"unknown tool: {tool_id}")


def _visible(field: dict, params: dict, fields: typing.Sequence[dict] = ()) -> bool:
    defaults = {item["name"]: item.get("default") for item in fields}
    for name, wanted in (field.get("show_if") or {}).items():
        value = params.get(name, defaults.get(name))
        if wanted == "*":
            if value in (None, "", []):
                return False
        elif isinstance(wanted, list):
            if value not in wanted:
                return False
        elif value != wanted:
            return False
    return True


def clean_params(project: Project, tool_id: str, params: dict) -> dict:
    """The parameters of a job: known fields that are shown, converted to their type; raises
    ValueError for a missing required field or a wrong value."""
    spec = tool(tool_id)
    params = dict(params or {})
    cleaned: dict[str, typing.Any] = {}
    for field in spec["fields"]:
        name, kind = field["name"], field["type"]
        if not _visible(field, params, spec["fields"]):
            continue
        value = params.get(name, field.get("default"))
        if value in (None, "") or (isinstance(value, list) and not value and not field.get("empty")):
            if field.get("required"):
                raise ValueError(f"{field['label']}: required")
            continue
        try:
            if kind == "int":
                value = int(value)
            elif kind == "float":
                value = float(value)
            elif kind == "bool":
                value = bool(value)
            elif kind in ("recordings", "choices"):
                value = [str(item) for item in (value if isinstance(value, list) else [value])]
            else:
                value = str(value).strip()
        except (TypeError, ValueError):
            raise ValueError(f"{field['label']}: {value!r} is not a valid {kind}") from None
        if kind == "choice" and value not in field["choices"]:
            raise ValueError(f"{field['label']}: one of {', '.join(field['choices'])}")
        if kind == "choices":
            unknown = [item for item in value if item not in field["choices"]]
            if unknown or (not value and not field.get("empty")):
                raise ValueError(f"{field['label']}: choose from {', '.join(field['choices'])}")
        if kind == "agent" and project.agents is None:
            raise ValueError("the project has no agents.json")
        if kind == "workflow" and project.workflows is None:
            raise ValueError("the project has no workflows.json")
        cleaned[name] = value
    if tool_id == "evaluate":
        for key in ("labels", "predicted_labels"):
            if cleaned.get(key) and not re.fullmatch(r"\s*-?\d+(\s*,\s*-?\d+)*\s*", cleaned[key]):
                raise ValueError(f"{'Target labels' if key == 'labels' else 'Found labels'}: numbers separated by commas, for instance 2 or 1,2")
        if cleaned.get("time_offset") not in (None, "auto") and not re.fullmatch(r"-?\d+", str(cleaned["time_offset"])):
            raise ValueError("Time offset: auto or a number of µs")
        for key in ("predictions", "reference"):
            if key in cleaned and not (project.root / cleaned[key]).exists():
                raise ValueError(f"{cleaned[key]}: not found")
        if cleaned.get("bin_ms") is not None and cleaned["bin_ms"] <= 0:
            raise ValueError("Time bins: more than 0 ms")
    if tool_id in ("workflow-benchmark", "tile-thresholds", "tile-filter") and project.workflows is None:
        raise ValueError("the project has no workflows.json")
    if tool_id in ("quantize", "compile") and project.frames is None:
        raise ValueError("the project has no frames.json")
    if tool_id == "benchmark" and not (cleaned.get("devices") or cleaned.get("together")):
        raise ValueError("Devices: choose at least one")
    if tool_id == "benchmark" and cleaned.get("recording") and project.frames is None:
        raise ValueError("the project has no frames.json")
    return cleaned


def command_line(project: Project, tool_id: str, params: dict) -> list[str]:
    """The same job as an openNVE command, relative to the project folder."""
    spec = tool(tool_id)
    rel = project.relative
    argv = ["opennve", *spec["command"].split()]
    if tool_id == "check":
        argv += [rel(getattr(project, kind)) for kind in params.get("files", []) if getattr(project, kind) is not None]
        if params.get("load"):
            argv.append("--load")
        return argv
    if tool_id in ("quantize", "compile", "benchmark"):
        argv.append(rel(project.agents) or "agents.json")
    if tool_id in ("workflow-benchmark", "tile-thresholds", "tile-filter"):
        argv.append(rel(project.workflows) or "workflows.json")
    for field in spec["fields"]:
        name = field["name"]
        if name not in params:
            continue
        value = params[name]
        flag = field.get("flag")
        if name == "agent":
            argv += ["--agent", value]
            continue
        if name == "workflow":
            argv += ["--workflow", value]
            continue
        if tool_id == "benchmark" and name in ("devices", "together"):
            if name == "devices":
                devices = list(value) + (["cpu+gpu"] if params.get("together") else [])
                if devices != field["default"] and devices:
                    argv += [flag, ",".join(devices)]
            continue
        if flag is None:
            argv.append(value)
            continue
        if tool_id == "evaluate" and name in ("labels", "predicted_labels"):
            value = ",".join(item.strip() for item in value.split(","))
        if field["type"] == "bool":
            if value:
                argv.append(flag)
            continue
        if field.get("default") is not None and value == field["default"] and not (tool_id == "compile" and name == "target"):
            continue
        if field["type"] == "recordings":
            argv.append(flag)
            argv += value
        elif field["type"] == "choices":
            argv += [flag, ",".join(value)]
        elif field.get("multiple"):
            for item in str(value).split():
                argv += [flag, item]
        else:
            argv += [flag, str(value)]
    if tool_id in ("quantize", "compile") or (tool_id == "benchmark" and params.get("recording")):
        argv += ["--frames", rel(project.frames) or "frames.json"]
    return argv


# phases of the openNVE output and where they start on the progress bar
_PHASES = [
    (re.compile(r"reading inputs|opening |reading \d+ windows"), 0.03),
    (re.compile(r"inputs .*from \d+ windows|random windows read"), 0.10),
    (re.compile(r"before the training"), 0.12),
    (re.compile(r"converting "), 0.90),
    (re.compile(r"comparing the int8|comparing the quantized"), 0.95),
    (re.compile(r"^writing the float model"), 0.12),
    (re.compile(r"^(parsing |network rebuilt)"), 0.15),
    (re.compile(r"^(optimizing \(|quantizing with)"), 0.20),
    (re.compile(r"^running \d+ other inputs"), 0.70),
    (re.compile(r"^compiling (for|with)"), 0.75),
    (re.compile(r"^Model alone"), 0.04),
]


# messages of TensorFlow, XLA and absl: not a stage (the Models page hides them too)
_SYSTEM = re.compile(r"(WARNING: All log messages|[IWE]\d{4} |=== Source Location|external/|WARNING:absl|WARNING:tensorflow|"
                     r"INFO: Created TensorFlow|fully_quantize:|\[agent\]|E0000|W0000|I0000)")


def _progress_of(line: str) -> typing.Optional[float]:
    """The progress (0..1) a line of the openNVE output shows, or None."""
    match = re.match(r"\s*epoch (\d+)/(\d+)", line)
    if match:  # the training: 12 % .. 88 %
        return 0.12 + 0.76 * int(match.group(1)) / max(1, int(match.group(2)))
    for pattern, fraction in _PHASES:
        if pattern.search(line):
            return fraction
    return None


class Job:
    """A running or finished tool: log lines, progress (0..1 or None), report, state."""

    # the process that runs the tool (tests replace it)
    runner: typing.ClassVar[list[str]] = [sys.executable, "-m", "neuroflow.toolrun"]

    def __init__(self, project: Project, tool_id: str, params: dict, job_id: typing.Optional[str] = None):
        self.project = project
        self.id = job_id or uuid.uuid4().hex[:10]
        self.tool = tool_id
        self.params = params
        self.command = command_line(project, tool_id, params)
        self.lines: list[str] = []
        self.dropped = 0
        self.state = "queued"  # running, done, failed, cancelled
        self.exit_code: typing.Optional[int] = None
        self.report: typing.Any = None
        self.progress: typing.Optional[float] = None
        self.stage: typing.Optional[str] = None
        self.created = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        self.started: typing.Optional[float] = None
        self.ended: typing.Optional[float] = None
        self.seconds: typing.Optional[float] = None
        self._process: typing.Optional[subprocess.Popen] = None
        self._cancelled = False
        self._lock = threading.Lock()
        self._thread: typing.Optional[threading.Thread] = None

    # ------------------------------------------------------------------ running

    def start(self) -> "Job":
        request = {
            "tool": self.tool,
            "params": self.params,
            "root": str(self.project.root),
            "agents": str(self.project.agents) if self.project.agents else None,
            "frames": str(self.project.frames) if self.project.frames else None,
            "files": {kind: str(getattr(self.project, kind)) for kind in ("cameras", "frames", "agents", "workflows")
                      if getattr(self.project, kind) is not None},
        }
        environment = dict(os.environ, PYTHONUNBUFFERED="1", TF_CPP_MIN_LOG_LEVEL=os.environ.get("TF_CPP_MIN_LOG_LEVEL", "2"),
                           PYTHONIOENCODING="utf-8")
        # the same packages as this process, also when it runs from a source folder (relative
        # PYTHONPATH entries would point elsewhere from the project folder)
        paths = [str(pathlib.Path(__file__).resolve().parent.parent)]
        paths += [str(pathlib.Path(entry).resolve()) for entry in os.environ.get("PYTHONPATH", "").split(os.pathsep) if entry]
        environment["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(paths))
        self._process = subprocess.Popen(
            list(self.runner),
            cwd=self.project.root, env=environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, bufsize=0,
        )
        self._process.stdin.write(json.dumps(request).encode())
        self._process.stdin.close()
        self.state = "running"
        self.started = time.time()
        self._thread = threading.Thread(target=self._read, name=f"neuroflow-job-{self.id}", daemon=True)
        self._thread.start()
        return self

    def _add(self, line: str) -> None:
        if line.startswith(REPORT_MARK):
            try:
                self.report = json.loads(line[len(REPORT_MARK):])
            except ValueError:
                pass
            return
        if line.startswith(PROGRESS_MARK):
            try:
                data = json.loads(line[len(PROGRESS_MARK):])
                self.progress = data.get("fraction", self.progress)
                self.stage = data.get("stage", self.stage)
            except ValueError:
                pass
            return
        fraction = _progress_of(line)
        if fraction is not None:
            self.progress = max(self.progress or 0.0, fraction)
        if line.strip() and not line.startswith(" ") and not _SYSTEM.match(line):
            self.stage = line.strip()[:160]
        with self._lock:
            self.lines.append(line)
            if len(self.lines) > MAX_LINES:
                drop = len(self.lines) - MAX_LINES
                del self.lines[:drop]
                self.dropped += drop

    def _read(self) -> None:
        buffer = b""
        stream = self._process.stdout
        while True:
            chunk = stream.read(4096)  # unbuffered: returns what is there
            if not chunk:
                break
            buffer += chunk
            # progress bars rewrite their line with \r: keep the last state of the line
            *complete, buffer = re.split(rb"\r?\n", buffer)
            for raw in complete:
                self._add(raw.decode("utf-8", "replace").split("\r")[-1].rstrip())
        if buffer.strip():
            self._add(buffer.decode("utf-8", "replace").split("\r")[-1].rstrip())
        self.exit_code = self._process.wait()
        self.ended = time.time()
        self.seconds = round(self.ended - (self.started or self.ended), 1)
        if self._cancelled:
            self.state = "cancelled"
        else:
            self.state = "done" if self.exit_code == 0 else "failed"
            if self.state == "done":
                self.progress = 1.0
        self.save()

    def cancel(self) -> None:
        if self._process is None or self._process.poll() is not None:
            return
        self._cancelled = True
        self._process.terminate()
        try:
            self._process.wait(5)
        except subprocess.TimeoutExpired:
            self._process.kill()

    def wait(self, timeout: typing.Optional[float] = None) -> "Job":
        if self._thread is not None:
            self._thread.join(timeout)
        return self

    # ------------------------------------------------------------------ data

    def summary(self) -> dict:
        elapsed = self.seconds
        if elapsed is None and self.started is not None:
            elapsed = round(time.time() - self.started, 1)
        return {
            "id": self.id, "tool": self.tool, "params": self.params, "state": self.state,
            "command": shlex.join(self.command), "created": self.created, "seconds": elapsed,
            "progress": self.progress, "stage": self.stage, "exit_code": self.exit_code,
            "report": self.report, "lines": self.dropped + len(self.lines),
        }

    def data(self, since: int = 0) -> dict:
        """The summary and the log lines from number since on."""
        with self._lock:
            start = max(0, since - self.dropped)
            lines = self.lines[start:]
        return {**self.summary(), "since": max(since, self.dropped), "log": lines}

    def save(self) -> None:
        folder = jobs_folder(self.project)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with self._lock:
                data = {**self.summary(), "log": self.lines, "dropped": self.dropped, "command_argv": self.command}
            (folder / f"{self.id}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
        except OSError:
            pass

    @classmethod
    def load(cls, project: Project, path: pathlib.Path) -> "Job":
        data = json.loads(path.read_text(encoding="utf-8"))
        job = cls.__new__(cls)
        job.project = project
        job.id, job.tool, job.params = data["id"], data["tool"], data.get("params", {})
        job.command = data.get("command_argv") or shlex.split(data.get("command", ""))
        job.lines, job.dropped = data.get("log", []), data.get("dropped", 0)
        job.state = data["state"] if data["state"] in ("done", "failed", "cancelled") else "failed"
        job.exit_code, job.report = data.get("exit_code"), data.get("report")
        job.progress, job.stage = data.get("progress"), data.get("stage")
        job.created, job.seconds = data.get("created"), data.get("seconds")
        job.started = job.ended = None
        job._process, job._cancelled, job._thread = None, False, None
        job._lock = threading.Lock()
        return job


def jobs_folder(project: Project) -> pathlib.Path:
    return project.root / ".neuroflow" / "jobs"


class JobManager:
    """The jobs of a project: the running ones and the last finished ones (from .neuroflow/jobs)."""

    def __init__(self, project: Project):
        self.project = project
        self.jobs: dict[str, Job] = {}
        folder = jobs_folder(project)
        if folder.is_dir():
            for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime)[-KEPT_JOBS:]:
                try:
                    job = Job.load(project, path)
                    self.jobs[job.id] = job
                except (OSError, ValueError, KeyError):
                    continue

    def start(self, tool_id: str, params: dict) -> Job:
        cleaned = clean_params(self.project, tool_id, params)
        job = Job(self.project, tool_id, cleaned).start()
        self.jobs[job.id] = job
        self._prune()
        return job

    def get(self, job_id: str) -> Job:
        if job_id not in self.jobs:
            raise KeyError(job_id)
        return self.jobs[job_id]

    def list(self) -> list[dict]:
        return [job.summary() for job in sorted(self.jobs.values(), key=lambda j: j.created or "", reverse=True)]

    def remove(self, job_id: str) -> None:
        job = self.get(job_id)
        if job.state == "running":
            raise ValueError("the job is still running: cancel it first")
        del self.jobs[job_id]
        try:
            (jobs_folder(self.project) / f"{job_id}.json").unlink()
        except OSError:
            pass

    def stop_all(self) -> None:
        for job in list(self.jobs.values()):
            job.cancel()

    def _prune(self) -> None:
        finished = [job for job in self.jobs.values() if job.state != "running"]
        finished.sort(key=lambda j: j.created or "")
        for job in finished[: max(0, len(self.jobs) - KEPT_JOBS)]:
            self.remove(job.id)
