"""Analyze COMSOL Phase 1A sweeps and plot the saved trajectories."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np


METRICS = ("xDW_end_nm", "fP_end", "Gnorm_end", "gdev_end", "Rnorm_end", "rdev_end")
AXES = ("j1_ratio", "j1_over_j2")
WINDOW_NM = (385.0, 415.0)
PANELS = (
    ("Domain-wall position (nm)", ("xDW_end_nm",)),
    ("MTJ fractions", ("fP_end", "fAP_end")),
    ("Normalized conductance", ("Gnorm_end", "gdev_end")),
    ("Normalized resistance", ("Rnorm_end", "rdev_end")),
)


def read_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def column(rows, name):
    return np.array([float(row[name] or "nan") for row in rows])


def linear_fit(x, y):
    if len(x) < 2 or not np.isfinite(x).all() or np.ptp(x) == 0:
        return None
    centered_x = x - x.mean()
    centered_y = y - y.mean()
    slope = float(centered_x @ centered_y / (centered_x @ centered_x))
    intercept = float(y.mean() - slope * x.mean())
    residual = centered_y - slope * centered_x
    max_inl = float(np.max(np.abs(residual)))
    span = float(np.ptp(y))
    return {
        "slope": slope,
        "intercept": intercept,
        "r_squared": float(1 - (residual @ residual) / (centered_y @ centered_y)) if span else None,
        "max_abs_inl": max_inl,
        "max_inl_percent_fs": 100 * max_inl / span if span else None,
    }


def fit_rows(rows):
    return {
        axis: {metric: linear_fit(column(rows, axis), column(rows, metric)) for metric in METRICS}
        for axis in AXES
    }


def analyze_tier(rows):
    xdw = column(rows, "xDW_end_nm")
    steps = np.diff(xdw)
    largest = int(np.argmax(np.abs(steps))) if steps.size else None
    active = [row for row, x in zip(rows, xdw) if WINDOW_NM[0] <= x <= WINDOW_NM[1]]
    ranges = {}
    for metric in (*METRICS, "fAP_end"):
        values = column(rows, metric)
        ranges[metric] = {
            "min": float(values.min()),
            "max": float(values.max()),
            "span": float(np.ptp(values)),
        }
    return {
        "points": len(rows),
        "unconverged_j1_ratios": [float(row["j1_ratio"]) for row in rows if row["converged"] == "false"],
        "monotonic_nondecreasing": bool(np.all(steps >= 0)) if steps.size else None,
        "monotonic_nonincreasing": bool(np.all(steps <= 0)) if steps.size else None,
        "max_adjacent_abs_step_nm": float(abs(steps[largest])) if largest is not None else None,
        "max_step_j1_ratio_pair": column(rows, "j1_ratio")[largest:largest + 2].tolist()
        if largest is not None else None,
        "equal_current_points": [
            {"j1_ratio": float(row["j1_ratio"]), "xDW_end_nm": float(row["xDW_end_nm"])}
            for row in rows if float(row["j1_ratio"]) == float(row["j2_ratio"])
        ],
        "dynamic_ranges": ranges,
        "all_points_fits": fit_rows(rows),
        "active_window_points": len(active),
        "active_window_j1_ratios": column(active, "j1_ratio").tolist(),
        "active_window_fits": fit_rows(active) if len(active) >= 3 else None,
    }


def extract_dense_metrics(root, rows):
    j1 = column(rows, "j1_ratio")
    if len(rows) != 17 or len(set(j1)) != 17 or (j1[0], j1[-1]) != (0, 1):
        raise ValueError("Expected 17 distinct J2/J0=0.2 points spanning J1/J0=0 to 1")

    for row, ratio in zip(rows, j1):
        series = read_rows(root / "series" / f"dc_j2_0.2_j1_{ratio:g}.csv")
        time = column(series, "t_ns")
        position = column(series, "xDW_nm")
        speed = np.abs(column(series, "vDW_ms"))
        end = float(row["t_end_ns"])
        pre = float(row["t_pre_ns"])
        if (
            len(time) != int(row["frames"])
            or not np.isclose(time[-1], end, rtol=0, atol=1e-9)
            or not np.all(np.diff(time) > 0)
            or not np.isfinite([time, position, speed]).all()
            or not np.isclose(position[-1], float(row["xDW_end_nm"]), rtol=0, atol=1e-9)
            or not np.isclose(float(series[-1]["vDW_ms"]), float(row["vDW_end_ms"]), rtol=0, atol=1e-9)
        ):
            raise ValueError(f"Invalid or mismatched trajectory at J1/J0={ratio:g}")

        tail = time >= end - 0.5 - 1e-9
        tail_speed = float(speed[tail].max())
        tail_dx = float(np.ptp(position[tail]))
        converged = tail_speed < 0.3 and tail_dx < 0.2
        settle = None
        if ratio and converged:
            suffix_speed = np.maximum.accumulate(speed[::-1])[::-1]
            suffix_max = np.maximum.accumulate(position[::-1])[::-1]
            suffix_min = np.minimum.accumulate(position[::-1])[::-1]
            valid = (time >= max(1.0, pre + 0.5)) & (suffix_speed < 0.3) & (suffix_max - suffix_min < 0.5)
            settle = float(time[valid][0])

        row.update(
            max_abs_v_tail_ms=tail_speed,
            dx_tail_nm=tail_dx,
            strict_converged=str(converged).lower(),
            t_settle_ns=settle,
            t_settle_from_sot1_ns=round(settle - pre, 12) if settle is not None else None,
        )

    report = analyze_tier(rows)
    report["unconverged_j1_ratios"] = [
        float(row["j1_ratio"]) for row in rows if row["strict_converged"] == "false"
    ]
    xdw = column(rows, "xDW_end_nm")
    report["crossovers_400_nm"] = [
        {
            "j1_interval_ascending": j1[i:i + 2].tolist(),
            "j1_below_400_nm": float(j1[i + int(xdw[i] > 400)]),
            "j1_above_400_nm": float(j1[i + int(xdw[i] < 400)]),
        }
        for i in range(len(rows) - 1)
        if (xdw[i] - 400) * (xdw[i + 1] - 400) < 0
    ]
    peak = max(
        (row for row in rows if row["t_settle_from_sot1_ns"] is not None),
        key=lambda row: row["t_settle_from_sot1_ns"],
    )
    report.update(
        j2_ratio=0.2,
        active_window_nm=WINDOW_NM,
        full_scale_definition="Max minus min observed response within each fitted subset",
        peak_settling={
            "j1_ratio": float(peak["j1_ratio"]),
            "t_settle_ns": peak["t_settle_ns"],
            "t_settle_from_sot1_ns": peak["t_settle_from_sot1_ns"],
        },
    )
    with (root / "summary_phase1a_17pt.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    (root / "phase1a_17pt_metrics.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def plot_equilibria(tiers, reports, axis, output):
    import matplotlib.pyplot as plt

    axis_labels = {"j1_ratio": "J1 / J0", "j1_over_j2": "J1 / J2"}
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    for index, (ax, (title, metrics)) in enumerate(zip(axes.flat, PANELS)):
        for j2, rows in tiers.items():
            if axis == "j1_over_j2" and j2 == 0:
                continue
            x = column(rows, axis)
            fits = reports[str(j2)]["all_points_fits"][axis]
            for metric in metrics:
                line, = ax.plot(x, column(rows, metric), "o-", label=f"{metric}, J2/J0={j2:g}")
                if index >= 2 and (fit := fits[metric]) is not None:
                    ax.plot(x, fit["slope"] * x + fit["intercept"], "--", color=line.get_color())
        if index == 0:
            ax.axhspan(*WINDOW_NM, color="gray", alpha=0.14, label="Active MTJ window")
        ax.set(title=title, xlabel=axis_labels[axis])
        ax.grid(alpha=0.25)
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize=8)
    fig.suptitle("Phase 1A equilibrium curves (dashed lines show full-tier OLS fits)")
    fig.savefig(output, dpi=160)
    plt.close(fig)


def plot_trajectories(j2, rows, series_by_point, output):
    import matplotlib.pyplot as plt

    fig, (pos, vel) = plt.subplots(2, 1, sharex=True, figsize=(10, 8), layout="constrained")
    for row in rows:
        j1 = float(row["j1_ratio"])
        series = read_rows(series_by_point[j2, j1])
        time = column(series, "t_ns")
        if len(time) != int(row["frames"]) or not np.isclose(time[-1], float(row["t_end_ns"])):
            raise ValueError(f"Summary and trajectory disagree at J2/J0={j2:g}, J1/J0={j1:g}")
        line, = pos.plot(time, column(series, "xDW_nm"), label=f"{j1:g}")
        vel.plot(time, column(series, "vDW_ms"), color=line.get_color())
    pos.set_ylabel("xDW (nm)")
    vel.set(xlabel="Time (ns)", ylabel="vDW (m/s)")
    pos.legend(title="J1 / J0", ncols=3, fontsize=8)
    for ax in (pos, vel):
        ax.grid(alpha=0.25)
    fig.suptitle(f"Phase 1A trajectories, J2/J0 = {j2:g}")
    fig.savefig(output, dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-plots", action="store_true", help="Extract dense 17-point metrics only")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    grouped = defaultdict(list)
    for row in read_rows(root / "summary_phase1a.csv"):
        grouped[float(row["j2_ratio"])].append(row)
    if not grouped:
        raise ValueError("summary_phase1a.csv contains no sweep points")
    tiers = {j2: sorted(rows, key=lambda row: float(row["j1_ratio"])) for j2, rows in sorted(grouped.items())}
    if args.no_plots:
        extract_dense_metrics(root, tiers[0.2])
        return

    import matplotlib

    matplotlib.use("Agg")
    reports = {str(j2): analyze_tier(rows) for j2, rows in tiers.items()}
    series_by_point = {}
    for path in (root / "series").glob("dc_j2_*_j1_*.csv"):
        j2, j1 = path.stem.removeprefix("dc_j2_").split("_j1_")
        series_by_point[float(j2), float(j1)] = path
    plots = root / "plots"
    plots.mkdir(exist_ok=True)
    plot_equilibria(tiers, reports, "j1_ratio", plots / "phase1a_equilibrium_curves.png")
    if len(tiers) > 1:
        plot_equilibria(tiers, reports, "j1_over_j2", plots / "phase1a_equilibrium_curves_vs_j1_over_j2.png")
    for j2, rows in tiers.items():
        plot_trajectories(j2, rows, series_by_point, plots / f"phase1a_trajectories_j2_{j2:g}.png")
    report = {
        "active_window_nm": WINDOW_NM,
        "full_scale_definition": "Max minus min observed response within each fitted subset",
        "tiers": reports,
    }
    (root / "linearity_report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
