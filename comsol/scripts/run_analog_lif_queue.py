"""Run the Phase 1B and Phase 2 COMSOL queue sequentially on Windows."""
import argparse
import csv
from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / "exports" / "analog_lif"
WORK = ROOT / ".comsol_tmp"
PREFS = WORK / "prefs" / "comsol.prefs"
ARGV = WORK / "SweepAnalogNext.args"
LOCK = WORK / "analog_lif_queue.lock"
BIN = Path(r"C:\Program Files\COMSOL\COMSOL64\Multiphysics\bin\win64")
JAVA = ROOT / "scripts" / "SweepAnalogNext.java"
CLASS = JAVA.with_suffix(".class")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STAIR = "wave_1b1_staircase"
MAIN_LEAK = "wave_2a_leak_main"
TIERS = [(0.20, 60), (0.15, 84), (0.10, 120), (0.05, 180), (0.03, 240), (0.02, 300)]
CONVERGED = {"converged_A", "converged_B"}


def stamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log(message):
    EXPORT.mkdir(parents=True, exist_ok=True)
    with (EXPORT / "queue.log").open("a", encoding="utf-8") as stream:
        for line in str(message).splitlines():
            entry = f"{stamp()} {line}"
            print(entry, flush=True)
            print(entry, file=stream)


def fmt(value):
    return f"{value:.12f}".rstrip("0").rstrip(".")


def rows(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def atomic_text(path, content):
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(content, encoding="utf-8")
    temp.replace(path)


def set_permission(value):
    updated, count = re.subn(
        rb"(?m)^security\.external\.filepermission=[^\r\n]*",
        b"security.external.filepermission=" + value.encode("ascii"),
        PREFS.read_bytes(),
    )
    if count != 1:
        raise RuntimeError(f"Expected one filepermission setting in {PREFS}")
    temp = PREFS.with_suffix(".prefs.tmp")
    temp.write_bytes(updated)
    temp.replace(PREFS)


def ensure_idle():
    result = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"], check=True, capture_output=True,
        text=True, errors="replace", creationflags=NO_WINDOW,
    )
    processes = [row[0] for row in csv.reader(result.stdout.splitlines())
                 if row and row[0].lower().startswith("comsol")]
    if processes:
        raise RuntimeError(f"COMSOL processes active: {', '.join(processes)}")


def compile_java():
    if CLASS.exists() and CLASS.stat().st_mtime_ns >= JAVA.stat().st_mtime_ns:
        return
    ensure_idle()
    result = subprocess.run(
        [str(BIN / "comsolcompile.exe"), str(JAVA)], cwd=ROOT, capture_output=True,
        text=True, errors="replace", creationflags=NO_WINDOW,
    )
    if result.returncode or not CLASS.exists() or CLASS.stat().st_mtime_ns < JAVA.stat().st_mtime_ns:
        raise RuntimeError(f"COMSOL compile failed ({result.returncode})\n{result.stdout}\n{result.stderr}")


def checkpoint_size(path):
    size = Path(path).stat().st_size
    if not 50_000 < size < 30_000_000:
        raise ValueError(f"Invalid checkpoint size {size}: {path}")
    return size


def audit(out, run_id, save):
    summary = [row for row in rows(out / "summary.csv") if row["run_id"] == run_id]
    frames = rows(out / "series" / f"{run_id}.csv")
    if len(summary) != 1 or not frames:
        raise ValueError("Missing or duplicate summary row, or empty series")
    row = summary[0]
    if len(frames) != int(row["frames"]) or frames[-1]["xDW_nm"] != row["xDW_end_nm"]:
        raise ValueError("Series and summary disagree on frame count or final position")
    if row["ckpt_path"] != str(save):
        raise ValueError("Unexpected checkpoint path in summary")
    if save != "NONE":
        checkpoint_size(save)
    return row, frames


def mtime(path):
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return None


def mark_retry(path, run_id, attempt):
    data = rows(path)
    temp = path.with_suffix(".csv.tmp")
    with temp.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        for row in data:
            if row["run_id"] == run_id:
                row["oom_retry"] = attempt
            writer.writerow(row)
    temp.replace(path)


