"""H2 geometry contract derived from the existing hierarchical DSL, not new vision.

Coordinates are diagnostic constraints, not a renderer or a replacement for
semantic grouping. Never rewrite the DSL or silently rescale an old canvas.
"""
from __future__ import annotations

import hashlib
import json
import math
from numbers import Real
from typing import Any

from .canvas import Canvas


def build_geometry_contract(dsl: dict[str, Any], canvas: Canvas) -> dict[str, Any]:
    canvas.check_dsl(dsl)
    nodes, issues, seen = [], [], set()

    def number(value):
        return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)

    def visit(node, parent, origin, parent_size, location):
        if not isinstance(node, dict):
            issues.append({"path": location, "kind": "invalid_node"})
            return
        node_id = str(node.get("id", ""))
        if not node_id or node_id in seen:
            issues.append({"path": location, "id": node_id, "kind": "missing_or_duplicate_id"})
        seen.add(node_id)
        style = node.get("style")
        if not isinstance(style, dict):
            issues.append({"path": location, "id": node_id, "kind": "invalid_style"})
            return
        width, height = style.get("width"), style.get("height")
        offset = style.get("offset", [0, 0] if parent is None else None)
        if (not number(width) or not number(height) or width <= 0 or height <= 0 or
                not isinstance(offset, list) or len(offset) != 2 or not all(number(v) for v in offset)):
            issues.append({"path": location, "id": node_id, "kind": "invalid_or_missing_geometry"})
            return
        x, y = offset
        gx, gy = origin[0] + x, origin[1] + y
        nodes.append({"id": node_id, "parent": parent, "type": node.get("type"),
                      "parent_relative_box": [x, y, width, height],
                      "canvas_box": [gx, gy, width, height]})
        tolerance = 1  # Input rounding only; never silently clamp.
        if parent is not None and (x < -tolerance or y < -tolerance or x + width > parent_size[0] + tolerance or y + height > parent_size[1] + tolerance):
            issues.append({"path": location, "id": node_id, "kind": "outside_parent"})
        if gx < -tolerance or gy < -tolerance or gx + width > canvas.width + tolerance or gy + height > canvas.height + tolerance:
            issues.append({"path": location, "id": node_id, "kind": "outside_canvas"})
        children = node.get("children", [])
        if not isinstance(children, list):
            issues.append({"path": location, "id": node_id, "kind": "invalid_children"})
            return
        for index, child in enumerate(children):
            visit(child, node_id, (gx, gy), (width, height), f"{location}/children/{index}")

    visit(dsl, None, (0, 0), canvas.size, "")
    return {"candidate": "h2-geometry-contract-local-v1", "canvas": list(canvas.size),
            "dsl_sha256": hashlib.sha256(json.dumps(dsl, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
            "nodes": nodes, "issues": issues,
            "policy": "diagnostic only; never clamp, flatten hierarchy, resize canvas, or replace source assets"}


def contract_prompt(contract: dict[str, Any]) -> str:
    return (
        "\n\nH2 geometry contract (derived from the supplied DSL; no extra image observations):\n"
        + json.dumps(contract, ensure_ascii=False, separators=(",", ":"))
        + "\nPreserve the semantic parent-child grouping. parent_relative_box is relative to its parent; "
        "canvas_box is the cumulative diagnostic position, NOT another offset to add. "
        "Use one coordinate frame per container: do not add Flexbox centering/padding again to an already "
        "absolute offset. Keep the root tied to the supplied canvas, not 375x812. "
        "Check bottom controls and repeated rows for accidental viewport clipping. "
        "Issues are warnings: resolve contradictions against the reference image, not by blindly clipping "
        "children or flattening the tree. Preserve valid existing geometry during local repairs. "
        "Do not replace missing images with new inferred content; follow the common asset policy."
    )
