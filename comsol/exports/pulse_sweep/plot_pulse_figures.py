# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "matplotlib"]
# ///
"""Build slides' pulse plots from the archived sweep and production exports."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent

BLUE, GREEN, ORANGE, PINK, PURPLE = "#0072B2", "#009E73", "#C56B00", "#CC3377", "#7559A6"
plt.rcParams.update({
    "font.size": 11, "axes.titlesize": 12.5, "axes.titleweight": "bold",
    "figure.titlesize": 15, "figure.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "axes.axisbelow": True, "grid.alpha": .20, "legend.frameon": False,
    "figure.facecolor": "white", "savefig.facecolor": "white",
})


def read_series(path):
    return np.genfromtxt(path, names=True, delimiter=",", encoding="utf-8-sig")


def sweep(tp, gap, cycles):
    return read_series(HERE / "sweeps" / f"sweep_Tp{tp}_Tgap{gap}_N{cycles}.csv")


def save(fig, name):
    fig.savefig(HERE / "plots" / (name + ".png"), dpi=300)
    plt.close(fig)


def timing_figure():
    with (HERE / "summary.csv").open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert [int(r["N_cyc"]) for r in rows] == [3] * 9 + [10]
    cases = np.arange(1, 11)
    colors = [
        GREEN if (float(r["Tp_ns"]), float(r["Tgap_ns"])) == (1.35, .05)
        else PINK if r["verdict"] == "FAIL" else BLUE for r in rows
    ]
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(17, 5.7), layout="constrained")
    fig.suptitle("Pulse timing sweep | 357.1 MHz at the selected timing")
    for ax in (a, b):
        ax.set_xticks(cases, [f'{float(r["Tp_ns"]):g} / {float(r["Tgap_ns"]):g}\nN={r["N_cyc"]}'
                              for r in rows], rotation=50, ha="right", fontsize=9)
        ax.set_xlabel("Pulse width / gap (ns), cycle count N")
        ax.grid(axis="x", visible=False)
    a.bar(cases, [float(r["max_abs_v_off_ms"]) for r in rows], color=colors)
    a.axhline(5, color=".3", ls="--", label="c1 limit: 5.0")
    a.set(title="(a) Turn-off speed across cases", ylabel="Peak |turn-off speed| (m/s)", ylim=(0, 7.7))
    a.legend(loc="upper right")
    for x, label, color in [(1.5, "FAIL", PINK), (5.5, "PASS", BLUE), (9.5, "Selected", GREEN)]:
        a.text(x, .22, label, ha="center", color="white",
               bbox=dict(facecolor=color, edgecolor="white", pad=2), fontsize=9)

    for key, marker, label, threshold, color, style in [
        ("max_pos_err_nm", "o", "Target error", 3, ORANGE, "--"),
        ("spread_x_nm", "s", "Repeat spread", 1.5, PURPLE, ":"),
    ]:
        vals = [float(r[key]) for r in rows]
        b.plot(cases, vals, marker=marker, color=color, label=label)
        b.scatter(cases[-2:], vals[-2:], marker=marker, color=GREEN, zorder=4, s=60)
        b.axhline(threshold, color=color, ls=style)
    b.text(10.3, 3.02, "c2", color=ORANGE, ha="right")
    b.text(10.3, 1.52, "c4", color=PURPLE, ha="right")
    b.set(title="(b) Position accuracy and repeatability", ylabel="Distance (nm)", ylim=(0, 3.7))
    b.legend(loc="upper left", ncol=2, fontsize=10)

    selected_peak = float(rows[-2]["max_abs_v_off_ms"])
    for tp, gap, stop, color, tag, label_pos, peak_note in [
        ("1.2", "0.6", 2.8, PINK, "FAIL", (.28, .95), ""),
        ("1.35", "0.05", 2.4, GREEN, "Selected", (.68, .95), f"\nN=3 peak: {selected_peak:.2f} m/s"),
    ]:
        series = sweep(tp, gap, 3)
        t, v = series["t_ns"], series["vDW_ms"]
        off = 1 + float(tp)
        keep = (t >= 1) & (t <= stop + 1e-9)
        speed = v[np.flatnonzero(np.isclose(t, off)).item()]
        c.plot(t[keep], v[keep], color=color, label=f"{tag}: {tp} / {gap} ns")
        c.axvline(off, color=color, ls=":", alpha=.7)
        c.scatter(off, speed, color=color, zorder=4)
        c.annotate(f"SOT1 off: {off:.2f} ns\n{speed:.2f} m/s{peak_note}", (off, speed),
                   xytext=label_pos, textcoords="axes fraction", va="top", color=color,
                   arrowprops=dict(arrowstyle="-", color=color), fontsize=10)
    c.axhline(0, color=".55", lw=.8)
    c.set(title="(c) Cycle 1 near SOT1 turn-off", xlabel="Time (ns)", ylabel="DW velocity (m/s)",
          xlim=(.98, 2.85), ylim=(-93, 40))
    c.legend(loc="lower right", fontsize=10)
    save(fig, "pulse_fig1_timing_sweep_criteria")


def production_figure():
    final = read_series(HERE / "final" / "final_Tp1.35_Tgap0.05_N10.csv")
    comparison = sweep("1.35", "0.05", 10)
    t = final["t_ns"]
    assert len(t) == 581 and np.array_equal(t, comparison["t_ns"])
    np.testing.assert_allclose(t, np.arange(581) * .05, rtol=0, atol=1e-12)
    x, v, mz, fp, resistance = (final[k] for k in
                                ("xDW_nm", "vDW_ms", "mzAvg_mtj", "fP_mtj", "Rnorm_mtj"))
    cycles = 20 + 56 * np.arange(10)[:, None] + np.arange(57)
    off = cycles[:, [27, 55]]
    ends = cycles[:, [28, 56]]
    peak_v = np.max(np.abs(v[off]))
    error = np.max(np.abs(x[ends] - [380, 420]))
    spread_x = np.ptp(x[ends], axis=0).max()
    spread_mz = np.ptp(mz[ends], axis=0).max()
    worst = (mz[ends[:, 0]].max(), mz[ends[:, 1]].min())
    assert peak_v < 5 and error <= 3 and worst[0] <= -.65 and worst[1] >= .65
    assert spread_x < 1.5 and spread_mz < .03
    fp_min, fp_max = fp.min(), fp.max()
    tmr = (fp_max - fp_min) * 1.5 / (1 + 1.5 * fp_min)
    conductance = 1 / resistance
    gdev = (fp - fp_min) / (fp_max - fp_min)
    rdev = (resistance / resistance.min() - 1) / tmr
    np.testing.assert_allclose(rdev, final["rdev_mtj"], atol=1e-9)
    print(f"Production: {len(t)} frames, {t[0]:g}..{t[-1]:g} ns")
    print(f"fPmin={fp_min:.9f}, fPmax={fp_max:.9f}, TMRsw={tmr:.8%}")
    print(f"peak_v_off={peak_v:.8f}, maxPosErr={error:.8f}, spreadX={spread_x:.8f}, "
          f"spreadMz={spread_mz:.8f}, worst_mz={worst}")
    print(f"Gnorm range [{conductance.min():.9f}, {conductance.max():.9f}]")
    print(f"DW x range [{x.min():.9f}, {x.max():.9f}], v range [{v.min():.9f}, {v.max():.9f}]")
    print(f"Sweep max |cant| at gap ends={np.abs(comparison['cant_dw'][ends]).max():.8g}; "
          f"max final/sweep differences: x={np.max(np.abs(x-comparison['xDW_nm'])):.8g} nm, "
          f"v={np.max(np.abs(v-comparison['vDW_ms'])):.8g} m/s")
    print(f"Cycle 10 minus cycle 1 gap-end mz: {mz[ends[-1]] - mz[ends[0]]}")

    fig = plt.figure(figsize=(15.6, 8.4), layout="constrained")
    fig.suptitle("357.1 MHz operation | Production model passes all 10 cycles")
    left, right = fig.subfigures(1, 2, width_ratios=(1.45, 1), wspace=.07)
    a, b, c = left.subplots(3, 1, sharex=True)
    d, e = right.subplots(2, 1, sharex=True)
    a.axhspan(385, 415, color=".88", label="Active MTJ window")
    for target in (380, 420):
        a.axhline(target, color=".35", lw=.9, ls="--")
    for key, color, label in [("p_sot1", BLUE, "SOT1 active"), ("p_sot2", ORANGE, "SOT2 active")]:
        edge = np.flatnonzero(np.diff(np.r_[False, comparison[key] > 0, False]))
        for start, stop in edge.reshape(-1, 2):
            for ax in (a, b):
                ax.axvspan(t[start] - .025, t[stop-1] + .025, color=color, alpha=.12,
                           lw=0, label=label if start == edge[0] else None)
    a.plot(t, x, color=BLUE, lw=1.35)
    a.set(title="(a) Position and active MTJ window", ylabel="DW position (nm)", ylim=(369, 445))
    a.set_yticks([380, 400, 420])
    a.legend(loc="upper center", ncol=3, fontsize=10)
    b.plot(t, v, color=BLUE, lw=1.15)
    b.scatter(t[off], v[off], s=10, color=PINK, zorder=4)
    b.set(title=f"(b) Peak turn-off speed = {peak_v:.2f} m/s < 5.0 m/s",
          ylabel="DW velocity (m/s)")
    twin = c.twinx()
    g_line, = c.plot(t, conductance, color=GREEN, label="Conductance")
    r_line, = twin.plot(t, resistance, color=PURPLE, label="Resistance")
    twin.grid(False)
    twin.spines["right"].set_visible(True)
    c.set(title=f"(c) MTJ readout | Switching TMR = {tmr:.2%}", xlabel="Time (ns)",
          ylabel=r"$G/G_\mathrm{P}$", xlim=(0, 29), ylim=(.40, 1.12))
    twin.set(ylabel=r"$R/R_\mathrm{P}$", ylim=(.95, 2.50))
    c.yaxis.label.set_color(GREEN)
    twin.yaxis.label.set_color(PURPLE)
    c.legend(handles=[g_line, r_line], loc="upper center", ncol=2, fontsize=10)

    phase = np.arange(57) * .05
    for ax, values, color, label in [(d, x, BLUE, "Position"), (e, gdev, GREEN, "Conductance state"),
                                      (e, rdev, PURPLE, "Resistance state")]:
        block = values[cycles]
        ax.plot(phase, block.T, color=color, alpha=.20, lw=.85)
        ax.fill_between(phase, block.min(axis=0), block.max(axis=0), color=color, alpha=.16)
        ax.plot(phase, block.mean(axis=0), color=color, lw=1.65, label=label)
    d.set(title="(d) Position overlap across 10 cycles", ylabel="DW position (nm)", ylim=(374, 433))
    d.text(.5, .96, f"Gap-end spread: {spread_x:.2f} nm  |  Max error: {error:.2f} nm",
           transform=d.transAxes, va="top", ha="center", fontsize=10)
    e.set(title=f"(e) Readout overlap | Gap-end $m_z$ spread = {spread_mz:.4f}",
          xlabel="Cycle phase (ns)", ylabel="Device state", xlim=(0, 2.8), ylim=(-.05, 1.22))
    e.legend(loc="upper center", ncol=2, fontsize=10)
    save(fig, "pulse_fig2_10cyc_highspeed_verification")


if __name__ == "__main__":
    (HERE / "plots").mkdir(exist_ok=True)
    timing_figure()
    production_figure()
