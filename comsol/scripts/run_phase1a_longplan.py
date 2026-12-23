"""Run the Phase 1A sweeps sequentially through COMSOL Batch on Windows."""

import argparse
import csv
import json
from pathlib import Path
import re
import shutil
import subprocess
import time


ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / "exports" / "analog_lif" / "phase1a"
WORK = ROOT / ".comsol_tmp"
PREFS = WORK / "prefs" / "comsol.prefs"
BIN = Path(r"C:\Program Files\COMSOL\COMSOL64\Multiphysics\bin\win64")
JAVA = ROOT / "scripts" / "SweepAnalogDcAdaptive.java"
CLASS = JAVA.with_suffix(".class")
STATE = EXPORT / "run_state.json"
ARGV = WORK / "SweepAnalogDcAdaptive.args"
COARSE = (0, 0.5, 0.75, 1.0, 1.1, 1.25, 1.5, 2.0, 3.0, 5.0)
GEOMETRY_WAVE = "wave_3_geom"
SCOUTS = {
    "Lsot40": (40, 380, 420),
    "Lsot45": (45, 380, 420),
    "Lsot50": (50, 380, 420),
}
FALLBACK_GEOMETRY = "xc385_415_Lsot40"
WAVES = {
    "wave_2a_j020": (0.20, 96, 30, 380, 420, "j2_0.2", COARSE, True),
    "wave_2b_j040": (0.40, 72, 30, 380, 420, "j2_0.4", COARSE, True),
    "wave_2c_j010": (0.10, 150, 30, 380, 420, "j2_0.1", COARSE, True),
    "wave_2d_j005": (0.05, 240, 30, 380, 420, "j2_0.05",
                     (0.75, 0.95, 1.0, 1.05, 1.25), False),
    GEOMETRY_WAVE: (0.20, 96, 40, 380, 420, "geom_scout", COARSE, True),
}
SUMMARY = (
    "j2_ratio,j1_ratio,j1_over_j2,Je_sot2_Am2,Je_sot1_Am2,L_sot_nm,xc_sot1_nm,xc_sot2_nm,"
    "t_pre_ns,t_end_ns,frames,solve_s,chunk_count,oom_retry,xDW_end_nm,vDW_end_ms,"
    "max_abs_v_tail_ms,dx_tail_nm,status,t_settle_from_sot1_ns,mzAvg_end,fP_end,fAP_end,"
    "Gnorm_end,Gsw_end,gdev_end,Rnorm_end,Rsw_end,rdev_end,cant_end"
).split(",")
OBSERVABLES = dict(zip(SUMMARY[20:], (
    "mzAvg_mtj", "fP_mtj", "fAP_mtj", "Gnorm_mtj", "Gsw_mtj", "gdev_mtj",
    "Rnorm_mtj", "Rsw_mtj", "rdev_mtj", "cant_dw",
)))
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def fmt(number):
    return f"{number:.12f}".rstrip("0").rstrip(".") or "0"


def csv_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def series_name(j2, j1):
    return f"dc_j2_{fmt(j2)}_j1_{fmt(j1)}.csv"


def set_permission(value):
    original = PREFS.read_bytes()
    updated, count = re.subn(
        rb"(?m)^security\.external\.filepermission=[^\r\n]*",
        b"security.external.filepermission=" + value.encode("ascii"),
        original,
    )
    if count != 1:
        raise RuntimeError(f"Expected one filepermission setting in {PREFS}")
    temporary = PREFS.with_suffix(".prefs.tmp")
    temporary.write_bytes(updated)
    temporary.replace(PREFS)


def ensure_idle():
    result = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"], check=True, capture_output=True, text=True,
        errors="replace", creationflags=CREATE_NO_WINDOW,
    )
    processes = [row[0] for row in csv.reader(result.stdout.splitlines())
                 if row and row[0].lower().startswith("comsol")]
    if processes:
        raise RuntimeError(f"COMSOL_PROCS={len(processes)}: {', '.join(processes)}")


def save_state(state):
    state["last_updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    temporary = STATE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    temporary.replace(STATE)


def save_summary(out, rows):
    out.mkdir(parents=True, exist_ok=True)
    temporary = out / "summary.csv.tmp"
    with temporary.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, SUMMARY)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: float(row["j1_ratio"])))
    temporary.replace(out / "summary.csv")


