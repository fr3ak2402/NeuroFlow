"""Editing the openNVE configuration files: agents, frames and cameras.

The forms of the user interface are built from the openNVE configuration classes (AgentConfig,
FrameConfig, CameraConfig and their parts): fields, types, defaults, allowed values and the
description of each field from the class documentation. New fields of openNVE show up without
changes here. Saving checks every configuration with openNVE first.
"""

from __future__ import annotations

import dataclasses
import json
import pathlib
import re
import time
import types
import typing

from .project import Project, _write_json

KINDS = ("agents", "frames", "cameras")
MODEL_SUFFIXES = (".tflite", ".keras", ".h5", ".pt2", ".pt", ".pth", ".onnx", ".hef", ".xmodel")
HIDDEN_FIELDS = {"base_dir"}

# descriptions for fields that the openNVE classes do not describe one by one
EXTRA_DOCS = {
    ("FrameConfig", "name"): "Name of the configuration, used by agents and workflow steps.",
    ("FrameConfig", "width"): "Frame width in pixels (empty: the sensor width).",
    ("FrameConfig", "height"): "Frame height in pixels (empty: the sensor height).",
    ("FrameConfig", "mode"): '"time_surface" (time of the last event per pixel), "binary" (1 where an event occurred) '
                             'or "count" (number of events per pixel). Two channels: OFF and ON polarity.',
    ("FrameConfig", "tiles"): "Splits the frame into square tiles (for agents with input \"tiles\"); off: the whole frame.",
    ("FrameConfig", "time_surface"): "Decay of the time surface (mode time_surface).",
    ("TileConfig", "size"): "Edge length of the square tiles in pixels.",
    ("TileConfig", "min_events"): "Tiles with fewer events are skipped (not given to the agents).",
    ("CameraConfig", "name"): "Name of the camera, used by workflows (default: model and serial).",
    ("CameraConfig", "model"): "Camera model.",
    ("CameraConfig", "serial"): "Serial number (empty: the first camera of this model).",
    ("CameraConfig", "filter"): "Software filters applied to the events.",
    ("CameraConfig", "output"): "Fields of the output events.",
    ("CameraConfig", "window"): "Default length of the time windows.",
    ("WindowConfig", "duration_ms"): "Length of a time window in milliseconds.",
    ("OutputConfig", "fields"): "Fields of the events, in order: x, y, p (polarity), t (µs), l (label).",
    ("FilterConfig", "polarity"): 'Events to keep: "both", "on" or "off".',
}
CLASS_DOCS = {
    "AgentConfig": "An agent runs a model on the frames or tiles of a frame configuration and reads its outputs "
                   "(classification, or segmentation with target classes).",
    "FrameConfig": "A frame configuration turns the events of a time window into an image: time surface, binary "
                   "or count, optionally split into tiles.",
    "CameraConfig": "A camera: model, serial number, driver settings, software filters and time windows.",
}
# fields whose type is not a plain value in JSON
KIND_OVERRIDES = {
    ("CameraConfig", "model"): {"kind": "str", "nullable": False},
    ("AgentConfig", "device"): {"kind": "str", "nullable": True},
}


# ---------------------------------------------------------------------------- schemas


def _field_docs(cls) -> dict[str, str]:
    """Descriptions of the fields from the class documentation ("name: text", indented lines
    continue it)."""
    docs: dict[str, str] = {}
    current = None
    for line in (cls.__doc__ or "").splitlines():
        match = re.match(r"^\s{0,8}([a-z_]+):\s+(.*)$", line)
        if match and match.group(1) in {f.name for f in dataclasses.fields(cls)}:
            current = match.group(1)
            docs[current] = match.group(2).strip()
        elif current and line.strip() and line.startswith(" " * 8):
            docs[current] += " " + line.strip()
        elif not line.strip():
            current = None
    return docs


