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
import re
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


def compile_model(request: dict) -> int:
    from opennve.agents import compile_agent, compile_report, load_agent_config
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
    options = {key: params[key] for key in ("compiler_python", "samples", "validation", "window_ms", "stride", "max_windows",
                                             "seed", "sampling", "width", "height", "optimization_level",
                                             "compression_level", "arch", "keep") if key in params}
    say(f"agent {config.name}: {config.model_path} -> {params['target']}")
    result = compile_agent(config, recordings, frame_config, params["target"], params.get("output"), progress=say,
                           **options)
    result["output"] = str(pathlib.Path(result["output"]).resolve())
    result["project_output"] = _relative(result["output"], pathlib.Path(request["root"]))
    say("")
    say(compile_report(result))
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
    import inspect

    extra = {}
    if params.get("usage") and "usage_s" in inspect.signature(benchmark_agent).parameters:
        extra["usage_s"] = 2.0  # CPU, GPU and RAM usage (openNVE 2.0)
    results = benchmark_agent(config, devices, frames=frames, count=params.get("inputs", 0), **extra)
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


def parse_batch_sizes(text, what: str = "batch sizes") -> list[int]:
    """"8, 32,64" -> [8, 32, 64]; empty: [] (the batch size of the agents). ValueError if not
    positive integers."""
    if text is None or (isinstance(text, str) and not text.strip()):
        return []
    items = text if isinstance(text, list) else str(text).split(",")
    values = []
    for item in items:
        item = str(item).strip()
        if not item:
            continue
        if not item.isdigit() or int(item) <= 0:
            raise ValueError(f"{what} must be positive integers, comma separated, for instance 8,32,64: {text}")
        if int(item) not in values:
            values.append(int(item))
    return values


