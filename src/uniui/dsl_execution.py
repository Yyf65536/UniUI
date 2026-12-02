"""Opt-in, deterministic top-level region placement for Expo React Native.

The model supplies local interiors. This module owns the canvas and region boxes.
It deliberately does not repair DSL geometry or rewrite arbitrary TypeScript.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import subprocess
from typing import Any

from .canvas import Canvas


_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}\Z")
_COLOR = re.compile(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?\Z")
_PARSER = Path(__file__).resolve().parents[2] / "renderers/expo-runner/node_modules/typescript"
_PROMPT = Path(__file__).resolve().parents[2] / "prompts/codegen/dsl_execution.md"


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _box(node: dict[str, Any], path: str, parent: tuple[float, float]) -> tuple[float, float, float, float]:
    style = node.get("style")
    if not isinstance(style, dict):
        raise ValueError(f"REGION_DSL_STYLE:{path}")
    width, height, offset = style.get("width"), style.get("height"), style.get("offset")
    if not (_number(width) and _number(height) and width > 0 and height > 0
            and isinstance(offset, list) and len(offset) == 2 and all(_number(v) for v in offset)):
        raise ValueError(f"REGION_DSL_GEOMETRY:{path}")
    x, y = offset
    if x < 0 or y < 0 or x + width > parent[0] or y + height > parent[1]:
        raise ValueError(f"REGION_DSL_OUT_OF_BOUNDS:{path}")
    return x, y, width, height


def validate_region_dsl(dsl: dict[str, Any], canvas: Canvas, *,
                        allow_background_gradients: bool = False) -> list[dict[str, Any]]:
    """Return ordered top-level boxes or raise before any model call/compilation.

    Only top-level group positions are execution constraints. Interior DSL nodes
    remain model guidance and may contain diagnostics that require visual review.
    """
    if not isinstance(dsl, dict) or dsl.get("type") != "screen":
        raise ValueError("REGION_DSL_ROOT")
    root_dimensions = dsl.get("style", {})
    if (not isinstance(root_dimensions, dict) or
            not all(_number(root_dimensions.get(k)) and root_dimensions[k] > 0 for k in ("width", "height"))):
        raise ValueError("REGION_DSL_ROOT_GEOMETRY")
    canvas.check_dsl(dsl)
    root_style = dsl["style"]
    if root_style.get("offset", [0, 0]) != [0, 0]:
        raise ValueError("REGION_DSL_ROOT_OFFSET")
    background = root_style.get("backgroundColor")
    def valid_background(value, width, height):
        if isinstance(value, str) and _COLOR.fullmatch(value):
            return True
        if allow_background_gradients and isinstance(value, str):
            from .gradient_background import parse_linear_gradient
            return value == 'transparent' or parse_linear_gradient(value, width, height) is not None
        return False

    if not valid_background(background, canvas.width, canvas.height):
        raise ValueError("REGION_DSL_BACKGROUND")
    children = dsl.get("children")
    if not isinstance(children, list) or not children:
        raise ValueError("REGION_DSL_GROUPS")
    root_id = dsl.get("id")
    if not isinstance(root_id, str) or not _ID.fullmatch(root_id):
        raise ValueError("REGION_DSL_ROOT_ID")
    seen = {root_id}
    groups: list[dict[str, Any]] = []
    for index, node in enumerate(children):
        path = f"children/{index}"
        if not isinstance(node, dict) or node.get("type") not in ("container", "card"):
            raise ValueError(f"REGION_DSL_GROUP_SCHEMA:{path}")
        group_id = node.get("id")
        if not isinstance(group_id, str) or not _ID.fullmatch(group_id) or group_id in seen:
            raise ValueError(f"REGION_DSL_GROUP_ID:{path}")
        seen.add(group_id)
        if not isinstance(node.get("children"), list):
            raise ValueError(f"REGION_DSL_CHILDREN:{path}")
        x, y, width, height = _box(node, path, canvas.size)
        props = node.get("properties", {})
        if not isinstance(props, dict) or props.get("grouping_layer", "base") not in ("base", "overlay"):
            raise ValueError(f"REGION_DSL_LAYER:{path}")
        group_background = node["style"].get("backgroundColor")
        if group_background is not None and not valid_background(group_background, width, height):
            raise ValueError(f"REGION_DSL_GROUP_BACKGROUND:{path}")
        groups.append({"id": group_id, "x": x, "y": y, "width": width, "height": height,
                       "layer": props.get("grouping_layer", "base"), "background": group_background})
    return [g for layer in ("base", "overlay") for g in groups if g["layer"] == layer]


def region_codegen_prompt(dsl: dict[str, Any], canvas: Canvas) -> str:
    groups = validate_region_dsl(dsl, canvas)
    ids = [g["id"] for g in groups]
    return (_PROMPT.read_text(encoding="utf-8")
            .replace("{{REGION_IDS}}", json.dumps(ids, ensure_ascii=False))
            .replace("{{CANVAS}}", json.dumps(list(canvas.size)))
            .replace("{{GROUP_BOXES}}", json.dumps(
                [{k: g[k] for k in ("id", "x", "y", "width", "height", "layer")} for g in groups],
                ensure_ascii=False))
            .replace("{{UNIFIED_DSL}}", json.dumps(dsl, ensure_ascii=False, indent=2)))


_TS_INSPECTOR = r"""
const fs = require('fs');
const ts = require(process.argv[1]);
const source = fs.readFileSync(0, 'utf8');
const file = ts.createSourceFile('regions.tsx', source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const allowBoundArrows = process.argv[2] === 'allow-bound-arrows';
const allowStaticAliases = process.argv[3] === 'static-aliases';
const fail = (message) => { process.stdout.write(JSON.stringify({error: message})); process.exit(0); };
if (file.parseDiagnostics.length) fail('REGION_SOURCE_SYNTAX: ' + ts.flattenDiagnosticMessageText(file.parseDiagnostics[0].messageText, ' '));
const allowed = new Set(['react','react-native','react-native-paper','react-native-svg','@expo/vector-icons','expo','expo-image','expo-linear-gradient','expo-blur']);
const reserved = new Set(['GeneratedComponent','__UniUIReact','__UniUIRN']);
function scan(node) {
  if (ts.isIdentifier(node) && (reserved.has(node.text) || node.text.startsWith('__uniui_'))) fail('REGION_SOURCE_RESERVED_NAME: ' + node.text);
  if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === 'require') fail('REGION_SOURCE_REQUIRE');
  if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword) fail('REGION_SOURCE_DYNAMIC_IMPORT');
  ts.forEachChild(node, scan);
}
scan(file);
let registry = null;
const bindings = new Map();
for (const stmt of file.statements) {
  if (ts.isImportDeclaration(stmt)) {
    const spec = stmt.moduleSpecifier;
    if (!ts.isStringLiteral(spec) || !allowed.has(spec.text)) fail('REGION_SOURCE_IMPORT');
    continue;
  }
  if (ts.isInterfaceDeclaration(stmt) || ts.isTypeAliasDeclaration(stmt) || ts.isFunctionDeclaration(stmt)) {
    if (stmt.modifiers?.some(m => m.kind === ts.SyntaxKind.ExportKeyword || m.kind === ts.SyntaxKind.DefaultKeyword)) fail('REGION_SOURCE_EXTRA_EXPORT');
    continue;
  }
  if (ts.isVariableStatement(stmt)) {
    if (!(stmt.declarationList.flags & ts.NodeFlags.Const)) fail('REGION_SOURCE_TOP_LEVEL_CONST');
    const exported = stmt.modifiers?.some(m => m.kind === ts.SyntaxKind.ExportKeyword);
    if (stmt.modifiers?.some(m => m.kind === ts.SyntaxKind.DefaultKeyword)) fail('REGION_SOURCE_DEFAULT_EXPORT');
    for (const decl of stmt.declarationList.declarations) {
      if (!ts.isIdentifier(decl.name)) fail('REGION_SOURCE_BINDING');
      if (bindings.has(decl.name.text)) fail('REGION_SOURCE_DUPLICATE_BINDING');
      bindings.set(decl.name.text, decl);
      if (decl.name.text === 'regions') {
        if (!exported || registry) fail('REGION_SOURCE_REGISTRY_EXPORT');
        registry = decl.initializer;
      } else if (exported) fail('REGION_SOURCE_EXTRA_EXPORT');
    }
    continue;
  }
  fail('REGION_SOURCE_TOP_LEVEL_STATEMENT');
}
if (!registry) fail('REGION_SOURCE_REGISTRY_MISSING');
if (ts.isAsExpression(registry) || ts.isSatisfiesExpression(registry)) registry = registry.expression;
if (!ts.isObjectLiteralExpression(registry)) fail('REGION_SOURCE_REGISTRY_LITERAL');
const ids = [];
for (const entry of registry.properties) {
  const literalEntry = ts.isPropertyAssignment(entry) &&
    (ts.isStringLiteral(entry.name) || (allowStaticAliases && ts.isIdentifier(entry.name)));
  const shorthandEntry = allowStaticAliases && ts.isShorthandPropertyAssignment(entry);
  if (!literalEntry && !shorthandEntry) fail('REGION_SOURCE_REGION_ENTRY');
  let component = shorthandEntry ? entry.name : entry.initializer;
  if (allowBoundArrows && allowStaticAliases) {
    const seen = new Set();
    let before = registry.pos;
    while (component && ts.isIdentifier(component)) {
      const name = component.text;
      const decl = bindings.get(name);
      // Every link is a prior const binding. Reject calls, imports, cycles and TDZ.
      if (seen.has(name) || !decl || decl.end >= before) fail('REGION_SOURCE_REGION_BINDING');
      seen.add(name);
      before = decl.pos;
      component = decl.initializer;
    }
  } else if (allowBoundArrows && ts.isIdentifier(component)) {
    const decl = bindings.get(component.text);
    // A direct, already-initialized const arrow only: no mutable/imported bindings,
    // alias chains, calls, or declarations after the registry (TDZ).
    if (!decl || decl.end >= registry.pos) fail('REGION_SOURCE_REGION_BINDING');
    component = decl.initializer;
  }
  if (!component || !ts.isArrowFunction(component) || component.parameters.length !== 0) fail('REGION_SOURCE_REGION_COMPONENT');
  ids.push(entry.name.text);
}
process.stdout.write(JSON.stringify({ids}));
"""


def _inspect_source(source: str, allow_bound_arrows: bool = False,
                    allow_static_aliases: bool = False) -> list[str]:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("REGION_SOURCE_EMPTY")
    if not _PARSER.exists():
        raise RuntimeError(f"REGION_TYPESCRIPT_PARSER_MISSING:{_PARSER}")
    if allow_static_aliases and not allow_bound_arrows:
        raise ValueError('STATIC_ALIASES_REQUIRE_BOUND_ARROWS')
    result = subprocess.run(["node", "-e", _TS_INSPECTOR, str(_PARSER),
                             'allow-bound-arrows' if allow_bound_arrows else 'inline-only',
                             'static-aliases' if allow_static_aliases else 'legacy-literals'], input=source,
                            text=True, capture_output=True, check=False, timeout=15)
    if result.returncode != 0:
        raise ValueError("REGION_SOURCE_PARSER_FAILED:" + result.stderr.strip()[:400])
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("REGION_SOURCE_PARSER_OUTPUT") from exc
    if "error" in report:
        raise ValueError(report["error"])
    return report["ids"]


def compile_region_module(dsl: dict[str, Any], canvas: Canvas, region_source: str,
                          allow_bound_arrows: bool = False,
                          allow_static_aliases: bool = False) -> str:
    """Validate the TSX registry, then append a deterministic default export.

    The original module is preserved byte-for-byte. TypeScript's AST is used
    only to validate its structure; arbitrary JS is never textually rewritten.
    """
    groups = validate_region_dsl(dsl, canvas)
    expected = [g["id"] for g in groups]
    actual = _inspect_source(region_source, allow_bound_arrows, allow_static_aliases)
    if len(actual) != len(set(actual)) or set(actual) != set(expected):
        raise ValueError("REGION_SOURCE_ID_MISMATCH:" + json.dumps({"expected": expected, "actual": actual}))
    background = dsl["style"]["backgroundColor"]
    wrappers = []
    for z, group in enumerate(groups):
        style = {"position": "absolute", "left": group["x"], "top": group["y"],
                 "width": group["width"], "height": group["height"], "zIndex": z}
        if group["background"]:
            style["backgroundColor"] = group["background"]
        key = json.dumps(group["id"], ensure_ascii=False)
        test_id = json.dumps("uniui-region-" + group["id"], ensure_ascii=False)
        wrappers.append("      <__UniUIRN.View key={" + key + "} testID={" + test_id
                        + "} style={" + json.dumps(style, ensure_ascii=False, separators=(",", ":"))
                        + "}>{__UniUIReact.createElement(regions[" + key + "])}</__UniUIRN.View>")
    root_style = json.dumps({"position": "relative", "width": canvas.width, "height": canvas.height,
                             "backgroundColor": background}, separators=(",", ":"))
    return ("import * as __UniUIReact from 'react';\nimport * as __UniUIRN from 'react-native';\n"
            + region_source.rstrip() + "\n\n"
            + "export default function GeneratedComponent(): __UniUIReact.ReactElement {\n"
            + "  return (\n    <__UniUIRN.View testID=\"uniui-canvas\" style={" + root_style + "}>\n"
            + "\n".join(wrappers) + "\n    </__UniUIRN.View>\n  );\n}\n")
