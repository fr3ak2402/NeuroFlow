"""Recording the camera of the live view to an HDF5 file (a simulated camera)."""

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


class FakeCamera:
    """A camera: a window of 10 ms with 500 random events every 10 ms (camera time from 5 s on)."""

    def __init__(self):
        self.rng = np.random.default_rng(0)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def windows(self, window_ms=None):
        t = 5_000_000
        while True:
            events = np.zeros(500, DTYPE)
            events["t"] = np.sort(self.rng.integers(t, t + 10_000, 500))
            events["x"] = self.rng.integers(0, 64, 500)
            events["y"] = self.rng.integers(0, 32, 500)
            events["on"] = self.rng.integers(0, 2, 500).astype(bool)
            yield opennve.EventWindow(camera="fake", start_t=t, end_t=t + 10_000, width=64, height=32, polarity_events=events)
            t += 10_000
            time.sleep(0.01)


def _wait(condition, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


def test_record_the_camera(project, monkeypatch):
    monkeypatch.setattr(live.LiveSession, "_open", lambda self: FakeCamera())
    with TestClient(create_app(Project.open(project))) as client:
        assert client.post("/api/live/record", json={}).status_code == 400  # not running
        started = client.post("/api/live/start", json={"source": {"camera": "fake"}})
        assert started.status_code == 200, started.text
        assert _wait(lambda: client.get("/api/live/status").json()["statistics"].get("frames", 0) > 2, timeout=90), client.get("/api/live/status").json()
        status = client.post("/api/live/record", json={"path": "data/rec/test"}).json()
        assert status["recording"]["path"] == "data/rec/test.h5" and status["recording"]["recording"]
        assert client.post("/api/live/record", json={}).status_code == 400  # already recording
        assert _wait(lambda: client.get("/api/live/status").json()["recording"]["seconds"] >= 0.3)
        stopped = client.post("/api/live/record/stop").json()
        assert stopped["recording"] is None
        saved = stopped["last_recording"]
        assert saved["path"] == "data/rec/test.h5" and saved["events"] > 0 and saved["bytes"] > 0 and not saved["error"]
        # the file: all events, in order, with the sensor size; readable by openNVE
        data = opennve.read_hdf5(project / "data/rec/test.h5")
        assert len(data) == saved["events"] and np.all(np.diff(data["t"].astype(np.int64)) >= 0)
        with opennve.open_recording(project / "data/rec/test.h5") as reader:
            assert reader.width == 64 and reader.height == 32
        # no overwrite; a maximum length stops by itself
        assert client.post("/api/live/record", json={"path": "data/rec/test.h5"}).status_code == 409
        limited = client.post("/api/live/record", json={"max_s": 0.2})
        assert limited.status_code == 200 and limited.json()["recording"]["max_s"] == 0.2, limited.text
        assert _wait(lambda: client.get("/api/live/status").json()["recording"] is None)
        last = client.get("/api/live/status").json()["last_recording"]
        assert last["path"].startswith("data/recordings/fake_") and 0.2 <= last["seconds"] < 0.4
        # stopping the view closes a running recording
        client.post("/api/live/record", json={"path": "data/rec/third.h5"})
        time.sleep(0.2)
        client.post("/api/live/stop")
        assert len(opennve.read_hdf5(project / "data/rec/third.h5")) > 0
        assert client.post("/api/live/record", json={"path": "../outside.h5"}).status_code == 400


def test_recordings_are_not_recorded(project):
    with TestClient(create_app(Project.open(project))) as client:
        recording = next(iter(Project.open(project).recordings()), None)
        if recording is None:
            pytest.skip("no recording in the test project")
        client.post("/api/live/start", json={"source": {"recording": recording["path"]}})
        assert _wait(lambda: client.get("/api/live/status").json()["running"])
        answer = client.post("/api/live/record", json={})
        assert answer.status_code == 400 and "camera" in answer.json()["detail"]
        client.post("/api/live/stop")
