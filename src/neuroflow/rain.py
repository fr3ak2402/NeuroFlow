"""Rain detection in the live view, with the features of openNVE (opennve.events.rain, the workflow
step rain).

The live view shows short windows (some 40 ms); rain features need longer stretches (time slices of
10 ms, streaks across the image). RainMonitor therefore collects the windows of each camera into
blocks of block_ms (default 1000 ms, as the blocks of a workflow) and judges every full block; the
state (with the hysteresis of RainDetector) holds until the next block. While it rains the live
view does not run the agent.
"""

from __future__ import annotations

import dataclasses
import typing

import numpy as np

DEFAULT_BLOCK_MS = 1000.0
SETTINGS = ("min_rate", "min_coverage", "min_alignment", "min_streaks", "min_similarity", "min_motion", "max_angle",
            "min_verticality", "min_fall", "on_windows", "off_windows")


def available() -> bool:
    """Whether the installed openNVE can detect rain (openNVE 1.3 with the step rain)."""
    try:
        import opennve.events.rain  # noqa: F401
    except ImportError:
        return False
    return True


def defaults() -> dict[str, typing.Any]:
    """The default thresholds of openNVE and the block length, for the settings of the live view."""
    if not available():
        return {}
    from opennve.events.rain import RainConfig

    config = RainConfig()
    return {**{name: getattr(config, name) for name in SETTINGS}, "block_ms": DEFAULT_BLOCK_MS, "scope": "all"}


def check_settings(settings: typing.Optional[dict]) -> dict:
    """The settings of the rain detection (thresholds, block_ms, scope), checked; ValueError."""
    if not available():
        raise ValueError("rain detection needs openNVE 1.3 or newer (the step rain): update openNVE")
    from opennve.events.rain import RainConfig

    settings = dict(settings or {})
    block_ms = settings.pop("block_ms", None)
    scope = settings.pop("scope", None) or "all"
    if block_ms is not None and (isinstance(block_ms, bool) or not isinstance(block_ms, (int, float)) or block_ms < 100):
        raise ValueError("rain: block_ms must be a number of at least 100")
    if scope not in ("all", "camera"):
        raise ValueError("rain: scope must be all or camera")
    RainConfig.from_dict(settings)  # thresholds
    return {**settings, "block_ms": block_ms, "scope": scope}


@dataclasses.dataclass
class _Block:
    start_t: int
    width: int
    height: int
    camera: str
    parts: list


class RainMonitor:
    """Rain state of the live view: add every window, ask raining(camera)."""

    def __init__(self, settings: typing.Optional[dict] = None):
        from opennve.events.rain import RainConfig, RainDetector

        settings = check_settings(settings)
        self.block_ms = float(settings.pop("block_ms") or DEFAULT_BLOCK_MS)
        self.scope = settings.pop("scope")
        self.config = RainConfig.from_dict(settings)
        self.detector = RainDetector(self.config)
        self._blocks: dict[str, _Block] = {}
        self.features: dict[str, dict] = {}  # last full block per camera
        self.blocks = 0
        self.rainy_blocks = 0  # blocks judged while it rained (agent paused)
        self.since: typing.Optional[float] = None  # position (s) where the current rain began

    def _key(self, camera: str) -> str:
        return "" if self.scope == "all" else camera

    def raining(self, camera: str = "") -> bool:
        return self.detector.raining(self._key(camera))

    def add(self, camera: str, window) -> bool:
        """Adds a window of a camera; judges the block when it is full. Returns raining(camera)."""
        from opennve.events.rain import rain_features
        from opennve.events.window import EventWindow

        block = self._blocks.get(camera)
        if block is not None and window.start_t < block.start_t:  # a jump back (recording): start again
            block = None
        if block is None:
            block = self._blocks[camera] = _Block(window.start_t, window.width, window.height, camera, [])
        block.parts.append(window.polarity_events)
        if window.end_t - block.start_t >= self.block_ms * 1000:
            events = np.concatenate(block.parts) if len(block.parts) > 1 else block.parts[0]
            full = EventWindow(camera, block.start_t, window.end_t, block.width, block.height, events)
            features = rain_features(full, self.config)
            before = self.raining(camera)
            now = self.detector.update(self._key(camera), features)
            self.features[camera] = {key: round(float(value), 3) for key, value in features.items()}
            self.blocks += 1
            self.rainy_blocks += now
            if now and not before:
                self.since = window.start_t / 1e6
            elif not now and not any(self.raining(name) for name in self._blocks):
                self.since = None
            del self._blocks[camera]
        return self.raining(camera)

    def status(self, cameras: typing.Sequence[str] = ("",)) -> dict:
        """For the header of the live view."""
        return {
            "raining": any(self.raining(camera) for camera in cameras),
            "cameras": {camera: self.raining(camera) for camera in cameras if camera},
            "features": self.features,
            "thresholds": self.config.thresholds(),
            "block_ms": self.block_ms,
            "scope": self.scope,
            "blocks": self.blocks,
            "rainy_blocks": self.rainy_blocks,
            "since_s": self.since,
        }
