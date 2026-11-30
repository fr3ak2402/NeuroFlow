"""Live view: a camera or a recording, shown as images in the user interface.

A LiveSession reads time windows in a background thread, renders them (events, or a frame
configuration with tiles and the results of an agent) and publishes JPEG images to the Hub.
Every WebSocket client gets the newest image; slow clients skip images instead of falling
behind. Workflows with a "preview" step publish to the same hub.

Message format (binary WebSocket message): 4 bytes header length (big endian), the header as
JSON (statistics), then the JPEG image.
"""

from __future__ import annotations

import dataclasses
import json
import struct
import threading
import time
import traceback
import typing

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

    def status(self) -> dict:
        return {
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
                began = time.perf_counter()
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
            self.session.stop()

    def status(self) -> dict:
        if self.session is None:
            return {"running": False, "source": None, "error": None, "statistics": {}}
        return self.session.status()
