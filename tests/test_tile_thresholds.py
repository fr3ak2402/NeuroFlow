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
    assert data["state"] == "done", data.get("lines", [])[-15:]
    report = data["report"]
    assert report["agent"] == "unet" and [row["min_events"] for row in report["thresholds"]][-3:] == [2, 5, 20]
    assert report["folder"].startswith("output/tile_thresholds_")
