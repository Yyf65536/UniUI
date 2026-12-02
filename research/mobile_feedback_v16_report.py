"""Readable report of an audited run. Reads scores; never changes decisions."""
import json
import math
import sys
from pathlib import Path

CORE = [
    ("ssim_rgb_fullframe_v1", "SSIM", 1),
    ("lpips_alex_v01", "LPIPS", -1),
    ("text_box_iou_coverage", "Text-box IoU", 1),
    ("matched_center_distance_diagonal", "Text-center error", -1),
]
ARMS = ["no_visual_feedback", "previous_feedback", "feedback_v10", "full"]


def number(x):
    return f"{x:.6f}" if type(x) in (int, float) and math.isfinite(x) else "null"


def run(root):
    summary = json.loads((root / "SUMMARY.json").read_text())
    assert summary["passed"]
    rows = json.loads((root / "metrics/RESULTS.json").read_text())["rows"]
    assert len(rows) == 80
    lines = [
        "# Fixed20 fresh generation: revised feedback validation",
        "",
        "All four checkpoints share each newly generated initial DSL and the same corrected compiler. "
        "GUIGroup and DSL generation are fresh; fixed source OCR/UIED are cached. "
        "These are the same exposed development20, not an unseen test set. "
        "The GUIGroup upstream is borrowed. No new direct-RN comparison or other-model result is claimed.",
        "",
        "85/228 expansion remains paused. All old results and protocols are retained. "
        "Every renderable result is scored; strict geometry is reported separately. "
        "No composite score or per-page version selection is used.",
        "",
        "## Completion and initial generation",
        "",
        "| Checkpoint | Renderable /20 | Initial DSL first pass /20 | Strict geometry /20 | Status counts |",
        "|---|---:|---:|---:|---|",
    ]
    for arm in ARMS:
        item = summary["summaries"][arm]
        lines.append(f"| {arm} | {item['render_success']} | {item['initial_dsl_first_pass']} | "
                     f"{item['strict_geometry_pass']} | {json.dumps(item['status_counts'])} |")
    lines += ["", "Initial-generation flags are shared across checkpoints; they are not four independent generation trials.",
              f"Physical API attempts: {summary['physical_requests']}; ledger closed: {summary['ledger_closed']}.",
              "", "## All 14 metrics", "",
              "| Metric | No feedback mean (n) | Previous feedback mean (n) | v10 mean (n) | Revised full mean (n) |",
              "|---|---:|---:|---:|---:|"]
    for key in summary["summaries"]["full"]["means"]:
        cells = []
        for arm in ARMS:
            v = summary["summaries"][arm]["means"][key]
            cells.append(f"{number(v['mean'])} ({v['n']})")
        lines.append("| " + " | ".join([key, *cells]) + " |")
    for baseline in ARMS[:-1]:
        lines += ["", f"## Full minus {baseline}: paired comparison", "",
                  "Negative delta is better for LPIPS and text-center error. All20 remain the primary denominator. "
                  "The other18 column excludes pages10/20 only as the requested concentration diagnostic.", "",
                  "| Metric | Paired n | Delta | Relative delta | Better / worse / tied | Other18 delta (n) |",
                  "|---|---:|---:|---:|---:|---:|"]
        for key, name, sign in CORE:
            v = summary["comparisons"][baseline][key]
            relative = f"{100*v['delta']/v['baseline']:+.2f}%" if v['baseline'] else "null"
            lines.append(f"| {name} | {v['n']} | {number(v['delta'])} | {relative} | "
                         f"{v['improved']} / {v['worse']} / {v['unchanged']} | "
                         f"{number(v['other18_delta'])} ({v['other18_n']}) |")
        lines += ["", "| Page | SSIM delta | LPIPS delta | Text-box IoU delta | Text-center error delta |",
                  "|---|---:|---:|---:|---:|"]
        for page in map(str, range(1, 21)):
            cells = [number(summary["comparisons"][baseline][k]["page_deltas"].get(page)) for k, _, _ in CORE]
            lines.append("| " + " | ".join([page, *cells]) + " |")
    lines += ["", "## Complete 80-cell table", "",
              "| Page | Checkpoint | Status | Strict geometry | SSIM | LPIPS | Text-box IoU | Text-center error |",
              "|---|---|---|---|---:|---:|---:|---:|"]
    for row in sorted(rows, key=lambda r: (int(r["page"]), ARMS.index(r["arm"]))):
        values = [number((row.get("metrics") or {}).get(k)) for k, _, _ in CORE]
        lines.append("| " + " | ".join([row["page"], row["arm"], row["status"], str(row.get("geometry_pass")), *values]) + " |")
    lines += ["", "## Evidence and limits", "",
              "Source and generated images use the frozen status-bar policy: every source loses the fixed top96 native pixels; "
              "the generated canvas has no injected OS status bar and is not cropped a second time.", "",
              "Feedback and evaluation share OCR tooling. Source geometric evidence supports repair acceptance; "
              "SSIM/LPIPS are evaluated after the fixed repair decisions, not used to select a page version.", ""]
    for filename in ["metrics/RESULTS.json", "SUMMARY.json", "INDEPENDENT_AUDIT.json", "SAVED_DECISION_AUDIT.json", "PROTOCOL.json"]:
        path = root / filename
        if path.exists(): lines.append(f"- [{filename}]({path})")
    lines.append("")
    (root / "SUMMARY.md").write_text("\n".join(lines))
    print(root / "SUMMARY.md")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
