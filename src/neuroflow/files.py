"""The Files page: the files of the project folder (recordings, configuration, models, outputs).

Paths are relative to the project folder and may not leave it ("..", absolute paths); folders
linked into it (a symbolic link to a data drive) are followed. Deleted files go to
.neuroflow/trash/, from where they can be restored. Uploads are written to a temporary file
next to the destination and renamed when complete, so a cancelled upload leaves nothing behind.
"""

from __future__ import annotations

import csv
import datetime
import io
import json
import os
import pathlib
import shutil
import typing
import uuid

from .project import Project

HIDDEN = {".git", "__pycache__", "node_modules", ".venv", "venv", ".DS_Store", ".idea", ".pytest_cache"}
TRASH = pathlib.PurePosixPath(".neuroflow/trash")
PREVIEW_BYTES = 256 * 1024
PREVIEW_ROWS = 200

KINDS = [
    ("recording", (".h5", ".hdf5", ".raw")),
    ("model", (".keras", ".tflite", ".pt", ".pt2", ".pth", ".onnx", ".hef", ".xmodel")),
    ("table", (".csv", ".tsv")),
    ("json", (".json", ".jsonl")),
    ("image", (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp")),
    ("video", (".mp4", ".mov", ".webm", ".avi")),
    ("text", (".txt", ".md", ".log", ".py", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".sh")),
    ("archive", (".zip", ".tar", ".gz", ".tgz", ".xz", ".7z")),
]


def kind_of(name: str, is_dir: bool = False) -> str:
    """folder, recording, model, weights, table, json, image, video, text, archive or file."""
    if is_dir:
        return "folder"
    lower = name.lower()
    if lower.endswith(".weights.h5"):
        return "weights"
    for kind, suffixes in KINDS:
        if lower.endswith(suffixes):
            return kind
    return "file"


class Files:
    def __init__(self, project: Project):
        self.project = project
        self.root = pathlib.Path(project.root)

    # ------------------------------------------------------------------ paths

    def path(self, value: typing.Optional[str], must_exist: bool = True) -> pathlib.Path:
        """A path of the project (relative, "" = the project folder); ValueError if it leaves it."""
        value = (value or "").strip().replace("\\", "/")
        if value.startswith(("~", "/")) or ":" in value.split("/")[0]:
            raise ValueError("paths are relative to the project folder")
        value = value.strip("/")
        if pathlib.PurePosixPath(value).is_absolute():
            raise ValueError("paths are relative to the project folder")
        parts = pathlib.PurePosixPath(value).parts
        if ".." in parts:
            raise ValueError("paths may not leave the project folder")
        path = self.root.joinpath(*parts)
        if must_exist and not (path.exists() or path.is_symlink()):
            raise FileNotFoundError(f"not found: {value or '.'}")
        return path

    def relative(self, path: pathlib.Path) -> str:
        return path.relative_to(self.root).as_posix() if path != self.root else ""

    @staticmethod
    def _name(name: str) -> str:
        name = (name or "").strip()
        if not name or name in (".", "..") or "/" in name or "\\" in name or "\0" in name:
            raise ValueError(f"not a valid name: {name!r}")
        return name

    # ------------------------------------------------------------------ listing

    def entry(self, path: pathlib.Path) -> dict[str, typing.Any]:
        link = path.is_symlink()
        try:
            stat = path.stat()
        except OSError:  # a broken link
            stat = None
        is_dir = path.is_dir()
        entry = {
            "name": path.name, "path": self.relative(path), "kind": kind_of(path.name, is_dir), "link": link,
            "size": None if is_dir or stat is None else stat.st_size,
            "modified": None if stat is None else datetime.datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
            "hidden": path.name.startswith("."),
        }
        if is_dir:
            try:
                entry["items"] = sum(1 for child in path.iterdir() if child.name not in HIDDEN)
            except OSError:
                entry["items"] = None
        return entry

    def list(self, value: str = "", hidden: bool = False) -> dict[str, typing.Any]:
        folder = self.path(value)
        if not folder.is_dir():
            raise ValueError(f"not a folder: {value}")
        entries = []
        for child in folder.iterdir():
            if child.name in HIDDEN or (child.name.startswith(".") and not hidden):
                continue
            entries.append(self.entry(child))
        entries.sort(key=lambda item: (item["kind"] != "folder", item["name"].lower()))
        return {"path": self.relative(folder), "entries": entries, "places": self.places()}

    def places(self) -> list[dict]:
        """The usual folders of a project and the configuration folder, as far as they exist."""
        places = []
        seen = set()
        candidates = [("data", "Data"), ("config", "Configuration"), ("models", "Models"), ("output", "Outputs"),
                      ("wheels", "Wheels")]
        for name in ("cameras", "frames", "agents", "workflows"):
            file = getattr(self.project, name, None)
            if file is not None and pathlib.Path(file).parent != self.root:
                candidates.append((self.relative(pathlib.Path(file).parent), "Configuration"))
        for value, title in candidates:
            path = self.root / value
            if value in seen or not path.is_dir():
                continue
            seen.add(value)
            places.append({"path": value, "title": title})
        return places

    def search(self, query: str, limit: int = 300) -> list[dict]:
        """Files and folders whose name contains query (case-insensitive), depth first."""
        query = query.lower().strip()
        found = []
        if not query:
            return found
        for folder, folders, names in os.walk(self.root, followlinks=True):
            folders[:] = [name for name in folders if name not in HIDDEN and not name.startswith(".")]
            for name in folders + names:
                if name in HIDDEN or name.startswith("."):
                    continue
                if query in name.lower():
                    found.append(self.entry(pathlib.Path(folder) / name))
                    if len(found) >= limit:
                        return found
        return found

    # ------------------------------------------------------------------ changes

    def mkdir(self, folder: str, name: str) -> dict:
        path = self.path(folder) / self._name(name)
        if path.exists():
            raise ValueError(f"{name} exists already")
        path.mkdir()
        return self.entry(path)

    def rename(self, value: str, name: str) -> dict:
        path = self.path(value)
        if path == self.root:
            raise ValueError("the project folder cannot be renamed here")
        target = path.with_name(self._name(name))
        if target.exists():
            raise ValueError(f"{name} exists already")
        path.rename(target)
        return self.entry(target)

    def move(self, values: list[str], folder: str) -> list[dict]:
        destination = self.path(folder)
        if not destination.is_dir():
            raise ValueError(f"not a folder: {folder}")
        moved = []
        for value in values:
            path = self.path(value)
            if path == destination or destination.is_relative_to(path):
                raise ValueError(f"{value} cannot be moved into itself")
            target = destination / path.name
            if target.exists():
                raise ValueError(f"{folder}/{path.name} exists already")
            shutil.move(str(path), str(target))
            moved.append(self.entry(target))
        return moved

    def trash(self, values: list[str]) -> list[str]:
        """Moves files and folders to .neuroflow/trash/<id>/ (with the original path in a note)."""
        moved = []
        for value in values:
            path = self.path(value)
            if path == self.root or self.relative(path).startswith(str(TRASH)):
                raise ValueError(f"{value or '.'} cannot be deleted here")
            folder = self.root / TRASH / f"{datetime.datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}"
            folder.mkdir(parents=True)
            shutil.move(str(path), str(folder / path.name))
            (folder / ".origin.json").write_text(json.dumps({"path": self.relative(path), "deleted": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}))
            moved.append(self.relative(path))
        return moved

    def trash_list(self) -> list[dict]:
        folder = self.root / TRASH
        items = []
        if not folder.is_dir():
            return items
        for entry in sorted(folder.iterdir(), reverse=True):
            try:
                origin = json.loads((entry / ".origin.json").read_text())
            except (OSError, ValueError):
                continue
            content = [child for child in entry.iterdir() if child.name != ".origin.json"]
            if not content:
                continue
            item = self.entry(content[0])
            items.append({**item, "id": entry.name, "origin": origin["path"], "deleted": origin.get("deleted"),
                          "size": item["size"] if item["kind"] != "folder" else _size(content[0])})
        return items

    def restore(self, ids: list[str]) -> list[dict]:
        restored = []
        for trash_id in ids:
            folder = self.root / TRASH / self._name(trash_id)
            origin = json.loads((folder / ".origin.json").read_text())["path"]
            target = self.path(origin, must_exist=False)
            if target.exists():
                raise ValueError(f"{origin} exists again: rename it first")
            target.parent.mkdir(parents=True, exist_ok=True)
            content = next(child for child in folder.iterdir() if child.name != ".origin.json")
            shutil.move(str(content), str(target))
            shutil.rmtree(folder)
            restored.append(self.entry(target))
        return restored

    def empty_trash(self, ids: typing.Optional[list[str]] = None) -> int:
        folder = self.root / TRASH
        if not folder.is_dir():
            return 0
        targets = [folder / self._name(i) for i in ids] if ids else list(folder.iterdir())
        for target in targets:
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            elif target.exists() or target.is_symlink():
                target.unlink()
        return len(targets)

    # ------------------------------------------------------------------ upload

    def upload_target(self, folder: str, name: str, overwrite: bool = False) -> tuple[pathlib.Path, pathlib.Path]:
        """(destination, temporary file) for an upload; folders in name (a/b.h5) are created."""
        parts = [self._name(part) for part in name.replace("\\", "/").split("/") if part]
        if not parts:
            raise ValueError("no file name")
        destination = self.path(folder).joinpath(*parts)
        if destination.exists() and not overwrite:
            raise FileExistsError(f"{'/'.join(parts)} exists already")
        destination.parent.mkdir(parents=True, exist_ok=True)
        return destination, destination.with_name(f".{destination.name}.{uuid.uuid4().hex[:8]}.upload")

    # ------------------------------------------------------------------ preview

    def preview(self, value: str) -> dict[str, typing.Any]:
        """What the preview of a file shows: text (the start), a table (CSV: the first rows and the
        row count), JSON (formatted), or only the entry (recordings, models, images: the page
        asks other endpoints)."""
        path = self.path(value)
        entry = self.entry(path)
        if entry["kind"] == "folder":
            return {**entry, "preview": "folder", "total": _size(path)}
        kind = entry["kind"]
        if kind == "table":
            return {**entry, "preview": "table", **_table(path)}
        if kind in ("json", "text") or (kind == "file" and _is_text(path)):
            with open(path, "rb") as file:
                data = file.read(PREVIEW_BYTES + 1)
            text = data[:PREVIEW_BYTES].decode("utf-8", "replace")
            result = {**entry, "preview": "text", "text": text, "truncated": len(data) > PREVIEW_BYTES}
            if path.suffix.lower() == ".json" and not result["truncated"]:
                try:
                    result["text"] = json.dumps(json.loads(text), indent=2, ensure_ascii=False)
                    result["preview"] = "json"
                except ValueError:
                    pass
            return result
        return {**entry, "preview": kind}


def _size(path: pathlib.Path) -> int:
    total = 0
    for folder, _, names in os.walk(path):
        for name in names:
            try:
                total += (pathlib.Path(folder) / name).stat().st_size
            except OSError:
                pass
    return total


def _is_text(path: pathlib.Path) -> bool:
    try:
        with open(path, "rb") as file:
            sample = file.read(4096)
    except OSError:
        return False
    if b"\0" in sample:
        return False
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def _table(path: pathlib.Path) -> dict:
    with open(path, "rb") as file:
        data = file.read(PREVIEW_BYTES)
    text = data.decode("utf-8", "replace")
    if len(data) == PREVIEW_BYTES:  # the last line may be cut
        text = text[: text.rfind("\n") + 1] or text
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t") if text.strip() else csv.excel
    except csv.Error:
        dialect = csv.excel_tab if path.suffix.lower() == ".tsv" else csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    header, body = (rows[0], rows[1:]) if rows else ([], [])
    # the number of rows of the whole file (fast: count the line breaks)
    lines = 0
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            lines += chunk.count(b"\n")
    return {"columns": header, "rows": body[:PREVIEW_ROWS], "total_rows": max(0, lines - 1), "truncated": lines - 1 > len(body[:PREVIEW_ROWS])}
