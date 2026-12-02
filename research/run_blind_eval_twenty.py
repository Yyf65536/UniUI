"""Offline, symmetric OCR evaluation of the unchanged historical 20-page cohort.

No paid generation, no renderer, no DSL read and no access to API credentials.
This is an evaluator pilot on old real screenshots, NOT a new paired experiment.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
from datetime import datetime, timezone

from PIL import Image
from uniui.element_metrics import text_diagnostics

ROOT = Path(__file__).resolve().parents[1]
COHORT = ROOT / "outputs/stratified-20-20260928/cohort.json"
DIRECT = ROOT / "outputs/stratified-20-20260928/glm-frozen-v1/RESULTS.json"
REPAIRED = ROOT / "outputs/defect-closure-20260929/source-color-runs-twenty-v1/RESULTS.json"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    """Write newly derived run artifacts, never alter historical inputs."""
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def recognize(image, directory, binary):
    binding = {"image_sha256": sha(image), "binary_sha256": sha(binary), "os": platform.platform()}
    output = directory / (binding["image_sha256"] + ".json")
    if not output.exists():
        result = subprocess.run([str(binary), str(image), str(output)], capture_output=True,
                                text=True, timeout=45)
        if result.returncode:
            raise ValueError("ocr_failed: " + result.stderr[:500])
    value = read(output)
    if value["image_sha256"] != binding["image_sha256"] or value["schema"] != "apple-vision-blind-ui-eval-v1":
        raise ValueError("invalid_ocr_cache_binding")
    return value, binding


def summarize(rows, cohort):
    summary = {}
    for arm in ("historical_direct", "historical_repaired_dsl"):
        group = [r for r in rows if r["arm"] == arm]
        good = [r for r in group if r["status"] == "evaluated"]
        metrics = {}
        for key in ("character_multiset_f1", "exact_line_occurrence_f1", "soft_line_text_f1",
                    "text_box_iou_coverage", "matched_center_distance_diagonal"):
            values = [r["diagnostics"]["metrics"][key] for r in good
                      if r["diagnostics"]["metrics"][key] is not None]
            metrics[key] = {"mean": statistics.mean(values) if values else None, "n": len(values)}
        summary[arm] = {"planned": len(cohort), "evaluated": len(good),
                        "status_counts": dict(Counter(r["status"] for r in group)),
                        "historical_primary_status_counts": dict(Counter(r["historical_primary_status"] for r in group)),
                        "metrics_conditional_on_available_screenshot": metrics}
    paired = []
    for page in cohort:
        group = [r for r in rows if r["page"] == page["page"] and r["status"] == "evaluated"]
        if len(group) != 2:
            continue
        a = next(r for r in group if r["arm"] == "historical_direct")
        b = next(r for r in group if r["arm"] == "historical_repaired_dsl")
        deltas = {k: b["diagnostics"]["metrics"][k] - v for k, v in a["diagnostics"]["metrics"].items()
                  if v is not None and b["diagnostics"]["metrics"][k] is not None}
        paired.append({"page": page["page"], "type": page["type"],
                       "complexity": page["structure_complexity"], "deltas_absolute": deltas})
    return {"arms": summary, "paired_n": len(paired), "paired_rows": paired,
            "paired_mean_deltas_absolute": {k: statistics.mean(r["deltas_absolute"][k] for r in paired if k in r["deltas_absolute"])
                                            for k in {k for r in paired for k in r["deltas_absolute"]}},
            "warning": "Old screenshot evaluator pilot. Recovered historical failures remain failed in primary-status counts. Not evidence of a fresh method gain or all-element accuracy."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ocr-binary", type=Path, default=ROOT / ".local/evaluation-vision-ocr-v1")
    args = parser.parse_args()
    out, binary = args.out.resolve(), args.ocr_binary.resolve()
    if out.exists():
        raise ValueError("new run directory required; existing results never overwritten")
    cohort = read(COHORT)["pages"]
    if len(cohort) != 20 or len({p["page"] for p in cohort}) != 20:
        raise ValueError("expected frozen distinct 20-page cohort")
    direct = {r["page"]: r for r in read(DIRECT)["rows"] if r["condition"] == "direct"}
    repaired = {r["page"]: r for r in read(REPAIRED)["rows"]}
    lock = ROOT / ".local/evaluation-twenty.lock"
    with lock.open("x") as handle:
        handle.write(str(os.getpid()))
    try:
        out.mkdir(parents=True)
        cache = out / "ocr"
        cache.mkdir()
        protocol = {"schema": "blind-ocr-twenty-evaluation-v1", "created_utc": datetime.now(timezone.utc).isoformat(),
                    "pages": [p["page"] for p in cohort], "source": "historical_frozen_20_development_only",
                    "paid_calls": 0, "canvas_policy": "exact_equal_no_resize", "reference_truth": "symmetric_OCR_not_human",
                    "bindings": {str(p.relative_to(ROOT)): sha(p) for p in
                                 [COHORT, DIRECT, REPAIRED, Path(__file__), ROOT / "src/uniui/element_metrics.py",
                                  ROOT / "research/evaluation_vision_ocr.swift"]},
                    "ocr_binary_sha256": sha(binary), "os": platform.platform(),
                    "no_metric_weight_fit": True, "empty_both": "null_no_evidence"}
        save(out / "protocol.json", protocol)
        rows = []
        for page in cohort:
            key = page["page"]
            ref_path = Path(repaired[key]["reference"])
            reference, ref_error = None, None
            try:
                if sha(page["source"]) != page["source_sha256"]:
                    raise ValueError("original_source_hash_mismatch")
                with Image.open(ref_path) as image:
                    canvas = list(image.size)
                if canvas != page["canvas"]:
                    raise ValueError("reference_canvas_mismatch")
                reference, ref_binding = recognize(ref_path, cache, binary)
                if reference["canvas"] != canvas:
                    raise ValueError("reference_ocr_canvas_mismatch")
            except Exception as error:
                ref_error = str(error)
            for arm, old in (("historical_direct", direct[key]), ("historical_repaired_dsl", repaired[key])):
                rr = old.get("render_result", {})
                candidate = old.get("screenshot") or rr.get("screenshot") or rr.get("candidate", {}).get("path")
                row = {"page": key, "arm": arm, "type": page["type"], "complexity": page["structure_complexity"],
                       "historical_status": old["status"], "historical_primary_status": old.get("primary_status", old["status"]),
                       "reference": str(ref_path), "candidate": candidate, "diagnostics": None}
                try:
                    if ref_error:
                        raise ValueError("reference_failed: " + ref_error)
                    if not candidate:
                        row["status"] = "no_historical_screenshot"
                    else:
                        with Image.open(candidate) as image:
                            if list(image.size) != canvas:
                                raise ValueError("candidate_canvas_mismatch_no_resize")
                        expected = old.get("screenshot_sha256") or rr.get("screenshot_sha256") or rr.get("candidate", {}).get("sha256")
                        if expected and sha(candidate) != expected:
                            raise ValueError("historical_candidate_hash_mismatch")
                        pred, pred_binding = recognize(candidate, cache, binary)
                        if pred["canvas"] != canvas:
                            raise ValueError("candidate_ocr_canvas_mismatch")
                        row.update(status="evaluated", reference_binding=ref_binding, candidate_binding=pred_binding,
                                   historical_expected_hash=expected,
                                   diagnostics=text_diagnostics(reference["observations"], pred["observations"], canvas))
                except Exception as error:
                    row.update(status="evaluation_failed", error=str(error))
                rows.append(row)
            save(out / "progress.json", {"pid": os.getpid(), "completed_pages": len(rows) // 2, "planned_pages": 20,
                                         "status": "active", "last_page": key})
            save(out / "RESULTS.json", {"protocol": protocol, "rows": rows, "summary": summarize(rows, cohort)})
            print(key + ": " + ", ".join(r["arm"] + "=" + r["status"] for r in rows[-2:]), flush=True)
        save(out / "progress.json", {"pid": os.getpid(), "completed_pages": 20, "planned_pages": 20, "status": "complete"})
        print(json.dumps(summarize(rows, cohort), ensure_ascii=False), flush=True)
    finally:
        lock.unlink()


if __name__ == "__main__":
    main()
