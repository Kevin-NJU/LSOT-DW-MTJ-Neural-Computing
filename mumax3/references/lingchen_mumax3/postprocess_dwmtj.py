#!/usr/bin/env python3
r"""
MuMax3 Post-Processing, Aligned Benchmark Plot & MP4 Animation Script
for Clocked SAF DW-MTJ (Top Readout Layer m1, Layer z=1).

Auto-Sync Feature:
  Automatically reads the matching .mx3 script to sync pulse timing, electrode
  XRange windows, and MTJ Crop bounds (default 380..420 nm) into plots & MP4.
  Legends are concise (no numeric values/units) and placed outside plot areas.

Usage:
  python postprocess_DWMTJ.py
  python postprocess_DWMTJ.py --out-dir D:\MuMax3_Projects\DWMTJ\DWMTJ_SAF_clocked_xSOT.out
  python postprocess_DWMTJ.py --mx3 my_case.mx3 --out-dir my_case.out --fps 12
"""

import argparse
import glob
import os
import re
import shutil
import struct
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
from matplotlib.animation import FuncAnimation, FFMpegWriter, PillowWriter


# ---------------------------------------------------------------------------
# 0. Auto-parse simulation parameters from companion .mx3 file
# ---------------------------------------------------------------------------
def parse_mx3_params(mx3_path: str | None) -> dict:
    """Extract simulation parameters from .mx3 so pulse/geometry overlays stay synced."""
    params = {
        "Nx": 400,
        "cx_nm": 2.0,
        "L_nm": 800.0,
        "je_left": 1.2e12,
        "je_right": 0.6e12,
        "tr_ns": 0.01,
        "tf_ns": 0.01,
        "Tp_ns": 0.1,
        "t0_left_ns": 1.0,
        "t_off_left_ns": 8.0,
        "T_left_ns": 0.2,
        "wSOT1_nm": (365.0, 395.0),
        "wSOT2_nm": (405.0, 435.0),
        "MTJ_nm": (380.0, 420.0),
        "MTJ_ix0": 190,
        "MTJ_ix1": 210,
        "source_mx3": None,
    }
    if not mx3_path or not os.path.isfile(mx3_path):
        print("[Info] Companion .mx3 file not found; using built-in default metadata.")
        return params

    with open(mx3_path, "r", encoding="utf-8", errors="ignore") as f:
        text = f.read()
    clean = re.sub(r"//.*", "", text)

    def grab_float(name: str) -> float | None:
        m = re.search(rf"\b{name}\s*:?=\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)", clean)
        return float(m.group(1)) if m else None

    nx = grab_float("Nx")
    cx = grab_float("cx")
    if nx is not None:
        params["Nx"] = int(round(nx))
    if cx is not None:
        params["cx_nm"] = cx * 1e9
    params["L_nm"] = params["Nx"] * params["cx_nm"]
    half_L = 0.5 * params["L_nm"]

    for key, pkey, scale in [
        ("je_left", "je_left", 1.0),
        ("je_right", "je_right", 1.0),
        ("tr", "tr_ns", 1e9),
        ("tf", "tf_ns", 1e9),
        ("Tp", "Tp_ns", 1e9),
        ("t0_left", "t0_left_ns", 1e9),
        ("t_off_left", "t_off_left_ns", 1e9),
        ("T_left", "T_left_ns", 1e9),
    ]:
        v = grab_float(key)
        if v is not None:
            params[pkey] = v * scale

    for reg_id, pkey in [(1, "wSOT1_nm"), (2, "wSOT2_nm")]:
        m = re.search(
            rf"DefRegion\s*\(\s*{reg_id}\s*,[^)]*XRange\s*\(\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*,\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*\)",
            clean,
        )
        if m:
            x1 = float(m.group(1)) * 1e9 + half_L
            x2 = float(m.group(2)) * 1e9 + half_L
            params[pkey] = (x1, x2)

    m_crop = re.search(r"m_MTJ_m1\s*:?=\s*Crop\s*\(\s*m\s*,\s*(\d+)\s*,\s*(\d+)", clean)
    if m_crop:
        ix0, ix1 = int(m_crop.group(1)), int(m_crop.group(2))
        params["MTJ_ix0"] = ix0
        params["MTJ_ix1"] = ix1
        params["MTJ_nm"] = (ix0 * params["cx_nm"], ix1 * params["cx_nm"])

    params["source_mx3"] = mx3_path
    print(
        f"Auto-synced from {os.path.basename(mx3_path)}: "
        f"MTJ={params['MTJ_nm']} nm, active=[{params['t0_left_ns']:g}, {params['t_off_left_ns']:g}] ns"
    )
    return params


