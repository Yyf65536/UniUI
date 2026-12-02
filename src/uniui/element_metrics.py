"""Independent-reference UI diagnostics; no DSL or embedding inputs.

Original implementation inspired by block-level UI evaluation, not a copy of
an upstream evaluator. OCR line matching is exploratory and is NOT human element
ground truth. Both inputs must use the same canvas and annotation granularity.
"""
from __future__ import annotations

from collections import Counter
import math
import unicodedata

SCHEMA = "ui-independent-element-diagnostics-v1"
TEXT_GATE = 0.65


def normalize_text(text: str) -> str:
    """NFKC and whitespace removal only; retain case, punctuation and repeats."""
    return "".join(c for c in unicodedata.normalize("NFKC", text) if not c.isspace())


def _ratio(common: float, total: int) -> float | None:
    return 2 * common / total if total else None


def _multiset_f1(a: Counter, b: Counter) -> float | None:
    return _ratio(sum((a & b).values()), sum(a.values()) + sum(b.values()))


def _similarity(a: str, b: str) -> float:
    """Normalized Levenshtein similarity, including single-character labels."""
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(current[-1] + 1, previous[j] + 1,
                               previous[j - 1] + (ca != cb)))
        previous = current
    return 1 - previous[-1] / max(len(a), len(b))


def validate_rows(rows: list[dict], canvas: list[int]) -> list[dict]:
    if len(canvas) != 2 or any(type(v) is not int or v <= 0 for v in canvas):
        raise ValueError("canvas must be two positive integer dimensions")
    clean, ids = [], set()
    for row in rows:
        key = str(row["id"])
        if key in ids:
            raise ValueError("duplicate annotation id: " + key)
        ids.add(key)
        box = row["box"]
        if len(box) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float))
                                or not math.isfinite(v) for v in box):
            raise ValueError("box must be finite pixel xywh")
        x, y, w, h = map(float, box)
        if w <= 0 or h <= 0 or x < -2 or y < -2 or x + w > canvas[0] + 2 or y + h > canvas[1] + 2:
            raise ValueError("box outside canvas or non-positive: " + key)
        text = row.get("text", "")
        if not isinstance(text, str):
            raise ValueError("annotation text must be a string")
        clean.append({"id": key, "text": normalize_text(text), "box": [x, y, w, h],
                      "type": row.get("type")})
    return clean


def box_iou(a: list[float], b: list[float]) -> float:
    x = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    y = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    intersection = x * y
    return intersection / (a[2] * a[3] + b[2] * b[3] - intersection)


def _center_distance(a: list[float], b: list[float], canvas: list[int]) -> float:
    return math.hypot(a[0] + a[2] / 2 - b[0] - b[2] / 2,
                      a[1] + a[3] / 2 - b[1] - b[3] / 2) / math.hypot(*canvas)


