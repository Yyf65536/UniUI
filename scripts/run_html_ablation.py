"""Generate the three HTML module-ablation outputs for one prepared page.

Inputs are the structured source case and raw perception record described in
docs/NEW_RUNS.md. The adapter executable receives a canonical model request on
stdin and writes the model's response text to stdout. No transport is built in.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "research"), str(ROOT / "src")]

# The request builders use this key to select the study prompt and schema.
# The request sent to the reader's adapter carries the model selected on the CLI.
PROFILE = "deepseek-v4.1-flash"
RENDER_ERRORS = (ValueError, AssertionError, KeyError, subprocess.SubprocessError)


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def direct_control(case, raw, output, call, node):
    from html_generation_v5.ablation_controls_v2 import feedback_request
    from html_generation_v5.image_only_baseline_v1 import decode, render
    from html_generation_v5.raw_perception_baseline_v1 import request

    entry = case["entry"]
    groups = entry["preflight"]["groups"]
    last = None
    for i in range(2 * len(groups)):
        folder = output / f"direct-{i + 1}"
        folder.mkdir()
        if i == 0:
            body, _ = request(PROFILE, raw)
        else:
            body, _ = feedback_request(PROFILE, "page", "raw_perception", last,
                                       {"page": raw}, {"page": entry})
        text = call(body)
        try:
            last = render(folder, decode(text), entry, node)
        except RENDER_ERRORS as error:
            write(folder / "failure.json", {"error": type(error).__name__})
            if last is None:
                return {"status": "failed", "stage": "initial direct render"}
    return last


def structured(case, output, call, node, plan_file=None):
    from html_generation_v5.ablation_inputs_v1 import build, decode, enable_typography
    from html_generation_v5.color_diagnostics_v11 import diagnostics
    from html_generation_v5.compositor_v11 import enable as enable_compositor
    from paper_pipeline_html_v1 import generation_v2 as pipeline
    from paper_pipeline_v1.requests import request
    from paper_pipeline_v1.stage import validate_response
    from uniui.fullpage_metrics import load_srgb
    from viewport_v8.correction_context_v1 import build as correction_context

    enable_typography()
    enable_compositor()
    entry = case["entry"]
    groups = entry["preflight"]["groups"]
    reference = Path(entry["receipt"]["reference"])
    if plan_file:
        from viewport_v3.contracts import check_shallow
        from viewport_v4.live import base
        shallow = base.check(check_shallow(read(plan_file), groups, normalize=False))
    else:
        repair = None
        for _ in range(2):
            body, _ = request(PROFILE, "shallow", entry, groups,
                              [("source viewport", reference)], repair=repair)
            text = call(body)
            value, validation = validate_response(text, "shallow", entry, groups)
            if validation["pipeline_valid"]:
                shallow = validation["canonical"]
                break
            repair = correction_context(text, value, validation["issues"])
        else:
            failed = {"status": "failed", "stage": "shallow plan"}
            return failed, failed

    plan = output / "shallow.json"
    write(plan, shallow)
    case = dict(case, shallow=str(plan), explicit_grouping=True, crop_enabled=True)
    accepted = []
    for group in groups:
        repair = None
        for attempt in (1, 2):
            body, _, group_plan = build(PROFILE, case, group, "dsl", repair)
            text = call(body)
            value, check = decode(text, body, case, group, group_plan, "dsl")
            if value is not None:
                accepted.append((attempt, json.loads(text), value))
                break
            repair = {"previous_output": text, "errors": check["issues"]}
        else:
            failed = {"status": "failed", "stage": "local DSL", "group": group["id"]}
            return failed, failed

    emit = pipeline.HtmlEmitter(node)
    image, _ = load_srgb(reference, assume_untagged_srgb=True)
    surface = pipeline.surface(image, groups)
    paint = {"closed": surface, "planes": [] if surface else pipeline.planes(image, groups),
             "surround": pipeline.surround_color(image) if surface else None}

    def compile_groups(folder, values):
        locals_ = [item for _, _, value in values for item in value["locals"]]
        initial = emit(folder / "rendered", shallow, {"locals": locals_}, entry)
        return initial, pipeline.dsl_emit(folder, initial, entry, paint, image, node, False)

    try:
        _, initial_render = compile_groups(output / "initial", accepted)
    except RENDER_ERRORS as error:
        failure = {"status": "failed", "stage": "initial DSL render", "error": type(error).__name__}
        return failure, failure
    write(output / "no_feedback.json", initial_render)
    preview = Path(initial_render["folder"]) / "render/GeneratedScreen.png"
    errors = diagnostics(case, preview, output / "initial/ocr", node)["groups"]
    for i, (group, (attempt, payload, _)) in enumerate(zip(groups, accepted)):
        if attempt != 1 or not errors[group["id"]]:
            continue
        repair = dict(previous_output=payload, source_geometry_deviations=errors[group["id"]],
                      coordinate_units="viewport xyxy", score_used=False)
        body, _, group_plan = build(PROFILE, case, group, "dsl", repair, preview)
        text = call(body)
        value, _ = decode(text, body, case, group, group_plan, "dsl")
        if value is not None:
            accepted[i] = (attempt, json.loads(text), value)

    try:
        corrected, _ = compile_groups(output / "corrected", accepted)
        folder = output / "full"
        shared = pipeline.full_one(folder / "layout-feedback", corrected, entry, node)
        final, _ = pipeline.feedback(Path(shared["folder"]), folder / "source-feedback",
                                     entry, image, emit)
        result = pipeline.dsl_emit(folder, final, entry, paint, image, node, True)
    except RENDER_ERRORS as error:
        result = {"status": "failed", "stage": "feedback render", "error": type(error).__name__}
    return initial_render, result


def main():
    from hashlib import sha256
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--shallow-plan", type=Path, help="reuse the source-bound canonical plan for an archived case")
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--node", default="node")
    args = parser.parse_args()
    node = shutil.which(args.node)
    if not node:
        parser.error("Node.js is required for rendering")
    if not (ROOT / ".local/evaluation-vision-ocr-v1").is_file():
        parser.error("build the Vision OCR helper as described in docs/NEW_RUNS.md")
    case, raw = read(args.case), read(args.raw)
    receipt = case["entry"]["receipt"]
    if not case["entry"]["preflight"]["groups"]:
        parser.error("at least one source group is required")
    if (sha256(Path(raw["source_file"]).read_bytes()).digest() !=
            sha256(Path(receipt["reference"]).read_bytes()).digest()
            or raw["canvas"] != receipt["canvas"]):
        parser.error("the raw and structured cases must use the same source and viewport")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)

    def call(body):
        body = dict(body, model=args.model, max_output_tokens=32768)
        process = subprocess.run([str(args.adapter.resolve())], input=json.dumps(body),
                                 text=True, stdout=subprocess.PIPE, check=True)
        return process.stdout

    direct = direct_control(case, raw, output, call, node)
    write(output / "direct.json", direct)
    initial, full = structured(case, output, call, node, args.shallow_plan)
    write(output / "no_feedback.json", initial)
    write(output / "full.json", full)


if __name__ == "__main__":
    main()
