"""Offline, source-only diagnostics for shallow UniUI DSL completeness.

This module reads detector atoms and DSL literals only. Its candidates and
warnings are review signals; it never changes geometry, text, or the DSL.
"""

from __future__ import annotations

from collections import defaultdict
import math
import re
from typing import Any


_SPACE = re.compile(r"\s+")


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _text(value: Any) -> str:
    return _SPACE.sub(" ", value).strip() if isinstance(value, str) else ""


def _props(node: dict) -> dict:
    value = node.get("properties", node.get("props", {}))
    return value if isinstance(value, dict) else {}


def _color(node: dict) -> tuple[str | None, str | None]:
    for container, key in ((node.get("style"), "style.backgroundColor"),
                           (_props(node), "properties.backgroundColor")):
        if isinstance(container, dict):
            value = container.get("backgroundColor")
            if isinstance(value, str) and value.strip():
                return key, value
    return None, None


def _xywh(node: dict, origin: tuple[float, float]) -> list[float] | None:
    style = node.get("style")
    if not isinstance(style, dict):
        return None
    offset = style.get("offset")
    values = [*offset, style.get("width"), style.get("height")] if isinstance(offset, (list, tuple)) and len(offset) == 2 else []
    if len(values) != 4 or not all(_number(v) for v in values):
        return None
    x, y, width, height = values
    return [origin[0] + x, origin[1] + y, width, height]


def _xyxy(box: list[float]) -> list[float]:
    x, y, width, height = box
    return [x, y, x + width, y + height]


def _area(box: list[float]) -> float:
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def _intersection(a: list[float], b: list[float]) -> float:
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def _contains_center(group_box: list[float], atom_box: list[float]) -> bool:
    x = (atom_box[0] + atom_box[2]) / 2
    y = (atom_box[1] + atom_box[3]) / 2
    return group_box[0] <= x < group_box[2] and group_box[1] <= y < group_box[3]


def _canvas_size(canvas: Any) -> list[float]:
    size = getattr(canvas, "size", canvas)
    if not isinstance(size, (list, tuple)) or len(size) != 2 or not all(_number(v) and v > 0 for v in size):
        raise ValueError("VISUAL_AUDIT_CANVAS")
    return list(size)


