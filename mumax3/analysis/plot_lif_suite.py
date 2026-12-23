"""Plot and compare Scheme B MuMax3 runs using their companion scripts."""

import argparse
import csv
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import imageio_ffmpeg
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FFMpegWriter

from readout import fit_pullback_metrics, mtj_readout, x_dw_grad_weighted


CONFIG = Path(__file__).resolve().parents[1] / "config/baseline_params.json"
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
MTJ_LABEL = r"$\langle m_{1z}\rangle_{\mathrm{MTJ}}$"
DW_LABEL = r"$x_{\mathrm{DW}}$ (nm)"
VELOCITY_LABEL = r"$v_{\mathrm{DW}}$ (m/s)"
MTJ_COLOR = "#a02d40"
VELOCITY_COLOR = "#285e92"


def parse_mx3(path):
    source = re.sub(r"//[^\n]*", "", path.read_text(encoding="utf-8-sig"))

    def groups(pattern):
        match = re.search(pattern, source)
        if match is None:
            raise ValueError(f"{path}: missing {pattern}")
        return match.groups()

    def scalar(name):
        return float(groups(rf"\b{name}\s*:?=\s*({NUMBER})")[0])

    params = {key: scalar(key) for key in ("je_left", "je_right")}
    for key in ("tr", "tf", "Tp", "t0_left", "t_off_left", "T_left"):
        params[key] = scalar(key) * 1e9
    nx, ny = int(scalar("Nx")), int(scalar("Ny"))
    cx, cy = scalar("cx") * 1e9, scalar("cy") * 1e9
    params.update(nx=nx, ny=ny, cx=cx, length=nx * cx, width=ny * cy)
    params["sot"] = [
        tuple(float(x) * 1e9 + params["length"] / 2 for x in groups(
            rf"DefRegion\s*\(\s*{region}\s*,[^\n]*?XRange\s*\(\s*({NUMBER})\s*,\s*({NUMBER})"
        ))
        for region in (1, 2)
    ]
    ix0, ix1 = map(int, groups(r"m_MTJ_m1\s*:?=\s*Crop\s*\(\s*m\s*,\s*(\d+)\s*,\s*(\d+)"))
    params["mtj"] = (ix0 * cx, ix1 * cx)
    params["mtj_columns"] = (
        "m_mtj_m1z",
        f"m_xrange{ix0}-{ix1}_zrange1_z",
        f"m_xrange{ix0}-{ix1}_yrange0-{ny}_zrange1-2z",
    )
    return params


def load_table(path, params):
    with path.open(encoding="utf-8-sig") as stream:
        header = stream.readline().strip().lstrip("#").strip()
        names = [re.sub(r"\s*\([^)]*\)\s*$", "", name).lower() for name in header.split("\t")]
        data = np.loadtxt(stream, ndmin=2)
    columns = dict(zip(names, data.T, strict=True))

    def column(*candidates):
        for name in candidates:
            if name in columns:
                return columns[name]
        raise ValueError(f"{path}: expected one of {candidates}. Found {names}")

    t_ns = column("t") * 1e9
    if t_ns.size < 2 or not np.isfinite(data).all() or np.any(np.diff(t_ns) <= 0):
        raise ValueError(f"{path}: expected finite data and strictly increasing times")
    mtj = column(*params["mtj_columns"])
    layer = column("m_zrange1_z", "m_zrange1-2z", "m_layer1z", f"m_xrange0-{params['nx']}_yrange0-{params['ny']}_zrange1-2z")
    return t_ns, mtj, layer


