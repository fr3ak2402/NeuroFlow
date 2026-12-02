import json
import pathlib
import shutil

import numpy as np
import pytest
from fastapi.testclient import TestClient

from neuroflow.project import Project
from neuroflow.server import create_app

opennve = pytest.importorskip("opennve")
inspect = pytest.importorskip("opennve.networks.inspect", reason="needs openNVE with inspect_network")
MODEL = pathlib.Path(opennve.__file__).resolve().parent.parent / "tests" / "data" / "agent_unet.tflite"


def _litert() -> bool:
    try:
        from opennve.agents.backends import _tflite_interpreter_class

        _tflite_interpreter_class()
        return True
    except ImportError:
        return False


@pytest.mark.skipif(not MODEL.exists() or not _litert(), reason="needs the test model of openNVE and LiteRT")
def test_network_inspect_and_values(project):
    (project / "models").mkdir(exist_ok=True)
    shutil.copy(MODEL, project / "models" / "small.tflite")
    (project / "config" / "agents.json").write_text(json.dumps({"agents": [{"name": "net", "model": "../models/small.tflite"}]}))
    with TestClient(create_app(Project.open(project))) as client:
        assert client.get("/api/networks/agents").json() == [
            {"agent": "net", "model": "models/small.tflite", "exists": True, "safe_mode": True}]
        summary = client.get("/api/networks/inspect", params={"path": "models/small.tflite"}).json()
        assert summary["path"] == "models/small.tflite" and summary["format"] == "tflite" and summary["graph"]
        conv = next(layer for layer in summary["layers"] if layer["type"] == "CONV_2D")
        answer = client.get("/api/networks/values", params={"path": "models/small.tflite", "layer": conv["id"], "weight": "filter"})
        assert answer.status_code == 200
        shape = [int(d) for d in answer.headers["X-Shape"].split(",")]
        values = np.frombuffer(answer.content, dtype=np.float32)
        assert shape == conv["weights"][0]["shape"] and values.size == np.prod(shape)
        assert values.min() == pytest.approx(conv["weights"][0]["stats"]["min"], rel=1e-5)
        # outside the project, missing files, unknown layers
        assert client.get("/api/networks/inspect", params={"path": "../outside.keras"}).status_code == 400
        assert client.get("/api/networks/inspect", params={"path": "models/missing.keras"}).status_code == 404
        assert client.get("/api/networks/values", params={"path": "models/small.tflite", "layer": "nothing"}).status_code == 400