def audit_visual_completeness(dsl: dict, atoms: list[dict], canvas: Any) -> dict:
    """Report explicit group backgrounds and possible omitted detector text.

    `atoms` is the first return value from grouping.compact_atoms. Matching is
    exact after whitespace normalization, scoped to a unique center-owned group,
    and one-to-one so duplicate labels cannot hide omissions. Ambiguous owners
    are reported without claiming a missing leaf.
    """
    size = _canvas_size(canvas)
    if not isinstance(dsl, dict) or not isinstance(dsl.get("children"), list) or not isinstance(atoms, list):
        raise ValueError("VISUAL_AUDIT_INPUT")

    groups = []
    text_by_group: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    warnings = []
    for group in dsl["children"]:
        if not isinstance(group, dict) or not isinstance(group.get("children"), list):
            raise ValueError("VISUAL_AUDIT_GROUP")
        gid = group.get("id")
        group_xywh = _xywh(group, (0, 0))
        if not isinstance(gid, str) or not gid or group_xywh is None or group_xywh[2] <= 0 or group_xywh[3] <= 0:
            raise ValueError("VISUAL_AUDIT_GROUP_GEOMETRY")
        if any(entry["id"] == gid for entry in groups):
            raise ValueError("VISUAL_AUDIT_DUPLICATE_GROUP_ID")
        group_box = _xyxy(group_xywh)
        background_key, _ = _color(group)
        background = {"present": background_key is not None,
                      "source": background_key, "leaf_id": None, "coverage": 1.0 if background_key else 0.0}
        best_leaf_coverage = 0.0
        for index, leaf in enumerate(group["children"]):
            if not isinstance(leaf, dict):
                warnings.append({"issue": "invalid_leaf", "group_id": gid, "leaf_index": index})
                continue
            lid = leaf.get("id") if isinstance(leaf.get("id"), str) else None
            leaf_xywh = _xywh(leaf, (group_xywh[0], group_xywh[1]))
            leaf_box = _xyxy(leaf_xywh) if leaf_xywh is not None else None
            if leaf_box is None or _area(leaf_box) == 0:
                warnings.append({"issue": "leaf_boundary_size_risk", "group_id": gid, "leaf_id": lid,
                                 "reason": "missing_or_nonpositive_geometry"})
            elif (leaf_box[0] < group_box[0] or leaf_box[1] < group_box[1] or
                  leaf_box[2] > group_box[2] or leaf_box[3] > group_box[3] or
                  leaf_box[0] < 0 or leaf_box[1] < 0 or leaf_box[2] > size[0] or leaf_box[3] > size[1]):
                warnings.append({"issue": "leaf_boundary_size_risk", "group_id": gid, "leaf_id": lid,
                                 "reason": "extends_beyond_group_or_canvas", "canvas_box": leaf_box})

            props = _props(leaf)
            literal = props.get("text")
            normalized = _text(literal)
            if normalized:
                text_by_group[gid][normalized].append({"leaf_id": lid, "canvas_box": leaf_box})
                style = leaf.get("style") if isinstance(leaf.get("style"), dict) else {}
                font_size = style.get("fontSize", props.get("fontSize"))
                if not _number(font_size) or font_size <= 0:
                    warnings.append({"issue": "missing_font_size", "group_id": gid, "leaf_id": lid})
                elif leaf_xywh is not None and leaf_xywh[3] < font_size:
                    warnings.append({"issue": "leaf_boundary_size_risk", "group_id": gid, "leaf_id": lid,
                                     "reason": "text_box_shorter_than_font_size", "box_height": leaf_xywh[3],
                                     "font_size": font_size})
            elif leaf.get("type") == "text" and not isinstance(literal, str):
                warnings.append({"issue": "text_leaf_without_literal", "group_id": gid, "leaf_id": lid})

            leaf_background_key, _ = _color(leaf)
            if leaf_background_key and leaf_box is not None:
                coverage = _intersection(group_box, leaf_box) / _area(group_box)
                if coverage > best_leaf_coverage:
                    best_leaf_coverage = coverage
                    if background_key is None and coverage >= .9:
                        background = {"present": True, "source": "leaf." + leaf_background_key,
                                      "leaf_id": lid, "coverage": round(coverage, 4)}
        if not background["present"]:
            background["coverage"] = round(best_leaf_coverage, 4)
            warnings.append({"issue": "missing_explicit_group_background", "group_id": gid,
                             "best_leaf_coverage": round(best_leaf_coverage, 4)})
        groups.append({"id": gid, "canvas_box": group_box, "background": background})

    # Keep the cross-group diagnostic independent of match consumption order.
    all_text_groups = {gid: set(by_text) for gid, by_text in text_by_group.items()}
    missing = []
    matched = []
    for atom in atoms:
        if not isinstance(atom, dict) or not _text(atom.get("text")):
            continue
        aid = atom.get("id")
        raw_box = atom.get("canvas_box")
        if (not isinstance(raw_box, (list, tuple)) or len(raw_box) != 4 or
                not all(_number(v) for v in raw_box) or _area(raw_box) == 0):
            warnings.append({"issue": "invalid_text_atom_box", "atom_id": aid})
            continue
        atom_box = list(raw_box)
        owners = [group["id"] for group in groups if _contains_center(group["canvas_box"], atom_box)]
        if len(owners) > 1:
            warnings.append({"issue": "ambiguous_text_group", "atom_id": aid, "group_ids": owners})
            continue
        normalized = _text(atom["text"])
        owner = owners[0] if owners else None
        if owner is not None and text_by_group[owner][normalized]:
            available = text_by_group[owner][normalized]
            center = ((atom_box[0] + atom_box[2]) / 2, (atom_box[1] + atom_box[3]) / 2)
            def distance(item: dict) -> float:
                box = item["canvas_box"]
                if box is None:
                    return math.inf
                return ((box[0] + box[2]) / 2 - center[0]) ** 2 + ((box[1] + box[3]) / 2 - center[1]) ** 2
            closest = min(range(len(available)), key=lambda i: distance(available[i]))
            leaf = available.pop(closest)
            matched.append({"atom_id": aid, "group_id": owner, "leaf_id": leaf["leaf_id"]})
            continue
        other_groups = [gid for gid in (group["id"] for group in groups)
                        if gid != owner and normalized in all_text_groups.get(gid, ())]
        missing.append({"atom_id": aid, "text": atom["text"], "normalized_text": normalized,
                        "canvas_box": atom_box, "group_id": owner,
                        "reason": "no_containing_group" if owner is None else "no_unmatched_exact_text_in_group",
                        "same_text_other_group_ids": other_groups})

    return {"schema": "visual-completeness-source-v1", "canvas": size, "groups": groups,
            "missing_text_candidates": missing, "matched_text": matched, "warnings": warnings,
            "policy": "Source detector and DSL literals only; candidates require review and never alter text or geometry."}