def _choices() -> dict[tuple[str, str], list]:
    """Allowed values of fields with a fixed set (from openNVE, so plugin backends are included)."""
    from opennve.agents import config as agents
    from opennve.agents.registry import _BACKENDS, list_tasks
    from opennve.frames import config as frames

    try:
        from opennve.plugins import load_plugins

        load_plugins()
    except Exception:
        pass
    choices = {
        ("AgentConfig", "backend"): ["auto", *sorted(_BACKENDS)],
        ("AgentConfig", "input"): list(agents.INPUTS),
        ("AgentConfig", "gpu_precision"): list(agents.GPU_PRECISIONS),
        ("AgentConfig", "call"): list(agents.CALLS),
        ("AgentConfig", "device"): list(agents.DEVICES),
        ("PreprocessConfig", "channels"): list(agents.CHANNELS),
        ("PreprocessConfig", "layout"): list(agents.LAYOUTS),
        ("PredictionConfig", "activation"): list(agents.ACTIVATIONS),
        ("PredictionConfig", "task"): list_tasks(),
        ("FrameConfig", "mode"): list(frames.FRAME_MODES),
        ("TimeSurfaceConfig", "decay"): list(frames.TIME_SURFACE_DECAYS),
    }
    try:
        from opennve.cameras.models import MODELS
        from opennve.events.filters import POLARITIES

        choices[("CameraConfig", "model")] = [model.id for model in MODELS]
        choices[("FilterConfig", "polarity")] = list(POLARITIES)
    except Exception:  # no camera driver
        pass
    return choices


def _describe(annotation) -> dict:
    """{"kind": bool/int/float/str/list/object/json, "nullable": bool, ...} of a type."""
    nullable = False
    origin = typing.get_origin(annotation)
    if origin in (typing.Union, types.UnionType):
        arguments = [a for a in typing.get_args(annotation) if a is not type(None)]
        nullable = len(arguments) < len(typing.get_args(annotation))
        if len(arguments) == 1:
            return {**_describe(arguments[0]), "nullable": nullable or _describe(arguments[0])["nullable"]}
        kinds = {_describe(a)["kind"] for a in arguments}
        if kinds <= {"int", "str"}:
            return {"kind": "str", "nullable": nullable, "numeric": True}  # for instance threads: 4 or "auto"
        return {"kind": "json", "nullable": nullable}
    if annotation is bool:
        return {"kind": "bool", "nullable": False}
    if annotation is int:
        return {"kind": "int", "nullable": False}
    if annotation is float:
        return {"kind": "float", "nullable": False}
    if annotation is str:
        return {"kind": "str", "nullable": False}
    if origin in (list, tuple):
        arguments = [a for a in typing.get_args(annotation) if a is not Ellipsis]
        item = _describe(arguments[0])["kind"] if arguments else "json"
        return {"kind": "list", "item": item, "nullable": False, **({"length": len(arguments)} if origin is tuple else {})}
    if dataclasses.is_dataclass(annotation):
        return {"kind": "object", "nullable": False, "schema": schema_of(annotation)}
    return {"kind": "json", "nullable": False}


def schema_of(cls) -> dict:
    """The form of a configuration class: {"name", "doc", "fields": [{name, kind, nullable,
    default, choices, doc, schema (objects), item (lists)}]}."""
    hints = typing.get_type_hints(cls)
    docs = _field_docs(cls)
    choices = _choices()
    fields = []
    for field in dataclasses.fields(cls):
        if field.name in HIDDEN_FIELDS:
            continue
        info = KIND_OVERRIDES.get((cls.__name__, field.name)) or _describe(hints[field.name])
        info = dict(info)
        if field.default is not dataclasses.MISSING:
            default = field.default
        elif field.default_factory is not dataclasses.MISSING:
            default = field.default_factory()
        else:
            default = None
            info["required"] = True
        if info["kind"] == "object":
            # objects: on by default (a default object) or off (null by default)
            info["enabled_by_default"] = dataclasses.is_dataclass(default)
            default = None
        elif dataclasses.is_dataclass(default):
            default = None
        elif isinstance(default, tuple):
            default = list(default)
        if not isinstance(default, (str, int, float, bool, list, dict, type(None))):
            default = None
        info.update({
            "name": field.name,
            "default": default,
            "choices": choices.get((cls.__name__, field.name)),
            "doc": docs.get(field.name) or EXTRA_DOCS.get((cls.__name__, field.name), ""),
        })
        fields.append(info)
    doc = CLASS_DOCS.get(cls.__name__) or (cls.__doc__ or "").strip().split("\n\n")[0].replace("\n", " ")
    return {"name": cls.__name__, "doc": doc, "fields": fields}


