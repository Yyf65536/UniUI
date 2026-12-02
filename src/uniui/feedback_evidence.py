"""Explicitly labelled full-frame and fixed-region feedback inputs.

This changes the feedback information, not the evaluator or source screenshots.
Regions come from frozen input grouping, not scores or a model's chosen winner.
"""
import base64
import hashlib
from io import BytesIO
import math

from .fullpage_metrics import load_srgb, require_same_canvas


def image_block(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    data = buffer.getvalue()
    return {"image": "data:image/png;base64," + base64.b64encode(data).decode()}, hashlib.sha256(data).hexdigest()


def grounded_messages(prompt, reference_path, candidate_path, groups, max_regions=6):
    reference, _ = load_srgb(reference_path, assume_untagged_srgb=True)
    candidate, _ = load_srgb(candidate_path, assume_untagged_srgb=True)
    require_same_canvas(reference, candidate)
    if len(groups) > max_regions:
        raise ValueError("Too many reference regions for frozen feedback protocol")
    content, evidence = [{"text": prompt}], []

    def pair(name, box, first, second):
        item = {"region": name, "canvas_box_xyxy": box, "display_size": list(first.size)}
        for label, image in (("REFERENCE (target; do not edit)", first), ("CANDIDATE (current rendered code; this is what can change)", second)):
            content.append({"text": f"{name}; {label}; same canvas region {box}. No zoom rescaling. Local origin maps to ({box[0]},{box[1]})."})
            block, digest = image_block(image)
            content.append(block)
            item["reference_sha256" if label.startswith("REFERENCE") else "candidate_sha256"] = digest
        evidence.append(item)

    pair("FULL_CANVAS", [0, 0, reference.width, reference.height], reference, candidate)
    for group in groups:
        coords = [group["boundingBox"][key] for key in ("x1", "y1", "x2", "y2")]
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in coords):
            raise ValueError("Invalid reference region")
        x1, y1, x2, y2 = coords
        if not (0 <= x1 < x2 <= reference.width and 0 <= y1 < y2 <= reference.height):
            raise ValueError("Reference region outside canvas")
        box = [math.floor(x1), math.floor(y1), math.ceil(x2), math.ceil(y2)]
        pair(group["name"], box, reference.crop(box), candidate.crop(box))
    return [{"role": "user", "content": content}], {
        "variant": "labelled-fixed-regions-v2", "canvas": list(reference.size), "regions": evidence,
        "note": "Images consume extra tokens despite unchanged request count. Region evidence is not a measured defect or ground-truth box."
    }
