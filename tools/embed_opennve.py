"""Embeds openNVE into the NeuroFlow wheel, so that installing NeuroFlow is enough.

openNVE is built per platform (its wheels contain the compiled camera drivers of
neuromorphic_drivers), NeuroFlow is pure Python. For every openNVE wheel this script writes a
NeuroFlow wheel with the same platform tags that contains:

- everything of the NeuroFlow wheel (the neuroflow package with its built user interface)
- everything of the openNVE wheel except its metadata (the opennve and neuromorphic_drivers
  packages, the compiled extension)
- the dependencies of both (NeuroFlow's "opennve" requirement replaced by those of openNVE), the
  extras of openNVE (neuroflow[npu-apple], neuroflow[tensorflow], ...; not its development extras
  test, dev and all) and of NeuroFlow
- the console scripts and other entry points of both (neuroflow, opennve, ndls, ...)
- the licenses of openNVE and its bundled packages (licenses/opennve/...)
- neuroflow/_embedded.json: the embedded openNVE version

pip then picks the wheel of the platform: pip install --find-links <folder> neuroflow

Usage:
    python tools/embed_opennve.py dist/neuroflow-*.whl OPENNVE_WHEEL_OR_FOLDER... --out embedded
"""

from __future__ import annotations

import argparse
import base64
import email.parser
import email.policy
import hashlib
import json
import pathlib
import re
import sys
import zipfile


def _normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_name(requirement: str) -> str:
    match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
    return _normalize(match.group(1)) if match else ""


def _dist_info(names: list[str]) -> str:
    folders = {name.split("/")[0] for name in names if name.split("/")[0].endswith(".dist-info")}
    if len(folders) != 1:
        raise SystemExit(f"expected one .dist-info folder, found {sorted(folders)}")
    return folders.pop()


def _read_wheel(path: pathlib.Path) -> dict:
    with zipfile.ZipFile(path) as wheel:
        names = wheel.namelist()
        info = _dist_info(names)
        files = {name: wheel.read(name) for name in names if not name.endswith("/")}
    metadata = email.parser.BytesParser(policy=email.policy.compat32).parsebytes(files[f"{info}/METADATA"])
    parts = path.name[: -len(".whl")].split("-")
    if len(parts) < 5:
        raise SystemExit(f"not a wheel file name: {path.name}")
    return {"path": path, "info": info, "files": files, "metadata": metadata, "tags": "-".join(parts[-3:]),
            "name": parts[0], "version": parts[1]}


def _entry_points(text: str) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = groups.setdefault(line[1:-1], [])
        elif current is not None and line not in current:
            current.append(line)
    return groups


def _merge_entry_points(*texts: str) -> str:
    merged: dict[str, list[str]] = {}
    for text in texts:
        for group, lines in _entry_points(text).items():
            target = merged.setdefault(group, [])
            names = {line.split("=")[0].strip() for line in target}
            target.extend(line for line in lines if line.split("=")[0].strip() not in names)
    return "".join(f"[{group}]\n" + "".join(f"{line}\n" for line in lines) + "\n" for group, lines in merged.items())


# extras of openNVE for its own development, not for NeuroFlow ("all" pulls in pytest from "test")
SKIPPED_EXTRAS = {"test", "dev", "all"}


def _extra(requirement: str) -> str | None:
    """The extra a requirement belongs to (extra == "npu-apple"), None if it is always needed."""
    match = re.search(r"extra\s*==\s*['\"]([^'\"]+)['\"]", requirement)
    return match.group(1) if match else None


def _python_minimum(value: str) -> tuple[int, ...]:
    match = re.search(r">=\s*(\d+(?:\.\d+)*)", value or "")
    return tuple(int(part) for part in match.group(1).split(".")) if match else (0,)


