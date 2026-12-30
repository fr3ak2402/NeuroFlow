"""Live view: a camera or a recording, shown as images in the user interface.

A LiveSession reads time windows in a background thread, renders them (events, or a frame
configuration with tiles and the results of an agent) and publishes JPEG images to the Hub.
Every WebSocket client gets the newest image; slow clients skip images instead of falling
behind. Workflows with a "preview" step publish to the same hub.

Message format (binary WebSocket message): 4 bytes header length (big endian), the header as
JSON (statistics), then the JPEG image.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime
import json
import os
import pathlib
import queue
import re
import struct
import threading
import time
import traceback
import typing

import numpy as np

from . import render
from .project import Project


class Hub:
    """The newest image with its statistics; clients wait for newer ones."""

    def __init__(self):
        self._condition = threading.Condition()
        self._id = 0
        self._message: typing.Optional[bytes] = None
        self.header: dict = {}

    def publish(self, jpeg: bytes, header: dict) -> None:
        data = json.dumps(header, separators=(",", ":")).encode()
        message = struct.pack(">I", len(data)) + data + jpeg
        with self._condition:
            self._id += 1
            self._message = message
            self.header = header
            self._condition.notify_all()

    def clear(self) -> None:
        with self._condition:
            self._message = None
            self.header = {}

    def wait(self, after: int, timeout: float = 1.0) -> tuple[int, typing.Optional[bytes]]:
        """(id, message) of an image newer than after, or (after, None) after timeout."""
        with self._condition:
            if self._id <= after or self._message is None:
                self._condition.wait(timeout)
            if self._id > after and self._message is not None:
                return self._id, self._message
            return after, None


LAYOUTS = ("row", "column")
GAP = 8  # pixels between the images of several cameras
GAP_COLOR = (12, 12, 16)
MAX_QUEUED_MS = 300  # a camera without windows for this long is shown empty (else the others wait)


def clock_role(config) -> typing.Optional[str]:
    """"primary" (sends its clock on the sync output), "secondary" (takes the clock from the sync
    input) or None (own clock) of a camera configuration."""
    clock = getattr(getattr(config, "settings", None), "clock", None)
    name = getattr(clock, "name", str(clock or "")).upper()
    return {"INTERNAL_WITH_OUTPUT_ENABLED": "primary", "EXTERNAL": "secondary"}.get(name)


def paired_windows(cameras: dict, window_ms, stop: threading.Event) -> typing.Iterator[tuple[list, bool]]:
    """Windows of several cameras that belong together: ([window or None per camera], same time).

    Windows of the cameras with the same start_t are paired (with synchronized clocks they have the
    same boundaries). A camera that delivers no window for MAX_QUEUED_MS while the others do is
    shown empty (None). Clocks that are more than a second apart (no sync cable) are paired in the
    order the windows arrive (same time: False).
    """
    import collections

    names = list(cameras)
    queues = {name: collections.deque() for name in names}
    backlogs = {name: 0 for name in names}
    while not stop.is_set():
        # the camera with the largest backlog first, so that none falls behind
        for name in sorted(names, key=lambda n: -backlogs[n]):
            camera = cameras[name]
            try:
                windows = camera.read_windows(window_ms)
            except StopIteration:
                return
            queues[name].extend(windows)
            backlogs[name] = 0 if not windows else backlogs[name] + len(windows)
        while True:
            if all(queues[name] for name in names):
                fronts = [queues[name][0].start_t for name in names]
                low, high = min(fronts), max(fronts)
                if low == high:
                    yield [queues[name].popleft() for name in names], True
                elif high - low > 1_000_000:  # different clocks: pair as they come
                    yield [queues[name].popleft() for name in names], False
                else:  # windows that have no partner: the other cameras are already later
                    for name in names:
                        if queues[name][0].start_t < high:
                            queues[name].popleft()
                continue
            waiting = [name for name in names if queues[name]]
            if not waiting:
                break
            spans = [queues[name][-1].end_t - queues[name][0].start_t for name in waiting]
            if max(spans) < MAX_QUEUED_MS * 1000:
                break
            # a camera without windows (no events): show the others alone
            start = min(queues[name][0].start_t for name in waiting)
            yield [queues[name].popleft() if queues[name] and queues[name][0].start_t == start else None for name in names], True


def compose(images: list, layout: str) -> tuple[np.ndarray, list[dict]]:
    """The images of several cameras in one: side by side (row) or one above the other (column).
    Returns the image and the position and size of each part."""
    if len(images) == 1:
        return images[0], [{"x": 0, "y": 0, "width": images[0].shape[1], "height": images[0].shape[0]}]
    if layout == "column":
        width = max(image.shape[1] for image in images)
        height = sum(image.shape[0] for image in images) + GAP * (len(images) - 1)
    else:
        width = sum(image.shape[1] for image in images) + GAP * (len(images) - 1)
        height = max(image.shape[0] for image in images)
    canvas = np.empty((height, width, 3), np.uint8)
    canvas[:] = GAP_COLOR
    parts = []
    x = y = 0
    for image in images:
        h, w = image.shape[:2]
        canvas[y:y + h, x:x + w] = image
        parts.append({"x": x, "y": y, "width": w, "height": h})
        if layout == "column":
            y += h + GAP
        else:
            x += w + GAP
    return canvas, parts


@dataclasses.dataclass
class LiveSettings:
    """What the live view shows.

    source: {"camera": name} (from cameras.json), {"camera": {"model": ..., "serial": ...}}
        (a connected camera without configuration), {"cameras": [name, name]} (several cameras of
        cameras.json at once, for instance two connected with the sync cable: their windows with the
        same time are shown side by side) or {"recording": path, "loop": true, "speed": 1.0,
        "start_s": 0} (start_s: position in seconds from the start of the recording; the view can
        jump while it runs, LiveManager.seek).
    window_ms: length of a time window (None: from the camera configuration / 40 ms).
    frame: frame configuration (frames.json) to show instead of the plain events: time surface,
        binary or count, with the tile grid.
    agent: agent (agents.json) whose results are drawn.
    tiles: draw the tile grid (grey).
    detections: frame the tiles the agent selected (yellow).
    pixels: colour the target pixels of a segmentation agent (pink).
    layout: several cameras "row" (side by side) or "column" (one above the other).
    rain: detect rain (opennve.events.rain): the windows are judged in blocks of about a second;
        while it rains the agent does not run (no detections), the header says so.
    rain_settings: thresholds (min_rate, min_coverage, min_verticality, min_fall, on_windows,
        off_windows; null: not used), block_ms and scope ("all" or "camera") of the rain
        detection (None: the defaults of openNVE).
    max_rate: cameras: the most events per second (millions) each camera sends, with the
        Event Rate Controller of the sensor (rate_limiter of the camera settings; models with it:
        SE1-S4, EVK4, EVK3 HD). Above it the sensor drops events. None: as in cameras.json.
    tile_filter: drop the tiles a tile filter (opennve tile-filter train) rejects before the agent
        sees them; the dropped tiles are drawn red with the tile grid.
    tile_filter_file: the filter (.json, relative to the project folder; None: the first one found,
        models/tile_filter.json first). tile_filter_threshold: overrides its threshold (lower keeps
        more tiles; None: the filter's).
    tiles, detections, pixels, layout, rain, max_rate and the tile filter settings can be changed
    while the view runs (LiveManager.display).
    """

    source: dict
    window_ms: typing.Optional[float] = None
    frame: typing.Optional[str] = None
    agent: typing.Optional[str] = None
    tiles: bool = True
    detections: bool = True
    pixels: bool = True
    layout: str = "row"
    rain: bool = False
    rain_settings: typing.Optional[dict] = None
    max_rate: typing.Optional[float] = None
    tile_filter: bool = False
    tile_filter_file: typing.Optional[str] = None
    tile_filter_threshold: typing.Optional[float] = None

    @classmethod
    def from_dict(cls, data: dict) -> "LiveSettings":
        unknown = set(data) - {f.name for f in dataclasses.fields(cls)}
        if unknown:
            raise ValueError(f"unknown live view setting(s): {', '.join(sorted(unknown))}")
        settings = cls(**data)
        if not isinstance(settings.source, dict) or not ({"camera", "cameras", "recording"} & set(settings.source)):
            raise ValueError('source must be {"camera": ...}, {"cameras": [...]} or {"recording": path}')
        if "cameras" in settings.source:
            names = settings.source["cameras"]
            if not isinstance(names, list) or not names or not all(isinstance(name, str) and name for name in names):
                raise ValueError("cameras must be a list of camera names of cameras.json")
            if len(set(names)) != len(names):
                raise ValueError("a camera can be shown only once")
            if len(names) == 1:
                settings.source = {"camera": names[0]}
        if settings.layout not in LAYOUTS:
            raise ValueError(f"layout must be {' or '.join(LAYOUTS)}")
        if settings.window_ms is not None and not settings.window_ms > 0:
            raise ValueError("window_ms must be positive")
        if not isinstance(settings.rain, bool):
            raise ValueError("rain is true or false")
        settings.max_rate = check_max_rate(settings.max_rate)
        check_tile_filter_settings(settings.tile_filter, settings.tile_filter_file, settings.tile_filter_threshold)
        from . import rain

        if settings.rain or (settings.rain_settings and rain.available()):
            settings.rain_settings = rain.check_settings(settings.rain_settings)
        return settings


TILE_FILTER_KIND = "opennve tile filter"


def tile_filter_available() -> bool:
    """Whether this openNVE can filter tiles (TileFilter.apply)."""
    try:
        import opennve
    except ImportError:
        return False
    return hasattr(getattr(opennve, "TileFilter", None), "apply")


def tile_filters(root: pathlib.Path, limit: int = 2000) -> list[str]:
    """Tile filter files of the project (relative paths, models/tile_filter.json first)."""
    found = []
    skip = {".git", "node_modules", "output", "__pycache__", ".venv", "venv", "data"}
    seen = 0
    for folder, folders, files in os.walk(root):
        folders[:] = sorted(name for name in folders if name not in skip and not name.startswith("."))
        for name in sorted(files):
            if not name.endswith(".json"):
                continue
            seen += 1
            if seen > limit:
                break
            path = pathlib.Path(folder) / name
            try:
                if path.stat().st_size > 1_000_000:
                    continue
                with open(path, encoding="utf-8") as handle:
                    head = handle.read(200)
            except OSError:
                continue
            if TILE_FILTER_KIND in head:
                found.append(path.relative_to(root).as_posix())
    return sorted(found, key=lambda item: (item != "models/tile_filter.json", item))


def check_tile_filter_settings(on, file, threshold) -> None:
    if not isinstance(on, bool):
        raise ValueError("tile_filter is true or false")
    if file is not None and (not isinstance(file, str) or not file):
        raise ValueError("tile_filter_file is the path of a tile filter (.json) or null")
    if threshold is not None and (isinstance(threshold, bool) or not isinstance(threshold, (int, float))
                                  or not 0 <= threshold <= 1):
        raise ValueError("tile_filter_threshold is a number between 0 and 1 or null")
    if on and not tile_filter_available():
        raise ValueError("the tile filter needs openNVE with tile-filter (TileFilter.apply): update openNVE")


def load_tile_filter(root: pathlib.Path, file: typing.Optional[str]):
    """(relative path, opennve.TileFilter) of the file, or of the first filter of the project."""
    import opennve

    if file is None:
        files = tile_filters(root)
        if not files:
            raise ValueError("no tile filter in the project: train one (Models → Tile filter or opennve tile-filter train)")
        file = files[0]
    path = pathlib.Path(file)
    path = path if path.is_absolute() else root / path
    if not path.exists():
        raise ValueError(f"tile filter not found: {file}")
    return file, opennve.TileFilter.load(path)


def target_events(window, result) -> np.ndarray:
    """The events of the window at the target pixels of the agent's result (segmentation), or in
    its selected tiles (classification), as the label_events step of openNVE finds them."""
    events = window.polarity_events
    if result is None or not result.selected or not len(events):
        return events[:0]
    width, height = window.width, window.height
    lookup = np.zeros(width * height, bool)
    for prediction in result.selected:
        if prediction.pixels is not None:
            if len(prediction.pixels):
                lookup[prediction.pixels["y"].astype(np.int64) * width + prediction.pixels["x"].astype(np.int64)] = True
        elif prediction.tile is not None:
            tile = prediction.tile
            rows = np.arange(tile.y, min(tile.y + tile.height, height))[:, None] * width
            lookup[(rows + np.arange(tile.x, min(tile.x + tile.width, width))[None, :]).ravel()] = True
    position = events["y"].astype(np.int64) * width + events["x"].astype(np.int64)
    return events[lookup[position]]


class Recorder:
    """Writes the events of the live view to an HDF5 file (opennve.Hdf5Writer) in its own thread,
    so that writing does not slow down the view. add() takes the windows; stop() writes the rest
    and closes the file."""

    def __init__(self, path: pathlib.Path, relative: str, attrs: dict, max_s: typing.Optional[float] = None,
                 targets: typing.Optional[str] = None):
        self.path = path
        self.relative = relative
        self.attrs = attrs
        self.max_s = float(max_s) if max_s else None
        self.targets = targets  # agent name: only the events at its target pixels
        self.events = 0
        self.seen = 0
        self.first_t: typing.Optional[int] = None
        self.last_t: typing.Optional[int] = None
        self.started = time.time()
        self.stopped: typing.Optional[float] = None
        self.error: typing.Optional[str] = None
        self._queue: "queue.Queue" = queue.Queue()
        self._writer = None
        self._size = (None, None)
        self._thread = threading.Thread(target=self._write, name="neuroflow-record", daemon=True)
        self._thread.start()

    @property
    def seconds(self) -> float:
        if self.first_t is None or self.last_t is None:
            return 0.0
        return (self.last_t - self.first_t) / 1e6

    @property
    def full(self) -> bool:
        """The maximum length is reached."""
        return self.max_s is not None and self.seconds >= self.max_s

    def add(self, window, events=None) -> None:
        """Adds the events of a window (events: only these, for instance target_events)."""
        if self.stopped is not None or self.error:
            return
        if self.first_t is None:
            self.first_t = window.start_t
            self._size = (window.width, window.height)
        self.last_t = window.end_t
        self.seen += len(window.polarity_events)
        events = window.polarity_events if events is None else events
        if len(events):
            self.events += len(events)
            self._queue.put(np.array(events, copy=True))

    def _write(self) -> None:
        import opennve

        try:
            last_flush = time.time()
            while True:
                events = self._queue.get()
                if events is None:
                    break
                if self._writer is None:
                    width, height = self._size
                    # lzf: fast enough for millions of events per second (gzip is not)
                    self._writer = self._open()
                self._writer.write(events)
                if time.time() - last_flush > 2:
                    self._writer.flush()
                    last_flush = time.time()
        except Exception as error:  # shown in the user interface; the rest is dropped
            self.error = f"{type(error).__name__}: {error}"
            traceback.print_exc()
            while not self._queue.empty():
                self._queue.get_nowait()
        finally:
            if self._writer is None and self.first_t is not None and not self.error:
                with contextlib.suppress(Exception):  # no events kept: an empty recording, not no file
                    self._writer = self._open()
            if self._writer is not None:
                with contextlib.suppress(Exception):
                    self._writer._group.attrs["events_seen"] = self.seen
                    self._writer._group.attrs["duration_s"] = self.seconds
                    self._writer._group.attrs["first_t"] = self.first_t or 0
                self._writer.close()

    def _open(self):
        import opennve

        width, height = self._size
        # lzf: fast enough for millions of events per second (gzip is not)
        return opennve.Hdf5Writer(self.path, width=width, height=height, compression="lzf", mode="w",
                                  attrs={key: value for key, value in self.attrs.items() if value is not None})

    def stop(self, timeout: float = 60.0) -> None:
        if self.stopped is None:
            self.stopped = time.time()
            self._queue.put(None)
        self._thread.join(timeout)

    def status(self) -> dict:
        try:
            size = self.path.stat().st_size
        except OSError:
            size = 0
        return {
            "path": self.relative, "recording": self.stopped is None and not self.error, "writing": self._thread.is_alive(),
            "seconds": round(self.seconds, 2), "events": self.events, "seen": self.seen, "targets": self.targets,
            "bytes": size, "max_s": self.max_s,
            "backlog": self._queue.qsize(), "error": self.error,
            "started": datetime.datetime.fromtimestamp(self.started).astimezone().isoformat(timespec="seconds"),
        }


class RecorderSet:
    """Recorders of several cameras (one file per camera) with the interface of one Recorder."""

    def __init__(self, recorders: dict):
        self.recorders = recorders  # camera name -> Recorder
        self.targets = next(iter(recorders.values())).targets
        self.relative = ", ".join(recorder.relative for recorder in recorders.values())

    @property
    def full(self) -> bool:
        return any(recorder.full for recorder in self.recorders.values())

    def add(self, window, events=None) -> None:
        recorder = self.recorders.get(window.camera)
        if recorder is not None:
            recorder.add(window, events)

    def stop(self, timeout: float = 60.0) -> None:
        for recorder in self.recorders.values():
            if recorder.stopped is None:
                recorder.stopped = time.time()
                recorder._queue.put(None)
        for recorder in self.recorders.values():
            recorder.stop(timeout)

    def status(self) -> dict:
        files = [{**recorder.status(), "camera": name} for name, recorder in self.recorders.items()]
        first = files[0]
        return {
            **first,
            "recording": all(f["recording"] for f in files),
            "writing": any(f["writing"] for f in files),
            "seconds": max(f["seconds"] for f in files),
            "events": sum(f["events"] for f in files),
            "seen": sum(f["seen"] for f in files),
            "bytes": sum(f["bytes"] for f in files),
            "backlog": sum(f["backlog"] for f in files),
            "error": next((f"{f['camera']}: {f['error']}" for f in files if f["error"]), None),
            "files": files,
        }


RATE_PERIOD_US = 200  # reference period of the Event Rate Controller
MAX_RATE = 1000.0  # millions of events per second


def check_max_rate(value) -> typing.Optional[float]:
    """None or the maximum event rate in millions of events per second; ValueError."""
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value <= MAX_RATE:
        raise ValueError(f"max_rate is a number of millions of events per second (0 – {MAX_RATE:g}) or null")
    return float(value)


def rate_limiter(max_rate: typing.Optional[float]) -> typing.Optional[dict]:
    """The rate_limiter camera setting for max_rate (millions of events per second), None: off."""
    if max_rate is None:
        return None
    return {"reference_period_us": RATE_PERIOD_US,
            "maximum_events_per_period": max(1, round(max_rate * RATE_PERIOD_US))}


def has_rate_limiter(config) -> bool:
    """Whether the camera model has a rate limiter in its settings."""
    return hasattr(config.settings, "rate_limiter")


def with_max_rate(config, max_rate: typing.Optional[float]):
    """A copy of the camera configuration with the rate limiter for max_rate (unchanged without
    max_rate or without a rate limiter)."""
    if max_rate is None or not has_rate_limiter(config):
        return config
    import opennve
    from opennve.cameras.config import settings_to_dict

    settings = {**settings_to_dict(config.settings), "rate_limiter": rate_limiter(max_rate)}
    return dataclasses.replace(config, settings=opennve.CameraConfig(model=config.model, settings=settings).settings)


def _limit(config) -> typing.Optional[dict]:
    """The rate_limiter of a camera configuration as a dict (None: none or off)."""
    value = getattr(config.settings, "rate_limiter", None)
    return dataclasses.asdict(value) if value is not None and dataclasses.is_dataclass(value) else None


class Cameras:
    """Several cameras of cameras.json, opened together (sync secondaries first, see
    opennve.open_cameras), closed together."""

    def __init__(self, configs: list):
        import opennve

        self.configs = configs
        self.roles = {config.name: clock_role(config) for config in configs}
        self.cameras = opennve.open_cameras(configs)
        # sensor size per camera (EventCamera.resolution asks the device, so only once)
        self.sizes = {name: tuple(camera.resolution) for name, camera in self.cameras.items()}

    @property
    def synchronized(self) -> bool:
        """The configuration has one sync primary and the other cameras are secondaries."""
        roles = list(self.roles.values())
        return roles.count("primary") == 1 and roles.count("secondary") == len(roles) - 1

    def size(self, name: str) -> tuple[int, int]:
        """(width, height) of the camera's sensor."""
        return self.sizes[name]

    def __enter__(self) -> "Cameras":
        return self

    def __exit__(self, *_) -> None:
        for camera in self.cameras.values():
            with contextlib.suppress(Exception):
                camera.close()


class LiveSession:
    """Reads, renders and publishes until stop()."""

    def __init__(self, project: Project, hub: Hub, settings: LiveSettings):
        self.project = project
        self.hub = hub
        self.settings = settings
        self.error: typing.Optional[str] = None
        self.finished = False
        self.started = time.time()
        self.frames = 0
        self._stop = threading.Event()
        self._seek: typing.Optional[float] = None  # requested position (s), read by the thread
        self.duration_s: typing.Optional[float] = None
        self._thread = threading.Thread(target=self._run, name="neuroflow-live", daemon=True)
        self.label = self._label()
        self.recorder: typing.Optional[Recorder] = None
        self.last_recording: typing.Optional[dict] = None
        self.synchronized: typing.Optional[bool] = None  # several cameras: sync primary and secondaries
        self.rain = None  # RainMonitor while the rain detection is on
        self._filter: typing.Optional[tuple] = None  # (file, TileFilter) while the tile filter is on
        self.devices: dict = {}  # the opened cameras (opennve.EventCamera) by name, for the rate limiter
        self.original_limits: dict = {}  # their rate_limiter in cameras.json (back to it with max_rate None)

    def _label(self) -> str:
        source = self.settings.source
        if "recording" in source:
            return f"recording {source['recording']}"
        if "cameras" in source:
            return "cameras " + " + ".join(source["cameras"])
        camera = source["camera"]
        if isinstance(camera, dict):
            return f"camera {camera.get('model', '')} {camera.get('serial', '')}".strip()
        return f"camera {camera}"

    def start(self) -> "LiveSession":
        self._thread.start()
        return self

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        self._thread.join(timeout)

    @property
    def running(self) -> bool:
        return self._thread.is_alive()

    def seek(self, position_s: float) -> None:
        """Jumps to a position of the recording (seconds from its start) while the view runs."""
        if "recording" not in self.settings.source:
            raise ValueError("only recordings have a position")
        self._seek = max(0.0, float(position_s))

    # ------------------------------------------------------------------ recording

    def record(self, files: list, max_s: typing.Optional[float] = None, targets: bool = False) -> dict:
        """Starts writing the events of the camera to an HDF5 file, with several cameras one file per
        camera (files: [(camera name, path, relative path)]; targets: only the events at the target
        pixels of the agent of the view)."""
        if "camera" not in self.settings.source and "cameras" not in self.settings.source:
            raise ValueError("only the events of a camera are recorded")
        if not self.running:
            raise ValueError("the live view does not run")
        if self.recorder is not None:
            raise ValueError(f"already recording to {self.recorder.relative}")
        recorded = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        if "cameras" in self.settings.source:
            names = list(self.settings.source["cameras"])
            attrs = {"source": "NeuroFlow live view", "recorded": recorded, "cameras": ",".join(names),
                     "synchronized": bool(self.synchronized)}
        else:
            camera = self.settings.source["camera"]
            attrs = {"source": "NeuroFlow live view", "camera": camera if isinstance(camera, str) else camera.get("serial") or camera.get("model"),
                     "camera_model": camera.get("model") if isinstance(camera, dict) else None, "recorded": recorded}
        agent = None
        if targets:
            agent = self.settings.agent
            if not agent:
                raise ValueError("only target pixels: choose an agent in the live view first")
            attrs.update({"events": "only at the target pixels of the agent", "agent": agent})
        if "cameras" in self.settings.source:
            self.recorder = RecorderSet({name: Recorder(path, relative, {**attrs, "camera": name}, max_s, targets=agent)
                                         for name, path, relative in files})
        else:
            _, path, relative = files[0]
            self.recorder = Recorder(path, relative, attrs, max_s, targets=agent)
        return self.recorder.status()

    def stop_recording(self) -> typing.Optional[dict]:
        recorder = self.recorder
        if recorder is None:
            return self.last_recording
        # the status shows the recording as the last one at once ("writing" while the rest is written)
        self.last_recording = {**recorder.status(), "recording": False, "writing": True}
        self.recorder = None
        recorder.stop()
        self.last_recording = {**recorder.status(), "recording": False}
        return self.last_recording

    def status(self) -> dict:
        return {
            "recording": self.recorder.status() if self.recorder is not None else None,
            "last_recording": self.last_recording,
            "running": self.running,
            "duration_s": self.duration_s,
            "source": self.label,
            "settings": dataclasses.asdict(self.settings),
            "frames": self.frames,
            "seconds": round(time.time() - self.started, 1),
            "error": self.error,
            "finished": self.finished,
            "synchronized": self.synchronized,
            "max_rate": self.settings.max_rate,
            # cameras whose maximum event rate can be set (rate limiter of the sensor)
            "rate_limited": [name for name, camera in self.devices.items() if has_rate_limiter(camera.config)],
            "statistics": self.hub.header,
        }

    # ------------------------------------------------------------------ the thread

    def _open(self):
        import opennve

        source = self.settings.source
        if "recording" in source:
            path = self.project.resolve(source["recording"])
            if not path.is_file():
                raise ValueError(f"recording not found: {source['recording']}")
            return opennve.open_recording(path, zero_time=True)
        rate = self.settings.max_rate
        if "cameras" in source:
            configs = {config.name: config for config in self.project.camera_configs()}
            missing = [name for name in source["cameras"] if name not in configs]
            if missing:
                raise ValueError(f"no camera named {', '.join(map(repr, missing))} in "
                                 f"{self.project.relative(self.project.cameras) or 'cameras.json'}")
            self.original_limits = {name: _limit(configs[name]) for name in source["cameras"]}
            cameras = Cameras([with_max_rate(configs[name], rate) for name in source["cameras"]])
            self.synchronized = cameras.synchronized
            self.devices = dict(cameras.cameras)
            return cameras
        camera = source["camera"]
        if isinstance(camera, dict):
            config = opennve.CameraConfig.from_dict(camera)
            self.original_limits = {config.name or "camera": _limit(config)}
            camera = opennve.open_camera(with_max_rate(config, rate))
            self.devices = {camera.name or "camera": camera}
            return camera
        for config in self.project.camera_configs():
            if config.name == camera:
                self.original_limits = {config.name: _limit(config)}
                opened = opennve.open_camera(with_max_rate(config, rate))
                self.devices = {config.name: opened}
                return opened
        raise ValueError(f"no camera named {camera!r} in {self.project.relative(self.project.cameras) or 'cameras.json'}")

    def _run(self) -> None:
        try:
            frame_config, agent = self._prepare()
            try:
                start = float(self.settings.source.get("start_s") or 0) if "recording" in self.settings.source else 0.0
                while not self._stop.is_set():
                    with self._open() as source:
                        if "recording" in self.settings.source:
                            self._position(source, start)
                        self._show(source, frame_config, agent)
                    loop = "recording" in self.settings.source and self.settings.source.get("loop", True)
                    if not loop and self._seek is None:
                        break
                    start = self._seek if self._seek is not None else 0.0  # a jump after the end, or the loop
                    self._seek = None
            finally:
                if agent is not None:
                    agent.close()
                if self.recorder is not None:
                    self.stop_recording()
            self.finished = True
        except Exception as error:  # shown in the user interface
            self.error = f"{type(error).__name__}: {error}"
            traceback.print_exc()

    def _position(self, reader, start_s: float) -> None:
        """Duration of the recording and the start position (if the reader can seek)."""
        if not hasattr(reader, "seek"):
            return
        try:
            first, last = reader.time_range()
            self.duration_s = (last - first) / 1e6
            if start_s > 0:
                reader.seek(first + start_s * 1e6)
        except (NotImplementedError, ValueError):
            pass

    def _prepare(self):
        import opennve

        agent_config = self.project.agent_config(self.settings.agent)
        frame_name = self.settings.frame or (agent_config.frame if agent_config is not None else None)
        frame_config = self.project.frame_config(frame_name)
        agent = None
        if agent_config is not None:
            if frame_config is None:
                raise ValueError(f"agent {agent_config.name} needs a frame configuration")
            agent = opennve.Agent(agent_config).load()
        return frame_config, agent

    def set_max_rate(self, max_rate: typing.Optional[float]) -> list[str]:
        """Sets the rate limiter of the opened cameras (while they run; None: back to cameras.json);
        returns the names of the cameras that have none."""
        self.settings.max_rate = max_rate
        without = []
        for name, camera in list(self.devices.items()):
            if not has_rate_limiter(camera.config):
                without.append(name)
                continue
            limit = rate_limiter(max_rate) if max_rate is not None else self.original_limits.get(name)
            camera.update_configuration({"rate_limiter": limit})
        return without

    def _rain_monitor(self):
        """The RainMonitor while the rain detection is on (made when it is switched on)."""
        if not self.settings.rain:
            self.rain = None
            return None
        if self.rain is None:
            from .rain import RainMonitor

            self.rain = RainMonitor(self.settings.rain_settings)
        return self.rain

    def _tile_filter(self):
        """The TileFilter while the tile filter is on (loaded when it is switched on or changed)."""
        if not self.settings.tile_filter:
            self._filter = None
            return None
        if self._filter is None or self._filter[0] != (self.settings.tile_filter_file or self._filter[0]):
            self._filter = load_tile_filter(self.project.root, self.settings.tile_filter_file)
        return self._filter[1]

    def _groups(self, source):
        """([window or None per camera], same time) until the source ends."""
        if isinstance(source, Cameras):
            yield from paired_windows(source.cameras, self.settings.window_ms, self._stop)
        else:
            for window in source.windows(self.settings.window_ms):
                yield [window], True

    def _render(self, window, engine, frame_config, agent, size, tile_filter=None):
        """Image, header values and agent result of one window (None: an empty image)."""
        values: dict = {}
        result = None
        if window is None:
            width, height = size
            image = np.zeros((height, width, 3), np.uint8)
            return image, {"events": 0, "empty": True}, None, engine
        values["events"] = len(window)
        if frame_config is None:
            image = render.window_image(window)
        else:
            if engine is None:
                from opennve.frames import FrameEngine

                engine = FrameEngine.from_config(frame_config, window.width, window.height)
            frame = engine.build_window(window)
            values["tiles"] = len(frame.tiles)
            dropped = []
            if tile_filter is not None and frame.tiles:
                began = time.perf_counter()
                dropped = tile_filter.apply(frame, self.settings.tile_filter_threshold)
                values["filter_ms"] = (time.perf_counter() - began) * 1000
                values["tiles_kept"] = len(frame.tiles)
            image = render.frame_image(frame, self.settings.tiles)
            if dropped and self.settings.tiles:
                render.draw_dropped(image, dropped)
            if agent is not None:
                result = agent.predict(frame)
                values["inference_ms"] = round(result.inference_ms, 2)
                values.update(render.draw_results(image, [result], self.settings.detections, self.settings.pixels))
        return image, values, result, engine

    def _show(self, source, frame_config, agent) -> None:
        source_kind = "recording" if "recording" in self.settings.source else "camera"
        multi = isinstance(source, Cameras)
        names = list(source.cameras) if multi else [None]
        speed = float(self.settings.source.get("speed", 1.0) or 1.0)
        engines: dict = {}
        first_t = None
        wall_start = time.perf_counter()
        last = time.perf_counter()
        fps = 0.0
        rate = 0.0
        while True:
            jumped = False
            for windows, same_time in self._groups(source):
                if self._stop.is_set():
                    return
                if self._seek is not None and hasattr(source, "seek"):
                    # jump: continue there with new windows, real time from now on (the windows
                    # already read by this generator are dropped with it)
                    source.seek(self._seek * 1e6)
                    self._seek = None
                    first_t = None
                    jumped = True
                    break
                window = next(w for w in windows if w is not None)
                if first_t is None:
                    first_t = window.start_t
                    wall_start = time.perf_counter()
                if source_kind == "recording":
                    # recordings in real time (or speed times faster / slower): a window is shown
                    # when its time has come (its start, so that the first window after a start or
                    # a jump appears at once); waited in slices, so that a jump does not wait
                    due = wall_start + (window.start_t - first_t) / 1e6 / speed
                    while (delay := due - time.perf_counter()) > 0 and self._seek is None:
                        if self._stop.wait(min(delay, 0.1)):
                            return
                    if self._seek is not None and hasattr(source, "seek"):
                        source.seek(self._seek * 1e6)
                        self._seek = None
                        first_t = None
                        jumped = True
                        break
                recorder = self.recorder
                if recorder is not None and recorder.targets is None:
                    for item in windows:
                        if item is not None:
                            recorder.add(item)
                    if recorder.full:  # the maximum length: stop and close the file
                        self.stop_recording()
                began = time.perf_counter()
                monitor = self._rain_monitor()
                tile_filter = self._tile_filter() if frame_config is not None else None
                if monitor is not None:
                    for name, item in zip(names, windows):
                        if item is not None:
                            monitor.add(name or "", item)
                images, parts_values = [], []
                for index, (name, item) in enumerate(zip(names, windows)):
                    size = source.size(name) if multi else (window.width, window.height)
                    paused = monitor is not None and monitor.raining(name or "")
                    image, values, result, engines[index] = self._render(item, engines.get(index), frame_config,
                                                                         None if paused else agent, size, tile_filter)
                    images.append(image)
                    parts_values.append(values)
                    if recorder is not None and recorder.targets is not None and item is not None:
                        recorder.add(item, target_events(item, result) if result is not None else item.polarity_events[:0])
                if recorder is not None and recorder.targets is not None and recorder.full:
                    self.stop_recording()
                image, parts = compose(images, self.settings.layout)
                total = sum(values.get("events", 0) for values in parts_values)
                header: dict = {
                    "source": self.label,
                    "t_s": round((window.end_t - first_t) / 1e6, 3),
                    "position_s": round(window.start_t / 1e6, 3) if source_kind == "recording" else None,
                    "duration_s": self.duration_s,
                    "window_ms": round((window.end_t - window.start_t) / 1000, 2),
                    "events": total,
                    "width": image.shape[1],
                    "height": image.shape[0],
                }
                if frame_config is not None:
                    header["frame"] = frame_config.name
                    header["tiles"] = sum(values.get("tiles", 0) for values in parts_values)
                if agent is not None:
                    header["agent"] = agent.name
                    header["inference_ms"] = round(sum(values.get("inference_ms", 0) for values in parts_values), 2)
                    header["selected_tiles"] = sum(values.get("selected_tiles", 0) for values in parts_values)
                    header["target_pixels"] = sum(values.get("target_pixels", 0) for values in parts_values)
                    labels: dict = {}
                    for values in parts_values:
                        for label, count in values.get("labels", {}).items():
                            labels[label] = labels.get(label, 0) + count
                    header["labels"] = labels
                if tile_filter is not None:
                    seen = sum(values.get("tiles", 0) for values in parts_values)
                    kept = sum(values.get("tiles_kept", values.get("tiles", 0)) for values in parts_values)
                    header["tile_filter"] = {
                        "file": self._filter[0], "tiles": seen, "kept": kept,
                        "threshold": round(float(self.settings.tile_filter_threshold if self.settings.tile_filter_threshold
                                                 is not None else tile_filter.threshold), 4),
                        "ms": round(sum(values.get("filter_ms", 0.0) for values in parts_values), 2),
                    }
                if monitor is not None:
                    header["rain"] = monitor.status([name or "" for name in names])
                if multi:
                    header["cameras"] = [
                        {"name": name, **part, **values, "role": source.roles.get(name),
                         "start_t": item.start_t if item is not None else None}
                        for name, part, values, item in zip(names, parts, parts_values, windows)
                    ]
                    header["layout"] = self.settings.layout
                    header["synchronized"] = source.synchronized
                    header["same_time"] = same_time
                jpeg = render.encode_jpeg(image)
                now = time.perf_counter()
                elapsed = max(now - last, 1e-6)
                last = now
                fps = 1 / elapsed if fps == 0 else 0.9 * fps + 0.1 / elapsed
                events_per_s = total / max((window.end_t - window.start_t) / 1e6, 1e-6)
                rate = events_per_s if rate == 0 else 0.9 * rate + 0.1 * events_per_s
                header.update({"fps": round(fps, 1), "events_per_s": round(rate), "process_ms": round((now - began) * 1000, 1)})
                self.frames += 1
                header["frames"] = self.frames
                self.hub.publish(jpeg, header)
            if not jumped:
                return


class LiveManager:
    """At most one live session at a time."""

    def __init__(self, project: Project, hub: typing.Optional[Hub] = None):
        self.project = project
        self.hub = hub or Hub()
        self.session: typing.Optional[LiveSession] = None
        self._lock = threading.Lock()

    def start(self, settings: dict) -> dict:
        parsed = LiveSettings.from_dict(settings)
        if parsed.tile_filter:
            load_tile_filter(self.project.root, parsed.tile_filter_file)  # an error now, not in the running view
        with self._lock:
            self._stop_session()
            self.hub.clear()
            self.session = LiveSession(self.project, self.hub, parsed).start()
        return self.status()

    def stop(self) -> dict:
        with self._lock:
            self._stop_session()
        return self.status()

    def seek(self, position_s: float) -> dict:
        """Jumps to a position of the running recording (seconds from its start)."""
        with self._lock:
            if self.session is None or not self.session.running:
                raise ValueError("the live view does not run")
            self.session.seek(position_s)
        return self.status()

    def record(self, path: typing.Optional[str] = None, max_s: typing.Optional[float] = None, targets: bool = False) -> dict:
        """Starts writing the camera events to an HDF5 file (path relative to the project; default
        data/recordings/<camera>_<date>_<time>.h5)."""
        from .files import Files

        with self._lock:
            if self.session is None or not self.session.running:
                raise ValueError("the live view does not run: start the camera first")
            source = self.session.settings.source
            if "camera" not in source and "cameras" not in source:
                raise ValueError("only the events of a camera are recorded")
            if targets and not self.session.settings.agent:
                raise ValueError("only target pixels: choose an agent in the live view first (Apply settings)")
            stamp = f"{datetime.datetime.now():%Y%m%d_%H%M%S}{'_targets' if targets else ''}"

            def clean(name) -> str:
                return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name)).strip("_") or "camera"

            if "cameras" in source:
                # one file per camera: <name>_<date>_<time>.h5, or <path>_<name>.h5
                if path:
                    stem = path[:-3] if path.lower().endswith(".h5") else path[:-5] if path.lower().endswith(".hdf5") else path
                    paths = [(name, f"{stem}_{clean(name)}.h5") for name in source["cameras"]]
                else:
                    paths = [(name, f"data/recordings/{clean(name)}_{stamp}.h5") for name in source["cameras"]]
            else:
                if not path:
                    camera = source["camera"]
                    name = camera if isinstance(camera, str) else (camera.get("serial") or camera.get("model") or "camera")
                    path = f"data/recordings/{clean(name)}_{stamp}.h5"
                if not path.lower().endswith((".h5", ".hdf5")):
                    path += ".h5"
                paths = [(None, path)]
            files = Files(self.project)
            targets_files = []
            for name, item in paths:
                target = files.path(item, must_exist=False)
                if target.exists():
                    raise FileExistsError(f"{item} exists already")
                targets_files.append((name, target, files.relative(target)))
            if max_s is not None and float(max_s) <= 0:
                raise ValueError("the maximum length must be positive")
            for _, target, _ in targets_files:
                target.parent.mkdir(parents=True, exist_ok=True)
            self.session.record(targets_files, max_s, targets)
        return self.status()

    def stop_recording(self) -> dict:
        with self._lock:
            if self.session is not None:
                self.session.stop_recording()
        return self.status()

    DISPLAY = ("tiles", "detections", "pixels", "layout", "rain", "max_rate", "tile_filter", "tile_filter_file",
               "tile_filter_threshold")

    def display(self, changes: dict) -> dict:
        """Changes what is drawn (tiles, detections, pixels), the layout of several cameras, the
        rain detection (on / off) and the maximum event rate of the cameras (max_rate) without
        restarting the view."""
        unknown = set(changes) - set(self.DISPLAY)
        if unknown:
            raise ValueError(f"only {', '.join(self.DISPLAY)} can be changed while the view runs, not {', '.join(sorted(unknown))}")
        if "max_rate" in changes:
            changes["max_rate"] = check_max_rate(changes["max_rate"])
        values = ("layout", "max_rate", "tile_filter_file", "tile_filter_threshold")
        if any(not isinstance(value, bool) for key, value in changes.items() if key not in values):
            raise ValueError("tiles, detections, pixels, rain and tile_filter are true or false")
        if {"tile_filter", "tile_filter_file", "tile_filter_threshold"} & set(changes):
            current = self.session.settings if self.session is not None else None
            on = changes.get("tile_filter", current.tile_filter if current else False)
            file = changes.get("tile_filter_file", current.tile_filter_file if current else None)
            check_tile_filter_settings(on, file, changes.get("tile_filter_threshold"))
            if on:
                load_tile_filter(self.project.root, file)  # an error now, not in the running view
        if changes.get("rain"):
            from . import rain

            if not rain.available():
                raise ValueError("rain detection needs openNVE 2.0 or newer (the step rain): update openNVE")
        if "layout" in changes and changes["layout"] not in LAYOUTS:
            raise ValueError(f"layout must be {' or '.join(LAYOUTS)}")
        with self._lock:
            if self.session is not None:
                if changes.get("rain") and self.session.settings.rain_settings is None:
                    from . import rain

                    self.session.settings.rain_settings = rain.check_settings(None)
                if "max_rate" in changes:
                    self.session.set_max_rate(changes.pop("max_rate"))
                for key, value in changes.items():
                    setattr(self.session.settings, key, value)
        return self.status()

    def _stop_session(self) -> None:
        if self.session is not None:
            self.session.stop_recording()
            self.session.stop()

    def status(self) -> dict:
        if self.session is None:
            return {"running": False, "source": None, "error": None, "statistics": {}, "recording": None, "last_recording": None}
        return self.session.status()
