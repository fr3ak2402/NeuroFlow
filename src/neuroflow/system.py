"""The computer NeuroFlow runs on, as openNVE sees it (opennve.system_info()): operating system,
processor, CPU cores, RAM, GPUs, NPUs, LiteRT and PyTorch, as a short summary:

    macOS 27.2.1 (arm64), Python 3.14.10, openNVE 1.3.0 (build 335.2026)
      model       Mac Studio (2025) (Mac16,9)
      processor   Apple M4 Max
      CPU         16 logical CPUs, 16 physical cores, openNVE uses 16
      RAM         48.0 GB
      GPU         Apple M4 Max (40 cores)
      NPU         Apple Neural Engine
      LiteRT      2.4.1: GPU via Metal

The search for GPUs and NPUs takes up to a few seconds, so the server runs it once in the
background (SystemInfo) and the summary is ready a moment after the start.
"""

from __future__ import annotations

import platform
import threading
import typing


def _bytes(value: typing.Optional[int]) -> str:
    try:
        from opennve.system import format_bytes

        return format_bytes(value)
    except ImportError:
        return "-" if value is None else f"{value / 1024 ** 3:.1f} GB"


def _devices(items: list[dict]) -> list[str]:
    lines = []
    for item in items:
        details = [value for value in (_bytes(item["memory"]) if item.get("memory") else None, item.get("driver")) if value]
        lines.append(item["name"] + (f" ({', '.join(details)})" if details else ""))
    return lines


def summary(info: dict[str, typing.Any], version: typing.Optional[str] = None, build: typing.Optional[str] = None) -> dict:
    """The summary of opennve.system_info(): headline, rows [[label, value], ...] (a label for each
    GPU and NPU), short (processor, cores, RAM in one line) and text (all of it, to copy)."""
    system = info.get("os") or {}
    name = system.get("name") or info.get("platform") or platform.platform(terse=True)
    headline = f"{name} ({info.get('machine') or platform.machine()}), Python {info.get('python') or platform.python_version()}"
    if version:
        headline += f", openNVE {version}" + (f" (build {build})" if build else "")
    rows: list[list[str]] = []
    model = info.get("model")
    identifier = info.get("model_identifier")
    if model:
        rows.append(["model", str(model) + (f" ({identifier})" if identifier and identifier != model else "")])
    rows.append(["processor", str(info.get("processor") or "-")])
    cpu = f"{info.get('logical_cpus')} logical CPUs"
    if info.get("physical_cores"):
        cpu += f", {info['physical_cores']} physical cores"
    if info.get("usable_cpus"):
        cpu += f", openNVE uses {info['usable_cpus']}"
    rows.append(["CPU", cpu])
    memory = info.get("memory") or {}
    ram = _bytes(memory.get("total"))
    if memory.get("limit"):
        ram += f", limit {_bytes(memory['limit'])}"
    rows.append(["RAM", ram])
    for label, key in (("GPU", "gpus"), ("NPU", "npus")):
        lines = _devices(info.get(key) or []) or ["none found"]
        rows += [[label, line] for line in lines]
    litert = info.get("litert") or {}
    if litert.get("version"):
        parts = [f"GPU via {litert['gpu']}" if litert.get("gpu") else "no GPU accelerator"]
        for npu in litert.get("npu") or []:
            parts.append(f"NPU {npu['name']}" + ("" if npu.get("sdk_installed") else f" (needs pip install {npu['install']})"))
        if not litert.get("compiled_model"):
            parts = ["CPU only (GPU / NPU need ai-edge-litert 2.4 or newer)"]
        rows.append(["LiteRT", f"{litert['version']}: {', '.join(parts)}"])
    else:
        rows.append(["LiteRT", "not installed"])
    pytorch = info.get("pytorch") or {}
    if pytorch.get("installed"):
        gpu = {"cuda": "CUDA", "mps": "Apple MPS", "xpu": "Intel XPU"}.get(pytorch.get("gpu"), "")
        if pytorch.get("gpu_name"):
            gpu += f" ({pytorch['gpu_name']})"
        rows.append(["PyTorch", f"{pytorch['version']}: " + (f"GPU via {gpu}" if gpu else "CPU only")])
    short = ", ".join(filter(None, [
        str(model or ""),
        str(info.get("processor") or ""),
        f"{info.get('usable_cpus') or info.get('logical_cpus')} CPUs",
        _bytes(memory.get("total")) + " RAM" if memory.get("total") else "",
        name,
    ]))
    width = max(len(label) for label, _ in rows)
    text = "\n".join([headline] + [f"  {label:<{width + 3}}{value}" for label, value in rows])
    return {"headline": headline, "rows": rows, "short": short, "text": text}


def collect() -> dict:
    """The summary of this computer (searches the GPUs and NPUs: up to a few seconds)."""
    import opennve

    info = opennve.system_info()
    return summary(info, getattr(opennve, "__version__", None), getattr(opennve, "BUILD_NUMBER", None))


class SystemInfo:
    """collect() once in a background thread; get() is None until it is done."""

    def __init__(self) -> None:
        self._value: typing.Optional[dict] = None
        self._error: typing.Optional[str] = None
        self._thread: typing.Optional[threading.Thread] = None

    def start(self) -> "SystemInfo":
        self._thread = threading.Thread(target=self._collect, name="neuroflow-system", daemon=True)
        self._thread.start()
        return self

    def _collect(self) -> None:
        try:
            self._value = collect()
            self._error = None
        except Exception as error:  # shown instead of the summary
            self._error = f"{type(error).__name__}: {error}"

    def get(self, wait: float = 0.0) -> dict:
        if self._thread is not None and wait:
            self._thread.join(wait)
        if self._value is not None:
            return {"ready": True, **self._value}
        if self._error is not None:
            return {"ready": True, "error": self._error, "headline": None, "rows": [], "short": None, "text": None}
        return {"ready": False}

    def refresh(self) -> "SystemInfo":
        if self._thread is None or not self._thread.is_alive():
            self.start()
        return self
