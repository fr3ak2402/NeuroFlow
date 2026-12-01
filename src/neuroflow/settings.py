"""Settings of the user (not of a project): the theme of the user interface, ...

Stored in settings.json in the configuration folder of the user:
macOS ~/Library/Application Support/NeuroFlow, Windows %APPDATA%\\NeuroFlow, Linux
$XDG_CONFIG_HOME/neuroflow (~/.config/neuroflow); NEUROFLOW_CONFIG_DIR overrides it.
"""

from __future__ import annotations

import json
import os
import pathlib
import sys

DEFAULTS = {"theme": "system"}
CHOICES = {"theme": ("system", "light", "dark")}


def folder() -> pathlib.Path:
    if os.environ.get("NEUROFLOW_CONFIG_DIR"):
        return pathlib.Path(os.environ["NEUROFLOW_CONFIG_DIR"]).expanduser()
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "NeuroFlow"
    if sys.platform == "win32":
        return pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home() / "AppData" / "Roaming")) / "NeuroFlow"
    return pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "neuroflow"


def path() -> pathlib.Path:
    return folder() / "settings.json"


def load() -> dict:
    """The settings, with defaults for missing or invalid values."""
    try:
        stored = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stored = {}
    settings = dict(DEFAULTS)
    for key, value in stored.items() if isinstance(stored, dict) else ():
        if key in DEFAULTS and (key not in CHOICES or value in CHOICES[key]):
            settings[key] = value
    return settings


def save(changes: dict) -> dict:
    """Checks and stores changed settings; returns all settings."""
    unknown = set(changes) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"unknown setting(s): {', '.join(sorted(unknown))}")
    for key, value in changes.items():
        if key in CHOICES and value not in CHOICES[key]:
            raise ValueError(f"{key} must be one of {', '.join(CHOICES[key])}, not {value!r}")
    settings = {**load(), **changes}
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(json.dumps(settings, indent=4) + "\n", encoding="utf-8")
    os.replace(temporary, target)
    return settings
