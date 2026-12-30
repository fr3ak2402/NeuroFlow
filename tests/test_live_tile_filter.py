"""The tile filter in the live view: switched on and off while the view runs, the dropped tiles
counted in the header."""

import json
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from neuroflow import live
from neuroflow.project import Project
from neuroflow.server import create_app

opennve = pytest.importorskip("opennve")
if not live.tile_filter_available():
    pytest.skip("this openNVE has no tile filter", allow_module_level=True)

WIDTH, HEIGHT = 160, 128
DTYPE = np.dtype([("t", "<u8"), ("x", "<u2"), ("y", "<u2"), ("on", "?")])


def _wait(condition, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


def _event_filter(path, min_events):
    """A hand-made filter that keeps tiles with at least min_events events."""
    from opennve.workflows import tile_filter as tf

    width = len(tf.FEATURES)
    w1 = np.zeros((width, 1), np.float32)
    w1[tf.FEATURES.index("log_events"), 0] = 1.0
    model = opennve.TileFilter(mean=np.zeros(width, np.float32), scale=np.ones(width, np.float32), w1=w1,
                               b1=np.array([-np.log1p(min_events) + 0.01], np.float32),
                               w2=np.array([50.0], np.float32), b2=0.0, threshold=0.5)
    return model.save(path)


@pytest.fixture
def project(tmp_path):
    """data/blob.h5: sparse noise everywhere and a dense blob in one place; a frame with 16 px tiles;
    models/tile_filter.json keeps tiles with at least 20 events."""
    pytest.importorskip("h5py")
    rng = np.random.default_rng(0)
    seconds = 3
    noise = 4000 * seconds
    blob = 30_000 * seconds
    t = np.concatenate([rng.integers(0, seconds * 1_000_000, noise), rng.integers(0, seconds * 1_000_000, blob)])
    x = np.concatenate([rng.integers(0, WIDTH, noise), np.clip(rng.normal(40, 3, blob), 0, WIDTH - 1)]).astype(int)
    y = np.concatenate([rng.integers(0, HEIGHT, noise), np.clip(rng.normal(40, 3, blob), 0, HEIGHT - 1)]).astype(int)
    order = np.argsort(t, kind="stable")
    events = np.zeros(len(t), DTYPE)
    events["t"], events["x"], events["y"], events["on"] = t[order], x[order], y[order], True
    for name in ("data", "config", "models"):
        (tmp_path / name).mkdir()
    opennve.write_hdf5(tmp_path / "data" / "blob.h5", events, width=WIDTH, height=HEIGHT)
    (tmp_path / "config" / "frames.json").write_text(json.dumps(
        {"frames": [{"name": "t16", "mode": "count", "tiles": {"size": 16, "min_events": 1}}]}))
    _event_filter(tmp_path / "models" / "tile_filter.json", 20)
    (tmp_path / "models" / "other.json").write_text("{}")
    return tmp_path


def test_files_and_settings(project):
    assert live.tile_filters(project) == ["models/tile_filter.json"]
    with pytest.raises(ValueError, match="between 0 and 1"):
        live.LiveSettings.from_dict({"source": {"recording": "x.h5"}, "tile_filter_threshold": 2})
    with pytest.raises(ValueError, match="not found"):
        live.load_tile_filter(project, "models/missing.json")


def test_live_view_with_tile_filter(project):
    client = TestClient(create_app(Project.open(project)))
    with client:
        answer = client.get("/api/live/tile-filters").json()
        assert answer == {"available": True, "files": ["models/tile_filter.json"]}
        assert client.post("/api/live/start", json={"source": {"recording": "data/blob.h5"}, "frame": "t16",
                                                    "tile_filter": True, "tile_filter_file": "nope.json"}).status_code == 400
        started = client.post("/api/live/start", json={
            "source": {"recording": "data/blob.h5", "speed": 2, "loop": True}, "window_ms": 40, "frame": "t16",
            "tile_filter": True})
        assert started.status_code == 200, started.text
        header = lambda: client.get("/api/live/status").json()["statistics"]  # noqa: E731
        assert _wait(lambda: "tile_filter" in header()), client.get("/api/live/status").json()
        part = header()["tile_filter"]
        assert part["file"] == "models/tile_filter.json" and 0 < part["kept"] < part["tiles"]
        assert part["tiles"] > 20 and part["kept"] <= 9  # only the tiles of the blob
        # threshold 0 keeps everything, switched off: no tile filter in the header any more
        client.post("/api/live/display", json={"tile_filter_threshold": 0.0})
        assert _wait(lambda: header().get("tile_filter", {}).get("kept") == header().get("tile_filter", {}).get("tiles"))
        assert client.post("/api/live/display", json={"tile_filter_threshold": 1.5}).status_code == 400
        client.post("/api/live/display", json={"tile_filter": False})
        assert _wait(lambda: "tile_filter" not in header())
        client.post("/api/live/stop")


def test_dropped_tiles_are_drawn():
    from neuroflow import render

    image = np.full((32, 32, 3), 200, np.uint8)

    class Tile:
        x, y, width, height = 0, 0, 16, 16

    render.draw_dropped(image, [Tile])
    assert tuple(image[0, 0]) == render.DROPPED_COLOR and image[8, 8, 0] == 80 and image[20, 20, 0] == 200