def point(run_id, wave, j2, j1, *, init="NONE", save="NONE", label=None, x0=420,
          pre="none", previous=(0, 0), cap=96, t_pre=0, stop="strict"):
    mode = "dc_init" if init == "NONE" else "continue_ramp"
    if label is None:
        label = ("left_x380" if x0 == 380 else "right_x420") if mode == "dc_init" else f"ckpt_{init.stem}"
    return dict(run_id=run_id, wave=wave, j2=j2, j1=j1, mode=mode, init=init,
                save=save, label=label, x0=x0, pre=pre, previous=previous,
                cap=cap, t_pre=t_pre, stop=stop)


def run_batch(out, phase, p):
    run_id = p["run_id"]
    if p["init"] != "NONE":
        checkpoint_size(p["init"])
    series = out / "series" / f"{run_id}.csv"
    summary = out / "summary.csv"
    errors = []
    for attempt, (chunk, dt) in enumerate(((12, 0.1), (6, 0.1), (6, 0.2))):
        ensure_idle()
        args = [
            run_id, phase, p["wave"], p["mode"], p["init"], p["save"], p["label"],
            p["x0"], p["pre"], *(fmt(n) for n in (*p["previous"], p["j2"], p["j1"])),
            chunk, p["cap"], p["t_pre"], dt, 40, 380, 420, out, p["stop"],
        ]
        atomic_text(ARGV, "\n".join(map(str, args)) + "\n")
        prefix = WORK / f"next_{run_id}_try{attempt + 1}"
        batchlog = prefix.with_name(prefix.name + ".log")
        console = prefix.with_name(prefix.name + ".console")
        before = mtime(series), mtime(summary)
        log(f"{run_id} attempt {attempt + 1}: chunk={chunk} ns, dt={dt} ns")
        try:
            try:
                set_permission("full")
                with console.open("wb") as stream:
                    result = subprocess.run(
                        [str(BIN / "comsolbatch.exe"), "-inputfile", str(CLASS), "-nosave",
                         "-prefsdir", str(PREFS.parent), "-tmpdir", str(WORK / "tmp"),
                         "-configuration", str(WORK / "config"), "-batchlog", str(batchlog)],
                        cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                    )
            finally:
                try:
                    set_permission("limited")
                except (OSError, RuntimeError) as exc:
                    raise RuntimeError(f"Could not restore COMSOL file permissions: {exc}") from exc
            if result.returncode != 0:
                raise ValueError(f"COMSOL exit code {result.returncode}")
            if b"AdaptiveNext result committed:" not in console.read_bytes():
                raise ValueError("COMSOL commit marker missing")
            if any(old == mtime(path) for old, path in zip(before, (series, summary))):
                raise ValueError("Series or summary modification time did not change")
            row, frames = audit(out, run_id, p["save"])
            if attempt:
                mark_retry(summary, run_id, attempt)
                row["oom_retry"] = str(attempt)
            log(f"{run_id}: {row['status']}, {row['outcome']}, xDW={row['xDW_end_nm']} nm")
            return row, frames
        except (OSError, ValueError, KeyError, csv.Error) as exc:
            errors.append(str(exc))
            log(f"{run_id} attempt {attempt + 1} failed: {exc} ({console})")
    raise ValueError(f"{run_id} failed all attempts: {' | '.join(errors)}")


