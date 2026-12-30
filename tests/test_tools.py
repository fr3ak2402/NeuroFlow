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


def test_workflow_benchmark_offers_gpu_and_npu():
    from neuroflow.tools import TOOLS

    tool = next(item for item in TOOLS if item["command"] == "benchmark-workflow")
    settings = next(field for field in tool["fields"] if field["name"] == "settings")
    assert "gpu+npu" in settings["choices"]


def test_tool_list_and_command(client):
    ids = [item["id"] for item in client.get("/api/tools").json()]
    assert ids == ["quantize", "compile", "transfer", "benchmark", "workflow-benchmark", "tile-thresholds", "tile-filter", "evaluate", "check"]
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
        "agent": "net", "devices": ["cpu", "gpu", "npu"], "together": True}}).json()
    assert answer["command"] == "opennve benchmark config/agents.json --agent net --devices cpu,gpu,npu,cpu+gpu"
    answer = client.post("/api/tools/command", json={"tool": "benchmark", "params": {"agent": "net", "devices": [], "together": True}}).json()
    assert answer["command"] == "opennve benchmark config/agents.json --agent net --devices cpu+gpu"
    answer = client.post("/api/tools/command", json={"tool": "benchmark", "params": {"agent": "net", "devices": [], "together": False}}).json()
    assert answer["command"] is None and "at least one" in answer["error"]
    answer = client.post("/api/tools/command", json={"tool": "transfer", "params": {
        "source": "w.weights.h5", "to": "UNet", "set": "a=1 b=softmax"}}).json()
    assert answer["command"] == "opennve transfer w.weights.h5 --to UNet --set a=1 --set b=softmax"
    answer = client.post("/api/tools/command", json={"tool": "workflow-benchmark", "params": {
        "workflow": "insects", "settings": ["cpu", "gpu+cpu"], "quick": True, "recording": "data/recording.h5"}}).json()
    assert answer["command"] == ("opennve benchmark-workflow config/workflows.json --workflow insects --settings cpu,gpu+cpu "
                                 "--recording data/recording.h5 --quick"), answer
    answer = client.post("/api/tools/command", json={"tool": "workflow-benchmark", "params": {
        "workflow": "insects", "settings": ["cpu"], "profile": True}}).json()
    assert answer["command"].endswith("--settings cpu --profile"), answer
    answer = client.post("/api/tools/command", json={"tool": "workflow-benchmark", "params": {
        "workflow": "insects", "settings": ["gpu"], "batch_sizes": "8,32,64"}}).json()
    assert answer["command"].endswith("--settings gpu --batch-size 8,32,64"), answer
    answer = client.post("/api/tools/command", json={"tool": "workflow-benchmark", "params": {
        "workflow": "insects", "settings": ["gpu"], "batch_sizes": "64", "accelerator_threads": "2,3"}}).json()
    assert answer["command"].endswith("--batch-size 64 --accelerator-threads 2,3"), answer
    assert client.post("/api/jobs", json={"tool": "nothing"}).status_code == 400


def test_compile_command(client):
    # the target is always passed; Hailo options only for Hailo targets, the DPU only for Kria
    answer = client.post("/api/tools/command", json={"tool": "compile", "params": {
        "agent": "net", "data": ["data/recording.h5"], "optimization_level": 2, "arch": "dpu/arch.json"}}).json()
    assert answer["command"] == ("opennve compile config/agents.json --agent net --target hailo8l --data data/recording.h5 "
                                 "--optimization-level 2 --frames config/frames.json"), answer
    answer = client.post("/api/tools/command", json={"tool": "compile", "params": {
        "agent": "net", "target": "kria", "data": ["data/recording.h5"], "optimization_level": 2, "arch": "dpu/arch.json",
        "compiler_python": "/opt/vitis/bin/python"}}).json()
    assert answer["command"] == ("opennve compile config/agents.json --agent net --target kria --data data/recording.h5 "
                                 "--compiler-python /opt/vitis/bin/python --arch dpu/arch.json --frames config/frames.json")
    answer = client.post("/api/tools/command", json={"tool": "compile", "params": {
        "agent": "net", "target": "gpu", "data": ["data/recording.h5"]}}).json()
    assert answer["command"] is None and "Target" in answer["error"]


def test_compile_status(client, monkeypatch):
    agents = pytest.importorskip("opennve.agents")
    if not hasattr(agents, "compiler_status"):
        pytest.skip("this openNVE has no opennve compile")
    from opennve.agents import compile as compile_module

    monkeypatch.setattr(compile_module, "native_platform", lambda: (False, "only on Linux x86_64"))
    status = client.get("/api/tools/compile/status").json()
    assert status["available"] and not status["native"] and status["reason"] == "only on Linux x86_64"
    assert "kria" in [target["name"] for target in status["targets"]]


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
    # a compiled model: the plugin's backend and device, not those of the original agent
    agents[0].update(backend="tflite", device="gpu")
    (project / "config" / "agents.json").write_text(json.dumps({"agents": agents}))
    client.post("/api/agents/use-model", json={"agent": "net", "model": "../models/net_hailo8l.hef", "new_name": "net_hailo8l"})
    agents = json.loads((project / "config" / "agents.json").read_text())["agents"]
    assert agents[-1]["model"] == "../models/net_hailo8l.hef" and "backend" not in agents[-1] and "device" not in agents[-1]
    assert agents[0]["device"] == "gpu"


