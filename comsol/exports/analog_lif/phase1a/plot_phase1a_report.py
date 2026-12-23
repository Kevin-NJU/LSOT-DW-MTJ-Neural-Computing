# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "matplotlib"]
# ///
"""Regenerate Wave 4 with uv run exports/analog_lif/phase1a/plot_phase1a_report.py."""

import csv
from datetime import datetime, timezone
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PLOTS = HERE / "plots"
GROUPS = {
    "j2_0.4": ("j2_0.4", 12, "J2/J0 = 0.40", "#0072B2"),
    "j2_0.2": ("j2_0.2", 18, "J2/J0 = 0.20", "#009E73"),
    "j2_0.1": ("j2_0.1", 12, "J2/J0 = 0.10", "#C56B00"),
    "j2_0.05": ("j2_0.05", 5, "J2/J0 = 0.05", "#CC3377"),
    "Lsot40": ("geom_scout/Lsot40", 14, "40 nm | J2/J0 = 0.20", "#7559A6"),
    "Lsot45": ("geom_scout/Lsot45", 1, "45 nm", "#66717C"),
    "Lsot50": ("geom_scout/Lsot50", 1, "50 nm", "#8B5D3B"),
}
TIERS = tuple(GROUPS)[:4]
OBSERVABLES = ("xDW_end_nm", "fP_end", "Gnorm_end", "gdev_end", "Rnorm_end", "rdev_end")
FIT_AXES = ("j1_over_j2", "j1_ratio")
MTJ = (385.0, 415.0)
BAND = (0.0, 1.25)
CORE_BAND = (.75, 1.25)
DPI = 300
R = r"$r=J_1/J_2$"
XDW = r"$x_{\mathrm{DW}}$ (nm)"
SETTLE = r"$t_{\mathrm{settle}}$ (ns)"
COLORS = ("#0072B2", "#C56B00", "#009E73", "#CC3377", "#7559A6")
PORTRAIT_RATIOS = {30: (.90, 1., 1.05, 1.10, 1.50), 40: (.90, 1., 1.10, 1.50)}
TRANSIENT_RATIOS = (1.10, 1.25, 1.50, 2.)
STYLE = {
    "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
    "figure.titlesize": 15, "figure.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.alpha": 0.20, "legend.frameon": False, "savefig.facecolor": "white",
}
CAP = "cap_reached"
CONVERGENCE = {
    "tail_ns": 1.0,
    "converged_A": "max |vDW| < 0.05 m/s, span(xDW) < 0.05 nm, and both velocity signs occur",
    "converged_B": "max |vDW| < 0.02 m/s and span(xDW) < 0.02 nm",
    "marker": "Filled circles for A/B; hollow diamonds for cap_reached",
    "cap_time_plot": "t_end_ns - t_pre_ns (observed censoring time after SOT1 onset)",
    "missing_at_zero": "r=0 has no SOT1 turn-on and no reported settling time",
}


def read_csv(path, inputs):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    inputs[path.relative_to(ROOT).as_posix()] = len(rows)
    return rows


def dump(path, payload):
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def values(rows, key):
    return np.array([float(row[key]) for row in rows])


def ratio(row):
    return round(float(row["j1_over_j2"]), 8)


def select(rows, key, bounds):
    low, high = bounds
    return [row for row in rows if low - 1e-8 <= float(row[key]) <= high + 1e-8]


def ols(rows, xkey, ykey):
    result = dict(n=len(rows), r2=None, slope=None, intercept=None,
                  max_abs_inl=None, max_inl_pct_fs=None, full_scale=None)
    if len(rows) < 2 or len({float(row[xkey]) for row in rows}) < 2:
        return result
    x, y = values(rows, xkey), values(rows, ykey)
    slope, intercept = np.polyfit(x, y, 1)
    residual = y - (slope * x + intercept)
    full_scale = float(np.ptp(y))
    error = float(max(abs(residual)))
    result.update(slope=float(slope), intercept=float(intercept),
                  max_abs_inl=error, full_scale=full_scale)
    if full_scale > 0:
        result.update(r2=float(1 - residual @ residual / np.sum((y - y.mean()) ** 2)),
                      max_inl_pct_fs=100 * error / full_scale)
    return result