def audit_series(path, j1):
    frames = csv_rows(path)
    samples = [(float(row["t_ns"]), float(row["xDW_nm"]), float(row["vDW_ms"])) for row in frames]
    if len(samples) < 2 or any(not (-float("inf") < number < float("inf"))
                               for sample in samples for number in sample):
        raise ValueError("Missing or non-finite samples")
    dt = samples[1][0] - samples[0][0]
    if dt <= 0 or any(abs(t - i * dt) > 1e-8 for i, (t, _, _) in enumerate(samples)):
        raise ValueError("Invalid time grid")
    end, x_end, v_end = samples[-1]
    tail = [sample for sample in samples if sample[0] >= end - 1.0 - 1e-9]
    _, positions, velocities = zip(*tail)
    vmax = max(map(abs, velocities))
    dx = max(positions) - min(positions)
    status = "cap_reached"
    settle = ""
    if end >= 1.0 - 1e-9 and len(tail) >= int(1.0 / dt + 0.5) + 1:
        if vmax < 0.05 and dx < 0.05 and min(velocities) < 0 < max(velocities):
            status = "converged_A"
        elif vmax < 0.02 and dx < 0.02:
            status = "converged_B"
    if j1 and status != "cap_reached":
        xmin = xmax = x_end
        for t, x, v in reversed(samples):
            xmin, xmax = min(xmin, x), max(xmax, x)
            if t < 1.0 - 1e-9 or abs(v) >= 0.05 or xmax - xmin >= 0.05:
                break
            settle = fmt(t - 0.2)
    return {
        "j2_ratio": "0.2", "j1_ratio": fmt(j1), "j1_over_j2": fmt(j1 / 0.2),
        "Je_sot2_Am2": 4e11, "Je_sot1_Am2": j1 * 2e12, "L_sot_nm": 30,
        "xc_sot1_nm": 380, "xc_sot2_nm": 420, "t_pre_ns": 0.2,
        "t_end_ns": fmt(end), "frames": len(frames), "solve_s": "", "chunk_count": 1,
        "oom_retry": 0, "xDW_end_nm": x_end, "vDW_end_ms": v_end,
        "max_abs_v_tail_ms": vmax, "dx_tail_nm": dx, "status": status,
        "t_settle_from_sot1_ns": settle,
        **{column: frames[-1][expr] for column, expr in OBSERVABLES.items()},
    }


def point(wave, ratio, geom=None):
    work = {"wave": wave, "ratio": float(fmt(ratio))}
    if geom is not None:
        work["geom"] = geom
    return work


def point_key(wave, ratio, geom=None):
    return f"{wave}:{geom}:{fmt(ratio)}" if geom else f"{wave}:{fmt(ratio)}"


def anomaly(state, work, reason):
    entry = {**work, "reason": reason}
    if entry not in state["anomalies"]:
        state["anomalies"].append(entry)


def import_wave_2a(state, wave, out):
    summary = out / "summary.csv"
    rows = {float(row["j1_ratio"]): row for row in csv_rows(summary)} if summary.exists() else {}
    legacy_times = {
        float(row["j1_ratio"]): row["solve_s"]
        for row in csv_rows(EXPORT / "summary_phase1a.csv")
        if float(row["j2_ratio"]) == 0.2
    }
    series = out / "series"
    series.mkdir(parents=True, exist_ok=True)
    for source in sorted((EXPORT / "series").glob("dc_j2_0.2_j1_*.csv")):
        j1 = float(source.stem.rsplit("_", 1)[-1])
        work = point(wave, j1 / 0.2)
        key = point_key(wave, work["ratio"])
        if key in state["completed_points"]:
            continue
        try:
            row = audit_series(source, j1)
            row["solve_s"] = legacy_times.get(j1, "")
        except (ValueError, KeyError) as exc:
            anomaly(state, work, f"Legacy audit failed: {source.name}: {exc}")
            enqueue(state, work)
            save_state(state)
            continue
        destination = series / series_name(0.2, j1)
        temporary = destination.with_suffix(".csv.tmp")
        shutil.copyfile(source, temporary)
        temporary.replace(destination)
        rows[j1] = row
        save_summary(out, rows.values())
        if row["status"] == "cap_reached":
            anomaly(state, work, f"Legacy series needs strict convergence: {source.name}")
            enqueue(state, work)
        else:
            state["completed_points"][key] = {
                **work, "status": row["status"], "xDW_end_nm": row["xDW_end_nm"],
                "source": source.relative_to(ROOT).as_posix(),
            }
            if work in state["pending_queue"]:
                state["pending_queue"].remove(work)
        save_state(state)


def compile_java():
    ensure_idle()
    finished = subprocess.run(
        [str(BIN / "comsolcompile.exe"), str(JAVA)], cwd=ROOT,
        creationflags=CREATE_NO_WINDOW, capture_output=True, text=True, errors="replace",
    )
    if finished.returncode or not CLASS.exists() or "Compilation failed" in (
        finished.stdout + finished.stderr
    ):
        raise RuntimeError(f"COMSOL compile failed: {finished.stdout}\n{finished.stderr}")


