"""Workflow benchmark with profile as a job: the profile per step and report.txt to download."""

import inspect
import json
import pathlib
import shutil
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

opennve = pytest.importorskip("opennve")
if "profile" not in inspect.signature(opennve.benchmark_workflow).parameters:
    pytest.skip("this openNVE can not profile the steps", allow_module_level=True)
pytest.importorskip("h5py")
try:
    import ai_edge_litert  # noqa: F401
except ImportError:
    pytest.importorskip("tensorflow")

from neuroflow.project import Project  # noqa: E402
from neuroflow.server import create_app  # noqa: E402

MODEL = pathlib.Path(opennve.__file__).resolve().parents[1] / "tests" / "data" / "agent_unet.tflite"


@pytest.fixture
def project(tmp_path):
    if not MODEL.exists():
        pytest.skip("the test model of openNVE is not here (installed wheel)")
    (tmp_path / "config").mkdir()
    (tmp_path / "models").mkdir()
    (tmp_path / "data").mkdir()
    shutil.copy(MODEL, tmp_path / "models" / "unet.tflite")
    rng = np.random.default_rng(0)
    count = 60_000
    events = np.zeros(count, dtype=[("x", "<u2"), ("y", "<u2"), ("p", "u1"), ("t", "<i8")])
    events["x"], events["y"] = rng.integers(0, 64, count), rng.integers(0, 32, count)
    events["p"], events["t"] = rng.integers(0, 2, count), np.sort(rng.integers(0, 2_000_000, count))
    opennve.write_hdf5(tmp_path / "data" / "rec.h5", events, width=64, height=32)
    (tmp_path / "config" / "frames.json").write_text(json.dumps({"frames": [
        {"name": "t16", "mode": "binary", "tiles": {"size": 16, "min_events": 1}}]}))
    (tmp_path / "config" / "agents.json").write_text(json.dumps({"agents": [
        {"name": "unet", "model": "../models/unet.tflite", "frame": "t16",
         "prediction": {"task": "segmentation", "target_classes": [1]}}]}))
    (tmp_path / "config" / "workflows.json").write_text(json.dumps({"workflows": [{
        "name": "insects", "frames": "frames.json", "agents": "agents.json",
        "steps": [{"type": "hdf5", "path": "../data/rec.h5", "block_ms": 100}, {"type": "windows", "duration_ms": 40},
                  {"type": "frames", "frame": "t16"}, {"type": "agent", "agent": "unet"},
                  {"type": "label_events", "agent": "unet", "only_labeled": False},
                  {"type": "write", "format": "csv", "path": "../output/{workflow}.csv"}]}]}))
    return tmp_path


def test_profile_job(project):
    with TestClient(create_app(Project.open(project))) as client:
        job = client.post("/api/jobs", json={"tool": "workflow-benchmark", "params": {
            "workflow": "insects", "settings": ["cpu"], "skip_model": True, "profile": True}}).json()
        end = time.time() + 120
        while time.time() < end:
            data = client.get(f"/api/jobs/{job['id']}").json()
            if data["state"] not in ("queued", "running"):
                break
            time.sleep(0.2)
        assert data["state"] == "done", data.get("lines", [])[-15:]
        report = data["report"]
        groups = report["workflows"][0]["profile"]["groups"]
        assert {"frames", "agent", "write"} <= set(groups) and groups["agent"]["self"]
        assert not report["report"].startswith("/") and report["report"].endswith("report.txt")
        text = client.get("/api/files/raw", params={"path": report["report"], "download": True})
        assert text.status_code == 200 and "Profile:" in text.text and "== agent" in text.text


def test_parse_batch_sizes():
    from neuroflow.toolrun import parse_batch_sizes

    assert parse_batch_sizes(None) == [] and parse_batch_sizes(" ") == []
    assert parse_batch_sizes("8, 32,8,64") == [8, 32, 64]
    for text in ("8,x", "0", "-4"):
        with pytest.raises(ValueError):
            parse_batch_sizes(text)


def test_batch_sizes_job(project):
    if "batch_sizes" not in inspect.signature(opennve.benchmark_workflow).parameters:
        pytest.skip("this openNVE can not try batch sizes")
    with TestClient(create_app(Project.open(project))) as client:
        job = client.post("/api/jobs", json={"tool": "workflow-benchmark", "params": {
            "workflow": "insects", "settings": ["cpu"], "skip_model": True, "batch_sizes": "4,16"}}).json()
        end = time.time() + 120
        while time.time() < end:
            data = client.get(f"/api/jobs/{job['id']}").json()
            if data["state"] not in ("queued", "running"):
                break
            time.sleep(0.2)
        assert data["state"] == "done", data.get("lines", [])[-15:]
        assert [result["setting"] for result in data["report"]["workflows"]] == ["cpu b4", "cpu b16"]


def test_accelerator_threads_job(project):
    if "accelerator_threads" not in inspect.signature(opennve.benchmark_workflow).parameters:
        pytest.skip("this openNVE can not try accelerator threads")
    with TestClient(create_app(Project.open(project))) as client:
        job = client.post("/api/jobs", json={"tool": "workflow-benchmark", "params": {
            "workflow": "insects", "settings": ["cpu"], "skip_model": True, "accelerator_threads": "2,3"}}).json()
        end = time.time() + 120
        while time.time() < end:
            data = client.get(f"/api/jobs/{job['id']}").json()
            if data["state"] not in ("queued", "running"):
                break
            time.sleep(0.2)
        assert data["state"] == "done", data.get("lines", [])[-15:]
        assert data["report"]["accelerator_threads"] == [2, 3]
        assert [result["setting"] for result in data["report"]["workflows"]] == ["cpu"]
