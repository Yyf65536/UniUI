from __future__ import annotations

import argparse
import csv
import math
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable, Optional

import numpy as np


DEFAULT_IGNORED_STRUCT_TAGS = {"script", "style", "meta", "link", "title", "head", "svg", "path", "noscript"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "source", "track", "wbr"}
KEY_TAGS = {"a", "button", "input", "img", "nav", "header", "footer", "main", "section", "article", "form"}


class Node:
    def __init__(self, tag: str) -> None:
        self.tag = tag
        self.children: list["Node"] = []


class TreeParser(HTMLParser):
    def __init__(self, ignored_tags: set[str]) -> None:
        super().__init__()
        self.ignored_tags = ignored_tags
        self.root = Node("document")
        self.stack = [self.root]
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if self.skip_depth:
            return
        if tag in self.ignored_tags:
            self.skip_depth += 1
            return
        node = Node(tag)
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if self.skip_depth or tag in self.ignored_tags:
            return
        self.stack[-1].children.append(Node(tag))

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.ignored_tags and self.skip_depth:
            self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return


class TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tokens: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if self.skip_depth:
            return
        if tag in DEFAULT_IGNORED_STRUCT_TAGS:
            self.skip_depth += 1
            return
        self.tokens.append(tag)
        for key, value in attrs:
            if key in {"class", "id", "role", "aria-label", "alt"} and value:
                self.tokens.extend(value.lower().split())

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if self.skip_depth or tag in DEFAULT_IGNORED_STRUCT_TAGS:
            return
        self.tokens.append(tag)
        for key, value in attrs:
            if key in {"class", "id", "role", "aria-label", "alt"} and value:
                self.tokens.extend(value.lower().split())

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in DEFAULT_IGNORED_STRUCT_TAGS and self.skip_depth:
            self.skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.tokens.extend(data.lower().split())


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def parse_tree(path: Path, ignored_tags: set[str]) -> Node:
    parser = TreeParser(ignored_tags)
    parser.feed(read_text(path))
    return parser.root


def tree_size(node: Node) -> int:
    return 1 + sum(tree_size(child) for child in node.children)


def tree_edit_distance(left: Node, right: Node) -> int:
    rename_cost = 0 if left.tag == right.tag else 1
    left_children = left.children
    right_children = right.children
    dp = [[0] * (len(right_children) + 1) for _ in range(len(left_children) + 1)]
    for i, child in enumerate(left_children, start=1):
        dp[i][0] = dp[i - 1][0] + tree_size(child)
    for j, child in enumerate(right_children, start=1):
        dp[0][j] = dp[0][j - 1] + tree_size(child)
    for i, left_child in enumerate(left_children, start=1):
        for j, right_child in enumerate(right_children, start=1):
            dp[i][j] = min(
                dp[i - 1][j] + tree_size(left_child),
                dp[i][j - 1] + tree_size(right_child),
                dp[i - 1][j - 1] + tree_edit_distance(left_child, right_child),
            )
    return rename_cost + dp[-1][-1]


def collect_paths(node: Node, prefix: str = "") -> Counter[str]:
    path = f"{prefix}/{node.tag}"
    counts: Counter[str] = Counter({path: 1})
    for child in node.children:
        counts.update(collect_paths(child, path))
    return counts


def collect_key_tags(node: Node) -> Counter[str]:
    counts: Counter[str] = Counter()
    if node.tag in KEY_TAGS:
        counts[node.tag] += 1
    for child in node.children:
        counts.update(collect_key_tags(child))
    return counts


def counter_f1(reference: Counter[str], candidate: Counter[str]) -> float:
    overlap = sum((reference & candidate).values())
    precision = overlap / sum(candidate.values()) if candidate else 0.0
    recall = overlap / sum(reference.values()) if reference else 0.0
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


def ngrams(tokens: list[str], n: int) -> Counter[tuple[str, ...]]:
    return Counter(tuple(tokens[i : i + n]) for i in range(max(0, len(tokens) - n + 1)))


def html_tokens(path: Path) -> list[str]:
    parser = TextParser()
    parser.feed(read_text(path))
    return parser.tokens