def schemas() -> dict:
    from opennve.agents.config import AgentConfig
    from opennve.frames.config import FrameConfig

    result = {"agents": schema_of(AgentConfig), "frames": schema_of(FrameConfig)}
    try:
        from opennve.cameras.config import CameraConfig

        cameras = schema_of(CameraConfig)
        for field in cameras["fields"]:
            if field["name"] == "settings":  # depends on the model: see camera_models()
                field.update({"kind": "settings", "doc": "Settings of the camera driver (depend on the model)."})
        result["cameras"] = cameras
    except Exception as error:
        result["cameras"] = {"name": "CameraConfig", "doc": f"not available: {error}", "fields": []}
    return result


def camera_models() -> list[dict]:
    """Camera models with their default driver settings."""
    try:
        from opennve.cameras.config import settings_to_dict
        from opennve.cameras.models import MODELS
    except Exception:
        return []
    models = []
    for model in MODELS:
        try:
            settings = settings_to_dict(model.configuration_type())
        except Exception:
            settings = {}
        models.append({"id": model.id, "name": model.name, "settings": settings})
    return models


# ---------------------------------------------------------------------------- files


def _file_items(path: typing.Optional[pathlib.Path], key: str) -> list[dict]:
    if path is None or not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and key in data:
        data = data[key]
    return [data] if isinstance(data, dict) else list(data)


def load_items(project: Project, kind: str) -> list[dict]:
    """The configurations of a file as written (not filled with defaults)."""
    return _file_items(getattr(project, kind), kind)


def check_item(project: Project, kind: str, item: dict):
    """The openNVE configuration of an item (ValueError if it is invalid)."""
    if not isinstance(item, dict):
        raise ValueError("a configuration must be an object")
    if kind == "agents":
        from opennve.agents.config import AgentConfig

        return AgentConfig.from_dict(item, base_dir=project.path_of("agents").parent)
    if kind == "frames":
        from opennve.frames.config import FrameConfig

        return FrameConfig.from_dict(item)
    from opennve.cameras.config import CameraConfig

    return CameraConfig.from_dict(item)


