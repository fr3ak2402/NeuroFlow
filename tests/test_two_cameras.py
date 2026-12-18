"""Several cameras in the live view: windows of the same time side by side (simulated cameras)."""

import threading
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from neuroflow import live
from neuroflow.project import Project
from neuroflow.server import create_app

opennve = pytest.importorskip("opennve")
pytest.importorskip("h5py")

DTYPE = np.dtype([("t", "<u8"), ("x", "<u2"), ("y", "<u2"), ("on", "?")])


def _window(name, t, count=200, width=64, height=32, seed=0):
    rng = np.random.default_rng(seed + t // 10_000)
    events = np.zeros(count, DTYPE)
    events["t"] = np.sort(rng.integers(t, t + 10_000, count))
    events["x"] = rng.integers(0, width, count)
    events["y"] = rng.integers(0, height, count)
    events["on"] = rng.integers(0, 2, count).astype(bool)
    return opennve.EventWindow(camera=name, start_t=t, end_t=t + 10_000, width=width, height=height, polarity_events=events)


class ScriptedCamera:
    """read_windows() returns the next list of a script (then nothing)."""

    def __init__(self, script):
        self.script = list(script)

    def read_windows(self, window_ms=None):
        return self.script.pop(0) if self.script else []


def _collect(cameras, count):
    stop = threading.Event()
    result = []
    for group in live.paired_windows(cameras, 10, stop):
        result.append(group)
        if len(result) >= count:
            break
    return result


def test_pairs_windows_of_the_same_time():
    # right starts a window later and delivers in bursts: the windows are still paired by time
    left = ScriptedCamera([[_window("left", t)] for t in range(0, 200_000, 10_000)])
    right = ScriptedCamera([[], [_window("right", 10_000), _window("right", 20_000)], []]
                           + [[_window("right", t)] for t in range(30_000, 200_000, 10_000)])
    groups = _collect({"left": left, "right": right}, 5)
    assert [[w.start_t for w in windows] for windows, _ in groups] == [[t, t] for t in range(10_000, 60_000, 10_000)]
    assert all(same for _, same in groups)
    assert [w.camera for w in groups[0][0]] == ["left", "right"]


def test_a_quiet_camera_and_different_clocks():
    # right has no events: after MAX_QUEUED_MS left is shown alone
    left = ScriptedCamera([[_window("left", t)] for t in range(0, 1_000_000, 10_000)])
    groups = _collect({"left": left, "right": ScriptedCamera([])}, 3)
    assert all(windows[1] is None and windows[0] is not None for windows, _ in groups)
    # clocks 50 s apart (no sync cable): paired as they come
    left = ScriptedCamera([[_window("left", t)] for t in range(0, 100_000, 10_000)])
    right = ScriptedCamera([[_window("right", 50_000_000 + t)] for t in range(0, 100_000, 10_000)])
    groups = _collect({"left": left, "right": right}, 3)
    assert [[w.start_t for w in windows] for windows, _ in groups][0] == [0, 50_000_000]
    assert not any(same for _, same in groups)


def test_compose_and_roles():
    a = np.full((32, 64, 3), 100, np.uint8)
    b = np.full((20, 40, 3), 200, np.uint8)
    image, parts = live.compose([a, b], "row")
    assert image.shape == (32, 64 + live.GAP + 40, 3) and parts[1] == {"x": 64 + live.GAP, "y": 0, "width": 40, "height": 20}
    assert (image[:20, 64 + live.GAP:] == 200).all() and (image[:, 64:64 + live.GAP] == live.GAP_COLOR).all()
    image, parts = live.compose([a, b], "column")
    assert image.shape == (32 + live.GAP + 20, 64, 3) and parts[1]["y"] == 32 + live.GAP
    primary = opennve.CameraConfig.from_dict({"name": "left", "model": "EVK4", "settings": {"clock": "internal_with_output_enabled"}})
    secondary = opennve.CameraConfig.from_dict({"name": "right", "model": "EVK4", "settings": {"clock": "external"}})
    plain = opennve.CameraConfig.from_dict({"name": "x", "model": "EVK4"})
    assert [live.clock_role(c) for c in (primary, secondary, plain)] == ["primary", "secondary", None]
    with pytest.raises(ValueError, match="list of camera names"):
        live.LiveSettings.from_dict({"source": {"cameras": []}})
    with pytest.raises(ValueError, match="only once"):
        live.LiveSettings.from_dict({"source": {"cameras": ["a", "a"]}})
    assert live.LiveSettings.from_dict({"source": {"cameras": ["a"]}}).source == {"camera": "a"}
    with pytest.raises(ValueError, match="layout"):
        live.LiveSettings.from_dict({"source": {"cameras": ["a", "b"]}, "layout": "grid"})


class LiveCamera:
    """A synchronized camera in real time: a 10 ms window every 10 ms. Like opennve.EventCamera it
    tells its sensor size only as resolution."""

    def __init__(self, name, width, height):
        self.name, self._size = name, (width, height)
        self.t = 5_000_000
        self.next = time.perf_counter()

    def read_windows(self, window_ms=None):
        delay = self.next - time.perf_counter()
        if delay > 0:
            time.sleep(min(delay, 0.005))
            return []
        window = _window(self.name, self.t, width=self._size[0], height=self._size[1], seed=len(self.name))
        self.t += 10_000
        self.next += 0.01
        return [window]

    @property
    def resolution(self):
        return self._size

    def close(self):
        pass


class FakeCameras(live.Cameras):
    """live.Cameras with LiveCamera instead of opennve.open_cameras."""

    def __init__(self, names):
        from unittest import mock

        import opennve

        cameras = {name: LiveCamera(name, 64 if index == 0 else 48, 32) for index, name in enumerate(names)}
        with mock.patch.object(opennve, "open_cameras", lambda configs: cameras):
            super().__init__([])
        self.roles = {names[0]: "primary", **{name: "secondary" for name in names[1:]}}


def _wait(condition, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


def test_two_cameras_in_the_live_view(project, monkeypatch):
    monkeypatch.setattr(live.LiveSession, "_open", lambda self: FakeCameras(self.settings.source["cameras"]))
    with TestClient(create_app(Project.open(project))) as client:
        started = client.post("/api/live/start", json={"source": {"cameras": ["left", "right"]}})
        assert started.status_code == 200, started.text
        assert started.json()["source"] == "cameras left + right"
        assert _wait(lambda: client.get("/api/live/status").json()["statistics"].get("frames", 0) > 3, timeout=60)
        header = client.get("/api/live/status").json()["statistics"]
        assert header["width"] == 64 + live.GAP + 48 and header["height"] == 32
        assert [c["name"] for c in header["cameras"]] == ["left", "right"] and header["synchronized"] and header["same_time"]
        assert header["cameras"][0]["start_t"] == header["cameras"][1]["start_t"]
        assert header["cameras"][1]["x"] == 64 + live.GAP and header["cameras"][0]["role"] == "primary"
        assert header["events"] == 400
        # the layout changes while the view runs
        assert client.post("/api/live/display", json={"layout": "column"}).status_code == 200
        assert _wait(lambda: client.get("/api/live/status").json()["statistics"].get("layout") == "column")
        assert client.get("/api/live/status").json()["statistics"]["height"] == 32 + live.GAP + 32
        assert client.post("/api/live/display", json={"layout": "grid"}).status_code == 400
        # recording: one file per camera
        status = client.post("/api/live/record", json={"path": "data/rec/stereo"}).json()["recording"]
        assert [f["path"] for f in status["files"]] == ["data/rec/stereo_left.h5", "data/rec/stereo_right.h5"]
        assert _wait(lambda: client.get("/api/live/status").json()["recording"]["seconds"] >= 0.3)
        saved = client.post("/api/live/record/stop").json()["last_recording"]
        assert not saved["error"] and saved["events"] == sum(f["events"] for f in saved["files"])
        left = opennve.read_hdf5(project / "data/rec/stereo_left.h5")
        right = opennve.read_hdf5(project / "data/rec/stereo_right.h5")
        assert len(left) and len(right)
        with opennve.open_recording(project / "data/rec/stereo_right.h5") as reader:
            assert reader.width == 48
        assert client.post("/api/live/record", json={"path": "data/rec/stereo.h5"}).status_code == 409
        default = client.post("/api/live/record", json={}).json()["recording"]
        assert default["files"][0]["path"].startswith("data/recordings/left_") and default["files"][1]["path"].startswith("data/recordings/right_")
        client.post("/api/live/stop")
