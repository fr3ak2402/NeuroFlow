"""Saved benchmarks, side by side: to compare computers (and devices, settings, models).

Sources:
- finished jobs of the tools benchmark and workflow-benchmark (Models page);
- files in the project: benchmarks/*.json (kept or imported from another computer: a job saved
  with keep(), the benchmark.json of `opennve benchmark-workflow`, the JSON of
  `opennve benchmark --json`) and output/**/benchmark.json.

Each is normalized to one shape (normalize()): kind "model" (one agent on devices) or "workflow"
(a workflow per device setting), name, date, machine (label and rows of the computer) and rows
(one per device / setting with the numbers to compare).
"""

from __future__ import annotations

import datetime
import json
import pathlib
import re
import typing

from .project import Project
from .system import summary as system_summary

FOLDER = "benchmarks"
TOOLS = ("benchmark", "workflow-benchmark")
MAX_FILE = 20 * 2**20

# the numbers of a row: key, label, unit, higher is better
METRICS = {
    "model": [
        ("inputs_per_second", "Inputs per second", "/s", True),
        ("ms_per_input", "Time per input", "ms", False),
        ("load_ms", "Load time", "ms", False),
        ("agreement", "Agreement", "%", True),
    ],
    "workflow": [
        ("tiles_per_second", "Tiles per second", "/s", True),
        ("seconds", "Time", "s", False),
        ("speedup", "Speed compared with the CPU", "×", True),
        ("same_events", "Same events", "%", True),
        ("model_inputs_per_second", "Model alone: inputs per second", "/s", True),
    ],
}
USAGE_METRICS = [
    ("cpu", "CPU usage", "%", None),
    ("gpu", "GPU usage", "%", None),
    ("ram_mb", "RAM of openNVE", "MB", None),
]


def _usage(usage: typing.Optional[dict]) -> dict:
    usage = usage or {}

    def mean(name):
        value = usage.get(name)
        return value.get("mean") if isinstance(value, dict) else None

    return {"cpu": mean("cpu_process"), "gpu": mean("gpu"), "ram_mb": mean("ram_process_mb")}


def _machine(system: typing.Any) -> dict:
    """Label (model or processor), short line and rows of the computer."""
    if not isinstance(system, dict) or not system:
        return {"label": "unknown computer", "short": "", "rows": [], "headline": ""}
    if "rows" not in system:  # opennve.system_info() of the openNVE command line
        try:
            system = system_summary(system)
        except Exception:  # noqa: BLE001 - another shape
            return {"label": "unknown computer", "short": "", "rows": [], "headline": ""}
    rows = [list(row) for row in system.get("rows", []) if isinstance(row, (list, tuple)) and len(row) == 2]
    values = {label: value for label, value in rows}
    label = values.get("model") or values.get("processor") or system.get("headline") or "unknown computer"
    label = re.sub(r"\s*\((Mac[\w,]+|[\w-]+\d+,\d+)\)$", "", str(label))  # "Mac Studio (Mac16,9)" -> "Mac Studio"
    gpu = values.get("GPU")
    return {"label": label, "short": system.get("short", ""), "rows": rows, "headline": system.get("headline", ""),
            "processor": values.get("processor"), "gpu": gpu if gpu and gpu != "none found" else None}


def normalize(data: typing.Any, created: typing.Optional[str] = None) -> dict:
    """One benchmark in the common shape (see the module); ValueError if it is none."""
    if isinstance(data, dict) and isinstance(data.get("report"), (dict, list)) and data.get("tool") in TOOLS:
        created = created or data.get("created")
        data = data["report"]
    if isinstance(data, list):  # opennve benchmark --json: the results alone
        data = {"results": data}
    if not isinstance(data, dict):
        raise ValueError("not a benchmark")
    if isinstance(data.get("results"), list):
        rows = []
        for result in data["results"]:
            if not isinstance(result, dict) or "requested" not in result:
                continue
            rows.append({
                "key": result["requested"],
                "runs_on": result.get("device"),
                "error": result.get("error"),
                "inputs_per_second": result.get("inputs_per_second"),
                "ms_per_input": result.get("ms_per_input"),
                "load_ms": result.get("load_ms"),
                "agreement": None if result.get("agreement") is None else result["agreement"] * 100,
                **_usage(result.get("usage")),
            })
        if not rows:
            raise ValueError("a benchmark without results")
        model = data.get("model")
        return {
            "kind": "model",
            "name": data.get("agent") or "agent",
            "detail": pathlib.PurePath(model).name if isinstance(model, str) else None,
            "created": created or data.get("date"),
            "machine": _machine(data.get("system")),
            "inputs": (data["results"][0] or {}).get("inputs") if data["results"] else None,
            "rows": rows,
        }
    if isinstance(data.get("workflows"), list):
        model = {item.get("requested"): item for item in data.get("model") or [] if isinstance(item, dict)}
        rows = []
        for result in data["workflows"]:
            if not isinstance(result, dict) or "setting" not in result:
                continue
            setting = result["setting"]
            alone = model.get(setting) or {}
            rows.append({
                "key": setting,
                "runs_on": ", ".join(result.get("inputs_per_device") or {}) or None,
                "error": result.get("error"),
                "tiles_per_second": result.get("tiles_per_second"),
                "seconds": result.get("seconds"),
                "speedup": result.get("speedup"),
                "same_events": None if result.get("same_events") is None else result["same_events"] * 100,
                "model_inputs_per_second": alone.get("inputs_per_second"),
                "fell_back": bool(result.get("fell_back")),
                **_usage(result.get("usage")),
            })
        if not rows:
            raise ValueError("a workflow benchmark without results")
        recording = data.get("recording")
        return {
            "kind": "workflow",
            "name": data.get("workflow") or "workflow",
            "detail": pathlib.PurePath(recording).name if isinstance(recording, str) else None,
            "created": created or data.get("date"),
            "machine": _machine(data.get("system")),
            "precision": data.get("precision"),
            "rows": rows,
        }
    raise ValueError("not a benchmark of openNVE or NeuroFlow")


