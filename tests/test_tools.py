import json
import sys
import time

import pytest
from fastapi.testclient import TestClient

from neuroflow import tools
from neuroflow.project import Project
from neuroflow.server import create_app

AGENTS = {"agents": [{"name": "net", "model": "../models/net.keras", "frame": "t16", "input": "tiles"}]}


@pytest.fixture
def client(project):
    (project / "config" / "agents.json").write_text(json.dumps(AGENTS))
    with TestClient(create_app(Project.open(project))) as client:
        yield client


def _finished(client, job_id, timeout=60.0):
    end = time.time() + timeout
    while time.time() < end:
        data = client.get(f"/api/jobs/{job_id}").json()
        if data["state"] not in ("queued", "running"):
            return data
        time.sleep(0.1)
    raise AssertionError(f"job {job_id} still running")


def test_tool_list_and_command(client):
    ids = [item["id"] for item in client.get("/api/tools").json()]
    assert ids == ["quantize", "transfer", "benchmark", "check"]
    answer = client.post("/api/tools/command", json={"tool": "quantize", "params": {
        "agent": "net", "data": ["data/recording.h5"], "qat": True, "epochs": 5, "target_share": 0.6, "stride": 9}}).json()
    assert answer["error"] is None
    # defaults are left out, fields of other modes (stride: sequential sampling) too
    assert answer["command"] == ("opennve quantize config/agents.json --agent net --data data/recording.h5 --qat "
                                 "--target-share 0.6 --frames config/frames.json")
    answer = client.post("/api/tools/command", json={"tool": "quantize", "params": {"agent": "net"}}).json()
    assert answer["command"] is None and "Recordings" in answer["error"]
    answer = client.post("/api/tools/command", json={"tool": "benchmark", "params": {"agent": "net", "devices": ["cpu", "npu"]}}).json()
    assert answer["command"] == "opennve benchmark config/agents.json --agent net --devices cpu,npu"
    answer = client.post("/api/tools/command", json={"tool": "benchmark", "params": {
        "agent": "net", "devices": ["cpu", "gpu", "npu"], "together": ["cpu+gpu"]}}).json()
    assert answer["command"] == "opennve benchmark config/agents.json --agent net --devices cpu,gpu,npu,cpu+gpu"
    answer = client.post("/api/tools/command", json={"tool": "benchmark", "params": {"agent": "net", "devices": [], "together": ["gpu+npu", "gpu+gpu"]}}).json()
    assert answer["command"] == "opennve benchmark config/agents.json --agent net --devices gpu+npu,gpu+gpu"
    answer = client.post("/api/tools/command", json={"tool": "benchmark", "params": {"agent": "net", "devices": [], "together": []}}).json()
    assert answer["command"] is None and "at least one" in answer["error"]
    answer = client.post("/api/tools/command", json={"tool": "transfer", "params": {
        "source": "w.weights.h5", "to": "UNet", "set": "a=1 b=softmax"}}).json()
    assert answer["command"] == "opennve transfer w.weights.h5 --to UNet --set a=1 --set b=softmax"
    assert client.post("/api/jobs", json={"tool": "nothing"}).status_code == 400


def test_check_job_runs_and_is_kept(client, project):
    job = client.post("/api/jobs", json={"tool": "check", "params": {"files": ["frames", "agents"], "load": False}}).json()
    assert job["command"] == "opennve check config/frames.json config/agents.json"
    data = _finished(client, job["id"])
    assert data["state"] == "done", data["log"]
    assert data["report"]["ok"] is True
    assert any("frame t16" in line for line in data["log"])
    assert any("configuration is valid" in line for line in data["log"])
    # the log from a line on
    later = client.get(f"/api/jobs/{job['id']}?since=2").json()
    assert later["log"] == data["log"][2:]
    # kept after a restart of the server
    with TestClient(create_app(Project.open(project))) as other:
        assert job["id"] in [item["id"] for item in other.get("/api/jobs").json()]
        assert other.delete(f"/api/jobs/{job['id']}").json() == {"removed": job["id"]}
    assert not (project / ".neuroflow" / "jobs" / f"{job['id']}.json").exists()


def test_failing_job(client, project):
    (project / "config" / "frames.json").write_text('{"frames": [{"name": "x", "mode": "nothing"}]}')
    job = client.post("/api/jobs", json={"tool": "check", "params": {"files": ["frames"], "load": False}}).json()
    data = _finished(client, job["id"])
    assert data["state"] == "failed" and data["exit_code"] != 0


def test_progress_and_cancel(client, monkeypatch):
    script = ("import time\n"
              "for epoch in range(1, 4):\n"
              "    print(f'epoch {epoch}/10: loss 0.1', flush=True)\n"
              "print('progress \\r50 %\\r100 %', flush=True)\n"
              "time.sleep(30)\n")
    monkeypatch.setattr(tools.Job, "runner", [sys.executable, "-c", script])
    job = client.post("/api/jobs", json={"tool": "check", "params": {}}).json()
    end = time.time() + 20
    while time.time() < end:
        data = client.get(f"/api/jobs/{job['id']}").json()
        if len(data["log"]) >= 4:
            break
        time.sleep(0.1)
    assert data["state"] == "running"
    assert data["progress"] == pytest.approx(0.12 + 0.76 * 0.3)
    assert data["log"][-1] == "100 %"  # a line rewritten with \r: its last state
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 400  # still running
    client.post(f"/api/jobs/{job['id']}/cancel")
    assert _finished(client, job["id"], 15)["state"] == "cancelled"


def test_use_model(client, project):
    answer = client.post("/api/agents/use-model", json={"agent": "net", "model": "../models/net_int8.tflite", "new_name": "net_int8"})
    assert answer.status_code == 200, answer.text
    agents = json.loads((project / "config" / "agents.json").read_text())["agents"]
    assert [a["name"] for a in agents] == ["net", "net_int8"]
    assert agents[1]["model"] == "../models/net_int8.tflite" and agents[1]["frame"] == "t16"
    assert client.post("/api/agents/use-model", json={"agent": "net", "model": "x", "new_name": "net_int8"}).status_code == 400
    client.post("/api/agents/use-model", json={"agent": "net", "model": "../models/other.keras"})
    agents = json.loads((project / "config" / "agents.json").read_text())["agents"]
    assert agents[0]["model"] == "../models/other.keras"