def fit_grid(rows):
    return {xkey: {key: ols(rows, xkey, key) for key in OBSERVABLES} for xkey in FIT_AXES}


def timing(row):
    if row["status"] == CAP:
        return float(row["t_end_ns"]) - float(row["t_pre_ns"])
    raw = row["t_settle_from_sot1_ns"]
    return float(raw) if raw else None


def cross_j2(groups):
    shared = {}
    for dataset in TIERS:
        for row in groups[dataset]:
            j2 = float(row["j2_ratio"])
            time = timing(row)
            shared.setdefault(ratio(row), {})[dataset] = dict(
                j2_ratio=j2, xDW_nm=float(row["xDW_end_nm"]), status=row["status"],
                t_end_ns=float(row["t_end_ns"]),
                t_settle_ns=time if row["status"] != CAP else None,
                scaled_settle_ns=j2 * time if time is not None and row["status"] != CAP else None,
                censor_time_ns=time if row["status"] == CAP else None,
                scaled_censor_time_ns=j2 * time if row["status"] == CAP else None,
            )
    comparison = []
    for r, tiers in sorted(shared.items()):
        positions = [item["xDW_nm"] for item in tiers.values()]
        converged = [item["xDW_nm"] for item in tiers.values() if item["status"] != CAP]
        products = [item["scaled_settle_ns"] for item in tiers.values()
                    if item["scaled_settle_ns"] is not None]
        comparison.append(dict(
            r=r, n_tiers=len(tiers), shared=len(tiers) > 1, all_four=len(tiers) == 4, tiers=tiers,
            observed_position_spread_nm=max(positions) - min(positions) if len(positions) > 1 else None,
            converged_position_spread_nm=max(converged) - min(converged) if len(converged) > 1 else None,
            converged_scaled_settle_range_ns=[min(products), max(products)] if len(products) > 1 else None,
        ))
    return comparison


def figure(title, rows, columns, size):
    fig, axes = plt.subplots(rows, columns, figsize=size, layout="constrained", squeeze=False)
    fig.suptitle(title)
    return fig, axes


def draw_points(ax, rows, key, tag, line="-"):
    color = GROUPS[tag][3]
    get_y = key if callable(key) else lambda row: float(row[key])
    good = [row for row in rows if row["status"] != CAP and get_y(row) is not None]
    caps = [row for row in rows if row["status"] == CAP and get_y(row) is not None]
    if good:
        # Leave a gap where a cap interrupted the converged sequence.
        ax.plot([ratio(row) for row in rows],
                [np.nan if row["status"] == CAP or get_y(row) is None else get_y(row)
                 for row in rows], line, color=color, lw=1.15, alpha=0.80)
        ax.scatter([ratio(row) for row in good], [get_y(row) for row in good],
                   color=color, s=17, zorder=3)
    if caps:
        ax.scatter([ratio(row) for row in caps], [get_y(row) for row in caps],
                   marker="D", facecolors="none", edgecolors=color, s=36, lw=1.2, zorder=5)


def tier_legend(ax, tags, **kwargs):
    handles = [Line2D([], [], color=GROUPS[tag][3], marker="o", markersize=4,
                      label=GROUPS[tag][2]) for tag in tags]
    handles.append(Line2D([], [], color="#414141", linestyle="none", marker="D",
                          markerfacecolor="none", label="Time cap"))
    ax.legend(handles=handles, **kwargs)


def fit_line(ax, rows, key, tag):
    fit = ols(rows, "j1_over_j2", key)
    x = np.array([min(map(ratio, rows)), max(map(ratio, rows))])
    ax.plot(x, fit["intercept"] + fit["slope"] * x, "--", color=GROUPS[tag][3], lw=1.2)
    return fit


def window(x, center, length, half_width=4):
    def step(z):
        z = np.clip(z / half_width, -1, 1)
        return 0.5 + 15 * z / 16 - 5 * z**3 / 8 + 3 * z**5 / 16

    return step(x - center + length / 2) * step(center + length / 2 - x)


