"""Paired inference for the HTML ablations. The sampling unit is a source page."""
from __future__ import annotations

from collections import Counter
from numbers import Real
from typing import Iterable, Mapping, Sequence

import numpy as np


BOOTSTRAP_REPLICATES = 20_000
BOOTSTRAP_SEED = 20261110
RANDOMIZATION_REPLICATES = 100_000
RANDOMIZATION_SEED = 20261204
EXACT_MAX_N = 20
BATCH_SIZE = 2048


def method_spec() -> dict:
    """Machine-readable defaults to bind in the new statistical protocol."""
    return {
        "unit": "page",
        "difference": "left minus right",
        "interval": "two-sided 95% percentile paired bootstrap",
        "bootstrap_replicates": BOOTSTRAP_REPLICATES,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "randomization": "two-sided paired sign flip, absolute sum statistic",
        "exact_max_n": EXACT_MAX_N,
        "monte_carlo_replicates": RANDOMIZATION_REPLICATES,
        "randomization_seed": RANDOMIZATION_SEED,
        "monte_carlo_p": "(extreme_count + 1) / (draws + 1)",
        "batch_size": BATCH_SIZE,
        "multiplicity": (
            "Holm within the prespecified family, separately for each model; "
            "unestimable hypotheses remain in the declared family size"
        ),
        "missing": (
            "No imputation; quality estimates condition on paired successful "
            "renders with finite measurements. Report planned and success n."
        ),
        "rng": "NumPy Generator(PCG64); bootstrap and sign-flip streams are separate",
    }


