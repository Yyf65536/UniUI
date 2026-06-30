from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import Any


def extract_json_from_markdown(text: str) -> Any:
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    payload = fenced.group(1) if fenced else text
    return json.loads(payload.strip())


def extract_code_from_markdown(text: str, language: str | None = None) -> str:
    if language:
        pattern = rf"```{re.escape(language)}\s*([\s\S]*?)\s*```"
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    match = re.search(r"```\w*\s*([\s\S]*?)\s*```", text)
    return match.group(1).strip() if match else text.strip()


def find_nodes_with_empty_children(root: Any) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") in {"container", "card"} and node.get("children") == []:
                nodes.append(node)
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(root)
    return nodes


def attach_children_by_id(root: dict[str, Any], parent_id: str, children: list[dict[str, Any]]) -> dict[str, Any]:
    merged = deepcopy(root)

    def visit(node: Any) -> bool:
        if isinstance(node, dict):
            if node.get("id") == parent_id:
                node["children"] = children
                return True
            return any(visit(value) for value in node.values())
        if isinstance(node, list):
            return any(visit(item) for item in node)
        return False

    if not visit(merged):
        raise KeyError(f"Could not find DSL node with id={parent_id!r}")
    return merged