def geometry_windows():
    fig, (axes,) = figure("Local torque windows and effective wall potential", 1, 3, (12, 4))
    x = np.linspace(330, 470, 1401)
    offsets = x - 400
    kernel = 1 / np.cosh(offsets / 8.0)**2
    kernel /= kernel.sum()
    for ax, length in zip(axes[:2], (30, 40)):
        ax.plot(x, window(x, 380, length), label=r"$w_{\mathrm{sot1}}$", color=COLORS[0])
        ax.plot(x, window(x, 420, length), label=r"$w_{\mathrm{sot2}}$", color=COLORS[1])
        ax.plot(x, ((x >= MTJ[0]) & (x <= MTJ[1])).astype(float), "--",
                label=r"$\mathrm{mask}_{\mathrm{mtj}}$", color="#474747")
        ax.set(title=f"SOT length = {length} nm", ylabel="Window amplitude", ylim=(-.08, 1.32))
    axes[0].legend(loc="upper center", ncol=3, fontsize=8)
    for length, color in [(30, COLORS[0]), (40, COLORS[4])]:
        potential = -np.convolve(window(x, 380, length) + window(x, 420, length), kernel, "same")
        potential -= potential.min()
        axes[2].plot(x, potential, color=color, label=f"{length} nm")
        index = len(x) // 2
        assert (potential[index] > potential[index - 10]) == (length == 30)
    axes[2].axvline(400, color="0.55", lw=0.9, ls=":")
    axes[2].set(title="DW-convolved potential proxy", ylabel="Relative potential (a.u.)",
                ylim=(-0.03, .68))
    axes[2].legend(loc="upper center", ncol=2, fontsize=8)
    for ax in axes:
        ax.set(xlim=(350, 450), xlabel="Position (nm)")
    return fig


def equilibrium(groups):
    fig, axes = figure("Equilibrium response across four bias currents | SOT length 30 nm",
                       3, 3, (12, 9))
    panels = (
        (axes[0, 0], "xDW_end_nm", "Wall position", XDW),
        (axes[0, 1], "fP_end", "Parallel fraction", r"$f_{\mathrm{P}}$"),
        (axes[0, 2], "fAP_end", "Antiparallel fraction", r"$f_{\mathrm{AP}}$"),
        (axes[1, 0], "Gnorm_end", "Normalized conductance", r"$G_{\mathrm{norm}}$"),
        (axes[1, 1], "gdev_end", "Device conductance", r"$g_{\mathrm{dev}}$"),
        (axes[2, 0], "Rnorm_end", "Normalized resistance", r"$R_{\mathrm{norm}}$"),
        (axes[2, 1], "rdev_end", "Device resistance", r"$r_{\mathrm{dev}}$"),
    )
    fits = {}
    for ax, key, title, ylabel in panels:
        for tag in TIERS:
            draw_points(ax, groups[tag], key, tag)
            if key in OBSERVABLES[2:]:
                fits.setdefault(tag, {})[key] = fit_line(ax, groups[tag], key, tag)
        ax.set(xlabel=R, ylabel=ylabel, title=title, xlim=(-.10, 5.15))
    axes[1, 2].axis("off")
    tier_legend(axes[1, 2], TIERS, loc="center", title="Bias current")
    axes[2, 2].axis("off")
    axes[2, 2].text(0.05, 0.72, "Dashed: all-point OLS\n\nHollow diamonds show capped endpoints.\nThe position panel inset resolves r near 1.",
                    transform=axes[2, 2].transAxes, va="top")
    ax = axes[0, 0].inset_axes([.43, .47, .55, .48])
    for tag in TIERS:
        draw_points(ax, select(groups[tag], "j1_over_j2", (.90, 1.15)), "xDW_end_nm", tag)
    ax.set(xlim=(.88, 1.17), ylim=(385, 414), xticks=[.9, 1, 1.1], yticks=[390, 400, 410])
    ax.tick_params(labelsize=7)
    ax.annotate("406.69 nm", (1.05, 406.695), xytext=(1.16, 413), ha="right", fontsize=7,
                arrowprops=dict(arrowstyle="-", color=GROUPS["j2_0.05"][3]))
    return fig, fits


def series_path(tag, row):
    return HERE / GROUPS[tag][0] / "series" / (
        f"dc_j2_{float(row['j2_ratio']):g}_j1_{float(row['j1_ratio']):g}.csv")