def _positive_int(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return int(value)


def _finite_vector(values: Iterable[float]) -> np.ndarray:
    items = list(values)
    if any(isinstance(x, (bool, np.bool_)) or not isinstance(x, Real) for x in items):
        raise ValueError("paired differences must be real numbers, not booleans")
    d = np.asarray(items, dtype=np.float64)
    if d.ndim != 1 or not np.isfinite(d).all():
        raise ValueError("paired differences must be one-dimensional and finite")
    return d


def paired(
    values: Iterable[float],
    *,
    bootstrap_replicates: int = BOOTSTRAP_REPLICATES,
    bootstrap_seed: int = BOOTSTRAP_SEED,
    randomization_replicates: int = RANDOMIZATION_REPLICATES,
    randomization_seed: int = RANDOMIZATION_SEED,
    exact_max_n: int = EXACT_MAX_N,
    batch_size: int = BATCH_SIZE,
) -> dict:
    """Summarize finite page-level differences, preserving legacy field names.

    Caller-supplied nonfinite values are rejected. Use ``compare_paired_rows``
    to filter them with a page-level exclusion audit. Peak simulation arrays
    have at most ``batch_size * n`` elements, not ``replicates * n``.
    """
    boot_n = _positive_int(bootstrap_replicates, "bootstrap_replicates")
    mc_n = _positive_int(randomization_replicates, "randomization_replicates")
    block = _positive_int(batch_size, "batch_size")
    threshold = _positive_int(exact_max_n, "exact_max_n")
    if threshold > EXACT_MAX_N:
        raise ValueError(f"exact_max_n must not exceed the hard limit {EXACT_MAX_N}")
    d = _finite_vector(values)
    n = len(d)
    result = {
        "n": n,
        "mean_delta": None,
        "ci95": None,
        "p_two_sided": None,
        "standardized_paired_dz": None,
        "positive_differences": int(np.count_nonzero(d > 0)),
        "negative_differences": int(np.count_nonzero(d < 0)),
        "zero_differences": int(np.count_nonzero(d == 0)),
        "bootstrap": {
            "method": "percentile paired bootstrap",
            "confidence_level": 0.95,
            "seed": int(bootstrap_seed),
            "requested_replicates": boot_n,
            "actual_replicates": 0,
            "batch_size": block,
        },
        "randomization": {
            "method": "not_estimable",
            "statistic": "absolute sum of paired differences",
            "alternative": "two-sided",
            "seed": int(randomization_seed),
            "exact_max_n": threshold,
            "requested_monte_carlo_replicates": mc_n,
            "actual_assignments": 0,
            "extreme_count": None,
            "plus_one_correction": False,
            "batch_size": block,
        },
    }
    if n == 0:
        return result

    mean = float(d.mean())
    result["mean_delta"] = mean
    sd = float(d.std(ddof=1)) if n > 1 else 0.0
    if sd > 0:
        result["standardized_paired_dz"] = mean / sd

    if np.all(d == d[0]):
        # The empirical bootstrap distribution is exactly a point mass.
        result["ci95"] = [float(d[0]), float(d[0])]
        result["bootstrap"]["method"] = "degenerate point-mass paired bootstrap"
    else:
        rng = np.random.default_rng(bootstrap_seed)
        means = np.empty(boot_n, dtype=np.float64)
        for start in range(0, boot_n, block):
            size = min(block, boot_n - start)
            draws = rng.integers(0, n, size=(size, n), dtype=np.int64)
            means[start:start + size] = d[draws].mean(axis=1)
        result["ci95"] = np.quantile(means, [0.025, 0.975], method="linear").tolist()
        result["bootstrap"]["actual_replicates"] = boot_n

    if np.all(d == 0):
        result["p_two_sided"] = 1.0
        result["randomization"].update(method="degenerate_all_zero", extreme_count=0)
        return result

    observed = abs(float(d.sum()))
    # Guard equality at the floating-point boundary without a fixed metric-unit
    # epsilon that would erase genuinely small effects. Positive rescaling then
    # leaves the sign-flip p-value invariant (within floating-point accuracy).
    tolerance = 32 * np.finfo(np.float64).eps * float(np.abs(d).sum())
    extreme = 0
    if n <= threshold:
        total = 1 << n  # This branch has a hard n <= 20 guard above.
        bit_positions = np.arange(n, dtype=np.uint64)
        for start in range(0, total, block):
            states = np.arange(start, min(start + block, total), dtype=np.uint64)
            signs = ((states[:, None] >> bit_positions) & 1).astype(np.float64)
            signs *= 2
            signs -= 1
            null = (signs * d).sum(axis=1)
            extreme += int(np.count_nonzero(np.abs(null) >= observed - tolerance))
        p = extreme / total
        method = "exact_sign_flip"
        corrected = False
    else:
        total = mc_n
        rng = np.random.default_rng(randomization_seed)
        for start in range(0, total, block):
            size = min(block, total - start)
            # int64 draws make the random stream invariant to block boundaries.
            signs = rng.integers(0, 2, size=(size, n), dtype=np.int64)
            signs *= 2
            signs -= 1
            null = (signs * d).sum(axis=1)
            extreme += int(np.count_nonzero(np.abs(null) >= observed - tolerance))
        p = (extreme + 1) / (total + 1)
        method = "monte_carlo_sign_flip"
        corrected = True
    result["p_two_sided"] = float(p)
    result["randomization"].update(
        method=method,
        actual_assignments=total,
        extreme_count=extreme,
        plus_one_correction=corrected,
        equality_tolerance=tolerance,
        # Exact two-sided assignments occur in globally sign-reversed pairs.
        minimum_resolvable_p=(1 / (total + 1) if corrected else 2 / total),
    )
    return result


def holm(p_values: Sequence[float | None], *, family_size: int | None = None) -> list:
    """Holm-adjust p-values in original order; None does not shrink the family.

    ``family_size`` may exceed the number of supplied hypotheses when the frozen
    family includes comparisons omitted from the current report. Never infer a
    smaller family from which p-values happen to be available or significant.
    """
    p_values = list(p_values)
    if family_size is None:
        family_size = len(p_values)
    if not p_values and family_size == 0:
        return []
    m = _positive_int(family_size, "family_size")
    if m < len(p_values):
        raise ValueError("family_size cannot be smaller than the supplied hypotheses")
    valid = []
    for index, value in enumerate(p_values):
        if value is None:
            continue
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
            raise ValueError("p-values must be real numbers or None")
        p = float(value)
        if not np.isfinite(p) or not 0 <= p <= 1:
            raise ValueError("p-values must be finite and in [0, 1]")
        valid.append((p, index))
    adjusted = [None] * len(p_values)
    running = 0.0
    for rank, (p, index) in enumerate(sorted(valid)):
        running = max(running, min(1.0, (m - rank) * p))
        adjusted[index] = running
    return adjusted


def _index_rows(rows: Iterable[Mapping], planned: set[str], page_key: str) -> dict:
    index = {}
    for row in rows:
        if page_key not in row:
            raise ValueError(f"row lacks page key {page_key!r}")
        page = str(row[page_key])
        if page not in planned:
            raise ValueError(f"page outside frozen cohort: {page}")
        if page in index:
            raise ValueError(f"duplicate result for page: {page}")
        index[page] = row
    return index


def _observation(row, metric: str, status_key: str, metrics_key: str, success: set) -> dict:
    status = "missing_record" if row is None else row.get(status_key, "missing_status")
    metrics = {} if row is None else row.get(metrics_key) or {}
    if not isinstance(metrics, Mapping):
        raise ValueError(f"{metrics_key!r} must contain a mapping or null")
    raw = metrics.get(metric)
    measured = raw is not None
    numeric = isinstance(raw, Real) and not isinstance(raw, (bool, np.bool_))
    finite = numeric and bool(np.isfinite(raw))
    result = {
        "record_present": row is not None,
        "status": status,
        "render_success": status in success,
        "metric_status": (
            "missing" if not measured else "not_numeric" if not numeric
            else "nonfinite" if not finite else "finite"
        ),
        "metric_value": float(raw) if finite else None,
        "failure": None if row is None else row.get("failure", row.get("reason")),
    }
    if measured and not finite:
        result["invalid_metric_repr"] = repr(raw)
    return result


def compare_paired_rows(
    planned_pages: Sequence[str],
    left_rows: Iterable[Mapping],
    right_rows: Iterable[Mapping],
    metric: str,
    *,
    left_name: str = "left",
    right_name: str = "right",
    direction: str = "higher",
    page_key: str = "page",
    status_key: str = "render_status",
    metrics_key: str = "metrics",
    success_statuses: Sequence[str] = ("rendered",),
    **statistical_options,
) -> dict:
    """Audit two arms on a fixed cohort, then analyze their finite paired values.

    Each input must contain at most one result per planned page. Missing records,
    failed renders with stale metric fields, and nonfinite measurements cannot
    enter a paired quality estimate. All exclusions remain explicit in output.
    """
    if direction not in ("higher", "lower"):
        raise ValueError("direction must be 'higher' or 'lower'")
    pages = [str(page) for page in planned_pages]
    planned = set(pages)
    if len(planned) != len(pages):
        raise ValueError("planned_pages must contain unique IDs")
    success = set(success_statuses)
    if not success:
        raise ValueError("success_statuses must not be empty")
    left = _index_rows(left_rows, planned, page_key)
    right = _index_rows(right_rows, planned, page_key)
    observations = {}
    for page in pages:
        observations[page] = {
            "left": _observation(left.get(page), metric, status_key, metrics_key, success),
            "right": _observation(right.get(page), metric, status_key, metrics_key, success),
        }
    left_success = [page for page in pages if observations[page]["left"]["render_success"]]
    right_success = [page for page in pages if observations[page]["right"]["render_success"]]
    common = [page for page in pages if all(x["render_success"] for x in observations[page].values())]
    valid = [page for page in common if all(x["metric_status"] == "finite" for x in observations[page].values())]
    valid_set = set(valid)
    lhs = [observations[page]["left"]["metric_value"] for page in valid]
    rhs = [observations[page]["right"]["metric_value"] for page in valid]
    differences = [a - b for a, b in zip(lhs, rhs)]
    statistics = paired(differences, **statistical_options)
    sign = 1 if direction == "higher" else -1
    return {
        "metric": metric,
        "left": left_name,
        "right": right_name,
        "direction": direction,
        "difference": "left minus right",
        "planned_n": len(pages),
        "left_success_n": len(left_success),
        "right_success_n": len(right_success),
        "left_success_rate": len(left_success) / len(pages) if pages else None,
        "right_success_rate": len(right_success) / len(pages) if pages else None,
        "common_success_n": len(common),
        "metric_pair_n": len(valid),
        "left_status_counts": dict(Counter(observations[p]["left"]["status"] for p in pages)),
        "right_status_counts": dict(Counter(observations[p]["right"]["status"] for p in pages)),
        "planned_pages": pages,
        "left_success_pages": left_success,
        "right_success_pages": right_success,
        "common_success_pages": common,
        "metric_pair_pages": valid,
        "missing_metric_among_common_success_pages": [p for p in common if p not in valid_set],
        "left_mean_on_pairs": float(np.mean(lhs)) if valid else None,
        "right_mean_on_pairs": float(np.mean(rhs)) if valid else None,
        "paired_differences": differences,
        "left_wins": sum(x * sign > 0 for x in differences),
        "left_losses": sum(x * sign < 0 for x in differences),
        "ties": sum(x == 0 for x in differences),
        "excluded_pages": [dict(page=p, **observations[p]) for p in pages if p not in valid_set],
        "statistics": statistics,
        "interpretation": (
            "Quality estimates are conditional on paired render success and finite "
            "measurements; read alongside full planned-cohort success counts."
        ),
    }