def load_ovf2(path):
    """Read the rectangular OVF 2.0 data block and simulation time."""
    meta = {}
    with path.open("rb") as stream:
        if stream.readline().strip() != b"# OOMMF OVF 2.0":
            raise ValueError(f"{path}: expected OVF 2.0")
        for line in stream:
            key, _, value = line.decode("ascii", errors="replace").strip().lstrip("# ").partition(":")
            if key == "Begin" and value.strip().startswith("Data "):
                mode = value.strip()[5:].lower()
                break
            if key == "Desc":
                match = re.search(rf"Total simulation time\s*:\s*({NUMBER})", value, re.I)
                if match:
                    meta["time"] = float(match[1])
            else:
                meta[key.lower()] = value.strip()
        else:
            raise ValueError(f"{path}: missing OVF data block")
        shape = tuple(int(meta[key]) for key in ("znodes", "ynodes", "xnodes", "valuedim"))
        count = int(np.prod(shape))
        if mode in ("binary 4", "binary 8"):
            dtype, magic = ("<f4", 1234567.0) if mode == "binary 4" else ("<f8", 123456789012345.0)
            if np.fromfile(stream, dtype=dtype, count=1).tolist() != [magic]:
                raise ValueError(f"{path}: invalid OVF binary check value")
            values = np.fromfile(stream, dtype=dtype, count=count)
        elif mode == "text":
            lines = []
            for line in stream:
                if line.startswith(b"# End: Data"):
                    break
                if not line.startswith(b"#"):
                    lines.append(line)
            values = np.fromstring(b" ".join(lines), sep=" ")
        else:
            raise ValueError(f"{path}: unsupported OVF mode {mode}")
    return values.reshape(shape), float(meta["time"]) * 1e9


def left_pulse(t_ns, p):
    start, stop = p["t0_left"], p["t_off_left"]
    # OVF timestamps accumulate integration roundoff at pulse boundaries.
    t_ns = np.round(t_ns, 9)
    phase = np.round((t_ns - start) % p["T_left"], 9)
    envelope = np.clip(np.minimum(phase / p["tr"], (p["Tp"] - phase) / p["tf"]), 0, 1)
    return np.where((t_ns >= start) & (t_ns < stop), envelope, 0)


def effective_potential(x_nm, amplitude, p, config):
    """Evaluate the Thiele generalized effective potential in meV."""
    hbar, charge = 1.054571817e-34, 1.602176634e-19
    ms = config["material_llg"]["Ms_A_per_m"]
    spin_hall = config["local_sot"]["thSH"]
    thickness = config["local_sot"]["d_sot_nm"] * 1e-9
    delta = config["initial_dw"]["delta_nm"] * 1e-9
    width = p["width"] * 1e-9
    x = np.asarray(x_nm) * 1e-9
    well = 0.0
    for current, (a, b) in zip((amplitude * p["je_left"], p["je_right"]), p["sot"]):
        field = hbar * spin_hall * current / (2 * charge * ms * thickness)
        left = np.arctan(np.exp(np.clip((x - a * 1e-9) / delta, -50, 50)))
        right = np.arctan(np.exp(np.clip((x - b * 1e-9) / delta, -50, 50)))
        well += field * 2 * delta * (left - right)
    return -(ms * width * thickness * well) / charge * 1e3


@dataclass
class Run:
    params: dict
    t_ns: np.ndarray
    mtj: np.ndarray
    layer: np.ndarray
    gdev: np.ndarray
    x_table: np.ndarray
    v_table: np.ndarray
    x_grid: np.ndarray
    ovf_t: np.ndarray
    ovf_x: np.ndarray
    top: np.ndarray


def load_run(directory, mx3, config):
    p = parse_mx3(mx3)
    t_ns, mtj, layer = load_table(directory / "table.txt", p)
    x_table = 0.5 * p["length"] * (1.0 + layer)
    x_grid = (np.arange(p["nx"]) + 0.5) * p["cx"]
    frames = []
    for path in directory.glob("m*.ovf"):
        # SaveAs writes a named initialization file alongside numbered snapshots.
        if re.fullmatch(r"m\d+\.ovf", path.name):
            values, time = load_ovf2(path)
            frames.append((time, values[1]))
    frames.sort(key=lambda frame: frame[0])
    ovf_t = np.array([time for time, _ in frames])
    top = np.array([frame for _, frame in frames]).reshape(-1, p["ny"], p["nx"], 3)
    if not np.isfinite(ovf_t).all() or np.any(np.diff(ovf_t) <= 0):
        raise ValueError(f"{directory}: expected finite, unique OVF times")
    ovf_x = np.array([x_dw_grad_weighted(x_grid, profile) for profile in top[..., 2].mean(axis=1)])
    return Run(p, t_ns, mtj, layer, mtj_readout(mtj, config["mtj_readout"])["gdev"],
               x_table, np.gradient(x_table, t_ns), x_grid, ovf_t, ovf_x, top)


