# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "matplotlib"]
# ///
"""Report DW-MTJ pullback, retention, and the current-squared power proxy."""
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent
PLOTS = OUT / "plots"
MAIN = "wave_2a_leak_main"
MULTI = "wave_2b_leak_multi_init"
ZERO = "wave_2c_zero_bias"
TARGET = 415.0
COLORS = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9")
INIT_COLORS = {1.0: COLORS[0], 1.25: COLORS[1], 1.5: COLORS[2]}
OBS = {"xDW_nm": r"$x_\mathrm{DW}$ (nm)", "gdev_mtj": r"$g_\mathrm{dev}$",
       "vDW_ms": r"$v_\mathrm{DW}$ (m/s)"}

plt.rcParams.update({"font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
                     "axes.grid": True, "grid.alpha": 0.20, "legend.frameon": False,
                     "savefig.facecolor": "white"})


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def trajectory(run_id):
    frames = read_csv(OUT / "series" / f"{run_id}.csv")
    data = {key: np.array([float(frame[key]) for frame in frames]) for key in ("t_ns", *OBS)}
    if not frames or not all(np.all(np.isfinite(values)) for values in data.values()):
        raise ValueError(f"Empty or non-finite trajectory: {run_id}")
    return data


def first_reach(t, x, threshold):
    reached = np.flatnonzero(x >= threshold)
    return float(t[reached[0]]) if reached.size else None


def metrics(row, data):
    t, x, g = (data[k] for k in ("t_ns", "xDW_nm", "gdev_mtj"))
    start, end = float(x[0]), float(x[-1])
    dx = end - start
    j2 = float(row["j2_ratio"])
    r_init = round(float(row["j1_prev"]) / float(row["j2_prev"]), 10)
    pulled = row["outcome"] == "pulled_back"
    tau = None
    if pulled and dx > 0:
        residual = end - x
        window = (x >= start + 0.1 * dx) & (x <= start + 0.9 * dx) & (residual > 0)
        if np.count_nonzero(window) >= 2 and np.ptp(t[window]) > 0:
            slope = float(np.polyfit(t[window], np.log(residual[window]), 1)[0])
            if slope < 0:
                tau = -1 / slope
    return dict(
        run_id=row["run_id"], wave=row["wave"], status=row["status"], outcome=row["outcome"],
        j2_ratio=j2, r_init=r_init, x_start=start, x_end=end, dx_total=dx,
        t_reach_415_ns=first_reach(t, x, TARGET),
        t_90_ns=first_reach(t, x, start + 0.9 * dx) if pulled and dx > 0 else None,
        t_63_ns=first_reach(t, x, start + 0.63 * dx) if pulled and dx > 0 else None,
        tau_leak_ns=tau, power_proxy=j2**2,
        zero_bias_x_drift_nm=abs(dx) if row["wave"] == ZERO else None,
        zero_bias_gdev_drift=float(abs(g[-1] - g[0])) if row["wave"] == ZERO else None,
    )


def save(fig, name):
    fig.savefig(PLOTS / name, dpi=300)
    plt.close(fig)
    return name


def plot_main(main, zero, data):
    fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True, layout="constrained")
    for index, run in enumerate([*main, *zero]):
        samples = data[run["run_id"]]
        is_zero = run["wave"] == ZERO
        label = (f"Zero bias, r₀={run['r_init']:g}" if is_zero else
                 f"{run['j2_ratio']:.2f}" + (" (pinned)" if run["outcome"] == "pinned_stall" else ""))
        color = ("#333333" if run["r_init"] == 1.0 else "#777777") if is_zero else COLORS[index % len(COLORS)]
        for ax, (key, ylabel) in zip(axes, OBS.items()):
            ax.plot(samples["t_ns"], samples[key], "--" if is_zero else "-", color=color, lw=1.3, label=label)
            ax.set_ylabel(ylabel)
            if run["outcome"] == "pinned_stall":
                ax.scatter(samples["t_ns"][-1], samples[key][-1], color=color, marker="x", zorder=4)
    axes[0].axhline(TARGET, color="0.5", ls=":", lw=1, label="415 nm threshold")
    axes[0].legend(title=r"$J_2/J_0$", ncol=3, fontsize=8)
    axes[0].set_title("Pullback and zero-bias retention")
    axes[-1].set_xlabel("Time from current step (ns)")
    return save(fig, "fig1_leaky_pullback_vs_j2.png")


