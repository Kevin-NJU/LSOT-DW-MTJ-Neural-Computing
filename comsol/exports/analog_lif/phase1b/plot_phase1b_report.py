# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "matplotlib"]
# ///
"""Report DW-MTJ staircase hysteresis, initialization sensitivity, and mirror symmetry."""
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent
RIGHT = OUT.parent / "phase1a" / "geom_scout" / "Lsot40" / "summary.csv"
PLOTS = OUT / "plots"
CORE = (0.75, 1.25)
BANDS = {"core": CORE, "operating": (0, 1.25)}
OBS = {"xDW_end_nm": r"$x_\mathrm{DW}$ (nm)", "gdev_end": r"$g_\mathrm{dev}$",
       "rdev_end": r"$r_\mathrm{dev}$"}
LABELS = {"right": "Right-init (1A)", "left": "Left-init (1B)",
          "up": "Staircase up", "down": "Staircase down"}
COLORS = dict(zip(LABELS, ("#0072B2", "#D55E00", "#009E73", "#AA4499")))
MARKERS = dict(zip(LABELS, ("o", "s", "^", "v")))
CONVERGED = {"converged_A", "converged_B"}

plt.rcParams.update({"font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
                     "axes.grid": True, "grid.alpha": 0.20, "legend.frameon": False,
                     "savefig.facecolor": "white"})


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def ratio(row):
    return round(float(row["j1_over_j2"]), 10)


def fit(branch, key, bounds):
    data = [(r, float(row[key])) for r, row in sorted(branch.items()) if bounds[0] <= r <= bounds[1]]
    result = dict(n=len(data), r2=None, slope=None, intercept=None, max_abs_inl=None,
                  max_inl_pct_fs=None, full_scale=None)
    if len(data) < 2:
        return result
    x, y = np.asarray(data).T
    slope, intercept = np.polyfit(x, y, 1)
    residual = y - (slope * x + intercept)
    full_scale = float(np.ptp(y))
    error = float(np.max(np.abs(residual)))
    result.update(slope=float(slope), intercept=float(intercept), max_abs_inl=error, full_scale=full_scale)
    if full_scale > 0:
        result.update(r2=float(1 - np.sum(residual**2) / np.sum((y - y.mean())**2)),
                      max_inl_pct_fs=100 * error / full_scale)
    return result


def difference(a, b):
    per_r = [{"r": r, **{key: float(a[r][key]) - float(b[r][key]) for key in OBS}}
             for r in sorted(a.keys() & b.keys())]

    def stats(samples):
        return {key: {"max_abs": max(abs(row[key]) for row in samples) if samples else None,
                      "rms": float(np.sqrt(np.mean([row[key]**2 for row in samples]))) if samples else None}
                for key in OBS}

    return {"per_r": per_r, "all": stats(per_r),
            "core": stats([row for row in per_r if CORE[0] <= row["r"] <= CORE[1]])}


def mirror(row, partner, reference):
    result = {"reference": reference, "status": row["status"] if row else None,
              "reference_status": partner["status"] if partner else None,
              "xDW_residual_nm": None, "fP_residual": None}
    if row and partner:
        result.update(xDW_residual_nm=float(row["xDW_end_nm"]) + float(partner["xDW_end_nm"]) - 800,
                      fP_residual=float(row["fP_end"]) + float(partner["fP_end"]) - 1)
    return result


def save(fig, name):
    fig.savefig(PLOTS / name, dpi=300)
    plt.close(fig)
    return name


def show_branches(branches, fits):
    fig, axes = plt.subplots(3, 2, figsize=(13, 9), layout="constrained")
    for i, (key, label) in enumerate(OBS.items()):
        for name, branch in branches.items():
            for ax, bounds in zip(axes[i], ((0, float("inf")), CORE)):
                points = [(r, float(row[key])) for r, row in sorted(branch.items())
                          if bounds[0] <= r <= bounds[1]]
                if points:
                    ax.plot(*zip(*points), marker=MARKERS[name], color=COLORS[name], ms=4,
                            lw=1.2, label=LABELS[name])
        axes[i, 0].set_ylabel(label)
        axes[i, 1].set_xlim(CORE[0] - 0.025, CORE[1] + 0.025)
        handles = []
        labels = []
        for line in axes[i, 1].lines:
            name = next(name for name in LABELS if LABELS[name] == line.get_label())
            metrics = fits[name]["core"][key]
            handles.append(line)
            labels.append(line.get_label() if metrics["r2"] is None else
                          f'{line.get_label()}   $R^2$ {metrics["r2"]:.3f}   INL {metrics["max_inl_pct_fs"]:.2f}% FS')
        if handles:
            axes[i, 1].legend(handles, labels, fontsize=8)
    axes[0, 0].set_title("Converged branches")
    axes[0, 1].set_title("Core band and OLS residuals")
    if axes[0, 0].lines:
        axes[0, 0].legend(ncol=2, fontsize=8)
    for ax in axes[-1]:
        ax.set_xlabel(r"$r = J_1/J_2$")
    return save(fig, "fig1_hysteresis_and_init.png")