def metrics(run):
    off_ns = run.params["t_off_left"]
    leak = run.t_ns >= off_ns - 1e-6
    result = {
        "table_samples": run.t_ns.size,
        "ovf_frames": run.ovf_t.size,
        "xDW_initial_nm": float(run.x_table[0]),
        "xDW_final_nm": float(run.x_table[-1]),
        "peak_abs_vDW_ms": float(np.max(np.abs(run.v_table))),
        "m1z_MTJ_final": float(run.mtj[-1]),
        "g_dev_final": float(run.gdev[-1]),
    }
    if np.any(leak):
        elapsed = np.maximum(run.t_ns[leak] - off_ns, 0)
        result.update(fit_pullback_metrics(elapsed.tolist(), run.x_table[leak].tolist()))
    return result


def pulse_shading(axis, p):
    start, stop, period = p["t0_left"], p["t_off_left"], p["T_left"]
    for onset in np.arange(start, stop - 1e-9, period):
        axis.axvspan(onset, min(onset + p["Tp"], stop), color="#dd8792", alpha=0.20, lw=0)
    axis.axvline(stop, color="#555555", ls=":", lw=1, label=f"Left drive ends at {stop:g} ns")


def geometry(axis, p, *, horizontal=False, sot=True):
    span = axis.axhspan if horizontal else axis.axvspan
    line = axis.axhline if horizontal else axis.axvline
    if sot:
        for index, (bounds, color) in enumerate(zip(p["sot"], ("#b94a59", "#357eb3")), start=1):
            span(*bounds, color=color, alpha=0.17, label=f"SOT{index}")
    a, b = p["mtj"]
    line(a, color="#168353", ls=":", lw=1.2, label="MTJ")
    line(b, color="#168353", ls=":", lw=1.2)


def save_figure(fig, stem):
    fig.savefig(f"{stem}.png", dpi=300)
    fig.savefig(f"{stem}.pdf")
    plt.close(fig)


def static_plot(run, stem, title):
    fig, (readout, wall, velocity) = plt.subplots(
        3, 1, sharex=True, figsize=(10, 8), layout="constrained",
        gridspec_kw={"height_ratios": [1, 1.5, 1]},
    )
    fig.suptitle(title)
    for axis in (readout, velocity):
        pulse_shading(axis, run.params)
    conductance = readout.twinx()
    readout.plot(run.t_ns, run.mtj, color=MTJ_COLOR)
    conductance.plot(run.t_ns, run.gdev, color=VELOCITY_COLOR)
    readout.set_ylabel(MTJ_LABEL, color=MTJ_COLOR)
    conductance.set_ylabel(r"$g_{\mathrm{dev}}$", color=VELOCITY_COLOR)
    readout.legend(loc="upper right")
    if run.ovf_t.size:
        image = wall.pcolormesh(run.ovf_t, run.x_grid, run.top[..., 2].mean(axis=1).T,
                                shading="nearest", cmap="coolwarm", vmin=-1, vmax=1, rasterized=True)
        fig.colorbar(image, ax=[readout, wall, velocity], shrink=0.65, label=r"$m_{1z}(x,t)$")
        wall.plot(run.ovf_t, run.ovf_x, "k.", ms=2, label="OVF gradient-weighted")
    geometry(wall, run.params, horizontal=True)
    wall.plot(run.t_ns, run.x_table, color="#222222", ls="--", lw=1, label="Table position")
    wall.set(ylabel=DW_LABEL, ylim=(300, 520))
    wall.legend(loc="upper center", ncols=5, fontsize=8)
    velocity.axhline(0, color="#666666", lw=0.8)
    velocity.plot(run.t_ns, run.v_table, color=VELOCITY_COLOR, lw=1)
    velocity.set(xlabel="Time (ns)", ylabel=VELOCITY_LABEL, xlim=(0, 16))
    save_figure(fig, stem)


