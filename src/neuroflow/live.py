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


@dataclasses.dataclass
class LiveSettings:
    """What the live view shows.

    source: {"camera": name} (from cameras.json), {"camera": {"model": ..., "serial": ...}}
        (a connected camera without configuration) or {"recording": path, "loop": true, "speed": 1.0,
        "start_s": 0} (start_s: position in seconds from the start of the recording; the view can
        jump while it runs, LiveManager.seek).
    window_ms: length of a time window (None: from the camera configuration / 40 ms).
    frame: frame configuration (frames.json) to show instead of the plain events: time surface,
        binary or count, with the tile grid.
    agent: agent (agents.json) whose results are drawn.
    tiles: draw the tile grid (grey).
    detections: frame the tiles the agent selected (yellow).
    pixels: colour the target pixels of a segmentation agent (pink).
    tiles, detections and pixels can be changed while the view runs (LiveManager.display).
    """

    source: dict
    window_ms: typing.Optional[float] = None
    frame: typing.Optional[str] = None
    agent: typing.Optional[str] = None
    tiles: bool = True
    detections: bool = True
    pixels: bool = True

    @classmethod
    def from_dict(cls, data: dict) -> "LiveSettings":
        unknown = set(data) - {f.name for f in dataclasses.fields(cls)}
        if unknown:
            raise ValueError(f"unknown live view setting(s): {', '.join(sorted(unknown))}")
        settings = cls(**data)
        if not isinstance(settings.source, dict) or not ({"camera", "recording"} & set(settings.source)):
            raise ValueError('source must be {"camera": ...} or {"recording": path}')
        if settings.window_ms is not None and not settings.window_ms > 0:
            raise ValueError("window_ms must be positive")
        return settings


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

    def _label(self) -> str:
        source = self.settings.source
        if "recording" in source:
            return f"recording {source['recording']}"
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

    def record(self, path: pathlib.Path, relative: str, max_s: typing.Optional[float] = None, targets: bool = False) -> dict:
        """Starts writing the events of the camera to an HDF5 file (targets: only the events at the
        target pixels of the agent of the view)."""
        if "camera" not in self.settings.source:
            raise ValueError("only the events of a camera are recorded")
        if not self.running:
            raise ValueError("the live view does not run")
        if self.recorder is not None:
            raise ValueError(f"already recording to {self.recorder.relative}")
        camera = self.settings.source["camera"]
        attrs = {"source": "NeuroFlow live view", "camera": camera if isinstance(camera, str) else camera.get("serial") or camera.get("model"),
                 "camera_model": camera.get("model") if isinstance(camera, dict) else None,
                 "recorded": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
        agent = None
        if targets:
            agent = self.settings.agent
            if not agent:
                raise ValueError("only target pixels: choose an agent in the live view first")
            attrs.update({"events": "only at the target pixels of the agent", "agent": agent})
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
        camera = source["camera"]
        if isinstance(camera, dict):
            return opennve.open_camera(camera)
        for config in self.project.camera_configs():
            if config.name == camera:
                return opennve.open_camera(config)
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

    def _show(self, source, frame_config, agent) -> None:
        from opennve.frames import FrameEngine

        source_kind = "recording" if "recording" in self.settings.source else "camera"
        speed = float(self.settings.source.get("speed", 1.0) or 1.0)
        engine = None
        first_t = None
        wall_start = time.perf_counter()
        last = time.perf_counter()
        fps = 0.0
        rate = 0.0
        while True:
            jumped = False
            for window in source.windows(self.settings.window_ms):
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
                if first_t is None:
                    first_t = window.start_t
                    wall_start = time.perf_counter()
                if source_kind == "recording":
                    # recordings in real time (or speed times faster)
                    due = wall_start + (window.end_t - first_t) / 1e6 / speed
                    delay = due - time.perf_counter()
                    if delay > 0 and self._stop.wait(delay):
                        return
                recorder = self.recorder
                if recorder is not None and recorder.targets is None:
                    recorder.add(window)
                    if recorder.full:  # the maximum length: stop and close the file
                        self.stop_recording()
                began = time.perf_counter()
                result = None
                header: dict = {
                    "source": self.label,
                    "t_s": round((window.end_t - first_t) / 1e6, 3),
                    "position_s": round(window.start_t / 1e6, 3) if source_kind == "recording" else None,
                    "duration_s": self.duration_s,
                    "window_ms": round((window.end_t - window.start_t) / 1000, 2),
                    "events": len(window),
                    "width": window.width,
                    "height": window.height,
                }
                if frame_config is None:
                    image = render.window_image(window)
                else:
                    if engine is None:
                        engine = FrameEngine.from_config(frame_config, window.width, window.height)
                    frame = engine.build_window(window)
                    image = render.frame_image(frame, self.settings.tiles)
                    header["frame"] = frame_config.name
                    header["tiles"] = len(frame.tiles)
                    if agent is not None:
                        result = agent.predict(frame)
                        header["agent"] = agent.name
                        header["inference_ms"] = round(result.inference_ms, 2)
                        header.update(render.draw_results(image, [result], self.settings.detections, self.settings.pixels))
                if recorder is not None and recorder.targets is not None:
                    recorder.add(window, target_events(window, result) if result is not None else window.polarity_events[:0])
                    if recorder.full:
                        self.stop_recording()
                jpeg = render.encode_jpeg(image)
                now = time.perf_counter()
                elapsed = max(now - last, 1e-6)
                last = now
                fps = 1 / elapsed if fps == 0 else 0.9 * fps + 0.1 / elapsed
                events_per_s = len(window) / max((window.end_t - window.start_t) / 1e6, 1e-6)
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
            if "camera" not in self.session.settings.source:
                raise ValueError("only the events of a camera are recorded")
            if targets and not self.session.settings.agent:
                raise ValueError("only target pixels: choose an agent in the live view first (Apply settings)")
            if not path:
                camera = self.session.settings.source["camera"]
                name = camera if isinstance(camera, str) else (camera.get("serial") or camera.get("model") or "camera")
                name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name)).strip("_") or "camera"
                path = f"data/recordings/{name}_{datetime.datetime.now():%Y%m%d_%H%M%S}{'_targets' if targets else ''}.h5"
            if not path.lower().endswith((".h5", ".hdf5")):
                path += ".h5"
            files = Files(self.project)
            target = files.path(path, must_exist=False)
            if target.exists():
                raise FileExistsError(f"{path} exists already")
            target.parent.mkdir(parents=True, exist_ok=True)
            if max_s is not None and float(max_s) <= 0:
                raise ValueError("the maximum length must be positive")
            self.session.record(target, files.relative(target), max_s, targets)
        return self.status()

    def stop_recording(self) -> dict:
        with self._lock:
            if self.session is not None:
                self.session.stop_recording()
        return self.status()

    DISPLAY = ("tiles", "detections", "pixels")

    def display(self, changes: dict) -> dict:
        """Changes what is drawn (tiles, detections, pixels) without restarting the view."""
        unknown = set(changes) - set(self.DISPLAY)
        if unknown:
            raise ValueError(f"only {', '.join(self.DISPLAY)} can be changed while the view runs, not {', '.join(sorted(unknown))}")
        if any(not isinstance(value, bool) for value in changes.values()):
            raise ValueError("tiles, detections and pixels are true or false")
        with self._lock:
            if self.session is not None:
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
