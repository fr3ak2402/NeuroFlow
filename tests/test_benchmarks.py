"""Saved benchmarks compared: jobs, kept and imported files, normalized."""

import json

import pytest
from fastapi.testclient import TestClient

from neuroflow import benchmarks, tools
from neuroflow.project import Project
from neuroflow.server import create_app


@pytest.fixture
def client(project):
    with TestClient(create_app(Project.open(project))) as client:
        yield client

SYSTEM = {"headline": "macOS 26.1 (arm64), Python 3.14.0", "short": "Apple M4 Max, 16 cores, 48 GB",
          "rows": [["model", "Mac Studio (Mac16,9)"], ["processor", "Apple M4 Max"], ["CPU", "16 logical CPUs"],
                   ["RAM", "48.0 GB"], ["GPU", "Apple M4 Max (40 cores)"]]}


def _usage(cpu, gpu, ram):
    return {"cpu_process": {"mean": cpu, "max": cpu}, "gpu": {"mean": gpu, "max": gpu} if gpu is not None else None,
            "ram_process_mb": {"mean": ram, "max": ram}}


AGENT_REPORT = {"agent": "insects", "model": "models/unet.tflite", "system": SYSTEM, "results": [
    {"requested": "cpu", "device": "cpu", "inputs": 512, "ms_per_input": 0.7, "inputs_per_second": 1400,
     "load_ms": 4, "agreement": 1.0, "error": None, "usage": _usage(9, 2, 1200)},
    {"requested": "gpu", "device": "gpu", "inputs": 512, "ms_per_input": 0.1, "inputs_per_second": 10000,
     "load_ms": 180, "agreement": 0.9994, "error": None},
]}
WORKFLOW_REPORT = {  # the benchmark.json of `opennve benchmark-workflow`: system_info() unchanged
    "date": "2026-12-01T10:00:00+01:00", "workflow": "insects", "recording": "data/flight.h5", "precision": "fp16",
    "system": {"platform": "Linux-6.8-x86_64", "machine": "x86_64", "python": "3.14.0", "processor": "AMD Ryzen 9 7950X",
               "logical_cpus": 32, "physical_cores": 16, "memory": {"total": 64 * 2**30}, "gpus": [], "npus": []},
    "model": [{"requested": "cpu", "inputs_per_second": 3000}],
    "workflows": [
        {"setting": "cpu", "seconds": 30.0, "tiles_per_second": 5000, "speedup": 1.0, "same_events": 1.0,
         "inputs_per_device": {"cpu": 150000}, "fell_back": False, "usage": _usage(95, None, 900)},
        {"setting": "gpu", "seconds": 31.0, "tiles_per_second": 4800, "speedup": 0.97, "same_events": 1.0,
         "inputs_per_device": {"cpu": 150000}, "fell_back": True},
    ],
}


def test_normalize():
    model = benchmarks.normalize(AGENT_REPORT, "2026-12-03T10:00:00+01:00")
    assert model["kind"] == "model" and model["name"] == "insects" and model["detail"] == "unet.tflite"
    assert model["machine"]["label"] == "Mac Studio" and model["machine"]["processor"] == "Apple M4 Max"
    assert model["rows"][0] == {"key": "cpu", "runs_on": "cpu", "error": None, "inputs_per_second": 1400, "ms_per_input": 0.7,
                                "load_ms": 4, "agreement": 100.0, "cpu": 9, "gpu": 2, "ram_mb": 1200}
    assert model["rows"][1]["cpu"] is None
    workflow = benchmarks.normalize(WORKFLOW_REPORT)
    assert workflow["kind"] == "workflow" and workflow["created"].startswith("2026-12-01")
    assert workflow["machine"]["label"] == "AMD Ryzen 9 7950X" and "RAM" in dict(workflow["machine"]["rows"])
    assert workflow["rows"][0]["model_inputs_per_second"] == 3000 and workflow["rows"][1]["fell_back"]
    assert workflow["rows"][0]["same_events"] == 100.0 and workflow["rows"][0]["ram_mb"] == 900
    # opennve benchmark --json: the results alone; a job file
    assert benchmarks.normalize(AGENT_REPORT["results"])["machine"]["label"] == "unknown computer"
    assert benchmarks.normalize({"tool": "benchmark", "created": "x", "report": AGENT_REPORT})["created"] == "x"
    with pytest.raises(ValueError):
        benchmarks.normalize({"cameras": []})


def test_api(client, project):
    # a finished benchmark job (as the Models page leaves it)
    manager = client.app.state.jobs
    job = tools.Job(manager.project, "benchmark", {"agent": "insects"}, job_id="bench1")
    job.state, job.report, job.created = "done", AGENT_REPORT, "2026-12-03T10:00:00+01:00"
    manager.jobs[job.id] = job
    # imported from another computer, and the output of the openNVE command line
    (project / "benchmarks").mkdir()
    (project / "benchmarks" / "ryzen.json").write_text(json.dumps(WORKFLOW_REPORT))
    (project / "benchmarks" / "broken.json").write_text("{nothing")
    (project / "output" / "benchmark_1").mkdir(parents=True)
    (project / "output" / "benchmark_1" / "benchmark.json").write_text(json.dumps(WORKFLOW_REPORT))

    data = client.get("/api/benchmarks").json()
    items = {item["id"]: item for item in data["benchmarks"]}
    assert set(items) == {"job:bench1", "file:benchmarks/ryzen.json", "file:benchmarks/broken.json",
                          "file:output/benchmark_1/benchmark.json"}
    assert items["job:bench1"]["kind"] == "model" and items["job:bench1"]["source"] == "job"
    assert items["file:benchmarks/ryzen.json"]["kind"] == "workflow" and "error" in items["file:benchmarks/broken.json"]
    assert [m["key"] for m in data["metrics"]["model"]][:2] == ["inputs_per_second", "ms_per_input"]
    assert {"cpu", "gpu", "ram_mb"} <= {m["key"] for m in data["metrics"]["workflow"]}

    # keep the job with a label, rename it, download it, import it again
    kept = client.post("/api/benchmarks/keep", json={"id": "job:bench1", "label": "Studio"}).json()["path"]
    assert kept.startswith("benchmarks/Mac_Studio_insects_20261203_1000") and (project / kept).exists()
    items = {item["id"]: item for item in client.get("/api/benchmarks").json()["benchmarks"]}
    assert items[f"file:{kept}"]["label"] == "Studio" and items[f"file:{kept}"]["kind"] == "model"
    assert client.post("/api/benchmarks/label", json={"id": f"file:{kept}", "label": "M4 Max"}).status_code == 200
    assert json.loads((project / kept).read_text())["label"] == "M4 Max"
    assert client.post("/api/benchmarks/label", json={"id": "job:bench1", "label": "x"}).status_code == 400
    answer = client.get("/api/benchmarks/download", params={"id": "job:bench1"})
    assert answer.status_code == 200 and "attachment" in answer.headers["content-disposition"]
    assert benchmarks.normalize(answer.json())["name"] == "insects"
    assert client.get("/api/benchmarks/download", params={"id": "file:../secret.json"}).status_code in (400, 404)
    assert client.get("/api/benchmarks/download", params={"id": "job:nope"}).status_code == 404
