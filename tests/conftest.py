import json

import numpy as np
import pytest

import opennve


def events(seed=0, count=20000, width=64, height=48, duration=2_000_000):
    rng = np.random.default_rng(seed)
    data = np.zeros(count, dtype=[("t", "<u8"), ("x", "<u2"), ("y", "<u2"), ("on", "?")])
    data["t"] = np.sort(rng.integers(0, duration, count))
    data["x"] = rng.integers(0, width, count)
    data["y"] = rng.integers(0, height, count)
    data["on"] = rng.random(count) < 0.5
    return data


WORKFLOW = {
    "name": "preview",
    "frames": "frames.json",
    "steps": [
        {"type": "recording", "path": "../data/recording.h5", "block_ms": 200},
        {"type": "frames", "frame": "t16"},
        {"type": "preview", "frame": "t16"},
        {"type": "write", "format": "jsonl", "path": "../output/{workflow}.jsonl"},
    ],
}


@pytest.fixture(autouse=True)
def user_settings(tmp_path, monkeypatch):
    """The settings of the user in a temporary folder (not in the home folder)."""
    monkeypatch.setenv("NEUROFLOW_CONFIG_DIR", str(tmp_path / "user"))
    return tmp_path / "user"


@pytest.fixture
def project(tmp_path):
    """A project: data/recording.h5 (64 x 48, 2 s), config/frames.json, config/workflows.json."""
    (tmp_path / "data").mkdir()
    (tmp_path / "config").mkdir()
    opennve.write_hdf5(tmp_path / "data" / "recording.h5", events(), width=64, height=48)
    (tmp_path / "config" / "frames.json").write_text(json.dumps(
        {"frames": [{"name": "t16", "mode": "count", "tiles": {"size": 16, "min_events": 1}}]}))
    (tmp_path / "config" / "workflows.json").write_text(json.dumps({"workflows": [WORKFLOW]}))
    return tmp_path