class Queue:
    def __init__(self, phase, resume):
        self.phase = phase
        self.out = EXPORT / phase
        self.out.mkdir(parents=True, exist_ok=True)
        self.path = self.out / "run_state.json"
        self.state = (json.loads(self.path.read_text(encoding="utf-8"))
                      if resume and self.path.exists() else {})
        self.runs = self.state.setdefault("runs", {})
        self.waves = self.state.setdefault("waves", {})
        self.active = []

    def save(self):
        self.state["last_updated"] = stamp()
        self.state["active_run_ids"] = self.active
        atomic_text(self.path, json.dumps(self.state, indent=2) + "\n")

    def run(self, p, descendants=()):
        run_id = p["run_id"]
        saved = self.runs.get(run_id, {})
        source_mtime = mtime(p["init"]) if p["init"] != "NONE" else None
        if saved.get("state") == "completed" and saved.get("source_mtime") == source_mtime:
            try:
                row, _ = audit(self.out, run_id, p["save"])
            except (OSError, ValueError, KeyError, csv.Error) as exc:
                log(f"{run_id} resume audit failed: {exc}")
            else:
                self.active.append(run_id)
                log(f"{run_id} already completed")
                return row

        # Invalidate dependent results before replacing an upstream checkpoint.
        for item in descendants:
            self.runs.pop(item["run_id"], None)
        self.runs[run_id] = {"wave": p["wave"], "state": "running"}
        self.save()
        try:
            row, _ = run_batch(self.out, self.phase, p)
        except (OSError, ValueError, KeyError, csv.Error) as exc:
            self.runs[run_id].update(state="failed", error=str(exc))
            self.save()
            log(str(exc))
            return None
        self.runs[run_id].update(state="completed", status=row["status"], outcome=row["outcome"],
                                 source_mtime=source_mtime)
        self.active.append(run_id)
        self.save()
        return row

    def wave(self, name, points, dependent=False):
        completed = True
        for index, p in enumerate(points):
            row = self.run(p, descendants=points[index + 1:] if dependent else ())
            if row is None:
                completed = False
                if dependent:
                    blocked = [item["run_id"] for item in points[index + 1:]]
                    for run_id in blocked:
                        self.runs[run_id] = {"wave": name, "state": "blocked", "blocked_by": p["run_id"]}
                    log(f"{name} failed at {p['run_id']}; blocked downstream: {', '.join(blocked)}")
                    break
        self.waves[name] = "completed" if completed else "failed"
        self.save()
        return completed


def phase1b(queue):
    checkpoints = queue.out / "checkpoints"
    staircase = []
    previous_path, previous_ratio = "NONE", 0
    for direction, ratios in (
        ("up", [0, 0.5, 0.75, 0.80, 0.90, 0.95, 1.00, 1.05, 1.10, 1.25, 1.50]),
        ("down", [1.25, 1.10, 1.05, 1.00, 0.95, 0.90, 0.80, 0.75, 0.5, 0]),
    ):
        for ratio in ratios:
            run_id = f"stair_{direction}_r{fmt(ratio)}"
            save = checkpoints / f"{run_id}.mph"
            first = previous_path == "NONE"
            staircase.append(point(
                run_id, STAIR, 0.20, 0.20 * ratio, init=previous_path, save=save,
                pre="sot2" if first else "none", t_pre=0.2 if first else 0,
                previous=(0, 0) if first else (0.20, 0.20 * previous_ratio),
            ))
            previous_path, previous_ratio = save, ratio

    left = "wave_1b2_left_init"
    symmetry = "wave_1b3_symmetry"
    results = [
        queue.wave(STAIR, staircase, dependent=True),
        queue.wave(left, [
            point(f"left_init_r{fmt(r)}", left, 0.20, 0.20 * r, x0=380, pre="sot1", t_pre=0.2)
            for r in [0.5, 0.75, 0.80, 0.90, 1.00, 1.10, 1.25, 1.50]
        ]),
        queue.wave(symmetry, [
            point("sym_pairA_j1_0.2_j2_0.15", symmetry, 0.15, 0.20, x0=380, pre="sot1", t_pre=0.2),
            point("sym_pairB_j1_0.2_j2_0.25", symmetry, 0.25, 0.20, pre="sot2", t_pre=0.2),
        ]),
    ]
    return all(results)


