"""Source-canvas-only OCR partitioning, independent of DSL and model output.

Exploratory measurement adapter, not a method reward or human ground truth.
Keep the whole-image evaluator unchanged. The fixed short cores limit how far
image context can affect recognition; halos reduce (but cannot remove) seams.
"""
from __future__ import annotations

import math

from uniui.element_metrics import box_iou, normalize_text, validate_rows

SCHEMA = "fixed-source-canvas-regional-ocr-v1"
POLICY = {
    "core_height": "ceil(source_width / 3)",
    "halo": "ceil(core_height / 8)",
    "horizontal_extent": "full_width",
    "resize": False,
    "ownership": "box_center_y_in_half_open_core",
    "seam_dedup": "cross_stripe_exact_normalized_text_and_iou_ge_0.5",
    "dedup_preference": "larger_artificial_edge_clearance_then_stripe_then_id",
    "confidence_filter": "none",
    "partial_or_disagreeing_text": "retain_and_flag_no_fuzzy_merge",
    "role_or_score_dependent_rules": False,
}


def plan_stripes(canvas: list[int]) -> list[dict]:
    validate_rows([], canvas)
    width, height = canvas
    core_height = (width + 2) // 3
    halo = (core_height + 7) // 8
    return [{"index": i, "core_y": [top, min(top + core_height, height)],
             "crop_xyxy": [0, max(0, top - halo), width,
                           min(height, top + core_height + halo)]}
            for i, top in enumerate(range(0, height, core_height))]


def merge_stripes(canvas: list[int], stripe_outputs: list[dict]) -> dict:
    """Translate to global pixels, assign core ownership and dedup only seams.

    Each output is {stripe: frozen plan entry, canvas: local size, observations}.
    Missing stripes are a failed extraction, never a smaller successful sample.
    Repeated text at different positions and same-stripe duplicates are retained.
    """
    plan = plan_stripes(canvas)
    if len(stripe_outputs) != len(plan):
        raise ValueError("missing_or_extra_stripes")
    candidates, excluded = [], []
    for expected, output in zip(plan, stripe_outputs):
        if output["stripe"] != expected:
            raise ValueError("stripe_plan_mismatch")
        left, top, right, bottom = expected["crop_xyxy"]
        local_canvas = [right - left, bottom - top]
        if output["canvas"] != local_canvas:
            raise ValueError("stripe_canvas_mismatch")
        validate_rows(output["observations"], local_canvas)
        for local in output["observations"]:
            confidence = local.get("confidence")
            if (confidence is not None and (isinstance(confidence, bool)
                    or not isinstance(confidence, (int, float))
                    or not math.isfinite(confidence) or not 0 <= confidence <= 1)):
                raise ValueError("invalid_confidence")
            x, y, w, h = local["box"]
            row = dict(local, id=f"s{expected['index']}:{local['id']}",
                       box=[x + left, y + top, w, h], stripe=expected["index"])
            cy = row["box"][1] + h / 2
            core_top, core_bottom = expected["core_y"]
            if not core_top <= cy < core_bottom:
                excluded.append({"observation": row, "reason": "halo_not_owned"})
                continue
            edges = []
            if top > 0:
                edges.append(y)
            if bottom < canvas[1]:
                edges.append(bottom - top - (y + h))
            row["artificial_edge_clearance"] = min(edges) if edges else canvas[1]
            candidates.append(row)
    validate_rows(candidates, canvas)
    kept, deduplicated = [], []
    for row in sorted(candidates, key=lambda r: (-r["artificial_edge_clearance"], r["stripe"], r["id"])):
        match = next((other for other in kept if other["stripe"] != row["stripe"]
                      and normalize_text(other["text"]) == normalize_text(row["text"])
                      and box_iou(other["box"], row["box"]) >= 0.5), None)
        if match is None:
            kept.append(row)
        else:
            deduplicated.append({"removed": row, "retained_id": match["id"],
                                 "reason": "same_text_overlapping_cross_stripe"})
    kept.sort(key=lambda r: (r["box"][1], r["box"][0], r["id"]))
    conflicts = [{"first_id": a["id"], "second_id": b["id"], "iou": box_iou(a["box"], b["box"])}
                 for i, a in enumerate(kept) for b in kept[i + 1:]
                 if a["stripe"] != b["stripe"] and box_iou(a["box"], b["box"]) >= 0.5
                 and normalize_text(a["text"]) != normalize_text(b["text"])]
    return {"schema": SCHEMA, "canvas": canvas, "observations": kept,
            "audit": {"raw_count": sum(len(s["observations"]) for s in stripe_outputs),
                      "core_owned_before_dedup": len(candidates), "halo_excluded": excluded,
                      "seam_deduplicated": deduplicated, "unresolved_seam_conflicts": conflicts},
            "limitations": "Fixed crops can split, omit or change OCR lines. Equal pixels should have equal context only within the same crop. Not semantic element ground truth."}