def show_differences(hyst, lr, symmetry):
    fig, axes = plt.subplots(2, 2, figsize=(10, 7), layout="constrained")
    for ax, data, key, title, color in [
        (axes[0, 0], hyst, "xDW_end_nm", "Up − Down", COLORS["up"]),
        (axes[0, 1], hyst, "gdev_end", "Up − Down", COLORS["up"]),
        (axes[1, 0], lr, "xDW_end_nm", "Left − Right", COLORS["left"]),
    ]:
        ax.axhline(0, color="0.50", lw=0.8)
        ax.plot([row["r"] for row in data], [row[key] for row in data], "o-", ms=4, color=color)
        ax.set(xlabel=r"$r = J_1/J_2$", ylabel=r"$\Delta$ " + OBS[key], title=title)
    ax = axes[1, 1]
    ax.axhline(0, color="0.50", lw=0.8)
    for pair, result in symmetry.items():
        if result["xDW_residual_nm"] is not None:
            ax.bar(pair, result["xDW_residual_nm"], width=0.5, color="#0072B2")
    ax.set(ylabel=r"$x_\mathrm{DW}+x_\mathrm{mirror}-800$ (nm)", title="Mirror symmetry")
    return save(fig, "fig2_deviation_and_symmetry.png")


def show_dynamics(stair, series):
    fig, axes = plt.subplots(3, 1, figsize=(12, 8), layout="constrained")
    offset = 0
    step_labels = []
    seen = set()
    for index, row in enumerate(stair):
        run_id = row["run_id"]
        direction = "down" if run_id.startswith("stair_down_") else "up"
        frames = series[run_id]
        t = np.array([float(frame["t_ns"]) for frame in frames])
        name = LABELS[direction] if direction not in seen else None
        seen.add(direction)
        for ax, key in zip(axes[:2], ("xDW_nm", "gdev_mtj")):
            ax.axvline(offset, color="0.8", lw=0.55)
            ax.plot(t + offset, [float(frame[key]) for frame in frames],
                    color=COLORS[direction], lw=1.25, label=name)
        offset += t[-1]
        step_labels.append(f"{direction[0].upper()} {ratio(row):g}")
        if row["t_settle_ns"]:
            axes[2].bar(index, float(row["t_settle_ns"]), color=COLORS[direction])
        elif row["status"] == "cap_reached":
            axes[2].scatter(index, t[-1], marker="x", color="#333333",
                            label="Time cap" if not axes[2].collections else None)
    if seen:
        axes[0].legend(ncol=2)
    if axes[2].collections:
        axes[2].legend()
    axes[0].set_ylabel(OBS["xDW_end_nm"])
    axes[1].set(xlabel="Cumulative simulation time (ns)", ylabel=OBS["gdev_end"])
    axes[2].set(xlabel="Step (U up, D down)", ylabel="Settling time (ns)")
    axes[2].set_xticks(range(len(step_labels)), step_labels, rotation=45, ha="right")
    return save(fig, "fig3_staircase_dynamics.png")


def main():
    rows = read_csv(OUT / "summary.csv")
    state_path = OUT / "run_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    if "active_run_ids" in state:
        active = set(state["active_run_ids"])
        rows = [row for row in rows if row["run_id"] in active]
    right = {ratio(row): row for row in read_csv(RIGHT) if float(row["j2_ratio"]) == 0.20}
    by_id = {row["run_id"]: row for row in rows}
    raw_left = {ratio(row): row for row in rows if row["wave"] == "wave_1b2_left_init"}
    stair = [row for row in rows if row["wave"] == "wave_1b1_staircase"]
    stair.sort(key=lambda row: (1, -ratio(row)) if row["run_id"].startswith("stair_down_")
               else (0, ratio(row)))
    series = {run_id: read_csv(OUT / "series" / f"{run_id}.csv") for run_id in by_id}
    branches = {"right": right, "left": raw_left,
                **{direction: {ratio(row): row for row in stair
                               if row["run_id"].startswith(f"stair_{direction}_")}
                   for direction in ("up", "down")}}
    branches = {name: {r: row for r, row in branch.items() if row["status"] in CONVERGED}
                for name, branch in branches.items()}
    fits = {name: {band: {key: fit(branch, key, bounds) for key in OBS}
                   for band, bounds in BANDS.items()} for name, branch in branches.items()}
    hysteresis = difference(branches["up"], branches["down"])
    left_right = difference(branches["left"], branches["right"])
    symmetry = {
        "Pair A": mirror(by_id.get("sym_pairA_j1_0.2_j2_0.15"), right.get(0.75), "Phase 1A r=0.75"),
        "Pair B": mirror(by_id.get("sym_pairB_j1_0.2_j2_0.25"), raw_left.get(1.25), "left_init_r1.25"),
    }
    report = dict(bands=BANDS, branches=LABELS, fit_statuses=sorted(CONVERGED), fits=fits,
                  hysteresis=hysteresis, left_vs_right=left_right, symmetry=symmetry)
    PLOTS.mkdir(parents=True, exist_ok=True)
    figures = [show_branches(branches, fits), show_differences(hysteresis["per_r"], left_right["per_r"], symmetry),
               show_dynamics(stair, series)]
    (OUT / "phase1b_report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (PLOTS / "plot_manifest.json").write_text(json.dumps(dict(dpi=300, figures=figures), indent=2) + "\n",
                                             encoding="utf-8")
    print(f"Phase 1B report and {len(figures)} figures written to {OUT}")


if __name__ == "__main__":
    main()