def trajectories(groups, tag, ratios, inputs):
    lookup = {ratio(row): row for row in groups[tag]}
    return {r: (lookup[r], read_csv(series_path(tag, lookup[r]), inputs)) for r in ratios}


def phase_portrait(traces):
    fig, (axes,) = figure("Domain-wall phase portrait | J2/J0 = 0.20", 1, 2, (10, 4.5))
    for ax, (length, series) in zip(axes, traces.items()):
        for r, (point, rows) in series.items():
            color = COLORS[PORTRAIT_RATIOS[30].index(r)]
            active = values(rows, "t_ns") >= float(point["t_pre_ns"])
            x, v = values(rows, "xDW_nm")[active], values(rows, "vDW_ms")[active]
            ax.plot(x, v, lw=1.3, color=color, label=f"r = {r:.2f}")
            ax.scatter(x[-1], v[-1], s=18, color=color)
        ax.axvline(400, color="0.45", ls=":", lw=1)
        ax.axhline(0, color="0.55", lw=.7)
        ax.set(title=f"SOT length = {length} nm", xlabel=XDW, ylabel=r"$v_{\mathrm{DW}}$ (m/s)",
               xlim=(381, 422))
        ax.legend(loc="lower left", fontsize=8)
    limits = [ax.get_ylim() for ax in axes]
    for ax in axes:
        ax.set_ylim(min(limit[0] for limit in limits), max(limit[1] for limit in limits))
    return fig


def critical_slowing(groups, check):
    fig, (axes,) = figure("Critical slowing and bias-current scaling", 1, 2, (11, 4.6))
    tags = (*TIERS, "Lsot40")
    for tag in tags:
        draw_points(axes[0], groups[tag], timing, tag)
        draw_points(axes[1], groups[tag],
                    lambda row: None if timing(row) is None else timing(row) * float(row["j2_ratio"]), tag)
    for ax in axes:
        ax.axvspan(1., 1.10, color="#777777", alpha=.12)
        ax.set(xlabel=R, xlim=(.20, 5.15))
    axes[0].set(title="(a) Settling time and censoring", ylabel=SETTLE)
    axes[1].set(title="(b) Current-scaled settling time", ylabel=r"$(J_2/J_0)\,t_{\mathrm{settle}}$ (ns)")
    tier_legend(axes[0], tags, loc="upper right", fontsize=8)
    delta = check["delta_x_nm"]
    axes[1].text(.98, .98, f"Transient solver check, r = 1.10\n"
                 f"1 ns pre-relax, rtol = 1e-4\n"
                 f"Matched drive interval: $\\Delta x$ = {delta:+.3f} nm",
                 ha="right", va="top", fontsize=8, transform=axes[1].transAxes,
                 bbox=dict(facecolor="white", edgecolor="0.8", boxstyle="round,pad=.4"))
    return fig


def transient(traces):
    fig, axes = figure("Pulsed-transit reference and DC response | J2/J0 = 0.20", 2, 2, (11, 6.8))
    for (length, series), column in zip(traces.items(), axes.T):
        for color, (r, (point, rows)) in zip(COLORS, series.items()):
            t = values(rows, "t_ns") - float(point["t_pre_ns"])
            x = values(rows, "xDW_nm")
            g = values(rows, "gdev_mtj")
            inside = (t >= 0) & (x >= MTJ[0]) & (x <= MTJ[1])
            for ax, y in zip(column, (x, g)):
                ax.plot(t, np.where(inside, y, np.nan), color=color, label=f"r = {r:.2f}", lw=1.4)
        column[0].set(title=f"{length} nm | " + ("Route B: in-window transit" if length == 30
                                                  else "DC approach to equilibrium"),
                      ylabel=XDW, ylim=(384.5, 415.5))
        column[1].set(ylabel=r"$g_{\mathrm{dev}}$", xlabel="Time after SOT1 onset (ns)")
        column[0].legend(loc="upper right", fontsize=8)
        for ax in column:
            ax.set_xlim(0, 30)
    return fig


