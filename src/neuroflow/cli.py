"""Command line: neuroflow [project] [--web] ..."""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import typing
import webbrowser

from . import __version__

DEFAULT_PORT = 8765


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="neuroflow",
        description="NeuroFlow: live view of event cameras and a workflow editor for openNVE. "
                    "Opens a window; with --web it runs in the browser.",
    )
    parser.add_argument("project", nargs="?", help="project folder with cameras.json, frames.json, agents.json, "
                        "workflows.json (also in config/); default: the current folder")
    parser.add_argument("--web", action="store_true", help="run in the browser instead of a window")
    parser.add_argument("--host", default=None,
                        help="address to listen on (default 127.0.0.1; 0.0.0.0 for other computers, --web only)")
    parser.add_argument("--port", type=int, default=None, help=f"port (default {DEFAULT_PORT} with --web, a free port for the window)")
    parser.add_argument("--no-browser", action="store_true", help="--web: do not open the browser")
    for key in ("cameras", "frames", "agents", "workflows"):
        parser.add_argument(f"--{key}", help=f"{key}.json to use (default: found in the project folder)")
    parser.add_argument("--version", action="version", version=f"NeuroFlow {__version__}")
    return parser


def main(argv: typing.Optional[list[str]] = None) -> int:
    args = _parser().parse_args(argv)
    from .embedded import conflict
    from .project import Project
    from .server import create_app

    warning = conflict()
    if warning:
        print(f"neuroflow: warning: {warning}", file=sys.stderr)

    try:
        project = Project.open(args.project, cameras=args.cameras, frames=args.frames, agents=args.agents,
                               workflows=args.workflows)
    except ValueError as error:
        print(f"neuroflow: {error}", file=sys.stderr)
        return 2
    app = create_app(project)
    if args.web:
        return _run_web(app, args.host or "127.0.0.1", args.port or DEFAULT_PORT, not args.no_browser)
    return _run_window(app, args.port)


def _run_web(app, host: str, port: int, browser: bool) -> int:
    import uvicorn

    shown = "localhost" if host in ("127.0.0.1", "0.0.0.0", "::") else host
    url = f"http://{shown}:{port}"
    print(f"NeuroFlow {__version__}: {url}" + (" (reachable from other computers)" if host in ("0.0.0.0", "::") else ""))
    if browser:
        threading.Timer(1.0, webbrowser.open, (url,)).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _run_window(app, port: typing.Optional[int]) -> int:
    """The server in a thread, the user interface in a pywebview window."""
    try:
        import webview
    except ImportError:
        print("neuroflow: the window needs pywebview (pip install pywebview); starting in the browser instead",
              file=sys.stderr)
        return _run_web(app, "127.0.0.1", port or DEFAULT_PORT, True)
    import uvicorn

    port = port or _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, name="neuroflow-server", daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        print("neuroflow: the server did not start", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{port}"
    from . import settings

    background = "#f6f7fa" if settings.load()["theme"] == "light" else "#0b0d12"
    try:
        webview.create_window("NeuroFlow", url, width=1440, height=900, min_size=(960, 640), background_color=background)
        webview.start()
    except Exception as error:  # no GUI toolkit (Linux without GTK / Qt, the offline package), no display
        print(f"neuroflow: no window possible ({error}); open {url} in a browser, Ctrl+C to quit", file=sys.stderr)
        if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY") or sys.platform != "linux":
            webbrowser.open(url)
        try:
            while thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
    server.should_exit = True
    thread.join(10)
    return 0