def run_point(state, work):
    wave, ratio = work["wave"], work["ratio"]
    j2, cap_ns, length, xc1, xc2, folder, _, _ = WAVES[wave]
    j1 = float(fmt(j2 * ratio))
    out = EXPORT / folder
    geom = work.get("geom")
    if geom:
        length, xc1, xc2 = SCOUTS.get(geom, (40, 385, 415))
        out /= geom
    summary = out / "summary.csv"
    series = out / "series" / series_name(j2, j1)
    status_file = CLASS.with_suffix(".class.status")
    attempts = ((12, 0.1), (6, 0.1), (6, 0.2))
    for attempt, (chunk, dt) in enumerate(attempts):
        ensure_idle()
        status_file.unlink(missing_ok=True)
        ARGV.write_text("\n".join(map(str, (
            fmt(j2), fmt(j1), chunk, cap_ns, out.as_posix(), 0.2, dt, length, xc1, xc2,
        ))) + "\n", encoding="ascii")
        log = WORK / f"{geom or wave}-r{fmt(ratio)}-try{attempt + 1}.log"
        log.unlink(missing_ok=True)
        previous = series.stat().st_mtime_ns if series.exists() else None
        previous_summary = summary.stat().st_mtime_ns if summary.exists() else None
        console_path = log.with_suffix(".console")
        with console_path.open("wb") as console:
            finished = subprocess.run(
                [str(BIN / "comsolbatch.exe"), "-inputfile", str(CLASS), "-nosave",
                 "-prefsdir", str(WORK / "prefs"), "-tmpdir", str(WORK / "tmp"),
                 "-configuration", str(WORK / "config"), "-batchlog", str(log)],
                cwd=ROOT, stdout=console, stderr=subprocess.STDOUT,
                creationflags=CREATE_NO_WINDOW,
            )
        status = status_file.read_text(errors="replace").strip() if status_file.exists() else ""
        # COMSOL 6.4 can report Error after a successful Java batch. Check the commit marker and both CSVs.
        committed = b"Adaptive result committed:" in console_path.read_bytes()
        if (finished.returncode == 0 and committed
                and series.exists() and series.stat().st_mtime_ns != previous
                and summary.exists() and summary.stat().st_mtime_ns != previous_summary):
            rows = csv_rows(summary)
            matching = [row for row in rows if abs(float(row["j1_ratio"]) - j1) <= 1e-9]
            frames = csv_rows(series)
            if len(matching) == 1 and frames:
                row = matching[0]
                if (row["status"] in ("converged_A", "converged_B", "cap_reached")
                        and len(frames) == int(row["frames"])
                        and frames[-1]["t_ns"] == row["t_end_ns"]
                        and frames[-1]["xDW_nm"] == row["xDW_end_nm"]):
                    row["oom_retry"] = attempt
                    save_summary(out, rows)
                    if abs(float(row["cant_end"])) > 0.01:
                        anomaly(state, work, "High canting |cant_end| > 0.01")
                    return {**work, "status": row["status"], "xDW_end_nm": float(row["xDW_end_nm"]),
                            "source": series.relative_to(ROOT).as_posix()}
        anomaly(state, work, f"Batch attempt {attempt + 1} failed (exit {finished.returncode}, "
                f"status {status!r}, chunk {chunk} ns, dt {dt} ns): {log.name}")
        save_state(state)
    return {**work, "status": "failed"}


def enqueue(state, work):
    key = point_key(**work)
    if key not in state["completed_points"] and work not in state["pending_queue"]:
        state["pending_queue"].append(work)


def refine(state, wave, geom=None):
    results = [row for row in state["completed_points"].values()
               if row["wave"] == wave and row.get("geom") == geom]
    completed = sorted(
        (row for row in results if "xDW_end_nm" in row),
        key=lambda row: row["ratio"],
    )
    failed = [row["ratio"] for row in results if row["status"] == "failed"]
    for left, right in zip(completed, completed[1:]):
        lo, hi = left["ratio"], right["ratio"]
        if (hi - lo > 0.05 + 1e-12 and abs(right["xDW_end_nm"] - left["xDW_end_nm"]) > 5.0
                and not any(lo < ratio < hi for ratio in failed)):
            midpoint = round(round(((lo + hi) / 2) / 0.05) * 0.05, 4)
            if midpoint in (lo, hi):
                midpoint = round(lo + 0.05, 4)
            enqueue(state, point(wave, midpoint, geom))