def save_items(project: Project, kind: str, items: list[dict]) -> pathlib.Path:
    """Checks every item and writes the file ({"agents": [...]}, ...)."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    names = set()
    for index, item in enumerate(items):
        try:
            config = check_item(project, kind, item)
        except (ValueError, TypeError, KeyError) as error:
            label = item.get("name") if isinstance(item, dict) and item.get("name") else f"#{index + 1}"
            raise ValueError(f"{label}: {error}") from error
        name = getattr(config, "name", None)
        if name in names:
            raise ValueError(f"two configurations are named {name!r}")
        names.add(name)
    path = project.path_of(kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(path, {kind: items})
    setattr(project, kind, path)
    return path


def model_files(project: Project, depth: int = 5, limit: int = 300, weights: bool = False) -> list[dict]:
    """Model files and SavedModel folders in the project: path relative to the agents file (as
    written in agents.json) and to the project folder. weights: also weight files (.weights.h5,
    "weights": true in the entry)."""
    base = project.path_of("agents").parent
    found = []

    def relative(path: pathlib.Path) -> str:
        try:
            return path.relative_to(base).as_posix()
        except ValueError:
            import os

            return pathlib.Path(os.path.relpath(path, base)).as_posix()

    def walk(folder: pathlib.Path, level: int):
        if level > depth or len(found) >= limit:
            return
        try:
            entries = sorted(folder.iterdir())
        except OSError:
            return
        for entry in entries:
            if entry.name.startswith(".") or entry.name in {"node_modules", "__pycache__", "venv", ".venv"}:
                continue
            if entry.is_dir():
                if (entry / "saved_model.pb").is_file():
                    found.append({"path": relative(entry), "project_path": project.relative(entry), "size": None})
                else:
                    walk(entry, level + 1)
            elif weights and entry.name.endswith(".weights.h5"):
                found.append({"path": relative(entry), "project_path": project.relative(entry), "size": entry.stat().st_size,
                              "weights": True})
            elif entry.suffix.lower() in MODEL_SUFFIXES and not entry.name.endswith(".weights.h5") and (
                entry.suffix.lower() != ".h5" or _is_keras_h5(entry)
            ):
                found.append({"path": relative(entry), "project_path": project.relative(entry), "size": entry.stat().st_size})

    walk(project.root, 0)
    return found


def _is_keras_h5(path: pathlib.Path) -> bool:
    """A Keras model in HDF5 (not an event recording)."""
    try:
        import h5py

        with h5py.File(path, "r") as file:
            return "model_config" in file.attrs or "keras_version" in file.attrs or "model_weights" in file
    except Exception:
        return False


def test_agent(project: Project, item: dict) -> dict:
    """Loads an agent and runs it once on zeros: device, model input, outputs, times."""
    import numpy as np

    import opennve

    config = check_item(project, "agents", item)
    started = time.perf_counter()
    agent = opennve.Agent(config).load()
    try:
        load_ms = (time.perf_counter() - started) * 1000
        model_input = agent.input
        shape = list(model_input.shape)
        size = 64
        if config.frame and config.input == "tiles":
            try:
                frame = project.frame_config(config.frame)
                if frame is not None and frame.tiles is not None:
                    size = frame.tiles.size
            except ValueError:
                pass
        concrete = [1 if index == 0 else (value or size) for index, value in enumerate(shape)]
        batch = np.zeros(concrete, dtype=model_input.dtype)
        started = time.perf_counter()
        outputs = agent.predict_batch(batch)
        predict_ms = (time.perf_counter() - started) * 1000
        return {
            "name": agent.name,
            "device": agent.device_description(),
            "input": {"shape": shape, "dtype": str(np.dtype(model_input.dtype)), "name": model_input.name},
            "outputs": [{"shape": list(np.asarray(output).shape), "dtype": str(np.asarray(output).dtype)} for output in outputs],
            "load_ms": round(load_ms, 1),
            "predict_ms": round(predict_ms, 1),
            "tested_shape": concrete,
        }
    finally:
        agent.close()


def use_model(project: Project, agent: str, model: str, new_name: typing.Optional[str] = None) -> dict:
    """Sets the model of an agent (model relative to the agents file), or adds a copy of the
    agent named new_name with this model. Returns the saved item."""
    items = load_items(project, "agents")
    for item in items:
        if item.get("name") == agent:
            break
    else:
        raise ValueError(f"no agent named {agent!r}")
    compiled = pathlib.PurePath(model).suffix.lower() in (".hef", ".xmodel")
    if new_name:
        if any(other.get("name") == new_name for other in items):
            raise ValueError(f"an agent named {new_name!r} exists already")
        item = {**item, "name": new_name, "model": model}
        items.append(item)
    else:
        item["model"] = model
    if compiled:  # Hailo / Kria DPU: the plugin's backend and device, chosen by the suffix
        for key in ("backend", "device", "delegate", "gpu_precision"):
            item.pop(key, None)
    save_items(project, "agents", items)
    return item
