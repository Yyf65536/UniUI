"""Opt-in GROUP-frame output to the existing immediate-parent-local DSL.

Every input descendant uses the same group origin, including grandchildren.
The supplied parent retains its page position; its GROUP-frame origin is (0, 0).
Call exactly once on output requested with grounded_group_frame.md, then call
uniui.grouping.validate_local(result, parent). Legacy local output cannot be
autodetected or safely reinterpreted as this protocol; this is not idempotent.

Conversion preserves the tree and its geometry. It does not establish semantic
correctness, repair containment, or replace the existing validation gate.
"""
from __future__ import annotations

from copy import deepcopy
import math
from typing import Any


def _finite_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _geometry(node: Any, path: str) -> tuple[int | float, int | float]:
    if not isinstance(node, dict):
        raise ValueError(f"{path}:GROUP_FRAME_NODE_OBJECT")
    style = node.get("style")
    if not isinstance(style, dict):
        raise ValueError(f"{path}:GROUP_FRAME_STYLE_OBJECT")
    offset = style.get("offset")
    width, height = style.get("width"), style.get("height")
    if (not isinstance(offset, list) or len(offset) != 2
            or not all(_finite_number(v) for v in [width, height, *offset])
            or width <= 0 or height <= 0):
        raise ValueError(f"{path}:GROUP_FRAME_GEOMETRY_REQUIRED")
    return offset[0], offset[1]


def localize_children(
    children: list[dict[str, Any]], parent: dict[str, Any]
) -> list[dict[str, Any]]:
    """Return a deep copy with each offset relative to its immediate parent.

    Require explicit finite x/y and positive finite width/height on the parent
    and every descendant. Top-level offsets stay group-relative; the parent's
    page offset is validated but never subtracted from them. Nested offsets
    subtract only the immediate parent's ORIGINAL GROUP-frame position.

    Raise ValueError on malformed geometry/hierarchy or nonfinite subtraction.
    Negative offsets and out-of-parent boxes are left intact for validate_local
    (including its existing 2px tolerance). Never round, clip, move or resize a
    box, expand its parent, flatten the tree, or change non-offset properties.
    Neither input is mutated, including when validation fails partway through.
    """
    _geometry(parent, "parent")
    if not isinstance(children, list):
        raise ValueError("GROUP_FRAME_CHILDREN_ARRAY")
    result = deepcopy(children)

    def visit(node: Any, origin: tuple[int | float, int | float], path: str) -> None:
        x, y = _geometry(node, path)
        local = [x - origin[0], y - origin[1]]
        if not all(_finite_number(v) for v in local):
            raise ValueError(f"{path}:GROUP_FRAME_LOCAL_NONFINITE")
        node["style"]["offset"] = local
        sub = node.get("children", [])
        if not isinstance(sub, list):
            raise ValueError(f"{path}:GROUP_FRAME_CHILDREN_ARRAY")
        for index, child in enumerate(sub):
            visit(child, (x, y), f"{path}/{index}")

    for index, node in enumerate(result):
        visit(node, (0, 0), str(index))
    return result
