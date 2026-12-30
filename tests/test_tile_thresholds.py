"""Tool tile-thresholds: the command line and a real job."""

import inspect
import time

import opennve
import pytest
from fastapi.testclient import TestClient

from neuroflow.project import Project
from neuroflow.server import create_app

from test_benchmark_profile import project  # noqa: F401  (fixture)


def test_command_line(project):  # noqa: F811
    with TestClient(create_app(Project.open(project))) as client:
        answer = client.post("/api/tools/command", json={"tool": "tile-thresholds", "params": {
            "workflow": "insects", "thresholds": "2,5,10", "blocks": 5}}).json()
    assert answer["command"] == ("opennve tile-thresholds config/workflows.json --workflow insects "
                                 "--thresholds 2,5,10 --blocks 5"), answer


def test_job(project):  # noqa: F811
    if not hasattr(opennve, "analyze_tile_thresholds"):
        pytest.skip("this openNVE has no tile threshold analysis")
    with TestClient(create_app(Project.open(project))) as client:
        job = client.post("/api/jobs", json={"tool": "tile-thresholds", "params": {
            "workflow": "insects", "thresholds": "2,5,20"}}).json()
        end = time.time() + 120
        while time.time() < end:
            data = client.get(f"/api/jobs/{job['id']}").json()
            if data["state"] not in ("queued", "running"):
                break
            time.sleep(0.2)
    assert data["state"] == "done", data.get("log", [])[-15:]
    report = data["report"]
    assert report["agent"] == "unet" and [row["min_events"] for row in report["thresholds"]][-3:] == [2, 5, 20]
    assert report["folder"].startswith("output/tile_thresholds_")


def test_tile_filter_command_line(project):  # noqa: F811
    with TestClient(create_app(Project.open(project))) as client:
        answer = client.post("/api/tools/command", json={"tool": "tile-filter", "params": {
            "workflow": "insects", "recordings": ["data/a.h5", "data/b.h5"], "recall": 0.99}}).json()
        labels = client.post("/api/tools/command", json={"tool": "tile-filter", "params": {
            "workflow": "insects", "target": "labels", "pattern": "data/train/**/*.h5", "files": 200, "sample": 100,
            "validation": ["data/medium.h5"]}}).json()
        steps = {step["type"] for step in client.get("/api/steps").json()}
    assert answer["command"] == ("opennve tile-filter train config/workflows.json --workflow insects "
                                 "--recording data/a.h5 data/b.h5 --recall 0.99"), answer
    assert labels["command"] == ("opennve tile-filter train config/workflows.json --workflow insects --target labels "
                                 "--recording 'data/train/**/*.h5' --files 200 --sample 100 "
                                 "--validation-recording data/medium.h5"), labels
    assert "tile_statistics" not in steps and "callback" not in steps
    if hasattr(opennve, "train_tile_filter"):
        assert "tile_filter" in steps


def test_tile_filter_job(project):  # noqa: F811
    if not hasattr(opennve, "train_tile_filter"):
        pytest.skip("this openNVE has no tile filter")
    with TestClient(create_app(Project.open(project))) as client:
        job = client.post("/api/jobs", json={"tool": "tile-filter", "params": {"workflow": "insects"}}).json()
        end = time.time() + 120
        while time.time() < end:
            data = client.get(f"/api/jobs/{job['id']}").json()
            if data["state"] not in ("queued", "running"):
                break
            time.sleep(0.2)
    assert data["state"] == "done", data.get("log", [])[-15:]
    report = data["report"]
    assert report["filter"] == "models/tile_filter.json" and report["validation"]["tiles"] > 0
    assert (project / "models" / "tile_filter.json").exists()
