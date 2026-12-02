"""Offline FlutterAndroid development20 report, version mobile-flutter20-report-v1.

README: report(reportroot, partial=False) reads SOURCES.json and exactly 60
pages/{1..20}/{full,no_visual_feedback,direct}/RESULT.json cells. No generation,
rendering, or paid APIs are invoked. Full is transferred RN-selected feedback
DSL; no_visual_feedback is transferred pre-feedback DSL. This is backend
transfer evidence, not a causal test of feedback performed on Flutter.

Only explicitly recorded first_dart_analysis_success / initial_generation_success
are counted; missing fields remain unknown, including on transferred DSL cells.
The former is initial Dart analysis; the latter is initial static-contract
success, not compilation. Native build/render outcomes are reported separately.
Legacy first_build_success is never used to infer initial Dart-analysis success.
Constraint conformance is reported separately: safely rendered success cells
remain scored even with constraint_pass=False. Original issues are preserved;
this reporter neither reruns nor changes the frozen static validator.

Run with the existing perceptual-metrics Python environment. The CLI accepts
an absolute reportroot and --partial. Partial snapshots have separate immutable
manifests/metric directories; normal reporting requires all 60 RESULT files.
Existing metrics are reused only after their input bindings are verified.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys


VERSION = "mobile-flutter20-report-v1"
BACKEND = "FlutterAndroid"
ROOT = Path(__file__).resolve().parents[2]
PAGES = tuple(str(p) for p in range(1, 21))
ARMS = ("full", "no_visual_feedback", "direct")
LABELS = {
    "full": "transferred RN-selected feedback DSL",
    "no_visual_feedback": "transferred pre-feedback DSL",
    "direct": "direct FlutterAndroid generation",
}
NOTE = (
    "Full is transferred RN-selected feedback DSL; no_visual_feedback is "
    "transferred pre-feedback DSL. Feedback was not performed on Flutter. "
    "This exposed development20 backend-transfer comparison does not establish "
    "a causal Flutter-feedback benefit. Native build/render success, initial Dart "
    "analysis, and initial static-contract success are separate; absent flags "
    "remain unknown."
)
LOWER = {
    "lpips_alex_v01", "mae_rgb_01", "rmse_rgb_01", "deltaE2000_pixel_mean",
    "deltaE2000_pixel_p95", "matched_center_distance_diagonal",
}
METRICS = (
    "ssim_rgb_fullframe_v1", "ssim_gray_fullframe_v1", "lpips_alex_v01",
    "ms_ssim_rgb", "mae_rgb_01", "rmse_rgb_01", "psnr_rgb_db",
    "deltaE2000_pixel_mean", "deltaE2000_pixel_p95", "character_multiset_f1",
    "exact_line_occurrence_f1", "soft_line_text_f1", "text_box_iou_coverage",
    "matched_center_distance_diagonal",
)
EPSILON = 1e-10


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def absolute(value, label):
    path = Path(value)
    if not path.is_absolute():
        raise ValueError(f"{label} must be an absolute path: {path}")
    return path.resolve()


def observed_flags(rows, key):
    values = [r.get(key) for r in rows]
    return dict(success=sum(v is True for v in values),
                failed=sum(v is False for v in values),
                n=sum(type(v) is bool for v in values),
                unknown=sum(v is None for v in values))


def collect(root, partial):
    paths = [(page, arm, root / "pages" / page / arm / "RESULT.json")
             for page in PAGES for arm in ARMS]
    missing = [str(path) for _, _, path in paths if not path.is_file()]
    if missing and not partial:
        raise ValueError(f"WAIT_FOR_ALL_60_RESULTS: missing {len(missing)}; "
                         "use partial=True / --partial only for an explicit partial report")
    sources_path = root / "SOURCES.json"
    sources = read(sources_path)
    if not set(PAGES) <= set(sources):
        raise ValueError("SOURCES.json must contain string page IDs 1..20")
    bindings = {str(sources_path): sha(sources_path)}
    for page in PAGES:
        receipt = sources[page]["receipt"]
        reference = absolute(receipt["reference"], "reference")
        if sha(reference) != receipt["reference_sha256"]:
            raise ValueError(f"REFERENCE_HASH_MISMATCH: {reference}")
        bindings[str(reference)] = receipt["reference_sha256"]
    rows = []
    for page, arm, path in paths:
        if not path.is_file():
            result = dict(status="not_run", stage="missing_result", error=None,
                          build_success=None, render_success=None, geometry_pass=None)
        else:
            result = read(path)
            bindings[str(path)] = sha(path)
            for key in ("status", "render_folder", "build_success", "render_success", "geometry_pass"):
                if key not in result:
                    raise ValueError(f"Missing {key}: {path}")
        if result["status"] not in {"success", "failed", "not_run", "incomplete"}:
            raise ValueError(f"Unknown result status: {path}: {result['status']}")
        for key in ("build_success", "render_success", "geometry_pass", "constraint_pass",
                    "first_dart_analysis_success", "initial_generation_success"):
            if result.get(key) is not None and type(result[key]) is not bool:
                raise ValueError(f"Expected boolean/null {key}: {path}")
        for key, expected in (("page", page), ("arm", arm), ("backend", BACKEND)):
            if key in result and result[key] != expected:
                raise ValueError(f"Unexpected {key}: {path}")
        folder = result.get("render_folder")
        row = dict(result, page=page, arm=arm, backend=BACKEND,
                   model=result.get("model", "deepseek-v4.1-flash"),
                   arm_label=LABELS[arm], result_file=str(path),
                   result_present=path.is_file(), metrics=None, render_folder=None)
        if result["status"] == "success":
            if result.get("build_success") is not True or result.get("render_success") is not True or not folder:
                raise ValueError(f"Success requires successful build/render and render_folder: {path}")
            folder = absolute(folder, "render_folder")
            capture = folder / "render" / "GeneratedScreen.json"
            metadata = read(capture)
            if metadata.get("typechecked") is not True or metadata.get("pageErrors") != []:
                raise ValueError(f"Missing successful native capture evidence: {capture}")
            row["render_folder"] = str(folder)
            for artifact in (capture, folder / "render" / "GeneratedScreen.png"):
                bindings[str(artifact)] = sha(artifact)
        elif folder:
            # The frozen scorer scores any non-null folder regardless of status.
            # Retain the attempted path as evidence, but never score failed cells.
            row["attempted_render_folder"] = str(absolute(folder, "render_folder"))
        rows.append(row)
    return dict(report_version=VERSION, backend=BACKEND, sources=str(sources_path),
                rows=rows, input_bindings=bindings, partial=partial,
                missing_results=missing, interpretation=NOTE)


def validate_metrics(result, manifest):
    rows = result["rows"]
    expected = {(r["page"], r["arm"]): r for r in manifest["rows"]}
    if len(rows) != 60 or {(r["page"], r["arm"]) for r in rows} != set(expected):
        raise ValueError("METRIC_ROW_MEMBERSHIP_MISMATCH")
    for row in rows:
        original = expected[row["page"], row["arm"]]
        if any(row.get(k) != v for k, v in original.items() if k != "metrics"):
            raise ValueError("METRIC_ROW_PROVENANCE_MISMATCH")
        scores = row.get("metrics")
        if original["status"] != "success":
            if scores is not None:
                raise ValueError("FAILED_OR_NOT_RUN_SCORES_MUST_BE_NULL")
        elif not isinstance(scores, dict) or set(scores) != set(METRICS):
            raise ValueError("SUCCESS_REQUIRES_FROZEN_14_METRICS")
        elif any(v is not None and not finite(v) and not (k == "psnr_rgb_db" and v == "+Infinity")
                 for k, v in scores.items()):
            raise ValueError("INVALID_METRIC_VALUE")


def summarize(rows):
    summaries = {}
    for arm in ARMS:
        group = [r for r in rows if r["arm"] == arm]
        good = [r for r in group if r["status"] == "success"]
        block = dict(label=LABELS[arm], denominator=20,
                     status_counts=dict(Counter(r["status"] for r in group)),
                     result_files=sum(r["result_present"] for r in group),
                     evaluated=sum(r.get("metrics") is not None for r in good), means={})
        for key in ("build_success", "render_success", "geometry_pass", "constraint_pass",
                    "first_dart_analysis_success", "initial_generation_success"):
            block[key] = observed_flags(group, key)
        for key in METRICS:
            values = [(r.get("metrics") or {}).get(key) for r in good]
            numbers = [v for v in values if finite(v)]
            block["means"][key] = dict(n=len(numbers), mean=statistics.fmean(numbers) if numbers else None,
                                       nonfinite=sum(v == "+Infinity" for v in values))
        summaries[arm] = block
    index = {(r["page"], r["arm"]): r for r in rows}
    comparisons = {}
    for baseline in ("direct", "no_visual_feedback"):
        comparisons[baseline] = {}
        for key in METRICS:
            pairs = []
            for page in PAGES:
                base, full = index[page, baseline], index[page, "full"]
                a, b = (base.get("metrics") or {}).get(key), (full.get("metrics") or {}).get(key)
                if base["status"] == full["status"] == "success" and finite(a) and finite(b):
                    pairs.append((page, a, b))
            deltas = {page: b - a for page, a, b in pairs}
            sign = -1 if key in LOWER else 1
            comparisons[baseline][key] = dict(
                n=len(pairs), pages=[p for p, _, _ in pairs],
                baseline=statistics.fmean(a for _, a, _ in pairs) if pairs else None,
                full=statistics.fmean(b for _, _, b in pairs) if pairs else None,
                delta=statistics.fmean(deltas.values()) if pairs else None,
                improved=sum(sign * d > EPSILON for d in deltas.values()),
                worse=sum(sign * d < -EPSILON for d in deltas.values()),
                unchanged=sum(abs(d) <= EPSILON for d in deltas.values()), page_deltas=deltas)
    return summaries, comparisons


def markdown(summary):
    def fmt(value):
        return f"{value:.6f}" if finite(value) else "null"

    lines = ["# FlutterAndroid fixed development20", "", NOTE, "",
             f"Report version: {VERSION}. Partial: {summary['partial']}. "
             f"RESULT files: {summary['result_files']}/60. No paid API calls by this reporter.", "",
             "Build/render totals use all20 per arm. Flag n counts explicitly recorded booleans; "
             "unknown flags are not failures. Initial Dart analysis is not a native build. "
             "Initial contract reports initial_generation_success (static contract only), "
             "not compile/render success. Neither flag is inferred from native builds or legacy flags. "
             "Geometry or constraint failure does not exclude a safely rendered success cell "
             "from scoring or paired comparisons. Original static-validation failures and "
             "constraint issues remain unchanged; constraint conformance is separate from "
             "build/render availability. "
             "Metric means and pairs use finite values only; null OCR scores and +Infinity PSNR "
             "remain in the detailed results, with metric-specific denominators.", "",
             "| Arm | Build success (known n) | Render success (known n) | Initial Dart analysis (known n) | Initial contract (known n) | Geometry (known n) | Status counts |",
             "|---|---:|---:|---:|---:|---:|---|"]
    for arm in ARMS:
        block = summary["summaries"][arm]
        flags = [f"{block[k]['success']} ({block[k]['n']})" for k in
                 ("build_success", "render_success", "first_dart_analysis_success", "initial_generation_success", "geometry_pass")]
        lines.append("| " + " | ".join([LABELS[arm], *flags, json.dumps(block["status_counts"])]) + " |")
    lines += ["", "| Arm | Constraint pass | Constraint fail | Known n | Unknown |",
              "|---|---:|---:|---:|---:|"]
    for arm in ARMS:
        flags = summary["summaries"][arm]["constraint_pass"]
        lines.append(f"| {LABELS[arm]} | {flags['success']} | {flags['failed']} | "
                     f"{flags['n']} | {flags['unknown']} |")
    lines += ["", "| Metric | Full mean (n) | Pre-feedback mean (n) | Direct mean (n) |",
              "|---|---:|---:|---:|"]
    for metric in METRICS:
        cells = [summary["summaries"][a]["means"][metric] for a in ARMS]
        lines.append("| " + " | ".join([metric, *(f"{fmt(c['mean'])} ({c['n']})" for c in cells)]) + " |")
    for baseline, metrics in summary["comparisons"].items():
        lines += ["", f"Full minus {LABELS[baseline]}", "",
                  "| Metric | Paired n | Baseline | Full | Delta | Improved / worse / tied |",
                  "|---|---:|---:|---:|---:|---|"]
        for key, v in metrics.items():
            lines.append(f"| {key} | {v['n']} | {fmt(v['baseline'])} | {fmt(v['full'])} | "
                         f"{fmt(v['delta'])} | {v['improved']} / {v['worse']} / {v['unchanged']} |")
    lines += ["", "Failed, incomplete, or not-run cells (scores remain null):", ""]
    for r in summary["unavailable"]:
        detail = json.dumps(r, ensure_ascii=False).replace("`", "'")
        lines.append(f"- `{detail}`")
    if not summary["unavailable"]:
        lines.append("None.")
    lines += ["", "Constraint-failing cells (successful renders remain included):", ""]
    for row in summary["constraint_failures"]:
        lines.append("- `" + json.dumps(row, ensure_ascii=False).replace("`", "'") + "`")
    if not summary["constraint_failures"]:
        lines.append("None recorded.")
    lines += ["", f"[Metric results]({summary['metrics_results']}) · "
              f"[Manifest]({summary['manifest']}) · [Summary JSON]({summary['summary_path']})", ""]
    return "\n".join(lines)


def report(reportroot, partial=False):
    """Score once and summarize a new Flutter run; refuse incomplete default runs."""
    root = absolute(reportroot, "reportroot")
    manifest = collect(root, partial)  # Completeness and input checks precede writes.
    suffix = ".partial-" + hashlib.sha256(dump(manifest).encode()).hexdigest()[:16] if partial else ""
    manifest_path = root / ("METRIC_MANIFEST" + suffix + ".json")
    metrics_dir = root / ("metrics" + suffix)
    summary_path, md_path = root / "SUMMARY.json", root / "SUMMARY.md"
    for path in (manifest_path, metrics_dir, summary_path, md_path):
        if path.is_symlink():
            raise ValueError(f"REFUSE_SYMLINK_OUTPUT: {path}")
    if summary_path.exists():
        if read(summary_path).get("report_version") != VERSION:
            raise ValueError("REFUSE_OVERWRITE_UNOWNED_SUMMARY")
    elif md_path.exists():
        raise ValueError("REFUSE_OVERWRITE_UNOWNED_MARKDOWN")
    if manifest_path.exists():
        if read(manifest_path) != manifest:
            raise ValueError("INPUTS_CHANGED: preserve existing metrics; use a new report root")
    elif metrics_dir.exists():
        raise ValueError("REFUSE_REUSE_METRICS_WITHOUT_OWNED_MANIFEST")
    else:
        with manifest_path.open("x") as stream:
            stream.write(dump(manifest))
    if not metrics_dir.exists():
        # Lazy import keeps collection/report inspection independent of ML packages.
        for directory in (ROOT / "research", ROOT / "src"):
            if str(directory) not in sys.path:
                sys.path.insert(0, str(directory))
        from viewport_v8.measure_available_v3 import run
        run(str(manifest_path), str(metrics_dir))
    result = read(metrics_dir / "RESULTS.json")
    protocol = read(metrics_dir / "PROTOCOL.json")
    if protocol["inputs"].get(str(manifest_path)) != sha(manifest_path):
        raise ValueError("METRIC_MANIFEST_BINDING_MISMATCH")
    for bindings in (manifest["input_bindings"], protocol["inputs"], protocol["weights"]):
        for path, expected in bindings.items():
            if sha(path) != expected:
                raise ValueError(f"INPUT_BINDING_DRIFT: {path}")
    validate_metrics(result, manifest)
    summaries, comparisons = summarize(result["rows"])
    summary = dict(report_version=VERSION, backend=BACKEND, partial=partial,
                   planned_rows=60, result_files=60 - len(manifest["missing_results"]),
                   manifest=str(manifest_path), metrics_results=str(metrics_dir / "RESULTS.json"),
                   summary_path=str(summary_path), sources=manifest["sources"],
                   summaries=summaries, comparisons=comparisons, interpretation=NOTE,
                   direction_epsilon=EPSILON, reporter_paid_api_calls=0,
                   unavailable=[{k: r.get(k) for k in ("page", "arm", "status", "stage", "failure_phase", "failure_stage", "error")}
                                for r in result["rows"] if r["status"] != "success"],
                   constraint_failures=[dict(
                       {k: r.get(k) for k in ("page", "arm", "status", "constraint_pass", "constraint_issues")},
                       evaluated=r.get("metrics") is not None)
                       for r in result["rows"] if r.get("constraint_pass") is False])
    summary_path.write_text(dump(summary))
    md_path.write_text(markdown(summary))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reportroot", type=Path)
    parser.add_argument("--partial", action="store_true", help="Explicitly allow missing RESULT cells")
    args = parser.parse_args()
    value = report(args.reportroot, partial=args.partial)
    print(value["summary_path"])