# ---------------------------------------------------------------------------
# 1. MuMax3 table.txt parser
# ---------------------------------------------------------------------------
def load_mumax_table(table_path: str) -> dict:
    """Parse MuMax3 table.txt into a dict mapping column names to 1D numpy arrays."""
    with open(table_path, "r", encoding="utf-8", errors="ignore") as f:
        header_line = f.readline().strip()
    if header_line.startswith("#"):
        header_line = header_line[1:].strip()
    raw_cols = [c.strip() for c in header_line.split("\t") if c.strip()]
    clean_cols = [re.sub(r"\s*\([^)]*\)\s*$", "", c).strip() for c in raw_cols]

    data = np.loadtxt(table_path, comments="#")
    if data.ndim == 1:
        data = data[np.newaxis, :]

    table = {}
    for idx, name in enumerate(clean_cols):
        if idx < data.shape[1]:
            table[name] = data[:, idx]
    table["_raw_cols"] = raw_cols
    table["_clean_cols"] = clean_cols
    return table


def find_col(table: dict, candidates: list[str]) -> np.ndarray | None:
    """Return the first matching column array (case-insensitive fallback)."""
    for key in candidates:
        if key in table:
            return table[key]
    lower_map = {k.lower(): k for k in table if not k.startswith("_")}
    for key in candidates:
        lk = key.lower()
        if lk in lower_map:
            return table[lower_map[lk]]
    return None


# ---------------------------------------------------------------------------
# 2. Pure-Python OVF 2.0 reader (Binary 4 / Binary 8 / Text)
# ---------------------------------------------------------------------------
def load_ovf2(path: str) -> tuple[np.ndarray, dict]:
    """Read a MuMax3 OVF 2.0 file -> arr (nz, ny, nx, valuedim), meta dict."""
    meta = {}
    with open(path, "rb") as f:
        while True:
            line = f.readline()
            if not line:
                raise ValueError(f"Unexpected EOF before Begin: Data in {path}")
            s = line.decode("ascii", errors="ignore").strip()
            if s.startswith("# Begin: Data"):
                data_mode = s.split("Begin: Data", 1)[1].strip()
                break
            if s.startswith("#") and ":" in s:
                body = s[1:].strip()
                k, v = body.split(":", 1)
                k = k.strip().lower()
                v = v.strip()
                if k in ("xnodes", "ynodes", "znodes", "valuedim"):
                    meta[k] = int(v)
                elif k in ("xstepsize", "ystepsize", "zstepsize", "xmin", "xmax", "ymin", "ymax", "zmin", "zmax"):
                    meta[k] = float(v)
                elif k == "desc" and "total simulation time" in v.lower():
                    m_t = re.search(r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)", v)
                    if m_t:
                        meta["sim_time"] = float(m_t.group(1))

        nx = meta["xnodes"]
        ny = meta["ynodes"]
        nz = meta["znodes"]
        vdim = meta.get("valuedim", 3)
        n_vals = nx * ny * nz * vdim

        if data_mode.lower() == "binary 4":
            magic = struct.unpack("<f", f.read(4))[0]
            if abs(magic - 1234567.0) > 1e-1:
                raise ValueError(f"OVF Binary 4 magic mismatch ({magic}) in {path}")
            raw = np.fromfile(f, dtype="<f4", count=n_vals)
        elif data_mode.lower() == "binary 8":
            magic = struct.unpack("<d", f.read(8))[0]
            if abs(magic - 123456789012345.0) > 1e-3:
                raise ValueError(f"OVF Binary 8 magic mismatch ({magic}) in {path}")
            raw = np.fromfile(f, dtype="<f8", count=n_vals)
        elif data_mode.lower() == "text":
            vals = []
            for bline in f:
                st = bline.decode("ascii", errors="ignore").strip()
                if st.startswith("# End: Data"):
                    break
                if st and not st.startswith("#"):
                    vals.extend(float(x) for x in st.split())
            raw = np.array(vals[:n_vals], dtype=np.float64)
        else:
            raise ValueError(f"Unsupported OVF data mode: {data_mode}")

    arr = raw.reshape((nz, ny, nx, vdim))
    return arr, meta


