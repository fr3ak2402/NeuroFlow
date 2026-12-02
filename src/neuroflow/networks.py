"""The Networks page: models of the project opened with opennve.inspect_network (layers,
connections, weights and biases). Opened models stay in a small cache (by path and modification
time), so that the values of their weights can be read without loading them again."""

from __future__ import annotations

import collections
import pathlib
import threading
import typing

import numpy as np

from .project import Project

CACHE = 3


class Networks:
    def __init__(self, project: Project):
        self.project = project
        self._views: collections.OrderedDict = collections.OrderedDict()
        self._lock = threading.Lock()

    def path(self, value: str) -> pathlib.Path:
        """A model path of the project (relative to the project folder); ValueError outside it."""
        path = (self.project.root / value).resolve()
        if path != self.project.root and self.project.root not in path.parents:
            raise ValueError("only models inside the project folder")
        if not path.exists():
            raise FileNotFoundError(f"not found: {value}")
        return path

    def view(self, value: str, safe_mode: bool = True):
        from opennve.networks.inspect import inspect_network

        path = self.path(value)
        stamp = path.stat().st_mtime
        key = (str(path), safe_mode)
        with self._lock:
            cached = self._views.get(key)
            if cached is not None and cached[0] == stamp:
                self._views.move_to_end(key)
                return cached[1]
            view = inspect_network(path, safe_mode=safe_mode)
            self._views[key] = (stamp, view)
            while len(self._views) > CACHE:
                self._views.popitem(last=False)
            return view

    def summary(self, value: str, safe_mode: bool = True) -> dict:
        summary = self.view(value, safe_mode).summary()
        summary["path"] = self.project.relative(self.path(value))
        return summary

    def values(self, value: str, layer: str, weight: typing.Union[int, str], safe_mode: bool = True) -> tuple[bytes, list[int]]:
        """The values of a weight as float32 bytes and their shape."""
        array = np.asarray(self.view(value, safe_mode).values(layer, weight), dtype=np.float32)
        return np.ascontiguousarray(array).tobytes(), list(array.shape)

    def agents(self) -> list[dict]:
        """The agents of the project and their model (relative to the project folder)."""
        from . import configs

        if self.project.agents is None:
            return []
        base = self.project.agents.parent
        result = []
        for item in configs.load_items(self.project, "agents"):
            model = item.get("model")
            if not item.get("name") or not isinstance(model, str):
                continue
            path = (base / model).resolve()
            result.append({"agent": item["name"], "model": self.project.relative(path), "exists": path.exists(),
                           "safe_mode": item.get("safe_mode", True) is not False})
        return result
