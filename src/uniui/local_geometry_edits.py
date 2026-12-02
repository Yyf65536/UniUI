"""Atomic geometry patches for opt-in GROUP FRAME children, before localization.

Only selected nodes' width, height and offset may change. This module neither
infers the input coordinate frame nor converts coordinates. Pass the returned
GROUP FRAME tree through localize_children once, then the unchanged
validate_local gate. Already-localized output is not a valid substitute for the
original GROUP FRAME source. Containment and semantic correctness are not
guaranteed by accepting a patch.
"""
from copy import deepcopy
import hashlib
import json
import math


_GEOMETRY_KEYS = {"width", "height", "offset"}
_MAX_EDITS = 12


def _json_text(value):
    """Canonical JSON without silently coercing tuples or object keys."""
    try:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False)
        text.encode("utf-8")
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise ValueError("GEOMETRY_EDIT_JSON_REQUIRED") from exc

    def check(item):
        if isinstance(item, dict):
            if any(not isinstance(key, str) for key in item):
                raise ValueError("GEOMETRY_EDIT_JSON_STRING_KEYS_REQUIRED")
            for child in item.values():
                check(child)
        elif isinstance(item, list):
            for child in item:
                check(child)
        elif item is not None and not isinstance(item, (str, int, float, bool)):
            raise ValueError("GEOMETRY_EDIT_JSON_REQUIRED")

    # dumps has already rejected cycles and nonfinite JSON numbers.
    check(value)
    return text


