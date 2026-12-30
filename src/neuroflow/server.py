"""The NeuroFlow server: a REST API and WebSocket for the user interface, and the built frontend.

    GET  /api/info                      versions and the project
    GET  /api/files?path=               the files of a folder of the project (search=, hidden=)
    PUT  /api/files/upload?folder=&name= upload a file (the body), streamed to disk
    POST /api/files/delete              move to .neuroflow/trash (restore, empty)
    GET  /api/networks/inspect?path=     layers, connections and weight statistics of a model
    GET  /api/networks/values?path=&layer=&weight=   the values of a weight (float32)
    GET  /api/system                    the computer: processor, cores, RAM, GPUs, NPUs (?refresh=true)
    GET  /api/project                   names of the cameras, frame configurations, agents, workflows; recordings
    GET  /api/cameras                   connected and configured cameras
    POST /api/live/start                start the live view (see live.LiveSettings)
    POST /api/live/stop                 stop it
    POST /api/live/display              show or hide tile grid, detected tiles, target pixels, rain detection, tile filter (while running)
    GET  /api/live/tile-filters         tile filter files of the project (the live view's tile filter)
    GET  /api/live/rain                 rain detection available? default thresholds
    POST /api/live/seek                 jump to a position of the running recording ({"position_s": ...})
    GET  /api/recordings/info?path=     length, size and resolution of a recording
    POST /api/live/record               record the camera to an HDF5 file ({"path", "max_s"}); /stop ends it
    GET  /api/live/status               state and statistics
    WS   /api/live/stream               images: 4 bytes header length, JSON header, JPEG
    GET  /api/steps                     step types for the workflow editor
    GET  /api/workflows                 workflows.json and the node positions
    PUT  /api/workflows                 save both
    POST /api/workflows/{name}/start    run a workflow
    POST /api/workflows/{name}/stop     stop it
    GET  /api/runs                      state and statistics of the runs
    GET  /api/schemas                   forms of agents, frames and cameras (from the openNVE classes)
    GET  /api/config/{kind}             agents / frames / cameras as in the file
    PUT  /api/config/{kind}             check and save them
    POST /api/config/{kind}/check       check one configuration
    GET  /api/models                    model files in the project
    GET  /api/camera-models             camera models with their default driver settings
    POST /api/agents/test               load an agent and run it once
    GET  /api/benchmarks                saved benchmarks (jobs and files), normalized, to compare computers
    POST /api/benchmarks/keep           keep a benchmark job as benchmarks/<computer>_<name>_<date>.json
    POST /api/benchmarks/label          own label of a kept benchmark
    GET  /api/benchmarks/download?id=   a benchmark as JSON, to import on another computer
    GET  /api/tools/compile/status      Linux x86_64 and the Hailo / Vitis AI compilers (opennve compile)
    GET  /api/plugins                   openNVE plugins: installed (version, errors) and installable
    GET  /api/settings                  settings of the user (theme, ...)
    PUT  /api/settings                  change them
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import inspect
import json
import sys
import pathlib
import os
import platform
import threading
import typing

from fastapi import Body, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__, configs, files as project_files, networks as network_views, settings as user_settings, system as system_info, tools, workflows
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
    jobs = tools.JobManager(project)
    machine = system_info.SystemInfo().start()
    networks = network_views.Networks(project)
    files = project_files.Files(project)
    workflows.PREVIEW_HUB = live.hub

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        live.stop()
        runner.stop_all()
        jobs.stop_all()

    options = {}
    if "telemetry" in inspect.signature(FastAPI.__init__).parameters:
        # FastAPI 0.165+ instruments every request with OpenTelemetry; NeuroFlow does not use it,
        # and with opentelemetry-api 1.46 it fails on every request (get_logger arguments)
        options["telemetry"] = {"tracing": False, "metrics": False, "logs": False}
    app = FastAPI(title="NeuroFlow", version=__version__, lifespan=lifespan, **options)
    app.state.project = project
    app.state.live = live
    app.state.runner = runner
    app.state.jobs = jobs

    def fail(error: Exception, status: int = 400) -> HTTPException:
        return HTTPException(status, str(error))

    # ------------------------------------------------------------------ project

    @app.get("/api/info")
    def info():
        import opennve

        from .embedded import conflict, embedded_opennve

        return {
            "neuroflow": __version__,
            "opennve": getattr(opennve, "__version__", None),
            "opennve_embedded": embedded_opennve() is not None,
            "opennve_warning": conflict(),
            "python": platform.python_version(),
            "platform": platform.platform(terse=True),
            "project": project.summary(),
        }

    # ------------------------------------------------------------------ files

    def file_error(error: Exception) -> HTTPException:
        if isinstance(error, FileNotFoundError):
            return fail(error, 404)
        if isinstance(error, FileExistsError):
            return fail(error, 409)
        return fail(error)

    @app.get("/api/files")
    def file_list(path: str = "", hidden: bool = False, search: str = ""):
        try:
            if search.strip():
                return {"path": path, "entries": files.search(search), "places": files.places(), "search": search}
            return files.list(path, hidden)
        except Exception as error:
            raise file_error(error)

    @app.get("/api/files/preview")
    def file_preview(path: str):
        try:
            return files.preview(path)
        except Exception as error:
            raise file_error(error)

    @app.get("/api/files/raw")
    def file_raw(path: str, download: bool = False):
        """The file itself (inline for the preview, or as a download)."""
        try:
            file = files.path(path)
        except Exception as error:
            raise file_error(error)
        if not file.is_file():
            raise fail(ValueError(f"not a file: {path}"))
        return FileResponse(file, filename=file.name if download else None,
                            content_disposition_type="attachment" if download else "inline")

    @app.put("/api/files/upload")
    async def file_upload(request: Request, folder: str = "", name: str = "", overwrite: bool = False):
        """The body is the file (streamed to disk); name may contain folders (a/b.h5)."""
        try:
            destination, temporary = files.upload_target(folder, name, overwrite)
        except Exception as error:
            raise file_error(error)
        written = 0
        try:
            with open(temporary, "wb") as handle:
                async for chunk in request.stream():
                    handle.write(chunk)
                    written += len(chunk)
            expected = request.headers.get("content-length")
            if expected is not None and int(expected) != written:
                raise ValueError(f"upload incomplete: {written} of {expected} bytes")
            os.replace(temporary, destination)
        except BaseException as error:
            with contextlib.suppress(OSError):
                temporary.unlink()
            if isinstance(error, Exception):
                raise fail(error)
            raise
        return files.entry(destination)

    @app.post("/api/files/folder")
    def file_mkdir(body: dict = Body(...)):
        try:
            return files.mkdir(str(body.get("folder") or ""), str(body.get("name") or ""))
        except Exception as error:
            raise file_error(error)

    @app.post("/api/files/rename")
    def file_rename(body: dict = Body(...)):
        try:
            return files.rename(str(body.get("path") or ""), str(body.get("name") or ""))
        except Exception as error:
            raise file_error(error)

    @app.post("/api/files/move")
    def file_move(body: dict = Body(...)):
        try:
            return files.move([str(p) for p in body.get("paths") or []], str(body.get("folder") or ""))
        except Exception as error:
            raise file_error(error)

    @app.post("/api/files/delete")
    def file_delete(body: dict = Body(...)):
        """Moves to .neuroflow/trash (restore with /api/files/trash/restore)."""
        try:
            return {"deleted": files.trash([str(p) for p in body.get("paths") or []])}
        except Exception as error:
            raise file_error(error)

    @app.get("/api/files/trash")
    def file_trash():
        return files.trash_list()

    @app.post("/api/files/trash/restore")
    def file_restore(body: dict = Body(...)):
        try:
            return files.restore([str(i) for i in body.get("ids") or []])
        except Exception as error:
            raise file_error(error)

    @app.post("/api/files/trash/empty")
    def file_empty(body: dict = Body(default={})):
        try:
            return {"removed": files.empty_trash([str(i) for i in body.get("ids") or []] or None)}
        except Exception as error:
            raise file_error(error)

    # ------------------------------------------------------------------ networks

    @app.get("/api/networks/agents")
    def network_agents():
        return networks.agents()

    @app.get("/api/networks/inspect")
    def network_inspect(path: str, safe: bool = True):
        try:
            return networks.summary(path, safe)
        except FileNotFoundError as error:
            raise fail(error, 404)
        except Exception as error:
            raise fail(error)

    @app.get("/api/networks/values")
    def network_values(path: str, layer: str, weight: str = "0", safe: bool = True):
        """The values of a weight: float32 bytes (little endian), the shape in X-Shape."""
        from fastapi import Response

        try:
            data, shape = networks.values(path, layer, int(weight) if weight.isdigit() else weight, safe)
        except FileNotFoundError as error:
            raise fail(error, 404)
        except Exception as error:
            raise fail(error)
        return Response(data, media_type="application/octet-stream",
                        headers={"X-Shape": ",".join(str(d) for d in shape), "Access-Control-Expose-Headers": "X-Shape"})

    @app.get("/api/system")
    def system(refresh: bool = False, wait: float = 0.0):
        if refresh:
            machine.refresh()
        return machine.get(min(max(wait, 0.0), 15.0))

    @app.get("/api/plugins")
    def plugins():
        """The openNVE plugins: installed ones (version, could they be loaded) and the ones of the
        catalog that `opennve plugin install` knows."""
        try:
            from opennve import plugins as opennve_plugins
        except ImportError:
            return {"available": False, "plugins": []}
        installed = opennve_plugins.installed_plugins(reload=True)
        entries = {entry.name: entry for entry in opennve_plugins.catalog()}
        result = []
        for name in sorted(set(installed) | set(entries)):
            plugin, entry = installed.get(name), entries.get(name)
            result.append({
                "name": name,
                "description": plugin.description if plugin else entry.description,
                "installed": plugin is not None,
                "version": plugin.version if plugin else None,
                "distribution": plugin.distribution if plugin else entry.distribution,
                "error": plugin.error if plugin else None,
                "supported": entry.supported if entry else True,
                "platforms": list(entry.platforms) if entry else [],
                "repository": entry.repository if entry else None,
                "backends": list(entry.backends) if entry else [],
                "suffixes": list(entry.suffixes) if entry else [],
                "commands": list(entry.commands) if entry else [],
                "notes": entry.notes if entry else "",
                "install": f"opennve plugin install {name}" if entry else None,
                "in_catalog": entry is not None,
            })
        return {"available": True, "plugins": result, "platform": sys.platform}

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
        result["tables"] = project.recordings(suffixes=(".csv",))  # for instance the events a workflow wrote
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
        from .live import clock_role

        # role: sync primary / secondary from "clock" (several cameras in the live view)
        configured = [{"name": c.name, "model": c.model.id, "serial": c.serial, "role": clock_role(c)} for c in configs]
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

    @app.post("/api/live/display")
    def live_display(changes: dict = Body(...)):
        try:
            return live.display(changes)
        except ValueError as error:
            raise fail(error)

    @app.get("/api/live/tile-filters")
    def live_tile_filters():
        """Whether openNVE can filter tiles, and the tile filter files of the project."""
        from .live import tile_filter_available, tile_filters

        return {"available": tile_filter_available(), "files": tile_filters(project.root)}

    @app.get("/api/live/rain")
    def live_rain():
        """Whether openNVE can detect rain, and its default thresholds."""
        from . import rain

        return {"available": rain.available(), "defaults": rain.defaults()}

    @app.post("/api/live/record")
    def live_record(body: dict = Body(default={})):
        """{"path": "data/recordings/x.h5", "max_s": 60, "only_targets": true} (all optional): record the
        camera; only_targets: only the events at the target pixels of the view's agent."""
        try:
            return live.record(body.get("path") or None, body.get("max_s"), bool(body.get("only_targets")))
        except FileExistsError as error:
            raise fail(error, 409)
        except ValueError as error:
            raise fail(error)

    @app.post("/api/live/record/stop")
    def live_record_stop():
        return live.stop_recording()

    @app.post("/api/live/seek")
    def live_seek(body: dict = Body(...)):
        try:
            return live.seek(float(body.get("position_s", 0)))
        except (ValueError, TypeError) as error:
            raise fail(error)

    recording_infos: dict[tuple, dict] = {}

    @app.get("/api/recordings/info")
    def recording_info(path: str):
        """Duration (seconds), resolution and size of a recording. .raw files are decoded once
        for their duration (kept until the file changes)."""
        import opennve

        file = project.resolve(path)
        if not file.is_file():
            raise HTTPException(404, f"recording not found: {path}")
        key = (str(file), file.stat().st_mtime_ns)
        if key not in recording_infos:
            try:
                with opennve.open_recording(file, zero_time=True) as reader:
                    try:
                        first, last = reader.time_range()
                        duration = (last - first) / 1e6
                    except (AttributeError, NotImplementedError):
                        duration = None  # openNVE without time_range()
                    recording_infos[key] = {
                        "path": path,
                        "duration_s": duration,
                        "seekable": duration is not None and hasattr(reader, "seek"),
                        "width": reader.width,
                        "height": reader.height,
                        "size": file.stat().st_size,
                        "format": reader.info().get("format"),
                    }
            except (ValueError, OSError) as error:
                raise fail(error)
        return recording_infos[key]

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

    # ------------------------------------------------------------------ settings of the user

    @app.get("/api/settings")
    def settings_get():
        return {"settings": user_settings.load(), "path": str(user_settings.path())}

    @app.put("/api/settings")
    def settings_put(changes: dict = Body(...)):
        try:
            return {"settings": user_settings.save(changes), "path": str(user_settings.path())}
        except (ValueError, OSError) as error:
            raise fail(error)

    # ------------------------------------------------------------------ configurations

    def kind_of(kind: str) -> str:
        if kind not in configs.KINDS:
            raise HTTPException(404, f"unknown configuration kind {kind!r} (agents, frames, cameras)")
        return kind

    @app.get("/api/schemas")
    def config_schemas():
        return configs.schemas()

    @app.get("/api/camera-models")
    def camera_models():
        return configs.camera_models()

    @app.get("/api/config/{kind}")
    def config_list(kind: str):
        kind = kind_of(kind)
        try:
            items = configs.load_items(project, kind)
        except (ValueError, OSError) as error:
            raise fail(error)
        path = project.path_of(kind)
        return {"path": project.relative(path), "exists": path.is_file(), "items": items}

    @app.put("/api/config/{kind}")
    def config_save(kind: str, body: dict = Body(...)):
        kind = kind_of(kind)
        items = body.get("items")
        if not isinstance(items, list):
            raise fail(ValueError("items must be a list"))
        try:
            path = configs.save_items(project, kind, items)
        except (ValueError, TypeError) as error:
            raise fail(error)
        return {"path": project.relative(path), "saved": len(items)}

    @app.post("/api/config/{kind}/check")
    def config_check(kind: str, body: dict = Body(...)):
        kind = kind_of(kind)
        try:
            config = configs.check_item(project, kind, body.get("item"))
        except Exception as error:
            return {"ok": False, "error": str(error), "normalized": None}
        normalized = config.to_dict() if hasattr(config, "to_dict") else None
        return {"ok": True, "error": None, "normalized": normalized}

    @app.get("/api/models")
    def model_files(weights: bool = False):
        return configs.model_files(project, weights=weights)

    @app.post("/api/agents/use-model")
    def agent_use_model(body: dict = Body(...)):
        try:
            return configs.use_model(project, str(body.get("agent") or ""), str(body.get("model") or ""), body.get("new_name") or None)
        except Exception as error:
            raise fail(error)

    # ------------------------------------------------------------------ model tools

    @app.get("/api/tools")
    def tool_list():
        return tools.TOOLS

    @app.get("/api/tools/compile/status")
    def compile_status():
        """Linux x86_64? and the Hailo / Vitis AI compilers openNVE finds (opennve compile --status)."""
        try:
            from opennve.agents import compiler_status
        except ImportError:
            return {"available": False, "native": False,
                    "reason": "this openNVE cannot compile for Hailo or Kria yet: update openNVE (1.3 or newer)"}
        return {"available": True, **compiler_status()}

    @app.post("/api/tools/command")
    def tool_command(body: dict = Body(...)):
        """The openNVE command of a job (to show it before starting)."""
        import shlex

        try:
            params = tools.clean_params(project, str(body.get("tool")), body.get("params") or {})
        except ValueError as error:
            return {"command": None, "error": str(error)}
        return {"command": shlex.join(tools.command_line(project, str(body.get("tool")), params)), "error": None}

    from .benchmarks import Benchmarks, metrics as benchmark_metrics

    benchmarks = Benchmarks(project, jobs)

    @app.get("/api/benchmarks")
    def benchmark_list():
        return {"benchmarks": benchmarks.list(), "metrics": benchmark_metrics()}

    @app.post("/api/benchmarks/keep")
    def benchmark_keep(body: dict = Body(...)):
        try:
            return {"path": benchmarks.keep(str(body.get("id")), (body.get("label") or "").strip() or None)}
        except KeyError:
            raise fail(ValueError(f"no benchmark {body.get('id')}"), 404)
        except (ValueError, OSError) as error:
            raise fail(error)

    @app.post("/api/benchmarks/label")
    def benchmark_label(body: dict = Body(...)):
        try:
            benchmarks.label(str(body.get("id")), str(body.get("label") or "").strip())
            return {"ok": True}
        except (ValueError, OSError) as error:
            raise fail(error)

    @app.get("/api/benchmarks/download")
    def benchmark_download(id: str):  # noqa: A002 - the query parameter
        try:
            name, data = benchmarks.raw(id)
        except KeyError:
            raise fail(ValueError(f"no benchmark {id}"), 404)
        except (ValueError, OSError) as error:
            raise fail(error)
        return Response(json.dumps(data, indent=1), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/jobs")
    def job_list():
        return jobs.list()

    @app.post("/api/jobs")
    def job_start(body: dict = Body(...)):
        try:
            return jobs.start(str(body.get("tool")), body.get("params") or {}).summary()
        except ValueError as error:
            raise fail(error)

    @app.get("/api/jobs/{job_id}")
    def job_get(job_id: str, since: int = 0):
        try:
            return jobs.get(job_id).data(since)
        except KeyError:
            raise fail(ValueError(f"no job {job_id}"), 404)

    @app.post("/api/jobs/{job_id}/cancel")
    def job_cancel(job_id: str):
        try:
            job = jobs.get(job_id)
        except KeyError:
            raise fail(ValueError(f"no job {job_id}"), 404)
        threading.Thread(target=job.cancel, daemon=True).start()
        return job.summary()

    @app.delete("/api/jobs/{job_id}")
    def job_delete(job_id: str):
        try:
            jobs.remove(job_id)
        except KeyError:
            raise fail(ValueError(f"no job {job_id}"), 404)
        except ValueError as error:
            raise fail(error)
        return {"removed": job_id}

    @app.post("/api/agents/test")
    def agent_test(body: dict = Body(...)):
        try:
            return configs.test_agent(project, body.get("item"))
        except Exception as error:
            raise fail(error)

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
