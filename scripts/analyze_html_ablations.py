"""Analyze the full, no-DSL and no-visual-feedback HTML conditions.

Input JSON contains an ordered 'pages' list and a 'rows' list. Every page has
one row per arm with 'model', 'page', 'arm', 'render_status', and 'metrics'.
A successful render has status 'rendered'. Failed rows may have empty metrics.
Only the named model is analyzed. See --help for the optional Holm family CSV.
"""
import argparse
import csv
import json
import math
from pathlib import Path

from html_ablation_statistics import compare_paired_rows, holm

METRICS = ("ssim_rgb_fullframe_v1", "lpips_alex_v01", "text_box_iou_coverage")
# Input aliases used in the recorded measurement export.
ARMS = {"full": "full", "no_feedback": "no_feedback", "direct": "direct",
        "g1c1_full": "full", "g1c1_raw": "no_feedback", "raw_perception_budget": "direct"}


def analyze(snapshot, model, family):
    pages = [str(p) for p in snapshot["pages"]]
    if not pages or len(set(pages)) != len(pages):
        raise ValueError("Expected a nonempty list of distinct page IDs")
    groups = {arm: [] for arm in ("full", "direct", "no_feedback")}
    for row in snapshot["rows"]:
        if row["model"] == model and row["arm"] in ARMS:
            groups[ARMS[row["arm"]]].append(row)
    for arm, rows in groups.items():
        if len(rows) != len(pages) or {str(r["page"]) for r in rows} != set(pages):
            raise ValueError(f"Expected one outcome per planned page for {model} / {arm}")

    output = {}
    for metric in METRICS:
        contrasts = {}
        for arm in ("direct", "no_feedback"):
            q = compare_paired_rows(pages, groups["full"], groups[arm], metric,
                                    direction="lower" if metric == METRICS[1] else "higher")
            stats = q["statistics"]
            contrasts[arm] = dict(planned=q["planned_n"], full_rendered=q["left_success_n"],
                                  comparator_rendered=q["right_success_n"], paired=q["metric_pair_n"],
                                  full_mean=q["left_mean_on_pairs"], comparator_mean=q["right_mean_on_pairs"],
                                  difference=stats["mean_delta"], ci95=stats["ci95"],
                                  p_unadjusted=stats["p_two_sided"])
        if family is not None:
            subset = [r for r in family if r["model"] == model and r["metric"] == metric]
            names = [r["contrast"] for r in subset]
            if len(names) != 15 or len(set(names)) != 15 or "full_vs_raw_budget" not in names:
                raise ValueError(f"Expected the 15 original comparisons for {metric}")
            index = names.index("full_vs_raw_budget")
            raw = [float(r["p_two_sided"]) if r["p_two_sided"] else None for r in subset]
            if not all(p is None or 0 <= p <= 1 for p in raw):
                raise ValueError("Invalid family p-value")
            measured = contrasts["direct"]["p_unadjusted"]
            if raw[index] != measured and (None in (raw[index], measured) or
                                           not math.isclose(raw[index], measured)):
                raise ValueError(f"Family and paired data disagree for {metric}")
            contrasts["direct"]["p_holm_15"] = holm(raw)[index]
            contrasts["no_feedback"]["p_holm_16_post_hoc"] = holm(raw + [contrasts["no_feedback"]["p_unadjusted"]])[-1]
        output[metric] = contrasts
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurements", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--family-csv", type=Path,
                        help="original per-metric 15-test family (model,metric,contrast,p_two_sided)")
    args = parser.parse_args()
    family = None
    if args.family_csv:
        with args.family_csv.open(newline="") as stream:
            family = list(csv.DictReader(stream))
    print(json.dumps(analyze(json.loads(args.measurements.read_text()), args.model, family),
                     indent=2, allow_nan=False))
