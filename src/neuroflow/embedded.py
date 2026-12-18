"""openNVE embedded in the NeuroFlow wheel (tools/embed_opennve.py) or installed separately."""

from __future__ import annotations

import importlib.metadata
import importlib.resources
import json
import typing


def embedded_opennve() -> typing.Optional[str]:
    """The openNVE version embedded in this NeuroFlow installation, None if openNVE is a package
    of its own (source installs, development)."""
    try:
        data = json.loads((importlib.resources.files("neuroflow") / "_embedded.json").read_text())
    except (FileNotFoundError, OSError, ValueError):
        return None
    return data.get("opennve")


def separate_opennve() -> typing.Optional[str]:
    """The version of an openNVE package installed separately (pip package "opennve"), None if
    there is none."""
    try:
        return importlib.metadata.version("opennve")
    except importlib.metadata.PackageNotFoundError:
        return None


def conflict() -> typing.Optional[str]:
    """A warning if openNVE is embedded and installed separately as well: both write the same
    files, and pip uninstall opennve would remove the embedded openNVE too."""
    embedded = embedded_opennve()
    separate = separate_opennve()
    if embedded is None or separate is None:
        return None
    return (f"openNVE is embedded in NeuroFlow ({embedded}) and installed separately as well ({separate}); "
            "both use the same files. Remove the separate one and reinstall NeuroFlow: "
            "pip uninstall opennve, then pip install --force-reinstall <the NeuroFlow wheel>")