def overview_frames(times):
    ps = np.rint(times * 1000).astype(int)
    early, pulse = times <= 1.001, (times > 1.001) & (times <= 8.001)
    selected = (early & (ps % 100 == 0)) | (pulse & (ps % 50 == 0))
    selected |= (times > 8.001) & ((ps - 8000) % 200 == 0)
    return np.flatnonzero(selected), np.where(early, "2x", np.where(pulse, "1x Pulse Slow", "4x Leak Fast"))


def _fmt_sci_shared(value, exponent):
    mantissa = f"{value / (10 ** exponent):.2f}".rstrip("0").rstrip(".")
    if mantissa == "-0":
        mantissa = "0"
    return rf"{mantissa} \times 10^{{{exponent}}}" if exponent != 0 else mantissa


def animate(run, config, indexes, tags, path, fps, ffmpeg, title, *, slow=False, well_style="classic"):
    p = run.params
    x = run.x_grid
    baseline = effective_potential(x, 0, p, config)
    amplitudes = left_pulse(run.ovf_t, p)
    fig = plt.figure(figsize=(10, 9), dpi=120, layout="constrained")
    grid = fig.add_gridspec(4, 2, height_ratios=[0.55, 1, 1.1, 1.1], width_ratios=[1, 0.018])
    strip = fig.add_subplot(grid[0, 0])
    profile = fig.add_subplot(grid[1, 0], sharex=strip)
    well = fig.add_subplot(grid[2, 0], sharex=strip)
    history = fig.add_subplot(grid[3, 0])
    badge = fig.suptitle("")

    image = strip.imshow(run.top[indexes[0], ..., 2], origin="lower", aspect="auto",
                         extent=(0, p["length"], 0, p["width"]), cmap="coolwarm", vmin=-1, vmax=1)
    fig.colorbar(image, cax=fig.add_subplot(grid[0, 1]), label=r"$m_{1z}$")
    strip.set_ylabel("y (nm)")
    geometry(strip, p, sot=False)
    geometry(profile, p)
    mz, = profile.plot(x, np.zeros_like(x), color=MTJ_COLOR, label=r"$m_{1z}$")
    mx, = profile.plot(x, np.zeros_like(x), color=VELOCITY_COLOR, label=r"$m_{1x}$")
    profile.set(ylabel="Magnetization", ylim=(-1.1, 1.1))
    profile.legend(loc="upper right", ncols=5, fontsize=8)
    breathing = well_style in ("breathe-fade", "breathe-persist")
    soft = breathing or well_style in ("soft", "soft-envelope", "soft-eased", "avg-band")
    if soft:
        full_well = effective_potential(x, 1.0, p, config)
        well.fill_between(x, baseline, 0, color="#5a5a5a", alpha=0.14, lw=0, zorder=1)
        well.plot(x, baseline, color="#444444", ls="--", lw=1.3, label="Right bias only", zorder=3)
        if breathing or well_style in ("soft-envelope", "soft-eased", "avg-band"):
            well.plot(x, full_well, color="#7765ac", ls=":", lw=1.1,
                      alpha=0.30 if breathing else 0.45 if well_style == "soft-envelope" else 0.35,
                      label="Left ON envelope", zorder=2.5)
        if breathing:
            wells, = well.plot(x, full_well, color="#4b3b87", lw=1.4, alpha=0.45,
                               label="Left pulse (breathing)", zorder=4)
        elif well_style == "soft-eased":
            wells, = well.plot(x, baseline, color="#4b3b87", lw=1.3, alpha=0.35,
                               label="Current well (eased)", zorder=4)
            fill_alpha = 0.05
            vis_amps = np.zeros_like(amplitudes)
            v = 0.0
            for idx in indexes:
                a = float(amplitudes[idx])
                if a >= v:
                    v = 0.85 * a + 0.15 * v
                else:
                    decay = 0.55 if run.ovf_t[idx] < p["t_off_left"] else 0.40
                    v *= decay
                    if v < 0.03:
                        v = 0.0
                vis_amps[idx] = v
        elif well_style == "avg-band":
            duty = max(0.0, (p["Tp"] - 0.5 * (p["tr"] + p["tf"])) / p["T_left"])
            avg_well = effective_potential(x, duty, p, config)
            wells, = well.plot(x, baseline, color="#4b3b87", lw=1.5, alpha=0.80,
                               label="Cycle-avg well", zorder=4)
        else:
            wells, = well.plot(x, baseline, color="#4b3b87", lw=1.4, alpha=0.45,
                               label="Current well", zorder=4)
            fill_alpha = 0.08 if well_style == "soft-envelope" else 0.10
        shared_exp = int(np.floor(np.log10(max(abs(p["je_left"]), abs(p["je_right"]), 1e-30))))
        well.text(
            0.018, 0.08,
            rf"$J_{{e,\mathrm{{L}}}} = {_fmt_sci_shared(p['je_left'], shared_exp)}\ \mathrm{{A/m^2}}$",
            transform=well.transAxes, fontsize=8.5, ha="left", va="bottom", color="#8b2e3d",
        )
        well.text(
            0.982, 0.72,
            rf"$J_{{e,\mathrm{{R}}}} = {_fmt_sci_shared(p['je_right'], shared_exp)}\ \mathrm{{A/m^2}}$",
            transform=well.transAxes, fontsize=8.5, ha="right", va="top", color="#265c85",
        )
    else:
        wells, = well.plot(x, baseline, color="#4b3b87", label="Current well")
        well.plot(x, baseline, color="#5a5a5a", ls="--", label="Right bias only")
    ball, = well.plot([], [], "o", color="#191919", ms=6, label="Domain wall")
    if soft:
        ball.set_zorder(5)
    well.set(xlabel="Position x (nm)", ylabel=r"$U_{\mathrm{eff}}$ (meV)",
             xlim=(300, 520), ylim=(-45, 5))
    well.legend(loc="lower right", fontsize=7.5 if soft else 8)
    for axis in (strip, profile):
        axis.tick_params(labelbottom=False)
    wall_lines = [axis.axvline(0, color="black", ls="--", lw=1) for axis in (strip, profile, well)]
    pulse_shading(history, p)
    history.plot(run.t_ns, run.mtj, color=MTJ_COLOR)
    velocity = history.twinx()
    velocity.plot(run.t_ns, run.v_table, color=VELOCITY_COLOR, lw=0.85)
    history.set(xlabel="Time (ns)", xlim=(0.9, 8.1) if slow else (0, 16))
    history.set_ylabel(MTJ_LABEL, color=MTJ_COLOR)
    velocity.set_ylabel(VELOCITY_LABEL, color=VELOCITY_COLOR)
    cursor = history.axvline(0, color="black", lw=1)

    with matplotlib.rc_context({"animation.ffmpeg_path": ffmpeg}):
        writer = FFMpegWriter(fps=fps, codec="libx264", extra_args=["-pix_fmt", "yuv420p"])
        try:
            with writer.saving(fig, str(path), dpi=120):
                fill = None
                for i in indexes:
                    time, wall_x, amp = run.ovf_t[i], run.ovf_x[i], amplitudes[i]
                    image.set_data(run.top[i, ..., 2])
                    mz.set_ydata(run.top[i, ..., 2].mean(axis=0))
                    mx.set_ydata(run.top[i, ..., 0].mean(axis=0))
                    if fill is not None:
                        fill.remove()
                    if breathing:
                        base_fill, peak_fill = 0.035, 0.14
                        base_line, peak_line = 0.20, 0.55
                        mid_fill, mid_line = 0.5 * (base_fill + peak_fill), 0.5 * (base_line + peak_line)
                        if time < p["t0_left"] - 1e-9:
                            fill_a, line_a = (0.0, 0.0) if well_style == "breathe-fade" else (base_fill, base_line)
                        elif time < p["t_off_left"] - 1e-9:
                            phase = (time - p["t0_left"]) % p["T_left"]
                            breath = 0.5 * (1.0 + np.cos(2.0 * np.pi * (phase - 0.5 * p["Tp"]) / p["T_left"]))
                            fill_a = base_fill + (peak_fill - base_fill) * breath
                            line_a = base_line + (peak_line - base_line) * breath
                        elif well_style == "breathe-fade":
                            fade = float(np.clip(1.0 - (time - p["t_off_left"]) / 0.8, 0.0, 1.0))
                            fill_a, line_a = mid_fill * fade, mid_line * fade
                        else:
                            settle = float(np.clip(1.0 - (time - p["t_off_left"]) / 0.6, 0.0, 1.0))
                            fill_a = base_fill + (mid_fill - base_fill) * settle
                            line_a = base_line + (mid_line - base_line) * settle
                        wells.set_alpha(line_a)
                        fill = well.fill_between(x, full_well, baseline, color="#7765ac",
                                                 alpha=fill_a, lw=0, zorder=2) if fill_a > 1e-4 else None
                        disp_amp = 0.0
                    elif well_style == "avg-band":
                        in_train = (time >= p["t0_left"] - 1e-9) and (time < p["t_off_left"] - 1e-9)
                        wells.set_ydata(avg_well if in_train else baseline)
                        disp_amp = duty if in_train else 0.0
                        fill = well.fill_between(x, full_well, baseline, color="#7765ac",
                                                 alpha=0.055, lw=0, zorder=2) if in_train else None
                    else:
                        disp_amp = vis_amps[i] if well_style == "soft-eased" else amp
                        current = effective_potential(x, disp_amp, p, config)
                        wells.set_ydata(current)
                        if soft:
                            fill = well.fill_between(x, current, baseline, color="#7765ac",
                                                     alpha=fill_alpha, lw=0, zorder=2)
                        else:
                            fill = well.fill_between(x, current, 0, color="#7765ac", alpha=0.22)
                    ball.set_data([wall_x], [effective_potential(wall_x, disp_amp, p, config)])
                    for line in wall_lines:
                        line.set_xdata([wall_x, wall_x])
                    cursor.set_xdata([time, time])
                    speed = np.interp(time, run.t_ns, run.v_table)
                    state = "ON" if amp > 0 else "OFF"
                    badge.set_text(f"{title}\nt = {time:.3f} ns  |  {tags[i]}  |  "
                                   f"x_DW = {wall_x:.2f} nm  |  v_DW = {speed:.2f} m/s  |  Left wSOT1: {state}")
                    writer.grab_frame()
        finally:
            plt.close(fig)


