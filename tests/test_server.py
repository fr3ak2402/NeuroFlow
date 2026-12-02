"""The API of the NeuroFlow server, with a synthetic recording."""

import json
import struct
import time

import pytest
from fastapi.testclient import TestClient

from neuroflow.project import Project
from neuroflow.server import create_app


@pytest.fixture
def client(project):
    app = create_app(Project.open(project))
    with TestClient(app) as client:
        yield client


def _message(data: bytes) -> tuple[dict, bytes]:
    (length,) = struct.unpack(">I", data[:4])
    return json.loads(data[4 : 4 + length]), data[4 + length :]


def _wait(client, url, until, timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data = client.get(url).json()
        if until(data):
            return data
        time.sleep(0.1)
    raise AssertionError(f"{url}: {data}")


def test_project(client):
    data = client.get("/api/project").json()
    assert data["frames"] == ["t16"] and data["workflows"] == ["preview"]
    assert data["files"]["frames"] == "config/frames.json" and data["files"]["cameras"] is None
    assert [r["path"] for r in data["recordings"]] == ["data/recording.h5"]
    info = client.get("/api/info").json()
    assert info["neuroflow"] and info["project"]["name"]


def test_live_view_of_a_recording(client):
    """Start: images with statistics over the WebSocket; frame configuration with tiles; stop."""
    status = client.post("/api/live/start", json={"source": {"recording": "data/recording.h5", "speed": 4},
                                                  "window_ms": 40, "frame": "t16"}).json()
    assert status["running"] and status["source"] == "recording data/recording.h5"
    with client.websocket_connect("/api/live/stream") as socket:
        header, jpeg = _message(socket.receive_bytes())
        header2, _ = _message(socket.receive_bytes())
    assert jpeg[:2] == b"\xff\xd8"  # JPEG
    assert header["frame"] == "t16" and header["width"] == 64 and header["window_ms"] == 40
    assert header["events"] > 0 and header["tiles"] > 0 and header2["frames"] > header["frames"]
    assert client.post("/api/live/stop").json()["running"] is False


def test_recording_slider(client):
    """Length of a recording, start at a position, jump while the view runs."""
    from opennve.recordings.reader import RecordingReader

    if not hasattr(RecordingReader, "seek"):
        pytest.skip("openNVE without seek() (openNVE PR: recordings time_range and seek)")
    info = client.get("/api/recordings/info", params={"path": "data/recording.h5"}).json()
    assert info["seekable"] and 1.99 < info["duration_s"] <= 2.0 and info["width"] == 64
    assert client.get("/api/recordings/info", params={"path": "missing.h5"}).status_code == 404

    client.post("/api/live/start", json={"source": {"recording": "data/recording.h5", "start_s": 1.5, "loop": False, "speed": 0.25},
                                         "window_ms": 40})
    with client.websocket_connect("/api/live/stream") as socket:
        header, _ = _message(socket.receive_bytes())
    assert 1.45 <= header["position_s"] <= 1.6 and header["duration_s"] == info["duration_s"]
    assert client.post("/api/live/seek", json={"position_s": 0.2}).status_code == 200
    with client.websocket_connect("/api/live/stream") as socket:
        positions = [_message(socket.receive_bytes())[0]["position_s"] for _ in range(4)]
    assert min(positions) < 0.6
    client.post("/api/live/stop")
    assert client.post("/api/live/seek", json={"position_s": 1}).status_code == 400


def test_slow_motion_and_jump(client):
    """At 0.01x a 100 ms window takes 10 s; a jump does not wait for it."""
    import time

    from opennve.recordings.reader import RecordingReader

    if not hasattr(RecordingReader, "seek"):
        pytest.skip("openNVE without seek()")
    client.post("/api/live/start", json={"source": {"recording": "data/recording.h5", "loop": False, "speed": 0.01},
                                         "window_ms": 100})
    with client.websocket_connect("/api/live/stream") as socket:
        first, _ = _message(socket.receive_bytes())
        assert first["position_s"] < 0.1
        began = time.perf_counter()
        assert client.post("/api/live/seek", json={"position_s": 1.5}).status_code == 200
        header, _ = _message(socket.receive_bytes())
    assert 1.45 <= header["position_s"] <= 1.6 and time.perf_counter() - began < 3
    client.post("/api/live/stop")


def test_overlays_change_while_running(client):
    client.post("/api/live/start", json={"source": {"recording": "data/recording.h5", "speed": 4}, "frame": "t16"})
    status = client.post("/api/live/display", json={"detections": False, "tiles": False}).json()
    assert status["settings"]["detections"] is False and status["settings"]["tiles"] is False
    assert status["settings"]["pixels"] is True and status["running"]
    assert client.post("/api/live/display", json={"frame": "x"}).status_code == 400
    assert client.post("/api/live/display", json={"pixels": "no"}).status_code == 400
    client.post("/api/live/stop")


def test_draw_results_switches():
    """Detected tiles and target pixels are drawn only when switched on; the counts stay."""
    from types import SimpleNamespace

    import numpy as np

    from neuroflow import render

    pixels = np.zeros(2, dtype=[("x", "<u2"), ("y", "<u2")])
    pixels["x"], pixels["y"] = [3, 4], [5, 6]
    tile = SimpleNamespace(x=0, y=0, width=16, height=16)
    result = SimpleNamespace(predictions=[SimpleNamespace(selected=True, pixels=pixels, tile=tile, label=None)])
    for tiles, target in ((True, True), (False, True), (True, False), (False, False)):
        image = np.zeros((32, 32, 3), np.uint8)
        counts = render.draw_results(image, [result], tiles, target)
        assert counts["selected_tiles"] == 1 and counts["target_pixels"] == 2
        assert (tuple(image[0, 8]) == render.SELECTED_COLOR) == tiles
        assert (tuple(image[5, 3]) == render.PIXEL_COLOR) == target


def test_live_view_errors(client):
    assert client.post("/api/live/start", json={"source": {}}).status_code == 400
    assert client.post("/api/live/start", json={"source": {"recording": "x.h5"}, "colour": 1}).status_code == 400
    client.post("/api/live/start", json={"source": {"recording": "missing.h5"}})
    status = _wait(client, "/api/live/status", lambda s: s["error"])
    assert "recording not found" in status["error"]
    client.post("/api/live/start", json={"source": {"camera": "left"}})
    assert "no camera named 'left'" in _wait(client, "/api/live/status", lambda s: s["error"])["error"]


def test_step_catalog(client):
    steps = {step["type"]: step for step in client.get("/api/steps").json()}
    assert {"recording", "camera", "frames", "tiles", "agent", "write", "preview"} <= set(steps)
    assert "callback" not in steps
    assert steps["recording"]["kind"] == "source" and steps["write"]["kind"] == "sink"
    frames = {p["name"]: p for p in steps["frames"]["parameters"]}
    assert frames["frame"]["reference"] == "frame"
    write = {p["name"]: p for p in steps["write"]["parameters"]}
    assert write["format"]["choices"] == ["csv", "jsonl", "hdf5"] and write["format"]["default"] == "csv"


def test_save_and_run_a_workflow(client, project):
    """Save with node positions (kept out of workflows.json), run with the preview step, stop."""
    data = client.get("/api/workflows").json()
    assert data["path"] == "config/workflows.json" and data["workflows"][0]["name"] == "preview"
    layout = {"preview": {"positions": [[0, 0], [250, 0], [500, 0], [750, 0]]}}
    assert client.put("/api/workflows", json={"workflows": data["workflows"], "layout": layout}).status_code == 200
    saved = json.loads((project / "config" / "workflows.json").read_text())
    assert saved["workflows"][0]["steps"] == data["workflows"][0]["steps"]
    assert client.get("/api/workflows").json()["layout"] == layout

    status = client.post("/api/workflows/preview/start").json()
    assert status["name"] == "preview"
    with client.websocket_connect("/api/live/stream") as socket:
        header, _ = _message(socket.receive_bytes())
    assert header["source"] == "workflow preview" and header["events"] > 0
    runs = _wait(client, "/api/runs", lambda runs: runs and not runs[0]["running"])
    assert runs[0]["error"] is None
    steps = {step["name"]: step for step in runs[0]["statistics"]["steps"]}
    assert steps["write"]["items"] == 10  # 2 s in blocks of 200 ms
    assert (project / "output" / "preview.jsonl").is_file()


def test_invalid_workflows_are_refused(client, project):
    before = (project / "config" / "workflows.json").read_text()
    bad = {"workflows": [{"name": "x", "steps": [{"type": "frames"}], "colour": 1}]}
    response = client.put("/api/workflows", json=bad)
    assert response.status_code == 400 and "colour" in response.json()["detail"]
    twice = {"workflows": [{"name": "x", "steps": [{"type": "log"}]}] * 2}
    assert "two workflows" in client.put("/api/workflows", json=twice).json()["detail"]
    assert (project / "config" / "workflows.json").read_text() == before
    assert client.post("/api/workflows/missing/start").status_code == 404


def test_user_settings(client, user_settings):
    data = client.get("/api/settings").json()
    assert data["settings"] == {"theme": "system"} and data["path"].startswith(str(user_settings))
    assert client.put("/api/settings", json={"theme": "light"}).json()["settings"]["theme"] == "light"
    assert json.loads((user_settings / "settings.json").read_text()) == {"theme": "light"}
    assert client.get("/api/settings").json()["settings"]["theme"] == "light"
    assert client.put("/api/settings", json={"theme": "pink"}).status_code == 400
    assert client.put("/api/settings", json={"colour": 1}).status_code == 400
    (user_settings / "settings.json").write_text("{broken")
    assert client.get("/api/settings").json()["settings"] == {"theme": "system"}


def test_frontend_or_hint(client):
    response = client.get("/")
    assert response.status_code == 200 and "NeuroFlow" in response.text
    assert client.get("/api/missing").status_code == 404
