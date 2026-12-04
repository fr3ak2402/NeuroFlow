"""The openNVE plugins in the settings (GET /api/plugins)."""

import pytest
from fastapi.testclient import TestClient

from neuroflow.project import Project
from neuroflow.server import create_app

plugins = pytest.importorskip("opennve.plugins")


def test_installed_and_available(project, monkeypatch):
    hailo = plugins.InstalledPlugin("hailo", "1.0.2", "opennve-hailo", plugins.Plugin("hailo", description="Hailo accelerators"))
    broken = plugins.InstalledPlugin("mine", "0.1", "opennve-mine", error="No module named 'mine_driver'")
    monkeypatch.setattr(plugins, "installed_plugins", lambda reload=False: {"hailo": hailo, "mine": broken})
    with TestClient(create_app(Project.open(project))) as client:
        data = client.get("/api/plugins").json()
    assert data["available"]
    by_name = {item["name"]: item for item in data["plugins"]}
    assert by_name["hailo"]["installed"] and by_name["hailo"]["version"] == "1.0.2"
    assert by_name["hailo"]["backends"] == ["hailo"] and by_name["hailo"]["suffixes"] == [".hef"]
    assert by_name["mine"]["installed"] and by_name["mine"]["error"].startswith("No module") and not by_name["mine"]["in_catalog"]
    assert not by_name["vitis"]["installed"] and by_name["vitis"]["install"] == "opennve plugin install vitis"
    assert by_name["vitis"]["repository"].startswith("https://github.com/")
