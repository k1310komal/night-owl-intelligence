"""Phase 4 Statistical Analysis helpers (stdlib-exact math; zero external package dependency).

Provides:
- Normal CDF / two-sided p-value via `math.erfc`
- Two-proportion z-test with unpooled 95% CI and relative lift
- Welch's two-sample test with 95% CI and Cohen's d effect size
- Non-parametric bootstrap 95% CI for skewed order-count & monetary metrics
- Standardized Mean Difference (SMD) for randomization balance checks
- Chi-square Sample Ratio Mismatch (SRM) test (1 df exact survival)
"""

from __future__ import annotations

import math
import random
from typing import Any


def normal_cdf(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2.0))


def two_sided_p(z: float) -> float:
    return max(0.0, min(1.0, 2.0 * (1.0 - normal_cdf(abs(z)))))


def srm_chi_square(n_control: int, n_treatment: int) -> dict[str, Any]:
    total = n_control + n_treatment
    expected = total / 2.0
    if expected <= 0:
        return {"chi2": 0.0, "p_value": 1.0, "srm_passed": True}
    chi2 = ((n_control - expected) ** 2) / expected + ((n_treatment - expected) ** 2) / expected
    p_val = math.erfc(math.sqrt(chi2 / 2.0))
    return {
        "expected_each": expected,
        "chi2": round(chi2, 4),
        "p_value": round(p_val, 4),
        "srm_passed": p_val >= 0.01,
    }


def standardized_mean_diff(mean_c: float, var_c: float, mean_t: float, var_t: float) -> float:
    pooled_sd = math.sqrt((var_c + var_t) / 2.0)
    return (mean_t - mean_c) / pooled_sd if pooled_sd > 0 else 0.0


def two_proportion_z_test(n_c: int, k_c: int, n_t: int, k_t: int) -> dict[str, Any]:
    if n_c == 0 or n_t == 0:
        return {"control": None, "treatment": None, "p_value": None}
    p_c = k_c / n_c
    p_t = k_t / n_t
    diff = p_t - p_c
    pooled = (k_c + k_t) / (n_c + n_t)
    se_pooled = math.sqrt(pooled * (1.0 - pooled) * (1.0 / n_c + 1.0 / n_t))
    se_unpooled = math.sqrt(p_c * (1.0 - p_c) / n_c + p_t * (1.0 - p_t) / n_t)
    z = diff / se_pooled if se_pooled > 0 else 0.0
    p = two_sided_p(z)
    rel_lift = ((p_t - p_c) / p_c * 100.0) if p_c > 0 else None
    return {
        "test_type": "Two-proportion z-test",
        "control": round(p_c * 100.0, 4),
        "treatment": round(p_t * 100.0, 4),
        "abs_diff_pp": round(diff * 100.0, 4),
        "rel_lift_pct": round(rel_lift, 2) if rel_lift is not None else None,
        "ci_95_low": round((diff - 1.96 * se_unpooled) * 100.0, 4),
        "ci_95_high": round((diff + 1.96 * se_unpooled) * 100.0, 4),
        "z_stat": round(z, 4),
        "p_value": round(p, 6),
        "significant_at_05": p < 0.05,
        "unit": "%",
    }


def welch_test_from_samples(ctrl: list[float], treat: list[float]) -> dict[str, Any]:
    n_c, n_t = len(ctrl), len(treat)
    if n_c < 2 or n_t < 2:
        return {"control": None, "treatment": None, "p_value": None}
    mean_c = sum(ctrl) / n_c
    mean_t = sum(treat) / n_t
    var_c = sum((x - mean_c) ** 2 for x in ctrl) / (n_c - 1)
    var_t = sum((x - mean_t) ** 2 for x in treat) / (n_t - 1)
    se = math.sqrt(var_c / n_c + var_t / n_t)
    diff = mean_t - mean_c
    z = diff / se if se > 0 else 0.0
    p = two_sided_p(z)
    smd = standardized_mean_diff(mean_c, var_c, mean_t, var_t)
    rel_lift = (diff / abs(mean_c) * 100.0) if mean_c != 0 else None
    return {
        "test_type": "Welch two-sample test (normal approx, large n)",
        "control": round(mean_c, 4),
        "treatment": round(mean_t, 4),
        "abs_diff": round(diff, 4),
        "rel_lift_pct": round(rel_lift, 2) if rel_lift is not None else None,
        "ci_95_low": round(diff - 1.96 * se, 4),
        "ci_95_high": round(diff + 1.96 * se, 4),
        "z_stat": round(z, 4),
        "p_value": round(p, 6),
        "cohens_d": round(smd, 4),
        "significant_at_05": p < 0.05,
    }


def bootstrap_diff_ci(
    ctrl: list[float],
    treat: list[float],
    n_boot: int = 1000,
    seed: int = 42,
) -> dict[str, float]:
    """Non-parametric percentile bootstrap 95% CI for mean(treatment) - mean(control)."""
    rng = random.Random(seed)
    n_c, n_t = len(ctrl), len(treat)
    if n_c == 0 or n_t == 0:
        return {"boot_ci_low": 0.0, "boot_ci_high": 0.0, "boot_mean_diff": 0.0, "n_boot": 0}
    # Use fast stratified resampling via integer indices
    diffs: list[float] = []
    choices = rng.choices
    for _ in range(n_boot):
        mc = sum(choices(ctrl, k=n_c)) / n_c
        mt = sum(choices(treat, k=n_t)) / n_t
        diffs.append(mt - mc)
    diffs.sort()
    lo_idx = max(0, int(0.025 * n_boot))
    hi_idx = min(n_boot - 1, int(0.975 * n_boot))
    return {
        "boot_mean_diff": round(sum(diffs) / n_boot, 4),
        "boot_ci_low": round(diffs[lo_idx], 4),
        "boot_ci_high": round(diffs[hi_idx], 4),
        "n_boot": n_boot,
    }