def first_transits(traces):
    results = {}
    for r, (point, rows) in traces.items():
        on = float(point["t_pre_ns"])
        segment = []
        for row in rows:
            t, x = float(row["t_ns"]) - on, float(row["xDW_nm"])
            if t >= 0 and MTJ[0] <= x <= MTJ[1]:
                segment.append(dict(row, post_onset_ns=t))
            elif segment:
                break
        results[r] = dict(
            entry_ns=segment[0]["post_onset_ns"], last_in_window_ns=segment[-1]["post_onset_ns"],
            xDW_nm=ols(segment, "post_onset_ns", "xDW_nm"),
            gdev=ols(segment, "post_onset_ns", "gdev_mtj"),
        )
    return results


def geometry_comparison(groups):
    fig, axes = figure("Geometry comparison | J2/J0 = 0.20", 2, 2, (11, 7))
    panels = (
        (axes[0, 0], "xDW_end_nm", "(a) Wall position", XDW),
        (axes[0, 1], "gdev_end", "(b) Conductance and operating-band fits", r"$g_{\mathrm{dev}}$"),
        (axes[1, 0], "rdev_end", "(c) Resistance readout", r"$r_{\mathrm{dev}}$"),
        (axes[1, 1], timing, "(d) Settling time and geometry scouts", SETTLE),
    )
    tags = ("j2_0.2", "Lsot40")
    fits = {}
    for ax, key, title, label in panels:
        ax.axvspan(*BAND, color="#6D7A85", alpha=.08)
        for tag in tags:
            draw_points(ax, groups[tag], key, tag)
        ax.set(title=title, ylabel=label, xlabel=R, xlim=(-.10, 5.15))
    axes[0, 0].axhspan(*MTJ, color="#9AA6AE", alpha=.11)
    axes[0, 0].legend(handles=[
        Line2D([], [], color=GROUPS[tag][3], marker="o", label=f"{length} nm")
        for tag, length in zip(tags, (30, 40))
    ], loc="upper right")
    fit_ax = axes[0, 1]
    for index, (tag, length) in enumerate(zip(tags, (30, 40))):
        rows = select(groups[tag], "j1_over_j2", BAND)
        fits[tag] = {"operating_band": fit_line(fit_ax, rows, "gdev_end", tag)}
        core = select(groups[tag], "j1_over_j2", CORE_BAND)
        fits[tag]["core_band"] = ols(core, "j1_over_j2", "gdev_end")
        fit = fits[tag]["operating_band"]
        fit_ax.text(.98, .92 - index*.10,
                    f"{length} nm: $R^2$ {fit['r2']:.3f} | INL {fit['max_inl_pct_fs']:.1f}% FS",
                    color=GROUPS[tag][3], ha="right", va="top", transform=fit_ax.transAxes, fontsize=9)
    fit_ax.text(.98, .66, "Dashed fits: 0 to 1.25", ha="right", va="top",
                transform=fit_ax.transAxes, fontsize=8)
    inset = axes[1, 1].inset_axes([.64, .48, .34, .47])
    scout_tags = (*tags, "Lsot45", "Lsot50")
    scout_times = [timing(next(row for row in groups[tag] if ratio(row) == 1)) for tag in scout_tags]
    inset.bar(range(4), scout_times, color=[GROUPS[tag][3] for tag in scout_tags])
    inset.set_xticks(range(4), ["30", "40", "45", "50"])
    inset.set(title="r = 1.00 scouts", xlabel="SOT length (nm)", ylabel="ns", ylim=(0, 36))
    inset.title.set_fontsize(8)
    inset.xaxis.label.set_size(7)
    inset.yaxis.label.set_size(7)
    inset.tick_params(labelsize=7)
    return fig, fits


