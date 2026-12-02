"""A common, declared asset catalog for all compared generation conditions."""
import hashlib
import json
import re
from pathlib import Path


def load_catalog(path, sample_id=None):
    path = Path(path).resolve()
    catalog = json.loads(path.read_text())
    if catalog.get("schema") != "uniui-common-assets-v1" or (sample_id is not None and catalog["page"] != sample_id):
        raise ValueError("Asset catalog page/schema mismatch")
    seen = set()
    for entry in catalog["assets"]:
        if not re.fullmatch(r"[a-z0-9_-]+", entry["id"]) or entry["id"] in seen or entry["uri"] != f"https://uniui-assets.invalid/{entry['id']}.png":
            raise ValueError("Invalid or duplicate asset identifier")
        seen.add(entry["id"])
        source = (path.parent / entry["file"]).resolve()
        if not source.is_relative_to(path.parent) or hashlib.sha256(source.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError("Asset path/hash mismatch")
    return catalog


def catalog_prompt(catalog):
    # Deliberately omit source boxes: same assets, not oracle page placement.
    entries = [{k: x[k] for k in ("id", "description", "uri")} for x in catalog["assets"]]
    return (
        "\nCOMMON ASSET CONDITION, supplied identically to every method:\n"
        + json.dumps(entries, ensure_ascii=False)
        + "\nUse these exact URIs with React Native Image for the corresponding photographic panels. "
        "They are locally provided by the experiment renderer, with no external download needed. "
        "Do not replace these available images by placeholders, text, emoji or generated drawings. "
        "Infer placement/size from the reference; the catalog gives no target coordinates. "
        "Do not display an image of the whole UI or bake interface labels into an image. "
        "Other missing assets follow the original prompt policy. This common asset policy overrides "
        "placeholder instructions only for the listed assets.\n"
    )