def extract_dw_position_nm(mz_profile: np.ndarray, x_nm: np.ndarray, L_nm: float) -> float:
    """Locate the main DW zero-crossing x_DW (nm) via linear interpolation."""
    mask = (x_nm >= 0.125 * L_nm) & (x_nm <= 0.875 * L_nm)
    idx_valid = np.where(mask)[0]
    mz_sub = mz_profile[idx_valid]
    x_sub = x_nm[idx_valid]

    crossings = np.where(np.signbit(mz_sub[:-1]) != np.signbit(mz_sub[1:]))[0]
    if len(crossings) == 0:
        return float(x_sub[np.argmin(np.abs(mz_sub))])
    best_c = crossings[np.argmin(np.abs(x_sub[crossings] - 0.5 * L_nm))]
    y0, y1 = mz_sub[best_c], mz_sub[best_c + 1]
    x0, x1 = x_sub[best_c], x_sub[best_c + 1]
    if abs(y1 - y0) < 1e-12:
        return float(0.5 * (x0 + x1))
    return float(x0 - y0 * (x1 - x0) / (y1 - y0))


# ---------------------------------------------------------------------------
# 3. Dynamic pulse envelope helper (driven directly by parsed .mx3 params)
# ---------------------------------------------------------------------------
def compute_left_pulse(t_ns: np.ndarray, params: dict) -> np.ndarray:
    """Return left wSOT1 pulse mask using parameters parsed from .mx3."""
    tr = max(params["tr_ns"], 1e-6)
    tf = max(params["tf_ns"], 1e-6)
    Tp = params["Tp_ns"]
    t0 = params["t0_left_ns"]
    t_off = params["t_off_left_ns"]
    T_left = params["T_left_ns"]

    active = (t_ns >= t0) & (t_ns < t_off)
    tau = np.mod(np.maximum(t_ns - t0, 0.0), T_left)
    in_p = active & (tau <= Tp)
    r = np.clip(tau / tr, 0.0, 1.0)
    f = np.clip((Tp - tau) / tf, 0.0, 1.0)
    return np.where(in_p, np.minimum(r, f), 0.0)


