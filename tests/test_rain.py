"""Rain detection in the live view (openNVE with the step rain): windows collected into blocks,
the agent paused while it rains, switched on and off while the view runs."""

import json
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from neuroflow import rain
from neuroflow.project import Project
from neuroflow.server import create_app

opennve = pytest.importorskip("opennve")
if not rain.available():
    pytest.skip("this openNVE has no rain detection", allow_module_level=True)

WIDTH, HEIGHT = 160, 120
DTYPE = np.dtype([("t", "<u8"), ("x", "<u2"), ("y", "<u2"), ("on", "?")])


def _rain(rng, start, duration, drops=500):
    """Drops: vertical streaks of 15 - 45 pixels falling 1.5 - 6 pixels per ms."""
    length = rng.integers(15, 45, drops)
    steps = np.concatenate([np.arange(n) for n in length])
    owner = np.repeat(np.arange(drops), length)
    x0, y0 = rng.integers(0, WIDTH, drops), rng.integers(-HEIGHT // 2, HEIGHT, drops)
    t0, speed = rng.integers(start, start + duration, drops), rng.uniform(1.5, 6.0, drops)
    y = y0[owner] + steps
    t = t0[owner] + (steps / speed[owner] * 1000).astype(np.int64)
    keep = (y >= 0) & (y < HEIGHT) & (t < start + duration)
    return t[keep], x0[owner][keep], y[keep]


def _insects(rng, start, duration):
    times = np.repeat(np.arange(start, start + duration, 500), 8)
    x = np.clip(60 + rng.normal(0, 2, len(times)), 0, WIDTH - 1).astype(int)
    y = np.clip(50 + rng.normal(0, 2, len(times)), 0, HEIGHT - 1).astype(int)
    return times, x, y


def _events(parts):
    t, x, y = (np.concatenate(values) for values in zip(*parts))
    order = np.argsort(t, kind="stable")
    events = np.zeros(len(t), DTYPE)
    events["t"], events["x"], events["y"], events["on"] = t[order], x[order], y[order], True
    return events


def _wait(condition, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


def test_monitor_collects_blocks():
    rng = np.random.default_rng(0)
    monitor = rain.RainMonitor({"block_ms": 500, "on_windows": 1, "off_windows": 1})
    window_us = 40_000

    def feed(maker, start, seconds):
        events = _events([maker(rng, start, int(seconds * 1e6))])
        states = []
        for t in range(start, start + int(seconds * 1e6), window_us):
            part = events[(events["t"] >= t) & (events["t"] < t + window_us)]
            states.append(monitor.add("cam", opennve.EventWindow("cam", t, t + window_us, WIDTH, HEIGHT, part)))
        return states

    assert not any(feed(_insects, 0, 1.0))
    states = feed(_rain, 1_000_000, 1.0)
    assert states[-1] and not states[0]  # rain only after the first full block
    assert monitor.status(["cam"])["raining"] and monitor.status(["cam"])["since_s"] is not None
    assert monitor.features["cam"]["fall"] > 0.4
    assert not feed(_insects, 2_000_000, 1.0)[-1]
    assert monitor.blocks == 5  # blocks of 13 windows (520 ms) in 3 s


def test_settings():
    assert rain.check_settings({"min_fall": None, "block_ms": 800})["min_fall"] is None
    with pytest.raises(ValueError, match="scope"):
        rain.check_settings({"scope": "left"})
    with pytest.raises(ValueError, match="unknown"):
        rain.check_settings({"threshold": 1})
    with pytest.raises(ValueError, match="block_ms"):
        rain.check_settings({"block_ms": 10})


@pytest.fixture
def weather(tmp_path):
    """A project with data/weather.h5: 3 s dry, 3 s rain."""
    pytest.importorskip("h5py")
    rng = np.random.default_rng(1)
    parts = [(_insects if index < 6 else _rain)(rng, index * 500_000, 500_000) for index in range(12)]
    (tmp_path / "data").mkdir()
    (tmp_path / "config").mkdir()
    opennve.write_hdf5(tmp_path / "data" / "weather.h5", _events(parts), width=WIDTH, height=HEIGHT)
    (tmp_path / "config" / "frames.json").write_text(json.dumps({"frames": [{"name": "t16", "mode": "count"}]}))
    return tmp_path


def test_live_view_with_rain(weather):
    client = TestClient(create_app(Project.open(weather)))
    with client:
        assert client.get("/api/live/rain").json()["available"]
        assert client.post("/api/live/start", json={"source": {"recording": "data/weather.h5"}, "rain": True,
                                                    "rain_settings": {"min_fall": "high"}}).status_code == 400
        started = client.post("/api/live/start", json={
            "source": {"recording": "data/weather.h5", "speed": 4, "loop": False}, "window_ms": 50,
            "rain": True, "rain_settings": {"block_ms": 500, "on_windows": 1, "off_windows": 1}})
        assert started.status_code == 200, started.text
        header = lambda: client.get("/api/live/status").json()["statistics"]  # noqa: E731
        assert _wait(lambda: header().get("rain", {}).get("blocks", 0) >= 2), client.get("/api/live/status").json()
        assert not header()["rain"]["raining"]
        assert _wait(lambda: header().get("rain", {}).get("raining")), header().get("rain")
        # switched off while running: no rain in the header any more
        client.post("/api/live/display", json={"rain": False})
        assert _wait(lambda: "rain" not in header())
        client.post("/api/live/stop")