def overview_gif(ffmpeg, mp4, gif):
    filters = "fps=12,scale=960:-1:flags=lanczos"
    with TemporaryDirectory() as directory:
        palette = Path(directory) / "palette.png"
        command = [ffmpeg, "-y", "-loglevel", "error", "-i", str(mp4)]
        subprocess.run([*command, "-vf", f"{filters},palettegen", "-frames:v", "1", str(palette)], check=True)
        subprocess.run([*command, "-i", str(palette), "-lavfi", f"{filters}[x];[x][1:v]paletteuse",
                        str(gif)], check=True)


def single(args, config):
    run = load_run(args.run_dir, args.mx3, config)
    if not run.ovf_t.size:
        raise ValueError(f"{args.run_dir}: numbered OVF frames are required for the animation suite")
    stem = args.run_dir / args.prefix
    title = f"SAF DW-MTJ LIF · {args.title_tag}" if args.title_tag else "SAF DW-MTJ LIF"
    if not args.anim_only:
        ovf_positions = np.full_like(run.t_ns, np.nan)
        _, table_rows, frame_rows = np.intersect1d(
            run.t_ns.round(6), run.ovf_t.round(6), return_indices=True,
        )
        ovf_positions[table_rows] = run.ovf_x[frame_rows]
        np.savetxt(f"{stem}_summary.csv",
                   np.column_stack((run.t_ns, run.mtj, run.layer, run.gdev, run.x_table, run.v_table, ovf_positions)),
                   header="t_ns,m1z_MTJ,m1z_all,g_dev,xDW_table_nm,vDW_table_ms,xDW_ovf_grad_nm",
                   delimiter=",", comments="")
        Path(f"{stem}_metrics.json").write_text(json.dumps(metrics(run), indent=2) + "\n", encoding="utf-8")
        static_plot(run, f"{stem}_3panel_static", title)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    overview = Path(f"{stem}_anim_0-16ns_overview_varfps{args.overview_suffix}.mp4")
    indexes, tags = overview_frames(run.ovf_t)
    if not indexes.size:
        raise ValueError("No OVF timestamps match the overview sampling cadence")
    animate(run, config, indexes, tags, overview, args.fps, ffmpeg, title, well_style=args.well_style)
    overview_gif(ffmpeg, overview, overview.with_suffix(".gif"))
    if not args.anim_only and not args.skip_slow_anim:
        pulse = np.flatnonzero((run.ovf_t >= 1.0 - 1e-6) & (run.ovf_t <= 8.0 + 1e-6))
        if not pulse.size:
            raise ValueError("No OVF frames in the 1–8 ns pulse window")
        animate(run, config, pulse, ["Pulse 10 ps/frame Slow"] * run.ovf_t.size,
                Path(f"{stem}_anim_1-8ns_pulse_10ps_slow.mp4"), args.fps, ffmpeg, title,
                slow=True, well_style=args.well_style)