# ---------------------------------------------------------------------------
# 4. MP4 Animation Exporter (concise external legends, no overlap)
# ---------------------------------------------------------------------------
def resolve_ffmpeg_path() -> str | None:
    """Find ffmpeg executable from PATH or imageio_ffmpeg package."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def export_mp4_animation(
    ovf_times_ns: np.ndarray,
    x_nm_grid: np.ndarray,
    ovf_m1z_2d: list[np.ndarray],
    ovf_m1x_1d: list[np.ndarray],
    ovf_xDW_nm: np.ndarray,
    t_ns: np.ndarray,
    m1z_mtj: np.ndarray | None,
    params: dict,
    out_mp4: str,
    fps: int = 10,
):
    """Render synchronized 3-row MP4 animation with non-overlapping legends."""
    n_frames = len(ovf_times_ns)
    if n_frames < 2:
        print("Skipping MP4 export: fewer than 2 OVF frames found.")
        return

    w1_a, w1_b = params["wSOT1_nm"]
    w2_a, w2_b = params["wSOT2_nm"]
    mtj_a, mtj_b = params["MTJ_nm"]
    t_off = params["t_off_left_ns"]

    x_lo = max(0.0, min(w1_a, mtj_a) - 65.0)
    x_hi = min(params["L_nm"], max(w2_b, mtj_b) + 85.0)
    x_mask = (x_nm_grid >= x_lo) & (x_nm_grid <= x_hi)
    x_disp = x_nm_grid[x_mask]
    m1z_2d_disp = [frame[:, x_mask] for frame in ovf_m1z_2d]
    m1z_1d_disp = [frame.mean(axis=0) for frame in m1z_2d_disp]
    m1x_1d_disp = [prof[x_mask] for prof in ovf_m1x_1d]

    p_left = compute_left_pulse(t_ns, params)

    fig = plt.figure(figsize=(8.6, 7.6), dpi=160)
    gs = GridSpec(
        3, 2, figure=fig,
        height_ratios=[0.52, 1.05, 0.95],
        width_ratios=[1.0, 0.025],
        hspace=0.52, wspace=0.04,
    )

    ax_strip = fig.add_subplot(gs[0, 0])
    cax_strip = fig.add_subplot(gs[0, 1])
    ax_prof = fig.add_subplot(gs[1, 0], sharex=ax_strip)
    ax_mtj = fig.add_subplot(gs[2, 0])

    # Row 1: 2D Top-layer m1z(x, y) color strip
    im = ax_strip.imshow(
        m1z_2d_disp[0],
        aspect="auto",
        origin="lower",
        extent=[x_disp[0], x_disp[-1], 0, 5],
        cmap="coolwarm",
        vmin=-1,
        vmax=1,
    )
    cbar = fig.colorbar(im, cax=cax_strip)
    cbar.set_label(r"$m_{1z}$", fontsize=9)
    ax_strip.axvline(mtj_a, color="#27AE60", ls=":", lw=1.2)
    ax_strip.axvline(mtj_b, color="#27AE60", ls=":", lw=1.2)
    dw_vline_strip = ax_strip.axvline(ovf_xDW_nm[0], color="black", ls="--", lw=1.3)
    ax_strip.set_ylabel("y (nm)")
    title_txt = ax_strip.set_title("", fontsize=10.8, fontweight="bold", pad=8)

    # Row 2: 1D m1z(x) and m1x(x) profiles (legend outside top)
    ax_prof.axvspan(w1_a, w1_b, color="#E74C3C", alpha=0.14, label="Left wSOT1")
    ax_prof.axvspan(w2_a, w2_b, color="#2980B9", alpha=0.14, label="Right wSOT2")
    ax_prof.axvline(mtj_a, color="#27AE60", ls=":", lw=1.2, label="MTJ")
    ax_prof.axvline(mtj_b, color="#27AE60", ls=":", lw=1.2)
    line_mz, = ax_prof.plot(x_disp, m1z_1d_disp[0], color="#C0392B", lw=2.0, label=r"$m_{1z}$")
    line_mx, = ax_prof.plot(x_disp, m1x_1d_disp[0], color="#2E86C1", lw=1.4, ls="--", label=r"$m_{1x}$")
    dw_vline_prof = ax_prof.axvline(ovf_xDW_nm[0], color="black", ls="--", lw=1.2)
    ax_prof.set_xlim(x_lo, x_hi)
    ax_prof.set_ylim(-1.15, 1.15)
    ax_prof.set_xlabel("Position x (nm)")
    ax_prof.set_ylabel("Magnetization")
    ax_prof.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=5, fontsize=8.5, frameon=False)
    ax_prof.grid(alpha=0.25)

    # Row 3: Synchronized MTJ readout <m1z>(t) (legend outside top)
    ax_mtj.fill_between(t_ns, -1.15, 1.15, where=p_left > 0.5, color="#FDE2E2", alpha=0.65, label="Left pulse")
    ax_mtj.axvline(t_off, color="#7F8C8D", ls="--", lw=1.0, label="Left OFF")
    if m1z_mtj is not None:
        ax_mtj.plot(t_ns, m1z_mtj, color="#C0392B", lw=1.6, label=r"$\langle m_{1z}\rangle_{\mathrm{MTJ}}$")
    t_cursor = ax_mtj.axvline(ovf_times_ns[0], color="black", lw=1.5)
    ax_mtj.set_xlim(t_ns[0], t_ns[-1])
    ax_mtj.set_ylim(-1.12, 1.12)
    ax_mtj.set_xlabel("Time t (ns)")
    ax_mtj.set_ylabel(r"MTJ $\langle m_{1z}\rangle$")
    ax_mtj.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=3, fontsize=8.5, frameon=False)
    ax_mtj.grid(alpha=0.25)

    def update(i):
        t_cur = ovf_times_ns[i]
        xdw = ovf_xDW_nm[i]
        pulse_val = float(compute_left_pulse(np.array([t_cur]), params)[0])
        pulse_state = "ON" if pulse_val > 0.5 else "OFF"
        im.set_data(m1z_2d_disp[i])
        line_mz.set_ydata(m1z_1d_disp[i])
        line_mx.set_ydata(m1x_1d_disp[i])
        dw_vline_strip.set_xdata([xdw, xdw])
        dw_vline_prof.set_xdata([xdw, xdw])
        t_cursor.set_xdata([t_cur, t_cur])
        title_txt.set_text(
            f"Top Readout Layer | t = {t_cur:5.2f} ns | x_DW = {xdw:5.1f} nm | Left wSOT1: {pulse_state}"
        )
        return im, line_mz, line_mx, dw_vline_strip, dw_vline_prof, t_cursor, title_txt

    anim = FuncAnimation(fig, update, frames=n_frames, interval=1000 // max(fps, 1), blit=False)

    ffmpeg_exe = resolve_ffmpeg_path()
    if ffmpeg_exe:
        plt.rcParams["animation.ffmpeg_path"] = ffmpeg_exe
        writer = FFMpegWriter(fps=fps, codec="libx264", extra_args=["-pix_fmt", "yuv420p"])
        anim.save(out_mp4, writer=writer)
        print(f"Saved MP4 animation: {out_mp4} ({n_frames} frames @ {fps} fps)")
    else:
        gif_fallback = os.path.splitext(out_mp4)[0] + ".gif"
        anim.save(gif_fallback, writer=PillowWriter(fps=fps))
        print(
            f"[Note] ffmpeg not found; saved GIF fallback instead: {gif_fallback}\n"
            f"To enable MP4 output directly, run:  pip install imageio-ffmpeg"
        )
    plt.close(fig)


# ---------------------------------------------------------------------------
# 5. Main plotting & CSV export workflow (Concise External Legends + X-Aligned)
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Post-process MuMax3 DW-MTJ top readout layer.")
    parser.add_argument(
        "--out-dir",
        default="DWMTJ_SAF_clocked_xSOT.out",
        help="Path to MuMax3 .out directory (default: DWMTJ_SAF_clocked_xSOT.out)",
    )
    parser.add_argument(
        "--mx3",
        default=None,
        help="Optional path to companion .mx3 script (auto-detected from --out-dir if omitted).",
    )
    parser.add_argument(
        "--comsol-csv",
        default=None,
        help="Optional COMSOL exported CSV/TXT (columns: t_ns, m1z_MTJ, [xDW_nm]) for overlay.",
    )
    parser.add_argument(
        "--save-prefix",
        default="DWMTJ_MuMax3_benchmark",
        help="Output figure prefix (default: DWMTJ_MuMax3_benchmark)",
    )
    parser.add_argument("--fps", type=int, default=10, help="Animation FPS (default: 10)")
    parser.add_argument("--no-mp4", action="store_true", help="Skip MP4 animation generation")
    args = parser.parse_args()

    mx3_path = args.mx3
    if mx3_path is None:
        out_clean = args.out_dir.rstrip("/\\")
        if out_clean.endswith(".out"):
            candidate = out_clean[:-4] + ".mx3"
            if os.path.isfile(candidate):
                mx3_path = candidate
    params = parse_mx3_params(mx3_path)

    table_path = os.path.join(args.out_dir, "table.txt")
    if not os.path.isfile(table_path):
        raise FileNotFoundError(f"Cannot find table.txt at: {table_path}")

    tbl = load_mumax_table(table_path)
    cols = tbl["_clean_cols"]
    print("Loaded columns:", cols)

    t_s = find_col(tbl, ["t"])
    t_ns = t_s * 1e9

    ix0_tag = str(params["MTJ_ix0"])
    ix1_tag = str(params["MTJ_ix1"])
    m1z_mtj = find_col(tbl, ["m_MTJ_m1z", f"m_xrange{ix0_tag}-{ix1_tag}_yrange0-5_zrange1-2z"])
    m1z_all = find_col(tbl, ["m_zrange1-2z", "m_layer1z"])

    if m1z_mtj is None:
        mtj_candidates = [c for c in cols if c.endswith("z") and ix0_tag in c and ("1-2" in c or "m1" in c.lower())]
        if not mtj_candidates:
            mtj_candidates = [c for c in cols if c.endswith("z") and "xrange" in c]
        if mtj_candidates:
            m1z_mtj = tbl[mtj_candidates[-1]]
            print(f"Matched m1z_MTJ column: {mtj_candidates[-1]}")

    if m1z_all is None:
        layer1_candidates = [
            c for c in cols
            if c.endswith("z") and c != "mz" and "xrange" not in c and ("1-2" in c or "layer1" in c.lower() or "m1" in c.lower())
        ]
        if not layer1_candidates:
            layer1_candidates = [c for c in cols if c.endswith("z") and c != "mz" and "xrange" not in c]
        if layer1_candidates:
            m1z_all = tbl[layer1_candidates[-1]]
            print(f"Matched m1z_all (Layer 1) column: {layer1_candidates[-1]}")

    L_nm = params["L_nm"]
    xDW_from_table_nm = 0.5 * L_nm * (1.0 + m1z_all) if m1z_all is not None else np.full_like(t_ns, np.nan)

    ovf_files = sorted(glob.glob(os.path.join(args.out_dir, "m[0-9]*.ovf")))
    ovf_times_ns = []
    ovf_m1z_profiles = []
    ovf_m1x_profiles = []
    ovf_m1z_2d = []
    ovf_xDW_nm = []
    x_nm_grid = None

    for fp in ovf_files:
        arr, meta = load_ovf2(fp)
        nx = meta["xnodes"]
        cx_nm = meta["xstepsize"] * 1e9
        if x_nm_grid is None:
            x_nm_grid = (np.arange(nx) + 0.5) * cx_nm
        m1z_2d = arr[1, :, :, 2]
        m1z_1d = m1z_2d.mean(axis=0)
        m1x_1d = arr[1, :, :, 0].mean(axis=0)
        ovf_m1z_2d.append(m1z_2d)
        ovf_m1z_profiles.append(m1z_1d)
        ovf_m1x_profiles.append(m1x_1d)
        ovf_xDW_nm.append(extract_dw_position_nm(m1z_1d, x_nm_grid, L_nm))
        ovf_times_ns.append(meta.get("sim_time", np.nan) * 1e9)

    has_ovf = len(ovf_m1z_profiles) > 1
    if has_ovf:
        ovf_times_ns = np.array(ovf_times_ns)
        ovf_m1z_map = np.array(ovf_m1z_profiles)
        ovf_xDW_nm = np.array(ovf_xDW_nm)

    comsol_data = None
    if args.comsol_csv and os.path.isfile(args.comsol_csv):
        comsol_data = np.loadtxt(args.comsol_csv, delimiter=",", comments="#")
        print(f"Loaded COMSOL overlay data from {args.comsol_csv}, shape={comsol_data.shape}")

    csv_out = os.path.join(os.path.dirname(os.path.abspath(args.out_dir)), "mumax3_summary_for_comsol.csv")
    export_cols = [
        t_ns,
        m1z_mtj if m1z_mtj is not None else np.full_like(t_ns, np.nan),
        m1z_all if m1z_all is not None else np.full_like(t_ns, np.nan),
        xDW_from_table_nm,
    ]
    np.savetxt(
        csv_out,
        np.column_stack(export_cols),
        delimiter=",",
        header="t_ns,m1z_MTJ,m1z_all,xDW_est_nm",
        comments="",
    )
    print(f"Saved summary CSV: {csv_out}")

    w1_a, w1_b = params["wSOT1_nm"]
    w2_a, w2_b = params["wSOT2_nm"]
    mtj_a, mtj_b = params["MTJ_nm"]

    # ---------------- Strictly X-Aligned 2-Panel Plot (External Concise Legends) ----------------
    plt.rcParams.update({
        "font.size": 10,
        "axes.linewidth": 1.0,
        "xtick.direction": "in",
        "ytick.direction": "in",
    })
    fig = plt.figure(figsize=(8.8, 7.3))
    gs = GridSpec(
        2, 2, figure=fig,
        height_ratios=[1.0, 1.3],
        width_ratios=[1.0, 0.028],
        hspace=0.22, wspace=0.035,
    )
    ax0 = fig.add_subplot(gs[0, 0])
    ax1 = fig.add_subplot(gs[1, 0], sharex=ax0)
    cax = fig.add_subplot(gs[1, 1])

    p_left = compute_left_pulse(t_ns, params)

    # --- Panel (a): Top-Layer MTJ Readout <m1z>(t) ---
    ax0.fill_between(t_ns, -1.15, 1.15, where=p_left > 0.5, color="#FDE2E2", alpha=0.65, label="Left pulse")
    ax0.axvline(params["t_off_left_ns"], color="#7F8C8D", ls="--", lw=1.1, label="Left OFF")
    if m1z_mtj is not None:
        ax0.plot(t_ns, m1z_mtj, color="#C0392B", lw=1.6, label=r"$\langle m_{1z}\rangle_{\mathrm{MTJ}}$")
    if comsol_data is not None and comsol_data.shape[1] >= 2:
        ax0.plot(comsol_data[:, 0], comsol_data[:, 1], color="black", lw=1.2, ls=":", label="COMSOL")
    ax0.set_ylim(-1.12, 1.12)
    ax0.set_ylabel(r"Top-Layer MTJ $\langle m_{1z} \rangle$")
    ax0.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=4, fontsize=9.0, frameon=False)
    ax0.grid(alpha=0.25)
    plt.setp(ax0.get_xticklabels(), visible=False)

    # --- Panel (b): Top-Layer DW Evolution x_DW(t) & Space-Time Map ---
    if has_ovf:
        im = ax1.pcolormesh(
            ovf_times_ns, x_nm_grid, ovf_m1z_map.T,
            shading="auto", cmap="coolwarm", vmin=-1, vmax=1
        )
        cbar = fig.colorbar(im, cax=cax)
        cbar.set_label(r"$m_{1z}(x, t)$")
        ax1.plot(ovf_times_ns, ovf_xDW_nm, "ko-", ms=2.2, lw=1.1, label=r"$x_{\mathrm{DW}}$ (OVF)")
    else:
        cax.set_visible(False)

    if m1z_all is not None:
        ax1.plot(t_ns, xDW_from_table_nm, color="#111111", lw=1.4, ls="--" if has_ovf else "-", label=r"$x_{\mathrm{DW}}$ ($\langle m_{1z}\rangle$)")
    ax1.axvline(params["t_off_left_ns"], color="#7F8C8D", ls="--", lw=1.1)
    ax1.axhspan(w1_a, w1_b, color="#E74C3C", alpha=0.14, label="Left wSOT1")
    ax1.axhspan(w2_a, w2_b, color="#2980B9", alpha=0.14, label="Right wSOT2")
    ax1.axhline(mtj_a, color="#27AE60", ls=":", lw=1.2, label="MTJ")
    ax1.axhline(mtj_b, color="#27AE60", ls=":", lw=1.2)
    ax1.set_ylim(max(0.0, min(w1_a, mtj_a) - 65.0), min(L_nm, max(w2_b, mtj_b) + 85.0))
    ax1.set_xlim(t_ns[0], t_ns[-1])
    ax1.set_xlabel("Time t (ns)")
    ax1.set_ylabel("Position x (nm)")
    ax1.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=5, fontsize=8.8, frameon=False)
    ax1.grid(alpha=0.25)

    fig.suptitle("SAF DW-MTJ Top Readout Layer", fontsize=11.5, fontweight="bold", y=0.98)

    png_path = f"{args.save_prefix}.png"
    pdf_path = f"{args.save_prefix}.pdf"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    fig.savefig(pdf_path, bbox_inches="tight")
    print(f"Saved figures: {png_path} and {pdf_path}")

    # ---------------- Export MP4 Animation ----------------
    if not args.no_mp4 and has_ovf:
        mp4_path = f"{args.save_prefix}_animation.mp4"
        export_mp4_animation(
            ovf_times_ns=ovf_times_ns,
            x_nm_grid=x_nm_grid,
            ovf_m1z_2d=ovf_m1z_2d,
            ovf_m1x_1d=ovf_m1x_profiles,
            ovf_xDW_nm=ovf_xDW_nm,
            t_ns=t_ns,
            m1z_mtj=m1z_mtj,
            params=params,
            out_mp4=mp4_path,
            fps=args.fps,
        )

    plt.show()


if __name__ == "__main__":
    main()