class Benchmarks:
    """The benchmarks of a project: jobs and files."""

    def __init__(self, project: Project, jobs):
        self.project = project
        self.jobs = jobs

    def _files(self) -> list[pathlib.Path]:
        root = self.project.root
        found = []
        folder = root / FOLDER
        if folder.is_dir():
            found += sorted(path for path in folder.glob("*.json") if path.is_file())
        output = root / "output"
        if output.is_dir():
            found += sorted(path for path in output.glob("**/benchmark.json") if path.is_file())
        return found

    def _job_entries(self) -> list[tuple[str, typing.Any, str, dict]]:
        entries = []
        for job in self.jobs.jobs.values():
            if job.tool in TOOLS and job.state == "done" and job.report:
                entries.append((f"job:{job.id}", job.report, job.created, {"source": "job", "job": job.id}))
        return entries

    def _file_entries(self) -> list[tuple[str, typing.Any, typing.Optional[str], dict]]:
        entries = []
        for path in self._files():
            relative = path.relative_to(self.project.root).as_posix()
            info = {"source": "file", "path": relative}
            try:
                if path.stat().st_size > MAX_FILE:
                    raise ValueError("file too large")
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as error:
                entries.append((f"file:{relative}", None, None, {**info, "error": str(error)}))
                continue
            created = None
            if isinstance(data, dict) and data.get("created"):
                created = data["created"]
            else:
                created = datetime.datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")
            entries.append((f"file:{relative}", data, created, info))
        return entries

    def list(self) -> list[dict]:
        """All benchmarks, newest first: id, source, kind, name, created, machine, rows (normalized)
        or error."""
        result = []
        for entry_id, data, created, info in self._job_entries() + self._file_entries():
            if data is None:
                result.append({"id": entry_id, **info})
                continue
            try:
                normalized = normalize(data, created)
            except ValueError as error:
                result.append({"id": entry_id, **info, "error": str(error)})
                continue
            if info.get("source") == "file" and isinstance(data, dict) and data.get("label"):
                normalized["label"] = data["label"]
            result.append({"id": entry_id, **info, **normalized})
        result.sort(key=lambda item: item.get("created") or "", reverse=True)
        return result

    def raw(self, entry_id: str) -> tuple[str, dict]:
        """A benchmark to keep or to take to another computer: file name and the data (the job
        with its report, or the file as it is)."""
        kind, _, key = entry_id.partition(":")
        if kind == "job":
            job = self.jobs.get(key)
            if job.tool not in TOOLS or not job.report:
                raise ValueError("not a finished benchmark")
            normalized = normalize(job.report, job.created)
            stamp = (job.created or "")[:16].replace("-", "").replace(":", "").replace("T", "_")
            name = f"{_slug(normalized['machine']['label'])}_{_slug(normalized['name'])}_{stamp}.json"
            return name, {"tool": job.tool, "created": job.created, "params": job.params, "report": job.report}
        if kind == "file":
            path = (self.project.root / key).resolve()
            if self.project.root.resolve() not in path.parents or not path.is_file():
                raise FileNotFoundError(key)
            return path.name, json.loads(path.read_text(encoding="utf-8"))
        raise KeyError(entry_id)

    def keep(self, entry_id: str, label: typing.Optional[str] = None) -> str:
        """Saves a job as benchmarks/<computer>_<name>_<date>.json (jobs are removed after a while),
        optionally with an own label; returns the relative path."""
        name, data = self.raw(entry_id)
        if label:
            data["label"] = label
        folder = self.project.root / FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / name
        counter = 2
        while target.exists() and entry_id.startswith("job:"):
            target = folder / f"{pathlib.Path(name).stem}_{counter}.json"
            counter += 1
        target.write_text(json.dumps(data, indent=1), encoding="utf-8")
        return target.relative_to(self.project.root).as_posix()

    def label(self, entry_id: str, label: str) -> None:
        """Sets the own label of a kept benchmark (file)."""
        kind, _, key = entry_id.partition(":")
        if kind != "file":
            raise ValueError("keep the benchmark first")
        path = (self.project.root / key).resolve()
        if self.project.root.resolve() not in path.parents or not path.is_file():
            raise FileNotFoundError(key)
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            data = {"results": data}
        if label:
            data["label"] = label
        else:
            data.pop("label", None)
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", str(text)).strip("_")[:40] or "benchmark"


def metrics() -> dict:
    """The numbers that can be compared, per kind: [{key, label, unit, higher}]."""
    def entries(items):
        return [{"key": key, "label": label, "unit": unit, "higher": higher} for key, label, unit, higher in items]

    return {kind: entries(items + USAGE_METRICS) for kind, items in METRICS.items()}
