"""The NeuroFlow server: a REST API and WebSocket for the user interface, and the built frontend.

    GET  /api/info                      versions and the project
    GET  /api/project                   names of the cameras, frame configurations, agents, workflows; recordings
    GET  /api/cameras                   connected and configured cameras
    POST /api/live/start                start the live view (see live.LiveSettings)
    POST /api/live/stop                 stop it
    GET  /api/live/status               state and statistics
    WS   /api/live/stream               images: 4 bytes header length, JSON header, JPEG
    GET  /api/steps                     step types for the workflow editor
    GET  /api/workflows                 workflows.json and the node positions
    PUT  /api/workflows                 save both
    POST /api/workflows/{name}/start    run a workflow
    POST /api/workflows/{name}/stop     stop it
    GET  /api/runs                      state and statistics of the runs
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import pathlib
import platform
import typing

from fastapi import Body, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, workflows
from .live import LiveManager
from .project import Project

STATIC = pathlib.Path(__file__).parent / "static"

MISSING_FRONTEND = """<!doctype html><meta charset="utf-8"><title>NeuroFlow</title>
<body style="font-family:system-ui;background:#0b0d12;color:#e5e7eb;padding:3rem">
<h1>NeuroFlow</h1><p>The user interface is not built. In a source checkout run:</p>
<pre style="background:#151922;padding:1rem;border-radius:8px">cd frontend
npm install
npm run build</pre><p>The API runs: <a style="color:#818cf8" href="/docs">/docs</a></p></body>"""


def create_app(project: Project) -> FastAPI:
    live = LiveManager(project)
    runner = workflows.Runner(project)
    workflows.PREVIEW_HUB = live.hub

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        live.stop()
        runner.stop_all()

    app = FastAPI(title="NeuroFlow", version=__version__, lifespan=lifespan)
    app.state.project = project
    app.state.live = live
    app.state.runner = runner

    def fail(error: Exception, status: int = 400) -> HTTPException:
        return HTTPException(status, str(error))

    # ------------------------------------------------------------------ project

    @app.get("/api/info")
    def info():
        import opennve

        return {
            "neuroflow": __version__,
            "opennve": getattr(opennve, "__version__", None),
            "python": platform.python_version(),
            "platform": platform.platform(terse=True),
            "project": project.summary(),
        }

    @app.get("/api/project")
    def project_contents():
        result: dict[str, typing.Any] = {**project.summary(), "errors": {}}
        for key, load in (
            ("cameras", project.camera_configs),
            ("frames", project.frame_configs),
            ("agents", project.agent_configs),
        ):
            try:
                result[key] = [config.name for config in load()]
            except Exception as error:  # a broken file should not break the whole page
                result[key] = []
                result["errors"][key] = str(error)
        try:
            result["workflows"] = [w.get("name") for w in project.workflow_data()]
        except Exception as error:
            result["workflows"] = []
            result["errors"]["workflows"] = str(error)
        result["recordings"] = project.recordings()
        return result

    @app.get("/api/cameras")
    def cameras():
        import opennve

        try:
            configs = project.camera_configs()
        except Exception as error:
            raise fail(error)
        try:
            connected = [dataclasses.asdict(info) for info in opennve.list_cameras(configs)]
            error = None
        except Exception as problem:  # no driver, no permissions, ...
            connected, error = [], str(problem)
        configured = [{"name": c.name, "model": c.model.id, "serial": c.serial} for c in configs]
        return {"connected": connected, "configured": configured, "error": error}

    # ------------------------------------------------------------------ live view

    @app.post("/api/live/start")
    def live_start(settings: dict = Body(...)):
        try:
            return live.start(settings)
        except (ValueError, TypeError) as error:
            raise fail(error)

    @app.post("/api/live/stop")
    def live_stop():
        return live.stop()

    @app.get("/api/live/status")
    def live_status():
        return live.status()

    @app.websocket("/api/live/stream")
    async def live_stream(socket: WebSocket):
        await socket.accept()
        last = 0
        try:
            while True:
                last, message = await asyncio.to_thread(live.hub.wait, last, 1.0)
                if message is not None:
                    await socket.send_bytes(message)
        except (WebSocketDisconnect, RuntimeError):
            pass

    # ------------------------------------------------------------------ workflows

    @app.get("/api/steps")
    def steps():
        return workflows.step_catalog()

    @app.get("/api/workflows")
    def workflow_list():
        try:
            data = project.workflow_data()
        except Exception as error:
            raise fail(error)
        return {"path": project.relative(project.path_of("workflows")), "workflows": data, "layout": project.layout()}

    @app.put("/api/workflows")
    def workflow_save(body: dict = Body(...)):
        try:
            path = project.save_workflows(body.get("workflows", []))
        except (ValueError, TypeError) as error:
            raise fail(error)
        if "layout" in body:
            project.save_layout(body["layout"])
        return {"path": project.relative(path), "saved": len(body.get("workflows", []))}

    @app.post("/api/workflows/{name}/start")
    def workflow_start(name: str):
        try:
            return runner.start(name)
        except KeyError as error:
            raise fail(error.args[0], 404)
        except (ValueError, TypeError, RuntimeError) as error:
            raise fail(error)

    @app.post("/api/workflows/{name}/stop")
    def workflow_stop(name: str):
        try:
            return runner.stop(name)
        except KeyError as error:
            raise fail(error.args[0], 404)

    @app.get("/api/runs")
    def runs():
        return runner.status()

    # ------------------------------------------------------------------ frontend

    if (STATIC / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str):
            if path.startswith("api/"):
                raise HTTPException(404, "not found")
            file = (STATIC / path).resolve()
            if path and file.is_file() and STATIC.resolve() in file.parents:
                return FileResponse(file)
            return FileResponse(STATIC / "index.html")  # the app handles its own routes
    else:

        @app.get("/", include_in_schema=False)
        def frontend_missing():
            return HTMLResponse(MISSING_FRONTEND)

    return app