def complete_point(state, work):
    result = run_point(state, work)
    state["pending_queue"].remove(work)
    state["completed_points"][point_key(**work)] = result
    if result["status"] == "cap_reached":
        cap_ns = WAVES[work["wave"]][1]
        anomaly(state, work, f"Strict convergence threshold unmet at {cap_ns} ns")
    save_state(state)
    print(f"{work.get('geom', work['wave'])} r={fmt(work['ratio'])}: {result['status']}", flush=True)
    return result


def select_geometry(state):
    def scout(tag):
        work = point(GEOMETRY_WAVE, 1.0, tag)
        key = point_key(**work)
        if key not in state["completed_points"]:
            enqueue(state, work)
            save_state(state)
            return complete_point(state, work)
        return state["completed_points"][key]

    candidates = [scout(tag) for tag in SCOUTS]
    in_window = [row for row in candidates if row["status"].startswith("converged_")
                 and 398.0 <= row["xDW_end_nm"] <= 402.0]
    if in_window:
        return min(in_window, key=lambda row: SCOUTS[row["geom"]][0])["geom"]
    candidates.append(scout(FALLBACK_GEOMETRY))
    fallback = candidates[-1]
    if fallback["status"].startswith("converged_") and 398.0 <= fallback["xDW_end_nm"] <= 402.0:
        return FALLBACK_GEOMETRY
    converged = [row for row in candidates if row["status"].startswith("converged_")]
    if converged:
        return min(converged, key=lambda row: abs(row["xDW_end_nm"] - 400.0))["geom"]
    return None


def run_wave(state, wave, resume):
    if resume and state["wave_status"].get(wave) in ("complete", "complete_with_caps"):
        return
    state["wave_status"][wave] = "running"
    save_state(state)
    _, _, _, _, _, folder, coarse_ratios, allow_refine = WAVES[wave]
    geom = None
    if wave == "wave_2a_j020":
        import_wave_2a(state, wave, EXPORT / folder)
    elif wave == GEOMETRY_WAVE:
        geom = state.get("selected_geom") or select_geometry(state)
        state["selected_geom"] = geom
        if geom is None:
            state["wave_status"][wave] = "failed"
            save_state(state)
            return
    for ratio in coarse_ratios:
        enqueue(state, point(wave, ratio, geom))
    save_state(state)
    while True:
        work = next((item for item in state["pending_queue"]
                     if item["wave"] == wave and item.get("geom") == geom), None)
        if work is None:
            if allow_refine:
                refine(state, wave, geom)
                work = next((item for item in state["pending_queue"]
                             if item["wave"] == wave and item.get("geom") == geom), None)
            if work is None:
                break
            save_state(state)
        complete_point(state, work)
    statuses = {row["status"] for row in state["completed_points"].values()
                if row["wave"] == wave and row.get("geom") == geom}
    state["wave_status"][wave] = (
        "failed" if "failed" in statuses else "complete_with_caps" if "cap_reached" in statuses
        else "complete"
    )
    save_state(state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wave", required=True, choices=(*WAVES, "all"))
    parser.add_argument("--resume", action="store_true", help="Resume recorded work and retry failed points.")
    parser.add_argument("--executor-mode", default="local_batch", help="Executor label recorded in run_state.json.")
    args = parser.parse_args()
    waves = tuple(WAVES) if args.wave == "all" else (args.wave,)
    lock = WORK / "phase1a_longplan.lock"
    try:
        lock.mkdir()
    except FileExistsError:
        parser.exit(1, f"Executor lock present: {lock}\n")
    try:
        if args.resume and not STATE.exists():
            parser.error("--resume requires an existing run_state.json")
        state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {
            "completed_points": {}, "pending_queue": [], "anomalies": [], "wave_status": {},
        }
        for key, row in list(state["completed_points"].items()):
            if row["wave"] in waves and (not args.resume or row["status"] == "failed"):
                if (args.resume and row["wave"] == GEOMETRY_WAVE and state.get("selected_geom")
                        and row.get("geom") != state["selected_geom"]):
                    continue
                del state["completed_points"][key]
                if args.resume:
                    enqueue(state, point(row["wave"], row["ratio"], row.get("geom")))
        if not args.resume:
            state["pending_queue"] = [work for work in state["pending_queue"] if work["wave"] not in waves]
            if GEOMETRY_WAVE in waves:
                state.pop("selected_geom", None)
            for wave in waves:
                state["wave_status"][wave] = "pending"
        state["executor_mode"] = args.executor_mode
        save_state(state)
        compile_java()
        ensure_idle()
        try:
            set_permission("full")
            for wave in waves:
                run_wave(state, wave, args.resume)
        finally:
            set_permission("limited")
        return int(any(state["wave_status"].get(wave) == "failed" for wave in waves))
    finally:
        lock.rmdir()


if __name__ == "__main__":
    raise SystemExit(main())
