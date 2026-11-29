"""Builds the user interface (frontend/, Svelte) into src/neuroflow/static when a wheel is built
and the static files are missing. Needs Node.js (npm); set NEUROFLOW_SKIP_FRONTEND=1 to skip."""

import os
import pathlib
import shutil
import subprocess

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class FrontendBuildHook(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version, build_data):
        root = pathlib.Path(self.root)
        static = root / "src" / "neuroflow" / "static" / "index.html"
        frontend = root / "frontend"
        if static.is_file() or os.environ.get("NEUROFLOW_SKIP_FRONTEND") or not (frontend / "package.json").is_file():
            return
        npm = shutil.which("npm")
        if npm is None:
            raise RuntimeError(
                "NeuroFlow: building the user interface needs Node.js (npm). Install Node.js 20 or newer, "
                "or use a released wheel (or set NEUROFLOW_SKIP_FRONTEND=1 for a wheel without user interface)"
            )
        install = "ci" if (frontend / "package-lock.json").is_file() else "install"
        subprocess.run([npm, install], cwd=frontend, check=True)
        subprocess.run([npm, "run", "build"], cwd=frontend, check=True)
