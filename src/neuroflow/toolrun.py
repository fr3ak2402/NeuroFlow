"""Runs one model tool of NeuroFlow (see neuroflow.tools) in its own process.

Reads the request as JSON from stdin: {"tool", "params", "root", "agents", "frames", "files"}.
Prints the progress and the text report like the openNVE command line and, as the last line, the
report as JSON after tools.REPORT_MARK. Exit status 0: done, 1: the tool failed or found a problem.
"""

from __future__ import annotations

import contextlib
import glob
import io
import json
import os
import pathlib
import sys
import traceback

from .tools import REPORT_MARK


def say(message: str) -> None:
    print(message, flush=True)


def report(data) -> None:
    print(REPORT_MARK + json.dumps(data, default=str), flush=True)


def _relative(path: str, base: pathlib.Path) -> str:
    try:
        return pathlib.Path(os.path.relpath(pathlib.Path(path).resolve(), base.resolve())).as_posix()
    except ValueError:
        return pathlib.Path(path).as_posix()


def quantize(request: dict) -> int:
    from opennve.agents import load_agent_config, quantize_agent, quantize_report
    from opennve.frames import load_frame_config

    params = request["params"]
    config = load_agent_config(request["agents"], params["agent"])
    frame_name = params.get("frame") or config.frame
    if not frame_name:
        say("error: the agent has no \"frame\": choose the frame configuration")
        return 1
    recordings = []
    for pattern in params["data"]:
        matches = sorted(glob.glob(pattern, recursive=True))
        recordings.extend(matches or [pattern])
    missing = [path for path in recordings if not os.path.exists(path)]
    if missing:
        say(f"error: not found: {', '.join(missing)}")
        return 1
    frame_config = load_frame_config(request["frames"], frame_name)
    options = {key: params[key] for key in ("samples", "validation", "window_ms", "stride", "max_windows", "int8_io", "qat",
                                             "epochs", "batch_size", "learning_rate", "target_weight", "seed", "sampling",
                                             "width", "height", "target_share") if key in params}
    say(f"agent {config.name}: {config.model_path} -> int8 ({'quantization aware training' if params.get('qat') else 'post-training quantization'})")
    result = quantize_agent(config, recordings, frame_config, params.get("output"), progress=say, **options)
    result["output"] = str(pathlib.Path(result["output"]).resolve())
    result["project_output"] = _relative(result["output"], pathlib.Path(request["root"]))
    say("")
    say(quantize_report(result))
    result["agent_model"] = _relative(result["output"], pathlib.Path(request["agents"]).parent)
    report(result)
    return 0


def transfer(request: dict) -> int:
    from opennve.networks import transfer_weights

    params = request["params"]
    options = {}
    for item in str(params.get("set") or "").split():
        key, separator, value = item.partition("=")
        if not separator:
            say(f"error: network options are key=value, not {item!r}")
            return 1
        try:
            options[key] = json.loads(value)
        except ValueError:
            options[key] = value
    input_size = None
    if params.get("input"):
        try:
            height, width = (int(v) for v in params["input"].lower().split("x")[:2])
        except ValueError:
            say("error: the input size is HEIGHTxWIDTH, for instance 80x80")
            return 1
        input_size = (height, width)
    say(f"{params['source']} -> {params['to']}")
    result = transfer_weights(params["source"], params["to"], output=params.get("output"), reference=params.get("reference"),
                              match=params.get("match", "auto"), options=options, input_size=input_size,
                              safe_mode=not params.get("unsafe"))
    say(result.text())
    data = result.to_dict()
    if data.get("output"):
        data["project_output"] = _relative(data["output"], pathlib.Path(request["root"]))
    if request.get("agents") and data.get("output"):
        data["agent_model"] = _relative(data["output"], pathlib.Path(request["agents"]).parent)
    report(data)
    return 0 if result.ok else 1