def test_system_summary(client):
    from neuroflow.system import summary

    info = {
        "os": {"name": "macOS 27.2.1"}, "machine": "arm64", "python": "3.14.10", "model": "Mac Studio (2025)",
        "model_identifier": "Mac16,9",
        "processor": "Apple M4 Max", "logical_cpus": 16, "physical_cores": 16, "usable_cpus": 16,
        "memory": {"total": 48 * 1024 ** 3, "available": None, "limit": None},
        "gpus": [{"type": "gpu", "name": "Apple M4 Max", "vendor": "Apple", "memory": None, "driver": "40 cores"}],
        "npus": [{"type": "npu", "name": "Apple Neural Engine", "vendor": "Apple", "memory": None, "driver": None}],
        "litert": {"version": "2.4.1", "compiled_model": True, "gpu": "Metal", "npu": []},
        "pytorch": {"installed": False},
    }
    result = summary(info, "1.3.0", "335.2026")
    assert result["text"].splitlines() == [
        "macOS 27.2.1 (arm64), Python 3.14.10, openNVE 1.3.0 (build 335.2026)",
        "  model       Mac Studio (2025) (Mac16,9)",
        "  processor   Apple M4 Max",
        "  CPU         16 logical CPUs, 16 physical cores, openNVE uses 16",
        "  RAM         48.0 GB",
        "  GPU         Apple M4 Max (40 cores)",
        "  NPU         Apple Neural Engine",
        "  LiteRT      2.4.1: GPU via Metal",
    ]
    assert result["short"] == "Mac Studio (2025), Apple M4 Max, 16 CPUs, 48.0 GB RAM, macOS 27.2.1"
    # the server: this computer, in the background
    data = client.get("/api/system?wait=15").json()
    assert data["ready"] and data.get("error") is None, data
    assert data["rows"][0][0] in ("model", "processor") and "openNVE" in data["headline"]


def test_evaluate_job(client, project):
    import numpy as np

    h5py = pytest.importorskip("h5py")
    import opennve

    if not hasattr(opennve, "evaluate_events"):
        pytest.skip("openNVE without evaluate_events")
    rng = np.random.default_rng(0)
    count = 4000
    t = np.sort(rng.integers(1_000_000, 3_000_000, count))
    x, y = rng.integers(0, 64, count), rng.integers(0, 32, count)
    p = rng.integers(0, 2, count)
    labels = np.where(x < 20, 2, 0)
    (project / "data").mkdir(exist_ok=True)
    with h5py.File(project / "data" / "labeled.h5", "w") as file:
        group = file.create_group("events")
        for name, values in dict(t=t, x=x.astype(np.uint16), y=y.astype(np.uint16), p=p.astype(np.uint8), l=labels.astype(np.int32)).items():
            group.create_dataset(name, data=values)
        group.attrs["width"], group.attrs["height"] = 64, 32
    found = (x < 24) & (rng.random(count) < 0.9)  # some misses, some false positives at x 20..23
    (project / "output").mkdir(exist_ok=True)
    rows = ["t,x,y,p,l"] + [f"{a},{b},{c},{d},2" for a, b, c, d in zip(t[found], x[found], y[found], p[found])]
    (project / "output" / "found.csv").write_text("\n".join(rows) + "\n")

    assert {"path": "output/found.csv", "size": (project / "output" / "found.csv").stat().st_size} in client.get("/api/project").json()["tables"]
    params = {"predictions": "output/found.csv", "reference": "data/labeled.h5", "labels": "2", "output": "output/evaluation.json"}
    answer = client.post("/api/tools/command", json={"tool": "evaluate", "params": params}).json()
    assert answer["command"] == "opennve evaluate output/found.csv data/labeled.h5 --labels 2 --output output/evaluation.json"
    bad = client.post("/api/tools/command", json={"tool": "evaluate", "params": {**params, "labels": "insect"}}).json()
    assert "numbers" in bad["error"]
    data = _finished(client, client.post("/api/jobs", json={"tool": "evaluate", "params": params}).json()["id"])
    assert data["state"] == "done", data["log"]
    report = data["report"]
    positive = labels == 2
    assert report["tp"] == int((found & positive).sum()) and report["fp"] == int((found & ~positive).sum())
    assert report["fn"] == int((~found & positive).sum())
    assert 0.8 < report["recall"] < 1 and report["precision"] < 1
    assert len(report["maps"]["fp"]) == 32 and len(report["maps"]["fp"][0]) == 64
    assert json.loads((project / "output" / "evaluation.json").read_text())["tp"] == report["tp"]
    assert any("precision" in line for line in data["log"])