def _metadata(neuroflow: dict, opennve: dict) -> bytes:
    """NeuroFlow's METADATA with the requirements and extras of openNVE instead of "opennve"."""
    source = neuroflow["metadata"]
    other = opennve["metadata"]
    lines: list[str] = []
    skip = {"requires-dist", "provides-extra", "requires-python"}
    for key, value in source.items():
        if key.lower() not in skip:
            lines.append(f"{key}: {value}")
    python = max([source.get("Requires-Python", ""), other.get("Requires-Python", "")], key=_python_minimum)
    if python:
        lines.append(f"Requires-Python: {python}")
    requirements = [value for value in source.get_all("Requires-Dist", []) if _requirement_name(value) != "opennve"]
    requirements += [value for value in other.get_all("Requires-Dist", [])
                     if value not in requirements and _extra(value) not in SKIPPED_EXTRAS]
    lines += [f"Requires-Dist: {value}" for value in requirements]
    extras = []
    for value in source.get_all("Provides-Extra", []) + [value for value in other.get_all("Provides-Extra", [])
                                                         if value not in SKIPPED_EXTRAS]:
        if value not in extras:
            extras.append(value)
    lines += [f"Provides-Extra: {value}" for value in extras]
    body = source.get_payload()
    text = "\n".join(lines) + "\n"
    if body:
        text += "\n" + body
    return text.encode()


def _record_line(name: str, data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    return f"{name},sha256={digest},{len(data)}"


def embed(neuroflow_path: pathlib.Path, opennve_path: pathlib.Path, out: pathlib.Path) -> pathlib.Path:
    neuroflow = _read_wheel(neuroflow_path)
    opennve = _read_wheel(opennve_path)
    if _normalize(opennve["name"]) != "opennve":
        raise SystemExit(f"{opennve_path.name} is not an openNVE wheel")
    info = neuroflow["info"]
    files: dict[str, bytes] = {}
    for name, data in neuroflow["files"].items():
        if not name.startswith(f"{info}/"):
            files[name] = data
    for name, data in opennve["files"].items():
        if name.startswith(f"{opennve['info']}/"):
            continue
        if name in files:
            raise SystemExit(f"{name} is in both wheels")
        files[name] = data
    files["neuroflow/_embedded.json"] = (json.dumps({"opennve": opennve["version"], "wheel": opennve_path.name},
                                                    indent=2) + "\n").encode()
    # metadata of NeuroFlow, with the requirements, extras, entry points and licenses of openNVE
    for name, data in neuroflow["files"].items():
        if name.startswith(f"{info}/") and name.split("/", 1)[1] not in ("METADATA", "RECORD", "WHEEL", "entry_points.txt"):
            files[name] = data
    for name, data in opennve["files"].items():
        relative = name.split("/", 1)[1] if "/" in name else name
        if name.startswith(f"{opennve['info']}/") and relative.startswith("licenses/"):
            files[f"{info}/licenses/opennve/{relative[len('licenses/'):]}"] = data
    files[f"{info}/METADATA"] = _metadata(neuroflow, opennve)
    entry_points = _merge_entry_points(neuroflow["files"].get(f"{info}/entry_points.txt", b"").decode(),
                                       opennve["files"].get(f"{opennve['info']}/entry_points.txt", b"").decode())
    if entry_points:
        files[f"{info}/entry_points.txt"] = entry_points.encode()
    tags = [line.split(":", 1)[1].strip() for line in opennve["files"][f"{opennve['info']}/WHEEL"].decode().splitlines()
            if line.startswith("Tag:")]
    wheel = "Wheel-Version: 1.0\nGenerator: NeuroFlow tools/embed_opennve.py\nRoot-Is-Purelib: false\n"
    wheel += "".join(f"Tag: {tag}\n" for tag in tags)
    files[f"{info}/WHEEL"] = wheel.encode()
    record = [_record_line(name, data) for name, data in files.items()] + [f"{info}/RECORD,,"]
    files[f"{info}/RECORD"] = ("\n".join(record) + "\n").encode()

    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{neuroflow['name']}-{neuroflow['version']}-{opennve['tags']}.whl"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as wheel_file:
        # metadata last, as wheels usually have it
        for name in sorted(files, key=lambda item: (item.startswith(f"{info}/"), item)):
            wheel_file.writestr(name, files[name])
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("neuroflow", type=pathlib.Path, help="the NeuroFlow wheel (py3-none-any)")
    parser.add_argument("opennve", type=pathlib.Path, nargs="+", help="openNVE wheels or folders with them")
    parser.add_argument("--out", type=pathlib.Path, default=pathlib.Path("embedded"))
    args = parser.parse_args(argv)
    wheels = []
    for path in args.opennve:
        wheels += sorted(path.rglob("opennve-*.whl")) if path.is_dir() else [path]
    if not wheels:
        print("no openNVE wheels found", file=sys.stderr)
        return 1
    for path in wheels:
        print(embed(args.neuroflow, path, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