def phase2(queue):
    checkpoints = EXPORT / "phase1b" / "checkpoints"

    def leak(tag, wave, j1_prev, j2, cap):
        return point(f"leak_{tag}_j2_{fmt(j2)}", wave, j2, 0,
                     init=checkpoints / f"stair_up_{tag}.mph",
                     previous=(0.20, j1_prev), cap=cap, stop="pullback")

    queue.state["skipped_tiers"] = []
    pulled = []
    main_ok = True
    for index, (j2, cap) in enumerate(TIERS):
        row = queue.run(leak("r1.25", MAIN_LEAK, 0.25, j2, cap))
        if row is None:
            main_ok = False
        elif row["outcome"] == "pinned_stall":
            queue.state["skipped_tiers"] = [tier for tier, _ in TIERS[index + 1:]]
            log(f"{MAIN_LEAK}: pinned stall at {j2}; skipped {queue.state['skipped_tiers']}")
            break
        elif row["outcome"] == "pulled_back":
            pulled.append((j2, cap))
    queue.waves[MAIN_LEAK] = "completed" if main_ok else "failed"
    queue.save()

    multi = "wave_2b_leak_multi_init"
    representatives = []
    if pulled:
        middle = next((tier for tier in pulled if tier[0] == 0.10), pulled[len(pulled) // 2])
        representatives = list(dict.fromkeys((pulled[0], middle, pulled[-1])))
    multi_ok = queue.wave(multi, [
        leak(tag, multi, j1_prev, j2, cap)
        for j2, cap in representatives
        for tag, j1_prev in [("r1", 0.20), ("r1.5", 0.30)]
    ])
    zero = "wave_2c_zero_bias"
    zero_ok = queue.wave(zero, [
        point(f"zero_bias_{tag}", zero, 0, 0, init=checkpoints / f"stair_up_{tag}.mph",
              previous=(0.20, j1_prev), cap=48)
        for tag, j1_prev in [("r1", 0.20), ("r1.25", 0.25)]
    ])
    return main_ok and multi_ok and zero_ok


def smoke_test():
    out = WORK / "smoke_next"
    checkpoint = out / "ckpt_a.mph"
    a, a_frames = run_batch(out, "smoke", point(
        "smoke_a", "smoke", 0.20, 0, save=checkpoint, pre="sot2", cap=12, t_pre=0.2,
    ))
    b, b_frames = run_batch(out, "smoke", point(
        "smoke_b", "smoke", 0.20, 0.10, init=checkpoint, previous=(0.20, 0), cap=12,
    ))
    dx, dmz = (abs(float(b_frames[0][key]) - float(a_frames[-1][key]))
               for key in ("xDW_nm", "mzAvg_mtj"))
    size = checkpoint_size(checkpoint)
    log(f"Smoke continuity: A={a['status']}, B={b['status']}, checkpoint={size} bytes, "
        f"|dxDW|={dx!r} nm, |dmzAvg|={dmz!r}")
    if (a["status"] not in CONVERGED or b["status"] not in CONVERGED
            or not all(math.isfinite(v) and v < 1e-4 for v in (dx, dmz))):
        raise ValueError(f"Smoke test failed; artifacts retained at {out}")
    shutil.rmtree(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("phase1b", "phase2", "all"))
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args()
    if not args.smoke_test and args.phase is None:
        parser.error("--phase is required unless --smoke-test is set")
    WORK.mkdir(parents=True, exist_ok=True)
    try:
        lock = LOCK.open("x", encoding="utf-8")
    except FileExistsError:
        log(f"Queue lock exists: {LOCK}")
        return 1
    try:
        with lock:
            lock.write(f"{os.getpid()} {stamp()}\n")
        compile_java()
        if args.smoke_test:
            smoke_test()
            return 0

        phases = ("phase1b", "phase2") if args.phase == "all" else (args.phase,)
        success = True
        for phase in phases:
            queue = Queue(phase, args.resume)
            complete = (phase1b if phase == "phase1b" else phase2)(queue)
            if not complete:
                success = False
                if phase == "phase1b" and queue.waves.get(STAIR) == "failed" and len(phases) > 1:
                    log("Phase 2 blocked by failed Phase 1B staircase")
                    break
            elif not args.no_plot:
                result = subprocess.run(
                    ["uv", "run", str(queue.out / f"plot_{phase}_report.py")],
                    cwd=ROOT, creationflags=NO_WINDOW, capture_output=True, text=True, errors="replace",
                )
                if result.stdout:
                    log(result.stdout.rstrip())
                if result.stderr:
                    log(result.stderr.rstrip())
                success &= result.returncode == 0
                if result.returncode:
                    log(f"{phase} plot failed with exit code {result.returncode}")
        return 0 if success else 1
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        log(str(exc))
        return 1
    finally:
        LOCK.unlink()


if __name__ == "__main__":
    sys.exit(main())
