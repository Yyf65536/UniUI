"""Read-only leaf execution diagnostics, never a visual quality metric."""

from __future__ import annotations

import math


def _finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _box(value, label):
    if (not isinstance(value, (list, tuple)) or len(value) != 4
            or not all(_finite_number(v) for v in value)
            or value[2] <= 0 or value[3] <= 0):
        raise ValueError(f"Invalid finite xywh box: {label}")
    return list(value)


def _xyxy(value):
    return (isinstance(value, (list, tuple)) and len(value) == 4
            and all(_finite_number(v) for v in value)
            and value[2] >= value[0] and value[3] >= value[1])


def _normal_text(value):
    return " ".join(value.split())


def _expected(plan):
    if not isinstance(plan, dict) or plan.get("schema") != "leaf-execution-v1":
        raise ValueError("Expected leaf-execution-v1 plan")
    canvas = plan.get("canvas")
    if (not isinstance(canvas, (list, tuple)) or len(canvas) != 2
            or not all(_finite_number(v) and v > 0 for v in canvas)):
        raise ValueError("Invalid finite canvas")
    groups, leaves = plan.get("groups"), plan.get("leaves")
    if not isinstance(groups, list) or not isinstance(leaves, list):
        raise ValueError("Plan groups and leaves must be lists")
    expected = {"uniui-canvas": [0, 0, *canvas]}
    group_ids = set()
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("id"), str) or not group["id"]:
            raise ValueError("Invalid group id")
        group_ids.add(group["id"])
        key = "uniui-region-" + group["id"]
        if key in expected:
            raise ValueError(f"Duplicate expected id: {key}")
        expected[key] = _box([group.get(k) for k in ("x", "y", "width", "height")], key)
    text_leaves = {}
    leaf_boxes = {}
    for leaf in leaves:
        if not isinstance(leaf, dict) or not isinstance(leaf.get("key"), str) or not leaf["key"]:
            raise ValueError("Invalid leaf key")
        if leaf.get("group_id") not in group_ids:
            raise ValueError(f"Unknown leaf group: {leaf['key']}")
        key = "uniui-region-" + leaf["key"]
        if key in expected:
            raise ValueError(f"Duplicate expected id: {key}")
        box = _box(leaf.get("global_box"), key)
        expected[key] = box
        leaf_boxes[key] = box
        if leaf.get("render_mode") == "text":
            if not isinstance(leaf.get("text"), str):
                raise ValueError(f"Missing text for {key}")
            text_leaves[key] = leaf["text"]
    return expected, leaf_boxes, text_leaves


def audit_leaf_execution(plan, diagnostics, tolerance=1):
    """Compare wrapper boxes and owned DOM text with a leaf execution plan.

    An incomplete text capture yields unknown text checks. Crossing text boxes
    are review risks; DOM presence cannot establish actual visual clipping.
    """
    if not _finite_number(tolerance) or tolerance < 0:
        raise ValueError("Tolerance must be finite and nonnegative")
    if not isinstance(diagnostics, dict):
        raise ValueError("Diagnostics must be an object")
    expected, leaf_boxes, text_leaves = _expected(plan)
    observed = {}
    for row in diagnostics.get("regionGeometry", []):
        if isinstance(row, dict):
            observed.setdefault(row.get("id"), []).append(row)

    missing, duplicate, mismatched, hidden, invalid_observed = [], [], [], [], []
    for key, box in expected.items():
        rows = observed.get(key, [])
        if not rows:
            missing.append(key)
            continue
        if len(rows) != 1:
            duplicate.append(key)
            continue
        row = rows[0]
        if not row.get("visible", False):
            hidden.append(key)
        actual = row.get("box")
        if (not isinstance(actual, (list, tuple)) or len(actual) != 4
                or not all(_finite_number(v) for v in actual)):
            invalid_observed.append(key)
            continue
        delta = [round(a - b, 3) for a, b in zip(actual, box)]
        if any(abs(v) > tolerance for v in delta):
            mismatched.append({"id": key, "expected_xywh": box,
                               "actual_xywh": list(actual), "delta": delta})

    text_rows = diagnostics.get("textGeometry")
    if not isinstance(text_rows, list):
        text_rows = None
    by_owner = {}
    if text_rows is not None:
        for row in text_rows:
            if isinstance(row, dict):
                by_owner.setdefault(row.get("ownerTestId"), []).append(row)
    capture_truncated = bool(diagnostics.get("textGeometryTruncated", False))
    if text_rows is not None and _finite_number(diagnostics.get("textGeometryCount")):
        capture_truncated |= diagnostics["textGeometryCount"] > len(text_rows)
    ownership_unknown = text_rows is not None and any(
        isinstance(row, dict) and "ownerTestId" not in row for row in text_rows)
    owned_text = diagnostics.get("ownedText")
    if not isinstance(owned_text, dict):
        owned_text = None
    text_mismatches, text_unknown, overflow_risks = [], [], []
    for key, expected_text in text_leaves.items():
        rows = by_owner.get(key, [])
        if text_rows is None or capture_truncated or ownership_unknown or any(
                row.get("textTruncated", False) or not isinstance(row.get("text"), str)
                for row in rows):
            text_unknown.append({"id": key, "reason": "incomplete_text_capture"})
            continue
        actual_text = (owned_text.get(key, "") if owned_text is not None
                       else "".join(row["text"] for row in rows))
        if not isinstance(actual_text, str):
            text_unknown.append({"id": key, "reason": "invalid_owned_text"})
            continue
        if _normal_text(actual_text) != _normal_text(expected_text):
            text_mismatches.append({"id": key, "expected": expected_text, "actual": actual_text})

    for key, box in leaf_boxes.items():
        left, top, width, height = box
        for row in by_owner.get(key, []):
            for kind, candidate in [("text", row.get("box"))] + [
                    ("line", line) for line in row.get("lineBoxes", [])]:
                if not _xyxy(candidate):
                    continue
                if (candidate[0] < left or candidate[1] < top
                        or candidate[2] > left + width or candidate[3] > top + height):
                    overflow_risks.append({"id": key, "text_id": row.get("id"),
                                           "kind": kind, "box_xyxy": list(candidate),
                                           "leaf_xywh": box})

    failures = (missing or duplicate or mismatched or hidden or invalid_observed
                or text_mismatches)
    status = "fail" if failures else "unknown" if text_unknown else "pass"
    return {"version": "leaf-execution-audit-v1", "expected_count": len(expected),
            "missing": missing, "duplicate": duplicate, "mismatched": mismatched,
            "hidden": hidden, "invalid_observed": invalid_observed,
            "text_mismatches": text_mismatches, "text_unknown": text_unknown,
            "overflow_risks": overflow_risks, "capture_truncated": capture_truncated,
            "ownership_unknown": ownership_unknown,
            "status": status, "passed": status == "pass", "tolerance_px": tolerance,
            "scope": "Execution diagnostics only, not a quality metric. DOM text presence and box crossings do not prove actual visual clipping or fidelity."}
