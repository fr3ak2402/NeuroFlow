"""Workflows in the user interface: the catalog of step types, running workflows, the preview step.

The node editor builds a chain of openNVE steps and saves it to workflows.json. Every
registered step type (also those of plugins) becomes a node; its parameters and defaults come
from the step class (Step.PARAMETERS).
"""

from __future__ import annotations

import collections
import inspect
import threading
import time
import traceback
import typing

from opennve.workflows import Step, register_step
from opennve.workflows.steps.base import get_step_class, list_steps

from . import render
from .live import Hub
from .project import Project

# parameters that name a configuration: the editor offers the names from the project files
REFERENCES = {"frame": "frame", "agent": "agent", "cameras": "cameras"}
CHOICES = {("write", "format"): ["csv", "jsonl", "hdf5"], ("windows", "align"): ["block", "first_event"],
           ("rain", "scope"): ["all", "camera"]}

# callback needs a Python function (only from code); the others are internal steps of openNVE's analysis tools
HIDDEN_STEPS = {"callback", "tile_statistics", "tile_filter_data"}

PREVIEW_HUB: typing.Optional[Hub] = None  # set by the server


def _kind_of_value(value) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, (list, dict)):
        return "json"
    return "any"


def step_catalog() -> list[dict]:
    """Every registered step type: type, kind (source / process / sink), description,
    parameters [{name, default, kind, reference, choices}], max_threads, default_threads."""
    catalog = []
    for name in list_steps():
        cls = get_step_class(name)
        doc = inspect.cleandoc(cls.__doc__ or "")
        parameters = []
        for parameter, default in cls.PARAMETERS.items():
            if callable(default):
                continue
            parameters.append({
                "name": parameter,
                "default": default,
                "kind": _kind_of_value(default),
                "reference": REFERENCES.get(parameter),
                "choices": CHOICES.get((name, parameter)),
            })
        if name in HIDDEN_STEPS:
            continue
        catalog.append({
            "type": name,
            "kind": cls.kind,
            "summary": doc.split("\n\n")[0].replace("\n", " ") if doc else "",
            "description": doc,
            "parameters": parameters,
            "max_threads": cls.MAX_THREADS,
            "default_threads": cls.DEFAULT_THREADS,
        })
    return catalog


@register_step("preview")
class PreviewStep(Step):
    """Shows the items in the NeuroFlow live view: the frame of a frame configuration (or the
    events) of each window, with the results of an agent. tiles: tile grid; detections: the
    tiles the agents selected; pixels: their target pixels. Passes the items on unchanged.
    Only in NeuroFlow (a workflow with this step needs NeuroFlow to run)."""

    PARAMETERS = {"frame": None, "agent": None, "tiles": True, "detections": True, "pixels": True}
    MAX_THREADS = 1
    ORDERED = True

    def setup(self):
        self._last = time.perf_counter()
        self._fps = 0.0

    def process(self, item):
        hub = PREVIEW_HUB
        if hub is None:
            return item
        for index, window in enumerate(item.windows):
            frames = item.frames[index] if index < len(item.frames) else {}
            frame = frames.get(self.params["frame"]) if self.params["frame"] else next(iter(frames.values()), None)
            image = render.window_image(window) if frame is None else render.frame_image(frame, self.params["tiles"])
            header = {
                "source": f"workflow {self.context.workflow}",
                "camera": item.camera,
                "block": item.index,
                "window_ms": round((window.end_t - window.start_t) / 1000, 2),
                "events": len(window),
                "width": image.shape[1],
                "height": image.shape[0],
            }
            results = item.results[index] if index < len(item.results) else {}
            if self.params["agent"]:
                results = {k: v for k, v in results.items() if k == self.params["agent"]}
            if results:
                header.update(render.draw_results(image, results.values(), self.params["detections"], self.params["pixels"]))
                header["inference_ms"] = round(sum(r.inference_ms for r in results.values()), 2)
            now = time.perf_counter()
            elapsed = max(now - self._last, 1e-6)
            self._last = now
            self._fps = 1 / elapsed if self._fps == 0 else 0.9 * self._fps + 0.1 / elapsed
            header["fps"] = round(self._fps, 1)
            hub.publish(render.encode_jpeg(image), header)
        return item


class Run:
    """A running (or finished) workflow."""

    def __init__(self, project: Project, data: dict):
        from opennve.workflows.engine import Workflow, WorkflowConfig

        base = project.workflows.parent if project.workflows is not None else project.root
        config = WorkflowConfig.from_dict(data, base_dir=base)
        self.name = config.name
        self.log: collections.deque[str] = collections.deque(maxlen=500)
        self.error: typing.Optional[str] = None
        self.started = time.time()
        self.finished: typing.Optional[float] = None
        self.workflow = Workflow(config)
        original = self.workflow.context.log

        def log(message: str):
            self.log.append(message)
            original(message)

        self.workflow.context.log = log
        self._watcher = threading.Thread(target=self._watch, name=f"neuroflow-{self.name}", daemon=True)

    def start(self) -> "Run":
        self.workflow.start()
        self._watcher.start()
        return self

    def _watch(self) -> None:
        try:
            self.workflow.join()
        except Exception as error:
            self.error = f"{type(error).__name__}: {error}"
            traceback.print_exc()
        self.finished = time.time()

    def stop(self) -> None:
        self.workflow.stop()

    @property
    def running(self) -> bool:
        return self.finished is None

    def status(self) -> dict:
        return {
            "name": self.name,
            "running": self.running,
            "error": self.error,
            "started": self.started,
            "finished": self.finished,
            "statistics": self.workflow.statistics(),
            "log": list(self.log)[-50:],
        }


class Runner:
    """The workflow runs of this session, by name (one run per workflow at a time)."""

    def __init__(self, project: Project):
        self.project = project
        self.runs: dict[str, Run] = {}
        self._lock = threading.Lock()

    def start(self, name: str) -> dict:
        data = next((w for w in self.project.workflow_data() if w.get("name") == name), None)
        if data is None:
            raise KeyError(f"no workflow named {name!r}")
        with self._lock:
            current = self.runs.get(name)
            if current is not None and current.running:
                raise RuntimeError(f"workflow {name} is already running")
            run = Run(self.project, data)
            self.runs[name] = run
        run.start()
        return run.status()

    def stop(self, name: str) -> dict:
        run = self.runs.get(name)
        if run is None:
            raise KeyError(f"workflow {name!r} was not started")
        run.stop()
        return run.status()

    def status(self) -> list[dict]:
        return [run.status() for run in self.runs.values()]

    def stop_all(self, timeout: float = 5.0) -> None:
        for run in self.runs.values():
            run.stop()
        for run in self.runs.values():
            try:
                run.workflow.join(timeout)
            except Exception:
                pass