def plot_multi(main, multi, data):
    tiers = sorted({run["j2_ratio"] for run in multi}, reverse=True)
    fig, axes = plt.subplots(2, max(len(tiers), 1), figsize=(4.1 * max(len(tiers), 1), 6),
                             squeeze=False, sharex="col", layout="constrained")
    for col, tier in enumerate(tiers):
        runs = sorted((run for run in [*main, *multi] if run["j2_ratio"] == tier),
                      key=lambda run: run["r_init"])
        for ax, key in zip(axes[:, col], ("xDW_nm", "gdev_mtj")):
            for run in runs:
                samples = data[run["run_id"]]
                ax.plot(samples["t_ns"], samples[key], color=INIT_COLORS[run["r_init"]], lw=1.35,
                        label=fr"$r_\mathrm{{init}}={run['r_init']:.2f}$")
        axes[0, col].axhline(TARGET, color="0.5", ls=":", lw=1)
        axes[0, col].set_title(fr"$J_2/J_0={tier:.2f}$")
        axes[1, col].set_xlabel("Time from current step (ns)")
    axes[0, 0].set_ylabel(OBS["xDW_nm"])
    axes[1, 0].set_ylabel(OBS["gdev_mtj"])
    if tiers:
        axes[0, 0].legend(fontsize=8)
    else:
        axes[0, 0].set_title("Multi-init tiers")
        axes[0, 0].text(0.5, 0.5, "No selected tiers", ha="center", transform=axes[0, 0].transAxes)
    return save(fig, "fig2_init_state_comparison.png")


def plot_tradeoff(main, j2_min):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for ax, key, label in zip(axes, ("j2_ratio", "power_proxy"),
                              (r"$J_2/J_0$", r"Standby power proxy $(J_2/J_0)^2$")):
        ax.set(xlabel=label, ylabel="Time (ns)")
        for metric, legend, color in [("tau_leak_ns", r"$\tau_\mathrm{leak}$", COLORS[0]),
                                       ("t_90_ns", r"$t_{90}$", COLORS[1])]:
            points = sorted((run[key], run[metric]) for run in main if run[metric] is not None)
            if points:
                ax.plot(*zip(*points), "o-", color=color, ms=4, lw=1.2, label=legend)
        if j2_min is not None:
            ax.axvline(j2_min if key == "j2_ratio" else j2_min**2,
                       color="0.4", lw=1, ls=":", label=fr"$J_{{2,\min}}/J_0={j2_min:g}$")
        if ax.lines:
            ax.legend()
    return save(fig, "fig3_tau_leak_power_tradeoff.png")


def main():
    rows = read_csv(OUT / "summary.csv")
    state_path = OUT / "run_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    if "active_run_ids" in state:
        active = set(state["active_run_ids"])
        rows = [row for row in rows if row["run_id"] in active]
    data = {row["run_id"]: trajectory(row["run_id"]) for row in rows}
    runs = [metrics(row, data[row["run_id"]]) for row in rows]
    main_runs = sorted((r for r in runs if r["wave"] == MAIN), key=lambda r: -r["j2_ratio"])
    multi_runs = [r for r in runs if r["wave"] == MULTI]
    zero_runs = [r for r in runs if r["wave"] == ZERO]
    j2_min = min((r["j2_ratio"] for r in main_runs if r["outcome"] == "pulled_back"), default=None)
    report = dict(J2_min=j2_min, target_nm=TARGET, skipped_tiers=state.get("skipped_tiers", []),
                  runs=runs, zero_bias_retention=zero_runs)
    PLOTS.mkdir(parents=True, exist_ok=True)
    figures = [plot_main(main_runs, zero_runs, data), plot_multi(main_runs, multi_runs, data),
               plot_tradeoff(main_runs, j2_min)]
    (OUT / "phase2_report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (PLOTS / "plot_manifest.json").write_text(json.dumps(dict(dpi=300, figures=figures), indent=2) + "\n",
                                             encoding="utf-8")
    print(f"Phase 2 report and {len(figures)} figures written to {OUT}")


if __name__ == "__main__":
    main()
