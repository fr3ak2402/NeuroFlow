"""tools/embed_opennve.py: NeuroFlow wheels with openNVE inside; the warning for a second openNVE."""

import base64
import hashlib
import importlib.util
import json
import pathlib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("embed_opennve", ROOT / "tools" / "embed_opennve.py")
embed_opennve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(embed_opennve)


def _wheel(path, name, version, tag, files, metadata, entry_points="", licenses=()):
    info = f"{name}-{version}.dist-info"
    with zipfile.ZipFile(path, "w") as wheel:
        for file, data in files.items():
            wheel.writestr(file, data)
        wheel.writestr(f"{info}/METADATA", metadata)
        wheel.writestr(f"{info}/WHEEL", f"Wheel-Version: 1.0\nRoot-Is-Purelib: {'true' if tag == 'py3-none-any' else 'false'}\nTag: {tag}\n")
        if entry_points:
            wheel.writestr(f"{info}/entry_points.txt", entry_points)
        for license_name in licenses:
            wheel.writestr(f"{info}/licenses/{license_name}", "license text")
        wheel.writestr(f"{info}/RECORD", "")
    return path


def _neuroflow(folder):
    return _wheel(folder / "neuroflow-1.1.0-py3-none-any.whl", "neuroflow", "1.1.0", "py3-none-any",
                  {"neuroflow/__init__.py": "", "neuroflow/static/index.html": "<html>"},
                  "Metadata-Version: 2.4\nName: neuroflow\nVersion: 1.1.0\nRequires-Python: >=3.14\n"
                  "Requires-Dist: opennve>=1.2\nRequires-Dist: fastapi>=0.115\n"
                  "Requires-Dist: pytest>=8; extra == 'test'\nProvides-Extra: test\n\nNeuroFlow readme\n",
                  "[console_scripts]\nneuroflow = neuroflow.cli:main\n")


def _opennve(folder, tag="cp314-cp314-macosx_11_0_arm64"):
    return _wheel(folder / f"opennve-2.0.0-{tag}.whl", "opennve", "2.0.0", tag,
                  {"opennve/__init__.py": "__version__ = '2.0.0'", "neuromorphic_drivers/__init__.py": "",
                   "neuromorphic_drivers/neuromorphic_drivers.so": b"\x00binary"},
                  "Metadata-Version: 2.4\nName: opennve\nVersion: 2.0.0\nRequires-Python: >=3.14\n"
                  "Requires-Dist: numpy>=1.26\n"
                  "Requires-Dist: ai-edge-litert-sdk-apple-coreai>=2.5; (sys_platform == 'darwin') and extra == \"npu-apple\"\n"
                  "Requires-Dist: pytest>=8; extra == \"test\"\nRequires-Dist: pytest>=8; extra == \"all\"\n"
                  "Provides-Extra: npu-apple\nProvides-Extra: test\nProvides-Extra: all\n",
                  "[console_scripts]\nopennve = opennve.cli:main\nndls=neuromorphic_drivers:print_device_list\n",
                  licenses=("neuromorphic_drivers/LICENSE",))


def test_embed(tmp_path):
    neuroflow = _neuroflow(tmp_path)
    for tag in ("cp314-cp314-macosx_11_0_arm64", "cp314-cp314-win_amd64"):
        target = embed_opennve.embed(neuroflow, _opennve(tmp_path, tag), tmp_path / "out")
        assert target.name == f"neuroflow-1.1.0-{tag}.whl"
        with zipfile.ZipFile(target) as wheel:
            names = wheel.namelist()
            info = "neuroflow-1.1.0.dist-info"
            assert {"neuroflow/static/index.html", "opennve/__init__.py", "neuromorphic_drivers/neuromorphic_drivers.so",
                    f"{info}/licenses/opennve/neuromorphic_drivers/LICENSE"} <= set(names)
            assert not any(name.startswith("opennve-2.0.0.dist-info") for name in names)
            metadata = wheel.read(f"{info}/METADATA").decode()
            requirements = [line for line in metadata.splitlines() if line.startswith("Requires-Dist:")]
            assert not any("opennve" in line for line in requirements)
            assert "Requires-Dist: numpy>=1.26" in requirements and "Requires-Dist: fastapi>=0.115" in requirements
            assert "Provides-Extra: npu-apple" in metadata and "Provides-Extra: all" not in metadata
            assert sum("pytest" in line for line in requirements) == 1  # only NeuroFlow's test extra
            assert metadata.rstrip().endswith("NeuroFlow readme")
            entry_points = wheel.read(f"{info}/entry_points.txt").decode()
            assert all(name in entry_points for name in ("neuroflow =", "opennve =", "ndls="))
            assert f"Tag: {tag}" in wheel.read(f"{info}/WHEEL").decode()
            assert json.loads(wheel.read("neuroflow/_embedded.json"))["opennve"] == "2.0.0"
            # every file is in RECORD with its hash
            record = dict(line.split(",", 1) for line in wheel.read(f"{info}/RECORD").decode().splitlines())
            for name in names:
                if name.endswith("/RECORD"):
                    continue
                digest = base64.urlsafe_b64encode(hashlib.sha256(wheel.read(name)).digest()).rstrip(b"=").decode()
                assert record[name].startswith(f"sha256={digest},")


def test_main_takes_folders(tmp_path, capsys):
    neuroflow = _neuroflow(tmp_path)
    folder = tmp_path / "opennve"
    folder.mkdir()
    _opennve(folder)
    _opennve(folder, "cp314-cp314-manylinux_2_28_x86_64")
    assert embed_opennve.main([str(neuroflow), str(folder), "--out", str(tmp_path / "out")]) == 0
    assert len(list((tmp_path / "out").glob("neuroflow-*.whl"))) == 2


def test_conflict_warning(monkeypatch):
    from neuroflow import embedded

    monkeypatch.setattr(embedded, "embedded_opennve", lambda: "2.0.0")
    monkeypatch.setattr(embedded, "separate_opennve", lambda: "1.2.0")
    assert "pip uninstall opennve" in embedded.conflict()
    monkeypatch.setattr(embedded, "separate_opennve", lambda: None)
    assert embedded.conflict() is None
    monkeypatch.setattr(embedded, "embedded_opennve", lambda: None)
    monkeypatch.setattr(embedded, "separate_opennve", lambda: "2.0.0")
    assert embedded.conflict() is None  # openNVE as a package of its own: no warning