def _number(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _check_geometry(value, where):
    if not isinstance(value, dict) or set(value) != _GEOMETRY_KEYS:
        raise ValueError(f"{where}:GEOMETRY_EDIT_GEOMETRY_SCHEMA")
    width, height, offset = value["width"], value["height"], value["offset"]
    if (not isinstance(offset, list) or len(offset) != 2
            or not all(_number(v) for v in [width, height, *offset])
            or width <= 0 or height <= 0):
        raise ValueError(f"{where}:GEOMETRY_EDIT_GEOMETRY_REQUIRED")


def _index(children):
    if not isinstance(children, list):
        raise ValueError("GEOMETRY_EDIT_CHILDREN_ARRAY")
    nodes = {}

    def visit(node):
        if not isinstance(node, dict):
            raise ValueError("GEOMETRY_EDIT_NODE_OBJECT")
        node_id = node.get("id")
        if not isinstance(node_id, str) or not node_id.strip():
            raise ValueError("GEOMETRY_EDIT_SOURCE_ID_REQUIRED")
        if node_id in nodes:
            raise ValueError(f"GEOMETRY_EDIT_DUPLICATE_SOURCE_ID:{node_id}")
        style = node.get("style")
        if not isinstance(style, dict):
            raise ValueError(f"{node_id}:GEOMETRY_EDIT_STYLE_OBJECT")
        _check_geometry({key: style.get(key) for key in _GEOMETRY_KEYS}, node_id)
        nodes[node_id] = node
        sub = node.get("children", [])
        if not isinstance(sub, list):
            raise ValueError(f"{node_id}:GEOMETRY_EDIT_CHILDREN_ARRAY")
        for child in sub:
            visit(child)

    for node in children:
        visit(node)
    return nodes


def _source(children):
    text = _json_text(children)
    return text, _index(children)


def canonical_children(children):
    """Return deterministic UTF-8-ready JSON for the complete GROUP FRAME tree.

    Sort object keys, preserve array order and every value, emit Unicode without
    ASCII escaping and omit optional whitespace. Require JSON data, globally
    unique nonempty node IDs and explicit finite xywh with positive dimensions.
    No coordinate conversion, normalization or containment repair is performed.
    """
    return _source(children)[0]


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def containment_residuals(children, parent):
    """Source-frame per-axis violations, without changing any coordinates.

    The outer parent is immutable and has GROUP origin (0,0), regardless of its
    page offset. A nested parent's bounds use its ORIGINAL group-frame offset.
    Report exact overflow and tolerated overflow separately; never suggest an
    automatic clamp or use a generated screenshot to choose a repair.
    """
    _source(children)
    style = parent['style']
    _check_geometry({k: style[k] for k in _GEOMETRY_KEYS}, 'enclosing_group')
    rows = []

    def visit(nodes, owner, bounds):
        px, py, pw, ph = bounds
        for node in nodes:
            s = node['style']; x, y = s['offset']; w, h = s['width'], s['height']
            excess = {'left': max(0, px-x), 'top': max(0, py-y),
                      'right': max(0, x+w-px-pw), 'bottom': max(0, y+h-py-ph)}
            if any(v > 2 for v in excess.values()):
                rows.append({'node_id': node['id'], 'parent_id': owner,
                    'group_frame_xywh': [x, y, w, h], 'parent_group_frame_xywh': bounds,
                    'overflow_px': excess,
                    'unresolved_axes': [a for a in ('x', 'y') if
                        (max(excess['left'], excess['right']) if a == 'x'
                         else max(excess['top'], excess['bottom'])) > 2],
                    'constraints': {'x_min': px, 'y_min': py,
                                    'x_plus_width_max': px+pw, 'y_plus_height_max': py+ph}})
            visit(node.get('children', []), node['id'], [x, y, w, h])

    visit(children, parent['id'], [0, 0, style['width'], style['height']])
    return rows


def geometry_patch_prompt(children, errors, parent=None):
    """Describe a bounded patch against this canonical source, in GROUP FRAME.

    Reference images must be supplied by the caller. Only source children and
    validation diagnostics are included here; no evaluation or filesystem data
    is added. Diagnostics from validate_local use immediate-parent-local xywh.
    """
    source = canonical_children(children)
    residuals = '' if parent is None else (
        '\nAXIS CONSTRAINTS (GROUP FRAME, exact nominal bounds; validator tolerance remains 2px):\n'
        + _json_text(containment_residuals(children, parent))
        + '\nResolve EVERY listed axis, then recompute all four inequalities for ALL edited nodes and their descendants. '
        'A height change cannot fix x+width overflow. The enclosing group cannot grow. '
        'Inspect the source crop to choose which position or size is wrong; do not just fit arbitrary boxes to bounds.\n')
    return (
        "Repair only the geometry of the existing nested children using the original clean reference and group crop.\n"
        "Return a JSON object only, with exactly source_sha256 and edits. Do not return a rewritten children array.\n"
        "Schema: {source_sha256, edits:[{node_id, before:{width,height,offset}, after:{width,height,offset}}]}.\n"
        "Use the source_sha256 below verbatim. edits is an array of at most 12 nodes with unique existing node_id values. "
        "Each edit has exactly node_id, before and after; before and after each have exactly width, height and offset. "
        "Copy all before numbers exactly from the canonical source; do not approximate. "
        "Both geometries require positive finite numeric width/height and offset=[x,y] with exactly two finite numbers. "
        "Booleans, nulls and numeric strings are invalid. Use edits=[] if no geometry change is justified.\n"
        "All before and after offsets at EVERY level, including grandchildren, use the same GROUP FRAME: "
        "(0,0) is this group's crop origin. Never output immediate-parent-local or page coordinates. "
        "The original children below are GROUP FRAME source, not localized output. "
        "CHILD_OUTSIDE_PARENT diagnostics describe local xywh AFTER coordinate conversion; "
        "do not copy their local offsets into a GROUP FRAME patch. Match diagnostic tree paths to the source node IDs.\n"
        "Preserve all text, type, id, hierarchy, child order, properties and every other style field exactly. "
        "Only style.width, style.height and style.offset on explicitly listed nodes may change. "
        "Never add, remove, reparent or reorder nodes, or repair a geometry failure by changing content. "
        "Leave unrelated nodes untouched.\n"
        "Every container's GROUP FRAME box must contain its children's GROUP FRAME bounds. "
        "If a parent is too narrow, use the original image to determine whether the parent box or the child's box is wrong, "
        "then request that correction explicitly. Do not assume that enlarging the parent is always correct. "
        "Every parent geometry change requires its own node_id/before/after edit; the program never expands parents, "
        "clips boxes or rearranges nodes automatically. Changing a parent does not move descendant GROUP FRAME offsets; "
        "any descendant change requires a separate edit. The enclosing group outside this children array cannot be edited.\n"
        "All edits are checked against the same original source and applied atomically. "
        "After applying them, the caller converts GROUP FRAME offsets to immediate-parent-local offsets once and uses "
        "the existing validate_local gate with its unchanged 2px rounding tolerance. "
        "A patch can still fail containment or be semantically incorrect.\n"
        f"source_sha256: {_sha(source)}\n"
        f"Validation errors (local-coordinate diagnostics):\n{_json_text(errors)}\n"
        + residuals +
        f"Canonical GROUP FRAME children:\n{source}"
    )


def apply_geometry_edits(children, response):
    """Apply a parsed JSON response, returning a deep copy in GROUP FRAME.

    Validate the complete response, source hash, unique IDs and all before/after
    geometries before applying anything. before uses exact numeric equality,
    without tolerance or coercion (JSON numbers 1 and 1.0 have the same value).
    The stored response supplies the explicit change record, including any
    requested parent resize. No metadata is injected into the returned DSL.

    Out-of-parent and negative coordinates are not repaired or suppressed here;
    localize_children followed by validate_local remains the containment gate.
    Neither children nor response is mutated, on success or failure.
    """
    source, nodes = _source(children)
    if not isinstance(response, dict) or set(response) != {"source_sha256", "edits"}:
        raise ValueError("GEOMETRY_EDIT_RESPONSE_SCHEMA")
    digest = response["source_sha256"]
    if (not isinstance(digest, str) or len(digest) != 64
            or any(c not in "0123456789abcdef" for c in digest)):
        raise ValueError("GEOMETRY_EDIT_SOURCE_HASH_SCHEMA")
    if digest != _sha(source):
        raise ValueError("GEOMETRY_EDIT_STALE_SOURCE")
    edits = response["edits"]
    if not isinstance(edits, list) or len(edits) > _MAX_EDITS:
        raise ValueError("GEOMETRY_EDIT_COUNT_LIMIT")

    seen, pending = set(), []
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"node_id", "before", "after"}:
            raise ValueError("GEOMETRY_EDIT_SCHEMA")
        node_id = edit["node_id"]
        if not isinstance(node_id, str) or node_id not in nodes:
            raise ValueError("GEOMETRY_EDIT_UNKNOWN_NODE")
        if node_id in seen:
            raise ValueError(f"GEOMETRY_EDIT_DUPLICATE_EDIT:{node_id}")
        seen.add(node_id)
        _check_geometry(edit["before"], f"{node_id}/before")
        _check_geometry(edit["after"], f"{node_id}/after")
        original = {key: nodes[node_id]["style"][key] for key in _GEOMETRY_KEYS}
        if edit["before"] != original:
            raise ValueError(f"GEOMETRY_EDIT_BEFORE_MISMATCH:{node_id}")
        pending.append((node_id, deepcopy(edit["after"])))

    # No update, even to a working copy, occurs until every edit is accepted.
    replacements = dict(pending)

    def copy_node(node):
        # Copy metadata, style and child branches independently. Even a caller
        # sharing Python dictionaries across these fields cannot accidentally
        # change an unedited node or a properties snapshot through an alias.
        result = deepcopy({key: value for key, value in node.items()
                           if key not in {"style", "children"}})
        result["style"] = deepcopy(node["style"])
        if node["id"] in replacements:
            result["style"].update(replacements[node["id"]])
        if "children" in node:
            result["children"] = [copy_node(child) for child in node["children"]]
        return result

    return [copy_node(node) for node in children]
