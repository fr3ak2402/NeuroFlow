"""Editing agents, frames and cameras through the API."""

import importlib.util
import json

import pytest
from fastapi.testclient import TestClient

from neuroflow.project import Project
from neuroflow.server import create_app

needs_tensorflow = pytest.mark.skipif(importlib.util.find_spec("tensorflow") is None, reason="TensorFlow is needed")


@pytest.fixture
def client(project):
    with TestClient(create_app(Project.open(project))) as client:
        yield client


def test_schemas_come_from_opennve(client):
    schemas = client.get("/api/schemas").json()
    agent = {field["name"]: field for field in schemas["agents"]["fields"]}
    assert agent["model"]["required"] and agent["model"]["doc"].startswith("path of the model")
    assert agent["input"]["choices"] == ["tiles", "frame"] and agent["input"]["default"] == "tiles"
    assert "tflite" in agent["backend"]["choices"]
    prediction = {field["name"]: field for field in agent["prediction"]["schema"]["fields"]}
    assert "segmentation" in prediction["task"]["choices"] and prediction["target_classes"]["kind"] == "list"
    frame = {field["name"]: field for field in schemas["frames"]["fields"]}
    assert frame["tiles"]["kind"] == "object" and frame["tiles"]["nullable"]
    assert frame["mode"]["choices"] == ["time_surface", "binary", "count"]
    camera = {field["name"]: field for field in schemas["cameras"]["fields"]}
    assert "EVK4" in camera["model"]["choices"] and camera["settings"]["kind"] == "settings"
    models = client.get("/api/camera-models").json()
    assert any(model["id"] == "EVK4" and model["settings"] for model in models)


def test_frames_check_and_save(client, project):
    data = client.get("/api/config/frames").json()
    assert data["path"] == "config/frames.json" and data["items"][0]["name"] == "t16"
    check = client.post("/api/config/frames/check", json={"item": {"name": "x", "mode": "colour"}}).json()
    assert not check["ok"] and "frame.mode" in check["error"]
    check = client.post("/api/config/frames/check", json={"item": {"name": "big", "tiles": {"size": 80}}}).json()
    assert check["ok"] and check["normalized"]["tiles"] == {"size": 80, "min_events": 1}

    items = data["items"] + [{"name": "big", "mode": "binary", "tiles": {"size": 80}}]
    assert client.put("/api/config/frames", json={"items": items}).json()["saved"] == 2
    saved = json.loads((project / "config" / "frames.json").read_text())
    assert saved == {"frames": items}  # written as given, not filled with defaults
    assert client.get("/api/project").json()["frames"] == ["t16", "big"]

    bad = client.put("/api/config/frames", json={"items": items + [{"name": "big"}]})
    assert bad.status_code == 400 and "two configurations" in bad.json()["detail"]
    bad = client.put("/api/config/frames", json={"items": [{"name": "x", "tiles": {"size": -1}}]})
    assert bad.status_code == 400 and bad.json()["detail"].startswith("x: ")
    assert json.loads((project / "config" / "frames.json").read_text()) == {"frames": items}


def test_new_agents_file_and_models(client, project):
    """agents.json does not exist yet: it is created in config/; model files are listed relative to it."""
    (project / "models").mkdir()
    (project / "models" / "unet.tflite").write_bytes(b"x")
    (project / "models" / "unet.weights.h5").write_bytes(b"x")
    assert client.get("/api/config/agents").json() == {"path": "config/agents.json", "exists": False, "items": []}
    models = client.get("/api/models").json()
    assert [m["path"] for m in models] == ["../models/unet.tflite"]
    agent = {"name": "insects", "model": "../models/unet.tflite", "frame": "t16",
             "prediction": {"task": "segmentation", "target_classes": [2]}}
    assert client.post("/api/config/agents/check", json={"item": agent}).json()["ok"]
    bad = client.post("/api/config/agents/check", json={"item": {**agent, "device": "tpu"}}).json()
    assert "agent.device" in bad["error"]
    assert client.put("/api/config/agents", json={"items": [agent]}).status_code == 200
    assert (project / "config" / "agents.json").is_file()
    assert client.get("/api/project").json()["agents"] == ["insects"]
    assert client.get("/api/config/colours").status_code == 404


def test_cameras(client, project):
    camera = {"name": "left", "model": "EVK4", "serial": "0001", "window": {"duration_ms": 20}}
    assert client.post("/api/config/cameras/check", json={"item": camera}).json()["ok"]
    bad = client.post("/api/config/cameras/check", json={"item": {**camera, "model": "XYZ"}}).json()
    assert "unknown camera model" in bad["error"]
    assert client.put("/api/config/cameras", json={"items": [camera]}).status_code == 200
    assert client.get("/api/project").json()["cameras"] == ["left"]


@needs_tensorflow
def test_agent_test(client, project):
    import opennve

    (project / "models").mkdir()
    network = opennve.Network.build("UNet", opennve.NetworkParameters(3, 16, 16, 2), layer_depth=2, filters_orig=4)
    network.save(project / "models" / "unet.keras")
    agent = {"name": "unet", "model": "../models/unet.keras", "frame": "t16",
             "prediction": {"task": "segmentation", "activation": "softmax"}}
    result = client.post("/api/agents/test", json={"item": agent}).json()
    assert result["input"]["shape"][1:] == [16, 16, 2] and result["outputs"][0]["shape"] == [1, 16, 16, 3]
    assert result["device"] and result["load_ms"] > 0
    missing = client.post("/api/agents/test", json={"item": {**agent, "model": "../models/missing.keras"}})
    assert missing.status_code == 400