def main():
    plt.rcParams.update(STYLE)
    PLOTS.mkdir(exist_ok=True)
    inputs = {}
    groups = {}
    summary_paths = {}
    combined = []
    metrics = {}
    for tag, (directory, expected, _, _) in GROUPS.items():
        path = HERE / directory / "summary.csv"
        rows = read_csv(path, inputs)
        assert len(rows) == len({ratio(row) for row in rows}) == expected, path
        assert all(row["status"] in (CAP, "converged_A", "converged_B") for row in rows), path
        groups[tag] = sorted(rows, key=ratio)
        summary_paths[tag] = path.relative_to(ROOT).as_posix()
        combined.extend(dict(dataset=tag, series_tag=directory, **row) for row in rows)
        filters = {"all_points": rows, "active_mtj_window": select(rows, "xDW_end_nm", MTJ)}
        if tag in ("j2_0.2", "Lsot40"):
            filters["operating_band"] = select(rows, "j1_over_j2", BAND)
            filters["core_band"] = select(rows, "j1_over_j2", CORE_BAND)
        metrics[tag] = {
            "linearity": {name: fit_grid(subset) for name, subset in filters.items()},
            "converged_only_linearity": {
                name: fit_grid([row for row in subset if row["status"] != CAP])
                for name, subset in filters.items()
            },
            "status_counts": {status: sum(row["status"] == status for row in rows)
                              for status in ("converged_A", "converged_B", CAP)},
        }
    combined.sort(key=lambda row: (float(row["L_sot_nm"]), float(row["j2_ratio"]), ratio(row)))
    with (HERE / "summary_multi_j2.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, combined[0])
        writer.writeheader()
        writer.writerows(combined)

    state_path = HERE / "run_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8-sig"))
    assert not state["pending_queue"] and state["selected_geom"] == "Lsot40"
    assert len(state["completed_points"]) == len(combined)
    comparison = cross_j2(groups)
    anomalies = []
    for item in comparison:
        r = item["r"]
        reference = item["tiers"].get("j2_0.2")
        for tag, point in item["tiers"].items():
            if point["status"] == CAP:
                anomalies.append(dict(kind=CAP, dataset=tag, r=r, **point))
            if (tag == "j2_0.05" and point["status"] != CAP and reference
                    and point["xDW_nm"] > 400 > reference["xDW_nm"]):
                anomalies.append(dict(kind="right_well_retention", dataset=tag, r=r, **point,
                                      xDW_reference_nm={
                                          key: item["tiers"][key]["xDW_nm"]
                                          for key in ("j2_0.4", "j2_0.2")
                                      }))
    assert [(entry["r"], entry["kind"]) for entry in anomalies] == [
        (1.05, CAP), (1.05, "right_well_retention"), (1.10, CAP), (1.25, CAP)
    ]
    check_file = Path("series/dc_j2_0.2_j1_0.22.csv")
    verify_path = HERE / "verify_check" / check_file
    original_path = HERE / check_file
    baseline = read_csv(original_path, inputs)[-1]
    verify = read_csv(verify_path, inputs)[-1]
    check = dict(
        j2_ratio=.2, r=1.10, extra_pre_relax_ns=1., verification_rtol=1e-4,
        baseline_t_pre_ns=.2, verification_t_pre_ns=1.2, drive_elapsed_ns=23.8,
        reference=dict(path=str(original_path.relative_to(ROOT).as_posix()),
                       t_ns=float(baseline["t_ns"]), xDW_nm=float(baseline["xDW_nm"])),
        verification=dict(path=str(verify_path.relative_to(ROOT).as_posix()),
                          t_ns=float(verify["t_ns"]), xDW_nm=float(verify["xDW_nm"])),
        delta_x_nm=float(verify["xDW_nm"]) - float(baseline["xDW_nm"]),
        interpretation="Matched transient endpoints; both trajectories are still moving.",
    )
    assert round(check["delta_x_nm"], 3) == -.027
    filters = {
        "all_points": "All endpoint rows, including explicitly flagged capped observations",
        "active_mtj_window_nm_inclusive": MTJ,
        "operating_band_r_inclusive": BAND,
        "core_band_r_inclusive": CORE_BAND,
        "operating_band_datasets": ["j2_0.2", "Lsot40"],
        "converged_only": "A/B endpoints only",
        "inl": "Maximum absolute OLS residual; %FS uses max(y) - min(y) within each fitted subset",
        "r_grouping_decimals": 8,
    }
    report = dict(
        n_points=len(combined), dataset_summary_paths=summary_paths, filters=filters,
        convergence=CONVERGENCE, datasets=metrics, cross_j2_scaling=comparison,
        physical_anomalies=anomalies, verification_check=check,
        run_state=dict(path=state_path.relative_to(ROOT).as_posix(),
                       completed_points=len(state["completed_points"]), pending=0,
                       wave_status=state["wave_status"], selected_geometry=state["selected_geom"],
                       last_updated=state["last_updated"]),
    )
    tags = {30: "j2_0.2", 40: "Lsot40"}
    portrait_data = {length: trajectories(groups, tags[length], rs, inputs)
                     for length, rs in PORTRAIT_RATIOS.items()}
    transit_data = {length: trajectories(groups, tag, TRANSIENT_RATIOS, inputs)
                    for length, tag in tags.items()}
    transit_fits = first_transits({r: transit_data[30][r] for r in (1.50, 2.0)})
    report["route_b_first_passage_fits"] = transit_fits
    dump(HERE / "phase1a_full_report.json", report)

    def trace_inputs(data):
        return [series_path(tags[length], row).relative_to(ROOT).as_posix()
                for length, traces in data.items() for row, _ in traces.values()]

    figs = {}

    def save(name, fig, paths, settings, fits=None, reference_sources=()):
        filename = f"{name}.png"
        fig.savefig(PLOTS / filename, dpi=DPI)
        figs[filename] = dict(
            width_px=round(fig.get_figwidth() * DPI), height_px=round(fig.get_figheight() * DPI),
            dpi=DPI, inputs_csv={path: inputs[path] for path in paths},
            reference_sources=list(reference_sources), filters=settings,
            convergence_and_markers=CONVERGENCE, fit_metrics=fits or {},
        )
        plt.close(fig)

    tier_paths = [summary_paths[tag] for tag in TIERS]
    save("fig1_window_and_potential", geometry_windows(), [],
         dict(sot_centers_nm=[380, 420], sot_lengths_nm=[30, 40], mtj_center_nm=400,
              mtj_length_nm=30, window_half_smoothing_nm=4, schematic_dw_width_nm=8,
              model="Negative convolution of summed equal-strength SOT windows with normalized sech^2 DW kernel; qualitative proxy"),
         reference_sources=("scripts/archive/AddLocalSot2.java", "scripts/archive/AddMtjIntegral.java"))
    eq_fig, eq_fits = equilibrium(groups)
    save("fig2_multi_j2_equilibrium_and_linearity", eq_fig, tier_paths,
         dict(dataset_filter="30 nm only", inset_r=[.90, 1.15], fit="all points, OLS vs r"), eq_fits)
    save("fig3_phase_portrait_v_vs_x", phase_portrait(portrait_data),
         [summary_paths[tag] for tag in tags.values()] + trace_inputs(portrait_data),
         dict(r_by_sot_length_nm=PORTRAIT_RATIOS, time="from SOT1 onset"))
    save("fig4_critical_slowing_down_tsettle", critical_slowing(groups, check),
         tier_paths + [summary_paths["Lsot40"], check["reference"]["path"], check["verification"]["path"]],
         dict(timing=CONVERGENCE["cap_time_plot"], highlight_r=[1., 1.10], verification=check))
    save("fig5_transient_linear_window", transient(transit_data),
         [summary_paths[tag] for tag in tags.values()] + trace_inputs(transit_data),
         dict(r=TRANSIENT_RATIOS, window_nm=MTJ, post_onset_display_ns=[0, 30],
              source="Independent DC trajectories; in-window transit is the Route B pulse-timing reference",
              fit="First contiguous in-window segment, 30 nm and r=1.50/2.00; fits are reported without overlays"),
         transit_fits)
    geom_fig, geom_fits = geometry_comparison(groups)
    save("fig6_geometry_before_vs_after", geom_fig,
         [summary_paths[tag] for tag in (*tags.values(), "Lsot45", "Lsot50")],
         dict(j2_ratio=.2, plotted_fit_r_inclusive=BAND, supplementary_core_r_inclusive=CORE_BAND,
              scout_r=1.), geom_fits)
    manifest = dict(
        script_path=str(Path(__file__).resolve()), script_workspace_path=Path(__file__).relative_to(ROOT).as_posix(),
        timestamp_utc=datetime.now(timezone.utc).isoformat(), csv_path_base=str(ROOT),
        all_input_csvs=inputs, input_json=[report["run_state"]["path"]],
        global_filters=filters, figures=figs,
    )
    dump(PLOTS / "plot_manifest.json", manifest)


if __name__ == "__main__":
    main()
