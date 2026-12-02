import json

from fastapi.testclient import TestClient

from neuroflow.project import Project
from neuroflow.server import create_app


def _client(project):
    return TestClient(create_app(Project.open(project)))


def test_list_upload_preview(project):
    with _client(project) as client:
        root = client.get("/api/files").json()
        names = [entry["name"] for entry in root["entries"]]
        assert "config" in names and root["entries"][0]["kind"] == "folder"  # folders first
        assert any(place["path"] == "config" for place in root["places"])
        # upload into a new subfolder, streamed
        data = "t,x,y,p\n" + "".join(f"{i},{i % 7},{i % 5},1\n" for i in range(500))
        answer = client.put("/api/files/upload", params={"folder": "", "name": "output/run1/events.csv"}, content=data.encode())
        assert answer.status_code == 200, answer.text
        assert answer.json()["path"] == "output/run1/events.csv" and answer.json()["kind"] == "table"
        # no overwrite unless asked; no temporary files left
        assert client.put("/api/files/upload", params={"name": "output/run1/events.csv"}, content=b"x").status_code == 409
        assert client.put("/api/files/upload", params={"name": "output/run1/events.csv", "overwrite": True}, content=data.encode()).status_code == 200
        assert sorted(p.name for p in (project / "output" / "run1").iterdir()) == ["events.csv"]
        table = client.get("/api/files/preview", params={"path": "output/run1/events.csv"}).json()
        assert table["preview"] == "table" and table["columns"] == ["t", "x", "y", "p"]
        assert table["total_rows"] == 500 and len(table["rows"]) == 200 and table["truncated"]
        assert client.get("/api/files/preview", params={"path": "config/frames.json"}).json()["preview"] == "json"
        raw = client.get("/api/files/raw", params={"path": "output/run1/events.csv", "download": True})
        assert raw.content == data.encode() and "attachment" in raw.headers["content-disposition"]
        found = client.get("/api/files", params={"search": "EVENTS"}).json()["entries"]
        assert [entry["path"] for entry in found] == ["output/run1/events.csv"]


def test_change_and_trash(project):
    with _client(project) as client:
        assert client.post("/api/files/folder", json={"folder": "", "name": "data2"}).json()["kind"] == "folder"
        assert client.post("/api/files/folder", json={"folder": "", "name": "data2"}).status_code == 400
        client.put("/api/files/upload", params={"folder": "data2", "name": "a.txt"}, content=b"hello")
        assert client.post("/api/files/rename", json={"path": "data2/a.txt", "name": "b.txt"}).json()["path"] == "data2/b.txt"
        client.post("/api/files/folder", json={"folder": "", "name": "archive"})
        assert client.post("/api/files/move", json={"paths": ["data2/b.txt"], "folder": "archive"}).json()[0]["path"] == "archive/b.txt"
        # delete: into the trash, then back
        assert client.post("/api/files/delete", json={"paths": ["archive/b.txt"]}).json() == {"deleted": ["archive/b.txt"]}
        assert not (project / "archive" / "b.txt").exists()
        trash = client.get("/api/files/trash").json()
        assert [item["origin"] for item in trash] == ["archive/b.txt"] and trash[0]["size"] == 5
        assert client.post("/api/files/trash/restore", json={"ids": [trash[0]["id"]]}).json()[0]["path"] == "archive/b.txt"
        assert (project / "archive" / "b.txt").read_bytes() == b"hello" and client.get("/api/files/trash").json() == []
        client.post("/api/files/delete", json={"paths": ["archive"]})
        assert client.post("/api/files/trash/empty", json={}).json()["removed"] == 1
        assert client.get("/api/files/trash").json() == []
        # the trash and .neuroflow are hidden unless asked for
        assert ".neuroflow" not in [e["name"] for e in client.get("/api/files").json()["entries"]]


def test_paths_stay_in_the_project(project):
    with _client(project) as client:
        for path in ("../", "../x", "/etc", "a/../../b", "~/x"):
            assert client.get("/api/files", params={"path": path}).status_code == 400, path
        assert client.put("/api/files/upload", params={"name": "../evil.txt"}, content=b"x").status_code == 400
        assert client.put("/api/files/upload", params={"folder": "..", "name": "evil.txt"}, content=b"x").status_code == 400
        assert client.post("/api/files/rename", json={"path": "config", "name": "../x"}).status_code == 400
        assert client.post("/api/files/delete", json={"paths": [""]}).status_code == 400
        assert client.get("/api/files/preview", params={"path": "missing.txt"}).status_code == 404
        assert not (project.parent / "evil.txt").exists()
