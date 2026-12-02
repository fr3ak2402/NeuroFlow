"""The project: a folder with the openNVE configuration files that NeuroFlow shows and edits.

NeuroFlow looks for the files in the project folder and in its config/ subfolder:

    cameras.json     camera configurations   (opennve.load_configs)
    frames.json      frame configurations    (opennve.load_frame_configs)
    agents.json      agent configurations    (opennve.load_agent_configs)
    workflows.json   workflows               (opennve.load_workflow_configs)

Recordings (.raw, .h5, .hdf5) are searched in the project folder (a few levels deep). Node
positions of the workflow editor are stored in .neuroflow/layout.json, so that workflows.json
stays a plain openNVE file.
"""

from __future__ import annotations

import dataclasses
import json
import os
import pathlib
import typing

FILES = {"cameras": "cameras.json", "frames": "frames.json", "agents": "agents.json", "workflows": "workflows.json"}
RECORDING_SUFFIXES = (".raw", ".h5", ".hdf5")
SKIPPED_FOLDERS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".neuroflow"}


@dataclasses.dataclass
class Project:
    """A project folder and the paths of its configuration files (None: not found)."""

    root: pathlib.Path
    cameras: typing.Optional[pathlib.Path] = None
    frames: typing.Optional[pathlib.Path] = None
    agents: typing.Optional[pathlib.Path] = None
    workflows: typing.Optional[pathlib.Path] = None

    @classmethod
    def open(cls, root: typing.Union[str, os.PathLike, None] = None, **paths) -> "Project":
        """The project in root (default: the current folder). paths: explicit files
        (cameras=, frames=, agents=, workflows=), relative to root."""
        root = pathlib.Path(root or os.getcwd()).expanduser().resolve()
        if not root.is_dir():
            raise ValueError(f"project folder not found: {root}")
        found = {}
        for key, name in FILES.items():
            given = paths.get(key)
            if given:
                path = pathlib.Path(given).expanduser()
                found[key] = path if path.is_absolute() else root / path
                continue
            for candidate in (root / name, root / "config" / name):
                if candidate.is_file():
                    found[key] = candidate
                    break
        return cls(root, **found)

    def path_of(self, key: str) -> pathlib.Path:
        """The file for key; a new file in config/ (if that folder exists) or the project folder."""
        current = getattr(self, key)
        if current is not None:
            return current
        folder = self.root / "config" if (self.root / "config").is_dir() else self.root
        return folder / FILES[key]

    def relative(self, path: typing.Union[str, os.PathLike, None]) -> typing.Optional[str]:
        if path is None:
            return None
        path = pathlib.Path(path)
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return str(path)

    def resolve(self, path: typing.Union[str, os.PathLike]) -> pathlib.Path:
        """A path given by the user interface (relative to the project folder)."""
        path = pathlib.Path(path).expanduser()
        return path if path.is_absolute() else self.root / path

    # ------------------------------------------------------------------ configurations

    def camera_configs(self) -> list:
        import opennve

        return [] if self.cameras is None else opennve.load_configs(self.cameras)

    def frame_configs(self) -> list:
        import opennve

        return [] if self.frames is None else opennve.load_frame_configs(self.frames)

    def frame_config(self, name: typing.Optional[str]):
        if not name:
            return None
        for config in self.frame_configs():
            if config.name == name:
                return config
        raise ValueError(f"no frame configuration named {name!r} in {self.relative(self.frames)}")

    def agent_configs(self) -> list:
        import opennve

        return [] if self.agents is None else opennve.load_agent_configs(self.agents)

    def agent_config(self, name: typing.Optional[str]):
        if not name:
            return None
        for config in self.agent_configs():
            if config.name == name:
                return config
        raise ValueError(f"no agent named {name!r} in {self.relative(self.agents)}")

    def recordings(self, depth: int = 4, limit: int = 500, suffixes=RECORDING_SUFFIXES) -> list[dict]:
        """Recordings in the project folder: [{path (relative), size}], sorted by path."""
        found = []

        def walk(folder: pathlib.Path, level: int):
            if level > depth or len(found) >= limit:
                return
            try:
                entries = sorted(folder.iterdir())
            except OSError:
                return
            for entry in entries:
                if entry.name in SKIPPED_FOLDERS or entry.name.startswith("."):
                    continue
                if entry.is_dir():
                    walk(entry, level + 1)
                elif entry.suffix.lower() in suffixes:
                    found.append({"path": self.relative(entry), "size": entry.stat().st_size})
                    if len(found) >= limit:
                        return

        walk(self.root, 0)
        return found

    # ------------------------------------------------------------------ workflows and layout

    def workflow_data(self) -> list[dict]:
        """The workflows as plain dictionaries (as in workflows.json)."""
        if self.workflows is None or not self.workflows.is_file():
            return []
        data = json.loads(self.workflows.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "workflows" in data:
            data = data["workflows"]
        return [data] if isinstance(data, dict) else list(data)

    def save_workflows(self, workflows: list[dict]) -> pathlib.Path:
        """Checks the workflows with openNVE and writes workflows.json ({"workflows": [...]})."""
        from opennve.workflows.engine import WorkflowConfig

        names = set()
        for data in workflows:
            config = WorkflowConfig.from_dict(data)
            if config.name in names:
                raise ValueError(f"two workflows are named {config.name!r}")
            names.add(config.name)
        path = self.path_of("workflows")
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_json(path, {"workflows": workflows})
        self.workflows = path
        return path

    @property
    def layout_path(self) -> pathlib.Path:
        return self.root / ".neuroflow" / "layout.json"

    def layout(self) -> dict:
        try:
            return json.loads(self.layout_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def save_layout(self, layout: dict) -> None:
        self.layout_path.parent.mkdir(parents=True, exist_ok=True)
        _write_json(self.layout_path, layout)

    def summary(self) -> dict:
        return {
            "root": str(self.root),
            "name": self.root.name,
            "files": {key: self.relative(getattr(self, key)) for key in FILES},
        }


def _write_json(path: pathlib.Path, data) -> None:
    """Writes JSON atomically (a temporary file, then a rename)."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)
