"""Reproduce COMSOL SAF-DWMTJ readout metrics with the Python standard library."""

import csv
import json
from math import isclose, log
from pathlib import Path
from statistics import mean


def mtj_readout(mz_avg, params):
    """Convert averaged top-layer mz using the mtj_readout parameter section."""
    f_p = (1 + params["mrefZ"] * mz_avg) / 2
    tmr = params["TMR0"]
    f_min, f_max = params["fPmin"], params["fPmax"]
    conductance = 1 + f_p * tmr
    r_sw = (1 + f_max * tmr) / conductance
    return {
        "fP": f_p,
        "fAP": 1 - f_p,
        "Rnorm": (1 + tmr) / conductance,
        "Rsw": r_sw,
        "rdev": (r_sw - 1) / params["TMRsw"],
        "Gnorm": conductance / (1 + tmr),
        "Gsw": 1 / r_sw,
        "gdev": (f_p - f_min) / (f_max - f_min),
    }


def x_dw_grad_weighted(x_nm, m1z):
    """Integrate the piecewise-linear mz profile using cell midpoint weights."""
    if len(x_nm) != len(m1z) or len(x_nm) < 2:
        raise ValueError("Provide matching x and mz samples with at least two points")
    moment = weight = 0.0
    for xl, xr, ml, mr in zip(x_nm, x_nm[1:], m1z, m1z[1:]):
        dx = xr - xl
        if dx <= 0:
            raise ValueError("x must increase strictly")
        segment_weight = (mr - ml) ** 2 / dx
        weight += segment_weight
        moment += (xl + xr) / 2 * segment_weight
    if weight == 0:
        raise ValueError("Constant magnetization has no gradient-weighted center")
    return moment / weight


def ols_linearity(x, y):
    """Fit a line with intercept and normalize INL by the sampled output span."""
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("Provide matching x and y samples with at least two points")
    x_mean, y_mean = mean(x), mean(y)
    x_variance = sum((value - x_mean) ** 2 for value in x)
    if x_variance == 0:
        raise ValueError("OLS requires varying x")
    slope = sum((a - x_mean) * (b - y_mean) for a, b in zip(x, y)) / x_variance
    intercept = y_mean - slope * x_mean
    residuals = [b - (slope * a + intercept) for a, b in zip(x, y)]
    total_ss = sum((b - y_mean) ** 2 for b in y)
    max_inl = max(map(abs, residuals))
    span = max(y) - min(y)
    return {
        "r2": 1 - sum(r ** 2 for r in residuals) / total_ss if total_ss else None,
        "slope": slope,
        "intercept": intercept,
        "max_abs_inl": max_inl,
        "max_inl_pct_fs": 100 * max_inl / span if span else None,
    }


def fit_pullback_metrics(t_ns, x_nm, target_nm=415.0):
    """Use sampled crossings and the Phase 2 fit for a completed pullback."""
    if len(t_ns) != len(x_nm) or not t_ns:
        raise ValueError("Provide matching nonempty time and position samples")

    def first_reach(threshold):
        return next((t for t, x in zip(t_ns, x_nm) if x >= threshold), None)

    metrics = {
        "t_reach_415_ns": first_reach(target_nm),
        "t_90_ns": None,
        "tau_leak_ns": None,
    }
    start, end = x_nm[0], x_nm[-1]
    if end <= start:
        return metrics
    lower = start + 0.1 * (end - start)
    upper = start + 0.9 * (end - start)
    metrics["t_90_ns"] = first_reach(upper)
    samples = [(t, log(end - x)) for t, x in zip(t_ns, x_nm) if lower <= x <= upper and x < end]
    if len(samples) >= 2:
        fit_t, log_residual = zip(*samples)
        if min(fit_t) < max(fit_t):
            slope = ols_linearity(fit_t, log_residual)["slope"]
            if slope < 0:
                metrics["tau_leak_ns"] = -1 / slope
    return metrics


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    params = json.loads((root / "config/baseline_params.json").read_text(encoding="utf-8"))
    index = json.loads((root / "legacy/LEGACY_INDEX.json").read_text(encoding="utf-8"))
    paths = [
        index["comsol_workspace_root"],
        *index["comsol_docs"],
        *index["comsol_models_readonly"],
        *index["benchmarks"].values(),
        *index["projectmem"].values(),
    ]
    missing = [path for path in paths if not (root / path).exists()]
    assert not missing, f"Missing legacy paths: {missing}"
    print(f"PASS: {len(paths)} indexed COMSOL paths")

    run_id = "leak_r1.25_j2_0.1"
    report_path = root / index["benchmarks"]["phase2_report"]
    report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    reference = next(row for row in report["runs"] if row["run_id"] == run_id)
    series_path = report_path.parent / "series" / f"{run_id}.csv"
    comparisons = 0
    for path, keys in (
        (root / index["benchmarks"]["pulse_10cyc"], ("rdev",)),
        (series_path, ("gdev", "rdev")),
    ):
        with path.open(newline="", encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        assert rows, f"Empty CSV: {path}"
        for row in rows:
            actual = mtj_readout(float(row["mzAvg_mtj"]), params["mtj_readout"])
            for key in keys:
                expected = float(row[f"{key}_mtj"])
                assert isclose(actual[key], expected, rel_tol=0, abs_tol=1e-6), (
                    path.name, row["t_ns"], key, actual[key], expected
                )
                comparisons += 1
    print(f"PASS: {comparisons} COMSOL MTJ values (absolute tolerance 1e-6)")

    metrics = fit_pullback_metrics(
        [float(row["t_ns"]) for row in rows],
        [float(row["xDW_nm"]) for row in rows],
        report["target_nm"],
    )
    for key, value in metrics.items():
        assert isclose(value, reference[key], rel_tol=0, abs_tol=1e-2), (
            key, value, reference[key]
        )
    print("PASS: pullback " + ", ".join(f"{key}={value:.6g}" for key, value in metrics.items()))

    assert x_dw_grad_weighted([0, 1, 3], [1, 0, -1]) == 1
    assert ols_linearity([0, 1, 2], [1, 3, 5]) == {
        "r2": 1, "slope": 2, "intercept": 1, "max_abs_inl": 0, "max_inl_pct_fs": 0
    }
    print("PASS: gradient-weighted DW center and OLS")