def workflow_benchmark(request: dict) -> int:
    import opennve

    from .tools import PROGRESS_MARK

    if not hasattr(opennve, "benchmark_workflow"):
        say(f"error: openNVE {opennve.__version__} has no workflow benchmark (needs openNVE 2.0 with benchmark_workflow)")
        return 1
    params = request["params"]
    settings = list(params.get("settings") or [])
    order = (["cpu"] if "cpu" in settings else []) + [item for item in settings if item != "cpu"]
    try:
        batch_sizes = parse_batch_sizes(params.get("batch_sizes"))
        accelerator_threads = parse_batch_sizes(params.get("accelerator_threads"), "GPU / NPU threads")
    except ValueError as error:
        say(f"error: {error}")
        return 1
    # the runs are named "<setting> b<size> t<threads>" (the cpu setting without threads)
    order = [item + ("" if size is None else f" b{size}") + ("" if threads is None else f" t{threads}")
             for item in order for size in (batch_sizes or [None])
             for threads in ((accelerator_threads or [None]) if item != "cpu" else [None])]

    def progress(line: str) -> None:
        say(line)
        if line.startswith("=== ") and line.rstrip().endswith(" ==="):
            name = line.strip("= \n")
            if name in order:  # the settings share 10 % .. 95 %
                fraction = 0.1 + 0.85 * order.index(name) / max(1, len(order))
                print(PROGRESS_MARK + json.dumps({"fraction": fraction, "stage": f"workflow with {name}"}), flush=True)

    root = pathlib.Path(request["root"])
    output = pathlib.Path(params.get("output") or "output")
    import inspect

    extra = {}
    parameters = inspect.signature(opennve.benchmark_workflow).parameters
    if "usage" in parameters:  # openNVE with usage measurement
        extra["usage"] = bool(params.get("usage"))
    if params.get("profile"):
        if "profile" not in parameters:
            say("error: this openNVE can not profile the steps (needs openNVE 2.0 with benchmark-workflow --profile)")
            return 1
        extra["profile"] = True
    if batch_sizes:
        if "batch_sizes" not in parameters:
            say("error: this openNVE can not try batch sizes (needs openNVE 2.0 with benchmark-workflow --batch-size)")
            return 1
        extra["batch_sizes"] = batch_sizes
    if accelerator_threads:
        if "accelerator_threads" not in parameters:
            say("error: this openNVE can not try GPU / NPU threads (needs openNVE 2.0 with "
                "benchmark-workflow --accelerator-threads)")
            return 1
        extra["accelerator_threads"] = accelerator_threads
    report_data = opennve.benchmark_workflow(
        request["files"]["workflows"], params["workflow"], settings=settings or None, recording=params.get("recording"),
        precision=params.get("precision", "fp16"), cpus=params.get("cpus"), blocks=10 if params.get("quick") else None,
        model=not params.get("skip_model"), output=output if output.is_absolute() else root / output, say=progress,
        **extra,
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
    for key in ("folder", "path", "report"):
        if report_data.get(key):
            report_data[key] = _relative(report_data[key], root)
    report(report_data)
    return 0


def tile_thresholds(request: dict) -> int:
    import opennve

    from .tools import PROGRESS_MARK

    if not hasattr(opennve, "analyze_tile_thresholds"):
        say(f"error: openNVE {opennve.__version__} has no tile threshold analysis (needs openNVE with tile-thresholds)")
        return 1
    params = request["params"]
    try:
        thresholds = parse_batch_sizes(params.get("thresholds"), "thresholds") or None
    except ValueError as error:
        say(f"error: {error}")
        return 1

    def progress(line: str) -> None:
        say(line)
        if line.startswith("Running"):
            print(PROGRESS_MARK + json.dumps({"fraction": 0.1, "stage": "running the workflow up to the agent"}), flush=True)

    root = pathlib.Path(request["root"])
    output = pathlib.Path(params.get("output") or "output")
    report_data = opennve.analyze_tile_thresholds(
        request["files"]["workflows"], params["workflow"], recording=params.get("recording"), thresholds=thresholds,
        blocks=params.get("blocks"), output=output if output.is_absolute() else root / output, say=progress,
    )
    say("")
    say(opennve.tile_thresholds_report(report_data))
    if report_data.get("folder"):
        report_data["folder"] = _relative(report_data["folder"], root)
    report(report_data)
    return 0


def tile_filter(request: dict) -> int:
    import inspect

    import opennve

    from .tools import PROGRESS_MARK

    if not hasattr(opennve, "train_tile_filter"):
        say(f"error: openNVE {opennve.__version__} has no tile filter (needs openNVE with tile-filter)")
        return 1
    params = request["params"]
    newer = ("target", "sample", "files", "validation", "pattern", "labels", "validation_labels")
    if "target" not in inspect.signature(opennve.train_tile_filter).parameters and (
            any(params.get(key) for key in newer if key != "target") or params.get("target", "agent") != "agent"):
        say(f"error: openNVE {opennve.__version__} cannot learn from labels, sample or use validation recordings "
            "(needs a newer openNVE)")
        return 1
    root = pathlib.Path(request["root"])
    recordings = list(params.get("recordings") or []) + ([params["pattern"]] if params.get("pattern") else [])
    validation = params.get("validation") or None
    count_match = re.compile(r"\((\d+) / (\d+)\) \.\.\.$")

    def progress(line: str) -> None:
        say(line)
        if line.startswith("Running"):
            match = count_match.search(line)
            done, total = (int(match[1]), int(match[2])) if match else (1, 1)
            stage = line[len("Running "):].rstrip(" .")
            print(PROGRESS_MARK + json.dumps({"fraction": 0.05 + 0.8 * (done - 1) / total, "stage": stage}), flush=True)
        elif line.startswith("Training"):
            print(PROGRESS_MARK + json.dumps({"fraction": 0.88, "stage": "training"}), flush=True)

    output = pathlib.Path(params.get("output") or "models/tile_filter.json")
    try:
        targets = [int(value) for value in params["labels"].split(",") if value.strip()] if params.get("labels") else [2]
        report_data = opennve.train_tile_filter(
            request["files"]["workflows"], params["workflow"],
            recordings=recordings or None,  # the job runs in the project folder
            output=output if output.is_absolute() else root / output, recall=params.get("recall", 0.995),
            blocks=params.get("blocks"), say=progress, target=params.get("target", "agent"), targets=targets,
            min_label_events=params.get("min_label_events", 1), sample=params.get("sample"), files=params.get("files"),
            validation_recordings=validation,
            **({"validation_targets": [int(value) for value in params["validation_labels"].split(",") if value.strip()]}
               if params.get("validation_labels") else {}),
        )
    except ValueError as error:
        say(f"error: {error}")
        return 1
    report_data.pop("model", None)
    say("")
    say(opennve.tile_filter_report(report_data))
    if report_data.get("filter"):
        report_data["filter"] = _relative(report_data["filter"], root)
    report(report_data)
    return 0


def _shrink(values, size: int = 256):
    """A pixel map summed into blocks, at most size pixels wide (for the browser)."""
    import numpy as np

    height, width = values.shape
    factor = max(1, -(-width // size), -(-height // size))
    rows, cols = -(-height // factor), -(-width // factor)
    padded = np.zeros((rows * factor, cols * factor), values.dtype)
    padded[:height, :width] = values
    return padded.reshape(rows, factor, cols, factor).sum(axis=(1, 3)), factor


def _evaluate(opennve, params, numbers, offset, progress):
    return opennve.evaluate_events(
        params["predictions"], params["reference"], labels=numbers(params.get("labels")),
        predicted_labels=numbers(params.get("predicted_labels")), bin_ms=params.get("bin_ms", 1000.0),
        start_s=params.get("start"), end_s=params.get("end"), time_offset=offset if offset == "auto" else int(offset),
        any_polarity=bool(params.get("any_polarity")), sort=bool(params.get("sort")), maps=True, progress=progress,
    )


def evaluate(request: dict) -> int:
    import opennve

    from .tools import PROGRESS_MARK

    if not hasattr(opennve, "evaluate_events"):
        say(f"error: openNVE {opennve.__version__} has no evaluation (needs openNVE 2.0 with evaluate_events)")
        return 1
    params = request["params"]
    root = pathlib.Path(request["root"])

    def numbers(text):
        return None if not text else [int(value) for value in str(text).split(",") if value.strip()]

    last = [-1.0]

    def progress(fraction: float) -> None:
        if fraction - last[0] >= 0.02 or fraction >= 1:
            last[0] = fraction
            print(PROGRESS_MARK + json.dumps({"fraction": 0.05 + 0.9 * fraction, "stage": "comparing the events"}), flush=True)

    offset = params.get("time_offset") or "auto"
    say(f"found events {params['predictions']}, labeled recording {params['reference']}")
    try:
        result = _evaluate(opennve, params, numbers, offset, progress)
    except (ValueError, FileNotFoundError) as error:
        say(f"error: {error}")
        return 1
    say("")
    say(result.text())
    if params.get("output"):
        saved = result.save(root / params["output"])
        say(f"report saved: {_relative(str(saved), root)}")
    data = result.to_dict()
    data["predictions"], data["reference"] = params["predictions"], params["reference"]
    if params.get("output"):
        data["saved"] = params["output"]
    if result.maps is not None:
        maps = {}
        for name, values in result.maps.items():
            small, factor = _shrink(values)
            maps[name] = small.tolist()
        data["maps"] = {**maps, "factor": factor}
    report(data)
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


TOOLS = {"quantize": quantize, "compile": compile_model, "transfer": transfer, "benchmark": benchmark, "check": check,
         "workflow-benchmark": workflow_benchmark, "evaluate": evaluate, "tile-thresholds": tile_thresholds,
         "tile-filter": tile_filter}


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