def bleu_score(reference_path: Path, candidate_path: Path, max_n: int = 4) -> Optional[float]:
    reference = html_tokens(reference_path)
    candidate = html_tokens(candidate_path)
    if not reference or not candidate:
        return None

    precisions: list[float] = []
    for n in range(1, max_n + 1):
        ref_counts = ngrams(reference, n)
        cand_counts = ngrams(candidate, n)
        if not cand_counts:
            precisions.append(0.0)
            continue
        overlap = sum((ref_counts & cand_counts).values())
        precisions.append((overlap + 1.0) / (sum(cand_counts.values()) + 1.0))

    brevity = 1.0 if len(candidate) > len(reference) else math.exp(1 - len(reference) / max(len(candidate), 1))
    return float(brevity * math.exp(sum(math.log(p) for p in precisions) / max_n))


def evaluate_pair(source_html: Path, generated_html: Path, ignored_tags: set[str]) -> dict[str, Optional[float]]:
    source = parse_tree(source_html, ignored_tags)
    generated = parse_tree(generated_html, ignored_tags)
    distance = tree_edit_distance(source, generated)
    normalizer = max(tree_size(source), tree_size(generated), 1)
    return {
        "bleu_score": bleu_score(source_html, generated_html),
        "tree_edit_similarity": max(0.0, 1.0 - distance / normalizer),
        "dom_path_f1": counter_f1(collect_paths(source), collect_paths(generated)),
        "key_element_f1": counter_f1(collect_key_tags(source), collect_key_tags(generated)),
    }


def collect_html_files(root: Path) -> list[Path]:
    if root.is_file() and root.suffix.lower() == ".html":
        return [root]
    return sorted(root.rglob("*.html"))


def find_source_html(source_root: Path, sample_id: str) -> Optional[Path]:
    candidates = [
        source_root / f"{sample_id}.html",
        source_root / sample_id / "index.html",
        source_root / sample_id / "final.html",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    matches = sorted(source_root.rglob(f"{sample_id}.html"))
    return matches[0] if matches else None


def load_existing_rows(csv_path: Path) -> tuple[list[dict[str, str]], set[str]]:
    rows: list[dict[str, str]] = []
    existing_ids: set[str] = set()
    if not csv_path.exists():
        return rows, existing_ids

    with csv_path.open("r", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            if row.get("id") == "AVERAGE":
                continue
            rows.append(row)
            if row.get("id"):
                existing_ids.add(row["id"])
    return rows, existing_ids


def to_float(value: object) -> Optional[float]:
    try:
        if value in ("", None):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def write_rows_with_average(csv_path: Path, rows: list[dict[str, object]]) -> None:
    header = [
        "id",
        "source_html",
        "generated_html",
        "bleu_score",
        "tree_edit_similarity",
        "dom_path_f1",
        "key_element_f1",
    ]
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    average = {key: "" for key in header}
    average["id"] = "AVERAGE"
    for key in header[3:]:
        values = [value for value in (to_float(row.get(key)) for row in rows) if value is not None]
        average[key] = f"{float(np.mean(values)):.6f}" if values else ""

    with csv_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=header)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in header})
        writer.writerow(average)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate generated HTML with code and structural metrics.")
    parser.add_argument("--generated-html-root", type=Path, required=True)
    parser.add_argument("--source-html-root", type=Path, required=True)
    parser.add_argument("--output-csv", type=Path, required=True)
    parser.add_argument("--ignore-struct-tags", action="store_true")
    parser.add_argument("--recompute-existing", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ignored_tags = DEFAULT_IGNORED_STRUCT_TAGS if args.ignore_struct_tags else set()
    rows, existing_ids = load_existing_rows(args.output_csv)
    if args.recompute_existing:
        rows = []
        existing_ids = set()

    generated_files = collect_html_files(args.generated_html_root)
    print(f"Evaluating {len(generated_files)} generated HTML file(s)")
    for generated_html in generated_files:
        sample_id = generated_html.stem
        if sample_id in existing_ids:
            continue
        source_html = find_source_html(args.source_html_root, sample_id)
        if not source_html:
            print(f"Skip {sample_id}: source HTML not found")
            continue

        scores = evaluate_pair(source_html, generated_html, ignored_tags)
        row: dict[str, object] = {
            "id": sample_id,
            "source_html": str(source_html),
            "generated_html": str(generated_html),
        }
        row.update({key: value if value is not None else "" for key, value in scores.items()})
        rows.append(row)
        existing_ids.add(sample_id)
        print(
            f"ID {sample_id}: bleu={row['bleu_score']}, tree={row['tree_edit_similarity']}, "
            f"dom_f1={row['dom_path_f1']}, key_f1={row['key_element_f1']}"
        )

    write_rows_with_average(args.output_csv, rows)
    print(f"Saved: {args.output_csv}")


if __name__ == "__main__":
    main()