def _assignment(weights: list[list[float]], n: int, m: int) -> list[tuple[int, int]]:
    """Hungarian max-weight one-to-one assignment with n+m dummy nodes.

    Forbidden edges have zero weight, dummy nodes permit leaving any real node
    unmatched. No greedy reuse of one reference for multiple repeated outputs.
    """
    size = n + m
    if not n or not m:
        return []
    costs = [[-weights[i][j] if i < n and j < m else 0.0
              for j in range(size)] for i in range(size)]
    u, v, p, way = [0.0] * (size + 1), [0.0] * (size + 1), [0] * (size + 1), [0] * (size + 1)
    for i in range(1, size + 1):
        p[0], j0 = i, 0
        minimum, used = [math.inf] * (size + 1), [False] * (size + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], math.inf, 0
            for j in range(1, size + 1):
                if not used[j]:
                    current = costs[i0 - 1][j - 1] - u[i0] - v[j]
                    if current < minimum[j]:
                        minimum[j], way[j] = current, j0
                    if minimum[j] < delta:
                        delta, j1 = minimum[j], j
            for j in range(size + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minimum[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    return [(p[j] - 1, j - 1) for j in range(1, size + 1)
            if 0 < p[j] <= n and j <= m and weights[p[j] - 1][j - 1] > 0]


def text_diagnostics(reference: list[dict], candidate: list[dict], canvas: list[int]) -> dict:
    ref = [r for r in validate_rows(reference, canvas) if r["text"]]
    pred = [r for r in validate_rows(candidate, canvas) if r["text"]]
    similarities = [[_similarity(a["text"], b["text"]) for b in pred] for a in ref]
    weights = [[s + 1e-6 * box_iou(ref[i]["box"], pred[j]["box"]) if s >= TEXT_GATE else 0
                for j, s in enumerate(row)] for i, row in enumerate(similarities)]
    pairs = _assignment(weights, len(ref), len(pred))
    matched = [{"reference_id": ref[i]["id"], "candidate_id": pred[j]["id"],
                "reference_text": ref[i]["text"], "candidate_text": pred[j]["text"],
                "text_similarity": similarities[i][j],
                "iou": box_iou(ref[i]["box"], pred[j]["box"]),
                "center_distance_diagonal": _center_distance(ref[i]["box"], pred[j]["box"], canvas)}
               for i, j in pairs]
    ri, pi = {i for i, _ in pairs}, {j for _, j in pairs}
    ref_lines, pred_lines = Counter(r["text"] for r in ref), Counter(r["text"] for r in pred)
    ref_chars, pred_chars = Counter("".join(ref_lines.elements())), Counter("".join(pred_lines.elements()))
    total = len(ref) + len(pred)
    return {"schema": SCHEMA, "canvas": canvas, "scope": "ocr_text_lines_not_all_ui_elements",
            "reference_count": len(ref), "candidate_count": len(pred), "matched_count": len(pairs),
            "metrics": {
                "character_multiset_f1": _multiset_f1(ref_chars, pred_chars),
                "exact_line_occurrence_f1": _multiset_f1(ref_lines, pred_lines),
                "soft_line_text_f1": _ratio(sum(r["text_similarity"] for r in matched), total),
                "text_box_iou_coverage": _ratio(sum(r["iou"] for r in matched), total),
                "matched_center_distance_diagonal": (sum(r["center_distance_diagonal"] for r in matched) / len(matched)
                                                       if matched else None)},
            "matched": matched, "missed": [ref[i] for i in range(len(ref)) if i not in ri],
            "extra": [pred[j] for j in range(len(pred)) if j not in pi],
            "extra_exact_occurrences": dict(pred_lines - ref_lines),
            "policy": {"text_gate": TEXT_GATE, "normalization": "NFKC_remove_whitespace_retain_case_punctuation",
                       "geometry_tiebreak": 1e-6, "empty_both": "no_evidence_null",
                       "confidence_filter": "none", "box_coordinates": "pixel_xywh",
                       "limitations": "OCR errors and different line segmentation affect scores. Character multiset ignores order. No aggregate quality score or human truth claim."}}


def element_diagnostics(reference: list[dict], candidate: list[dict], canvas: list[int], *, iou_gate: float = 0.5) -> dict:
    """Typed detection accuracy requiring independently annotated reference boxes.

    Candidate type labels must use the frozen reference ontology. This must not
    be called 'source element accuracy' if reference boxes come from our DSL.
    """
    if not 0 < iou_gate <= 1:
        raise ValueError("iou gate must be in (0,1]")
    ref, pred = validate_rows(reference, canvas), validate_rows(candidate, canvas)
    if any(not isinstance(r["type"], str) or not r["type"] for r in ref + pred):
        raise ValueError("element evaluation requires explicit types on both sides")
    weights = [[min(len(ref), len(pred)) + 1 + box_iou(a["box"], b["box"]) if a["type"] == b["type"]
                and box_iou(a["box"], b["box"]) >= iou_gate else 0 for b in pred] for a in ref]
    pairs = _assignment(weights, len(ref), len(pred))
    count, total = len(pairs), len(ref) + len(pred)
    return {"schema": SCHEMA, "scope": "typed_independent_reference_elements", "iou_gate": iou_gate,
            "reference_count": len(ref), "candidate_count": len(pred), "matched_count": count,
            "precision": count / len(pred) if pred else (0.0 if ref else None),
            "recall": count / len(ref) if ref else None, "f1": _ratio(count, total),
            "iou_coverage": _ratio(sum(box_iou(ref[i]["box"], pred[j]["box"]) for i, j in pairs), total),
            "matched": [{"reference_id": ref[i]["id"], "candidate_id": pred[j]["id"]} for i, j in pairs],
            "missed_ids": [r["id"] for i, r in enumerate(ref) if i not in {a for a, _ in pairs}],
            "extra_ids": [r["id"] for j, r in enumerate(pred) if j not in {b for _, b in pairs}]}
