"""Offline, condition-independent codegen guidance from installed dependencies.

Only package manifests and complete glyphmaps are read. No sample, image, score,
generated module, environment variable, or network input affects icon selection.
The caller may append result['prompt'] and save result['audit'] without another
build. This helper neither writes artifacts nor replaces full renderer tsc.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any


DEFAULT_EXPO_DIR = Path(__file__).resolve().parents[2] / "renderers/expo-runner"
MAX_PROMPT_BYTES = 7000
_GLYPH_DIR = Path("node_modules/@expo/vector-icons/build/vendor/react-native-vector-icons/glyphmaps")
_PACKAGES = ("@expo/vector-icons", "react", "@types/react", "typescript")
_PURPOSES = ("search", "settings", "menu", "close", "back", "forward", "add",
             "remove", "check", "sort", "mail", "home", "information", "refresh")

# Manually authored common UI candidates, in fixed preference order. These are
# suggestions, not a page-specific asset policy or inferred visual matches.
_CANDIDATES = {
    "Ionicons": (
        ("search", "search-outline"), ("settings-outline", "settings"), ("menu",),
        ("close",), ("chevron-back", "arrow-back"), ("chevron-forward", "arrow-forward"),
        ("add",), ("remove",), ("checkmark",), ("swap-vertical", "swap-vertical-outline"),
        ("mail-outline", "mail"), ("home-outline", "home"),
        ("information-circle-outline", "information-circle"), ("refresh",),
    ),
    "MaterialIcons": (
        ("search",), ("settings",), ("menu",), ("close",), ("chevron-left",),
        ("chevron-right",), ("add",), ("remove",), ("check",), ("unfold-more", "swap-vert"),
        ("mail-outline", "mail"), ("home",), ("info-outline", "info"), ("refresh",),
    ),
    "MaterialCommunityIcons": (
        ("magnify",), ("cog-outline", "cog"), ("menu",), ("close",), ("chevron-left",),
        ("chevron-right",), ("plus",), ("minus",), ("check",), ("swap-vertical",),
        ("email-outline", "email"), ("home-outline", "home"),
        ("information-outline", "information"), ("refresh",),
    ),
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(data: Any) -> bytes:
    return json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def _read_json(path: Path, limit: int) -> tuple[dict[str, Any], bytes]:
    try:
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("file size limit exceeded")
        data = json.loads(raw, object_pairs_hook=_unique_object)
        if not isinstance(data, dict) or not data:
            raise ValueError("expected nonempty JSON object")
    except (OSError, ValueError, UnicodeError) as exc:
        raise ValueError(f"INSTALLED_CODEGEN_INPUT:{path}: {exc}") from exc
    return data, raw


def _typescript_example(selected: list[dict[str, Any]]) -> str:
    names = {(row["family"], row["purpose"]): json.dumps(row["name"]) for row in selected}
    return "\n".join([
        "import type { ComponentProps } from 'react';",
        "import { Ionicons, MaterialIcons, MaterialCommunityIcons } from '@expo/vector-icons';",
        "type Action = readonly [label: string, icon: ComponentProps<typeof Ionicons>['name'], size: number];",
        "const actions = [",
        f"  ['Search', {names['Ionicons', 'search']}, 18],",
        f"  ['Settings', {names['Ionicons', 'settings']}, 20],",
        "] as const satisfies readonly Action[];",
        "export function InstalledIconExample(): import('react').JSX.Element {",
        "  return <>",
        "    {actions.map(([label, icon, size]) => <Ionicons key={label} name={icon} size={size} />)}",
        f"    <MaterialIcons name={names['MaterialIcons', 'sort']} size={{18}} />",
        f"    <MaterialCommunityIcons name={names['MaterialCommunityIcons', 'sort']} size={{18}} />",
        "  </>;",
        "}",
    ])


def build_installed_codegen_contract(expo_dir: str | Path | None = None) -> dict[str, Any]:
    """Return {'prompt', 'audit', 'typescript_example'} or fail closed.

    Hashes cover every byte of all three installed glyphmaps, including entries
    outside the bounded candidate list. Canonical hashes also cover their entire
    parsed contents. Audit identity excludes timestamps and absolute locations.
    """
    root = Path(expo_dir) if expo_dir is not None else DEFAULT_EXPO_DIR
    packages = {}
    for name in _PACKAGES:
        manifest, raw = _read_json(root / "node_modules" / name / "package.json", 131072)
        version = manifest.get("version")
        if (manifest.get("name") != name or not isinstance(version, str) or len(version) > 80
                or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.+-]+)?", version)):
            raise ValueError(f"INSTALLED_CODEGEN_PACKAGE:{name}")
        packages[name] = {"version": version, "package_json_sha256": _sha(raw)}

    glyphmaps = {}
    maps = {}
    selected = []
    for family, candidates in _CANDIDATES.items():
        relative = _GLYPH_DIR / f"{family}.json"
        glyphs, raw = _read_json(root / relative, 2_000_000)
        if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", key)
               or not isinstance(value, int) or isinstance(value, bool)
               or not 0 <= value <= 0x10FFFF for key, value in glyphs.items()):
            raise ValueError(f"INSTALLED_CODEGEN_GLYPHMAP:{family}")
        maps[family] = glyphs
        glyphmaps[family] = {"path": relative.as_posix(), "entry_count": len(glyphs),
                             "sha256": _sha(raw), "canonical_sha256": _sha(_canonical(glyphs))}
        for purpose, choices in zip(_PURPOSES, candidates):
            name = next((choice for choice in choices if choice in glyphs), None)
            if name is None:
                raise ValueError(f"INSTALLED_ICON_CANDIDATE_MISSING:{family}:{purpose}")
            selected.append({"purpose": purpose, "family": family, "name": name,
                             "pair": f"{family}:{name}", "codepoint": glyphs[name]})

    ownership = {"unfold-more": [family for family, glyphs in maps.items() if "unfold-more" in glyphs]}
    example = _typescript_example(selected)
    lines = [
        "Installed Expo/React codegen compatibility contract (same guidance for every condition).",
        "Installed versions: " + "; ".join(f"{name} {meta['version']}" for name, meta in packages.items()) + ".",
        "Icon names belong to a specific family. Import the named component from '@expo/vector-icons' "
        "and keep each family:name pair together. Never transfer a name between families by spelling alone.",
        "The following manually curated common UI candidates were checked against the complete installed "
        "glyphmaps. They are suggestions, not evidence that an icon occurs in any reference image.",
    ]
    for family in _CANDIDATES:
        rows = [row for row in selected if row["family"] == family]
        lines.append(f"{family}: " + "; ".join(f"{row['purpose']}={row['pair']}" for row in rows) + ".")
    lines.extend([
        "Exact installed ownership of 'unfold-more' among these three families: "
        + (", ".join(ownership["unfold-more"]) or "none") + ".",
        "For another icon name, verify that exact family's installed glyphmap before using it; if verification "
        "is unavailable, use a listed candidate only when semantically appropriate. Do not invent an icon name. "
        "Do not use 'as any', 'as const', a forced icon-name assertion, or @ts-ignore to hide an unknown or "
        "wrong-family icon. A const assertion cannot make a missing glyph valid.",
        "React 19 types: use React.JSX.Element when React is properly imported, or import('react').JSX.Element "
        "as below. Avoid the legacy bare JSX.Element namespace. Preserve any explicitly declared local namespace.",
        "Static mixed tuples: declare ordered slot types and validate the table with satisfies. "
        "Here 'as const' preserves already verified literal names and tuple positions; 'satisfies' still checks "
        "the family name union and numeric sizes. Do not let [label, icon, size] become (string | number)[].",
        "TSX syntax/type pattern only; adapt content and styling to the task:",
        "```tsx\n" + example + "\n```",
        "Keep full TypeScript checking enabled. This contract neither changes runtime data/layout nor repairs "
        "syntax errors or licenses suppressing other type errors.",
    ])
    prompt = "\n".join(lines)
    size = len(prompt.encode("utf-8"))
    if size > MAX_PROMPT_BYTES:
        raise ValueError(f"INSTALLED_CODEGEN_PROMPT_LIMIT:{size}>{MAX_PROMPT_BYTES}")
    audit = {
        "schema": "installed-codegen-contract-v1",
        "selection_policy": "manual-common-ui-candidates-v1; first installed choice; independent of samples/conditions",
        "packages": packages, "glyphmaps": glyphmaps, "selected_icons": selected,
        "name_ownership": ownership, "prompt_bytes": size, "max_prompt_bytes": MAX_PROMPT_BYTES,
        "prompt_sha256": _sha(prompt.encode("utf-8")),
        "typescript_example_sha256": _sha(example.encode("utf-8")),
    }
    audit["contract_sha256"] = _sha(_canonical(audit))
    return {"prompt": prompt, "audit": audit, "typescript_example": example}