def benchmark(request: dict) -> int:
    from opennve.agents import benchmark_agent, benchmark_report, load_agent_config
    from opennve.frames import load_frame_config

    params = request["params"]
    config = load_agent_config(request["agents"], params["agent"])
    frames = None
    if params.get("recording"):
        from opennve.recordings import open_recording

        frame_config = load_frame_config(request["frames"], params.get("frame") or config.frame)
        frames = []
        wanted = params.get("windows", 20)
        say(f"reading {wanted} windows of {params['recording']}")
        with open_recording(params["recording"], window={"duration_ms": params.get("window_ms", 40.0)}) as recording:
            for window in recording.windows():
                frame = window.frame(frame_config)
                if config.input != "tiles" or frame.tiles:
                    frames.append(frame)
                if len(frames) >= wanted:
                    break
    devices = list(params.get("devices") or [])
    if params.get("together"):
        from opennve.agents import benchmark as benchmark_module

        if hasattr(benchmark_module, "device_parts"):
            devices.append("cpu+gpu")
        else:
            say("note: this openNVE cannot run CPU and GPU together in the benchmark yet (needs a newer openNVE): "
                "cpu+gpu is left out")
    if not devices:
        say("error: no device to run")
        return 1
    say(f"agent {config.name}: {config.model_path.name} on {', '.join(devices)}")
    results = benchmark_agent(config, devices, frames=frames, count=params.get("inputs", 0))
    say("")
    say(benchmark_report(results))
    data = {"agent": config.name, "model": str(config.model_path), "results": results}
    try:  # the computer of the measurement, kept with the report
        from .system import collect

        data["system"] = collect()
        say("")
        say(data["system"]["text"])
    except Exception:
        pass
    report(data)
    return 0


def workflow_benchmark(request: dict) -> int:
    import opennve

    from .tools import PROGRESS_MARK

    if not hasattr(opennve, "benchmark_workflow"):
        say(f"error: openNVE {opennve.__version__} has no workflow benchmark (needs openNVE 1.3 with benchmark_workflow)")
        return 1
    params = request["params"]
    settings = list(params.get("settings") or [])
    order = (["cpu"] if "cpu" in settings else []) + [item for item in settings if item != "cpu"]

    def progress(line: str) -> None:
        say(line)
        if line.startswith("=== ") and line.rstrip().endswith(" ==="):
            name = line.strip("= \n")
            if name in order:  # the settings share 10 % .. 95 %
                fraction = 0.1 + 0.85 * order.index(name) / max(1, len(order))
                print(PROGRESS_MARK + json.dumps({"fraction": fraction, "stage": f"workflow with {name}"}), flush=True)

    root = pathlib.Path(request["root"])
    output = pathlib.Path(params.get("output") or "output")
    report_data = opennve.benchmark_workflow(
        request["files"]["workflows"], params["workflow"], settings=settings or None, recording=params.get("recording"),
        precision=params.get("precision", "fp16"), cpus=params.get("cpus"), blocks=10 if params.get("quick") else None,
        model=not params.get("skip_model"), output=output if output.is_absolute() else root / output, say=progress,
    )
    report_data.pop("system", None)  # replaced by the summary
    try:
        from .system import collect

        report_data["system"] = collect()
    except Exception:
        pass
    for result in report_data.get("workflows", []):
        result.pop("threads", None)
        for key in ("csv", "path"):
            if result.get(key):
                result[key] = _relative(result[key], root)
    for key in ("folder", "path"):
        if report_data.get(key):
            report_data[key] = _relative(report_data[key], root)
    report(report_data)
    return 0


def check(request: dict) -> int:
    from opennve.cli import main

    files = request.get("files") or {}
    paths = [files[kind] for kind in request["params"].get("files", []) if kind in files]
    if not paths:
        say("error: the project has none of these configuration files")
        return 1
    argv = ["check", *paths] + (["--load"] if request["params"].get("load") else [])
    output = io.StringIO()
    with contextlib.redirect_stderr(output):
        code = main(argv)
    if output.getvalue():
        say(output.getvalue().rstrip())
    report({"ok": code == 0, "files": [_relative(path, pathlib.Path(request["root"])) for path in paths]})
    return code


TOOLS = {"quantize": quantize, "transfer": transfer, "benchmark": benchmark, "check": check,
         "workflow-benchmark": workflow_benchmark}


def main() -> int:
    request = json.loads(sys.stdin.read())
    try:
        return TOOLS[request["tool"]](request)
    except KeyboardInterrupt:
        return 130
    except Exception as error:  # shown in the log of the job
        traceback.print_exc(file=sys.stdout)
        say(f"error: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