def compare(args, config):
    runs = [
        (args.label_a, load_run(args.run_a, args.mx3_a, config)),
        (args.label_b, load_run(args.run_b, args.mx3_b, config)),
    ]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    stem = args.out_dir / "cmp_gap10nm_vs_gap12nm"
    fig, (mtj, wall, velocity) = plt.subplots(3, 1, sharex=True, figsize=(10, 7.5), layout="constrained")
    fig.suptitle("SAF DW-MTJ gap comparison")
    rows = []
    for (label, run), color in zip(runs, (MTJ_COLOR, VELOCITY_COLOR)):
        mtj.plot(run.t_ns, run.mtj, label=label, color=color)
        wall.plot(run.t_ns, run.x_table, label=f"{label} table", color=color)
        if run.ovf_t.size:
            wall.plot(run.ovf_t, run.ovf_x, ".", ms=2, label=f"{label} OVF", color=color)
        velocity.plot(run.t_ns, run.v_table, color=color)
        rows.append({"label": label, **metrics(run)})
    mtj.set_ylabel(MTJ_LABEL)
    wall.set_ylabel(DW_LABEL)
    velocity.set(xlabel="Time (ns)", ylabel=VELOCITY_LABEL, xlim=(0, 16))
    velocity.axhline(0, color="#666666", lw=0.8)
    mtj.legend()
    wall.legend(ncols=2)
    save_figure(fig, f"{stem}_overlay")
    with Path(f"{stem}_metrics.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--mx3", type=Path)
    parser.add_argument("--prefix", default="lif")
    parser.add_argument("--title-tag", default="")
    parser.add_argument("--skip-slow-anim", action="store_true")
    parser.add_argument("--well-style", choices=("classic", "soft", "soft-envelope", "soft-eased", "avg-band",
                                                "breathe-fade", "breathe-persist"),
                        default="classic")
    parser.add_argument("--overview-suffix", default="")
    parser.add_argument("--anim-only", action="store_true")
    parser.add_argument("--fps", type=int, default=12)
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--run-a", type=Path)
    parser.add_argument("--mx3-a", type=Path)
    parser.add_argument("--label-a", default="10 nm gap")
    parser.add_argument("--run-b", type=Path)
    parser.add_argument("--mx3-b", type=Path)
    parser.add_argument("--label-b", default="12 nm gap")
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args()
    required = ("run_a", "mx3_a", "run_b", "mx3_b", "out_dir") if args.compare else ("run_dir", "mx3")
    missing = [f"--{name.replace('_', '-')}" for name in required if getattr(args, name) is None]
    if missing:
        parser.error("required for this mode: " + ", ".join(missing))
    if args.fps <= 0:
        parser.error("--fps must be positive")
    if not args.compare and (not args.prefix or any(char in args.prefix for char in "/\\:")):
        parser.error("--prefix must be a filename prefix")
    if any(char in args.overview_suffix for char in "/\\:"):
        parser.error("--overview-suffix must be a filename suffix")
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    try:
        (compare if args.compare else single)(args, config)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
