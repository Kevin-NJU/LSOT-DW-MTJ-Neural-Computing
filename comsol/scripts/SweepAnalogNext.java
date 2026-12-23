import com.comsol.model.Model;
import com.comsol.model.util.ModelUtil;
import java.io.BufferedWriter;
import java.io.IOException;
import java.math.BigDecimal;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

public class SweepAnalogNext {
    private static final String ROOT = "C:/Users/28960/COMSOL_Workspaces/Micromagnetics";
    private static final String MODEL_PATH =
            ROOT + "/models/runs/Local-SOT-DWMTJ_analog_lif_base.mph";
    private static final double J0 = 2.0e12;
    private static final String SERIES_HEADER =
            "t_ns,xDW_nm,vDW_ms,mzAvg_mtj,fP_mtj,fAP_mtj,Rnorm_mtj,Rsw_mtj,rdev_mtj,"
            + "Gnorm_mtj,Gsw_mtj,gdev_mtj,p_sot1,p_sot2,cant_dw";

    private static final String SUMMARY_HEADER = "run_id,phase,wave,mode,init_label,x0_nm,pre_ch,j2_prev,j1_prev,j2_ratio,j1_ratio,j1_over_j2,Je_sot2_Am2,Je_sot1_Am2,L_sot_nm,xc_sot1_nm,xc_sot2_nm,t_pre_ns,t_end_ns,frames,solve_s,chunk_count,oom_retry,xDW_start_nm,xDW_end_nm,vDW_end_ms,max_abs_v_tail_ms,dx_tail_nm,status,outcome,t_settle_ns,mzAvg_end,fP_end,fAP_end,Gnorm_end,Gsw_end,gdev_end,Rnorm_end,Rsw_end,rdev_end,cant_end,ckpt_path";
    public static void main(String[] args) throws IOException {
        if (args == null || args.length != 22) {
            args = Files.readAllLines(Path.of(ROOT, ".comsol_tmp", "SweepAnalogNext.args"))
                    .toArray(String[]::new);
        }
        if (args.length != 22) throw new IllegalArgumentException("Expected 22 arguments");
        String runId = args[0], mode = args[3], preCh = args[8], stopMode = args[21];
        boolean dc = mode.equals("dc_init");
        if ((!dc && !mode.equals("continue_ramp")) || !List.of("sot1", "sot2", "none").contains(preCh)
                || !List.of("strict", "pullback").contains(stopMode)
                || !runId.matches("[A-Za-z0-9_.-]+") || runId.equals(".") || runId.equals("..")) {
            throw new IllegalArgumentException("Invalid run ID, mode, pre-channel or stop mode");
        }
        for (int i : new int[]{1, 2, 6, 5}) {
            if (args[i].contains(",") || args[i].contains("\n") || args[i].contains("\r")
                    || args[i].contains("\"")) {
                throw new IllegalArgumentException("Unsupported CSV character in argument " + i);
            }
        }
        String saveCkpt = args[5].equalsIgnoreCase("NONE") ? "NONE" : args[5];
        if ((!dc && !Path.of(args[4]).isAbsolute())
                || (!saveCkpt.equals("NONE") && !Path.of(saveCkpt).isAbsolute())) {
            throw new IllegalArgumentException("Checkpoint paths must be absolute");
        }
        double x0 = nonnegative(args[7]), j2Prev = nonnegative(args[9]), j1Prev = nonnegative(args[10]);
        double j2 = nonnegative(args[11]), j1 = nonnegative(args[12]);
        double chunk = nonnegative(args[13]), cap = nonnegative(args[14]);
        double tPre = nonnegative(args[15]), dt = nonnegative(args[16]);
        double length = nonnegative(args[17]), xc1 = nonnegative(args[18]), xc2 = nonnegative(args[19]);
        Path out = Path.of(args[20]);
        if (dt == 0 || chunk == 0 || cap == 0 || length == 0
                || !Double.isFinite(Math.max(Math.max(j1, j2), Math.max(j1Prev, j2Prev)) * J0)) {
            throw new IllegalArgumentException("Invalid timing, geometry or current density");
        }
        int chunkSteps = steps(chunk, dt), capSteps = steps(cap, dt);
        String tag = ModelUtil.uniquetag("SweepAnalogNext");
        List<double[]> series = new java.util.ArrayList<>();
        String status = "cap_reached";
        double[] tail = null;
        int chunks = 0;
        long solveNanos = 0;
        Path tempCkpt = null;
        try {
            Model model = ModelUtil.loadCopy(tag, dc ? MODEL_PATH : args[4]);
            var par7 = model.param().group("par7");
            var par8 = model.param().group("par8");
            par7.set("L_sot1", fmt(length) + "[nm]");
            par8.set("L_sot2", fmt(length) + "[nm]");
            par7.set("xc_sot1", fmt(xc1) + "[nm]");
            par8.set("xc_sot2", fmt(xc2) + "[nm]");
            var par9 = model.param().group("par9");
            if (!"400[nm]".equals(par9.get("xc_mtj")) || !"30[nm]".equals(par9.get("L_mtj"))) {
                throw new IOException("Unexpected MTJ geometry: " + par9.get("xc_mtj") + ", "
                        + par9.get("L_mtj"));
            }
            var comp = model.component("comp1");
            var solver = model.sol("sol1");
            if (dc) {
                model.param().group("default").set("x0", fmt(x0) + "[nm]");
                String midMain = BigDecimal.valueOf(tPre).add(new BigDecimal("0.05")).toPlainString();
                par7.set("Je_sot1", fmtSci(j1 * J0) + "[A/m^2]");
                par8.set("Je_sot2", fmtSci(j2 * J0) + "[A/m^2]");
                comp.variable("var6").set("p_sot1", dcEnvelope(j1, preCh.equals("sot2") ? midMain : "0.05"));
                comp.variable("var7").set("p_sot2", dcEnvelope(j2, preCh.equals("sot1") ? midMain : "0.05"));
                comp.geom("geom1").run();
                comp.mesh("mesh1").run();
                solver.clearSolutionData();
                solver.runFromTo("st1", "v1", false);
            } else {
                if (solver.isEmpty() || solver.getPVals().length != 1) {
                    throw new IOException("Expected a one-frame continuation checkpoint");
                }
                par7.set("Je_sot1", density(j1Prev, j1));
                par8.set("Je_sot2", density(j2Prev, j2));
                comp.variable("var6").set("p_sot1", ramp(j1Prev, j1));
                comp.variable("var7").set("p_sot2", ramp(j2Prev, j2));
            }

            for (int cur = 0; cur < capSteps;) {
                int next = cur + Math.min(chunkSteps, capSteps - cur);
                String times = "range(" + time(cur, dt) + "," + fmt(dt) + "," + time(next, dt) + ")";
                configureTimeSolver(model, times, "1e-3");
                long start = System.nanoTime();
                if (cur == 0) {
                    solver.feature("t1").set("initialstepgenalphaactive", "on");
                    solver.feature("t1").set("initialstepgenalpha", dc ? "0.024[ns]" : "0.01[ns]");
                    if (dc) model.study("std1").run();
                    else continueFromLast(model);
                } else {
                    solver.feature("t1").set("initialstepgenalphaactive", "off");
                    continueFromLast(model);
                }
                solveNanos += System.nanoTime() - start;
                int frames = next - cur + 1;
                double[] solvedTimes = solver.getPVals();
                if (solvedTimes.length != frames
                        || Math.abs(solvedTimes[0] * 1e9 - cur * dt) > 1e-8
                        || Math.abs(solvedTimes[frames - 1] * 1e9 - next * dt) > 1e-8) {
                    throw new IOException("Unexpected solved time range for " + times + ": "
                            + Arrays.toString(solvedTimes));
                }
                double[][] values = evaluate(model, frames);
                for (int frame = cur == 0 ? 0 : 1; frame < frames; frame++) {
                    double[] row = new double[values.length];
                    for (int col = 0; col < row.length; col++) {
                        row[col] = values[col][frame];
                    }
                    series.add(row);
                }
                chunks++;
                cur = next;
                tail = trailing(series, dt);
                System.out.printf(Locale.ROOT, "chunk=%d end=%s ns frames=%d xDW=%.9f vDW=%.9f%n",
                        chunks, time(cur, dt), series.size(), series.get(cur)[0], series.get(cur)[1]);
                String convergence = convergence(tail, cur, dt);
                if (convergence != null) {
                    status = convergence;
                    break;
                }
            }
            if (!saveCkpt.equals("NONE")) {
                tempCkpt = saveCheckpoint(model, Path.of(saveCkpt), series.get(series.size() - 1));
            }
        } finally {
            ModelUtil.remove(tag);
        }
        if (tempCkpt != null) {
            long bytes = Files.size(tempCkpt);
            if (bytes <= 50_000L || bytes >= 30_000_000L) {
                throw new IOException("Unexpected checkpoint size: " + bytes);
            }
            replace(tempCkpt, Path.of(saveCkpt));
        }
        double[] end = series.get(series.size() - 1);
        boolean capped = status.equals("cap_reached");
        String outcome = capped ? status : stopMode.equals("pullback")
                ? (end[0] >= 415.0 ? "pulled_back" : "pinned_stall")
                : (j2 == 0 && j1 == 0 ? "zero_bias_hold" : "converged");
        boolean preOnly = dc && ((preCh.equals("sot2") && j1 == 0) || (preCh.equals("sot1") && j2 == 0));
        String settled = capped || preOnly ? "" : settle(series, dt, dc && !preCh.equals("none") ? tPre : 0);
        Object[] columns = {runId, args[1], args[2], mode, args[6], fmt(x0), preCh, fmt(j2Prev), fmt(j1Prev),
                fmt(j2), fmt(j1), j2 == 0 ? "" : j1 / j2, j2 * J0, j1 * J0, fmt(length), fmt(xc1),
                fmt(xc2), fmt(tPre), time(series.size() - 1, dt), series.size(),
                String.format(Locale.ROOT, "%.3f", solveNanos / 1e9), chunks, 0, series.get(0)[0], end[0],
                end[1], tail[0], tail[1], status, outcome, settled, end[2], end[3], end[4], end[8], end[9],
                end[10], end[5], end[6], end[7], end[13], saveCkpt};
        writeResults(out, runId, dt, series, columns);
    }

    private static String dcEnvelope(double current, String midpoint) {
        return current == 0 ? "0" : "flc2hs(t-" + midpoint + "[ns],0.05[ns])";
    }

    private static String density(double previous, double current) {
        double reference = Math.max(previous, current);
        return reference == 0 ? "0[A/m^2]" : fmtSci(reference * J0) + "[A/m^2]";
    }

    private static String ramp(double previous, double current) {
        double reference = Math.max(previous, current);
        if (reference == 0) return "0";
        if (Math.abs(current - previous) <= 1e-15) return "1";
        return fmt(previous / reference) + "+(" + fmt((current - previous) / reference)
                + ")*flc2hs(t-0.05[ns],0.05[ns])";
    }

    private static Path saveCheckpoint(Model model, Path path, double[] end) throws IOException {
        var solver = model.sol("sol1");
        continueFromLast(model, true);
        if (solver.isEmpty() || solver.getPVals().length != 1) {
            throw new IOException("Checkpoint must contain exactly one frame");
        }
        // evaluate() already applies the position unit correction.
        double[][] values = evaluate(model, 1);
        if (Math.abs(values[0][0] - end[0]) >= 1e-5 || Math.abs(values[2][0] - end[2]) >= 1e-5) {
            throw new IOException("Checkpoint state differs from the final frame");
        }
        model.result().table("tbl1").clearTableData();
        model.result().table("tbl2").clearTableData();
        Files.createDirectories(path.getParent());
        Path temporary = path.resolveSibling(path.getFileName() + ".tmp");
        model.save(temporary.toString());
        return temporary;
    }

    private static int steps(double duration, double dt) {
        double count = duration / dt;
        if (count >= Integer.MAX_VALUE - 1 || Math.round(count) == 0
                || Math.abs(count - Math.round(count)) >= 1e-9) {
            throw new IllegalArgumentException("Chunk and cap must be positive multiples of dt_out_ns");
        }
        return (int) Math.round(count);
    }

    private static String time(int step, double dt) {
        return BigDecimal.valueOf(dt).multiply(BigDecimal.valueOf(step)).stripTrailingZeros().toPlainString();
    }

    private static void continueFromLast(Model model) throws IOException {
        continueFromLast(model, false);
    }

    private static void continueFromLast(Model model, boolean checkpoint) throws IOException {
        var solver = model.sol("sol1");
        var variables = solver.feature("v1");
        String[] properties = {"initmethod", "initsol", "solnum", "notsolmethod", "notsol", "notsolnum"};
        var available = Arrays.asList(variables.properties());
        if (!available.containsAll(List.of(properties))) {
            throw new IOException("Unexpected v1 properties: " + available);
        }
        String[] previous = Arrays.stream(properties).map(variables::getString).toArray(String[]::new);
        String snapTag = model.sol().uniquetag("solSnap");
        try {
            solver.copySolution(snapTag);
            solver.clearSolutionData();
            variables.set("initmethod", "sol");
            variables.set("initsol", snapTag);
            variables.set("solnum", "last");
            variables.set("notsolmethod", "sol");
            variables.set("notsol", snapTag);
            variables.set("notsolnum", "last");
            if (checkpoint) {
                try {
                    configureTimeSolver(model, "0", "1e-3");
                    solver.runFromTo("st1", "t1", true);
                } catch (Exception timeFailure) {
                    try {
                        solver.clearSolutionData();
                        solver.runFromTo("st1", "v1", true);
                    } catch (RuntimeException fallbackFailure) {
                        fallbackFailure.addSuppressed(timeFailure);
                        throw fallbackFailure;
                    }
                }
            } else {
                solver.runFromTo("st1", "t1", true);
            }
        } finally {
            try {
                for (int i = properties.length - 1; i >= 0; i--) {
                    variables.set(properties[i], previous[i]);
                }
            } finally {
                if (Arrays.asList(model.sol().tags()).contains(snapTag)) {
                    model.sol().remove(snapTag);
                }
            }
        }
        if (Arrays.asList(model.sol().tags()).contains(snapTag)) {
            throw new IOException("Leaked continuation solution " + snapTag);
        }
        System.out.println("Removed continuation solution " + snapTag);
    }

    private static double[] trailing(List<double[]> series, double dt) {
        int last = series.size() - 1;
        int first = Math.max(0, last - (int) Math.floor((1.0 + 1e-9) / dt));
        double minX = Double.POSITIVE_INFINITY, maxX = Double.NEGATIVE_INFINITY;
        double minV = Double.POSITIVE_INFINITY, maxV = Double.NEGATIVE_INFINITY;
        for (int i = first; i <= last; i++) {
            double[] row = series.get(i);
            minX = Math.min(minX, row[0]);
            maxX = Math.max(maxX, row[0]);
            minV = Math.min(minV, row[1]);
            maxV = Math.max(maxV, row[1]);
        }
        return new double[]{Math.max(-minV, maxV), maxX - minX, minV, maxV};
    }

    private static String convergence(double[] tail, int last, double dt) {
        int tailSteps = (int) Math.floor((1.0 + 1e-9) / dt);
        if (last * dt >= 1.0 - 1e-9 && Math.min(last, tailSteps) >= Math.round(1.0 / dt)) {
            if (tail[0] < 0.05 && tail[1] < 0.05 && tail[2] < 0 && tail[3] > 0) {
                return "converged_A";
            }
            if (tail[0] < 0.02 && tail[1] < 0.02) {
                return "converged_B";
            }
        }
        return null;
    }

    private static String settle(List<double[]> series, double dt, double tPre) {
        double minX = Double.POSITIVE_INFINITY, maxX = Double.NEGATIVE_INFINITY;
        String settled = "";
        for (int i = series.size() - 1; i >= 0 && i * dt >= 1.0 - 1e-9; i--) {
            double[] row = series.get(i);
            minX = Math.min(minX, row[0]);
            maxX = Math.max(maxX, row[0]);
            if (Math.abs(row[1]) >= 0.05 || maxX - minX >= 0.05) {
                break;
            }
            settled = new BigDecimal(time(i, dt)).subtract(BigDecimal.valueOf(tPre)).toPlainString();
        }
        return settled;
    }

    private static void writeResults(Path out, String runId, double dt, List<double[]> series,
                                     Object[] columns) throws IOException {
        Path seriesDir = Files.createDirectories(out.resolve("series"));
        Path path = seriesDir.resolve(runId + ".csv");
        Path tmp = path.resolveSibling(path.getFileName() + ".tmp");
        try (BufferedWriter writer = Files.newBufferedWriter(tmp)) {
            writer.write(SERIES_HEADER);
            writer.newLine();
            for (int i = 0; i < series.size(); i++) {
                writer.write(time(i, dt));
                for (double value : series.get(i)) {
                    writer.write("," + value);
                }
                writer.newLine();
            }
        }
        replace(tmp, path);

        String row = String.join(",", Arrays.stream(columns).map(String::valueOf).toArray(String[]::new));
        Path summary = out.resolve("summary.csv");
        List<String> rows = Files.exists(summary) ? Files.readAllLines(summary)
                : new java.util.ArrayList<>(List.of(SUMMARY_HEADER));
        if (rows.isEmpty() || !SUMMARY_HEADER.equals(rows.get(0))) {
            throw new IOException("Unexpected summary header in " + summary);
        }
        String prefix = runId + ",";
        rows.subList(1, rows.size()).removeIf(existing -> existing.startsWith(prefix));
        rows.add(row);
        tmp = out.resolve("summary.csv.tmp");
        Files.write(tmp, rows);
        replace(tmp, summary);
        System.out.println("AdaptiveNext result committed: " + path);
    }

    private static void replace(Path tmp, Path path) throws IOException {
        Files.move(tmp, path, java.nio.file.StandardCopyOption.ATOMIC_MOVE,
                java.nio.file.StandardCopyOption.REPLACE_EXISTING);
    }

    private static double nonnegative(String input) {
        double value = Double.parseDouble(input);
        if (!Double.isFinite(value) || value < 0) {
            throw new IllegalArgumentException("Expected a finite nonnegative number, got " + input);
        }
        return value;
    }

    private static String fmt(double value) {
        return BigDecimal.valueOf(value).stripTrailingZeros().toPlainString();
    }

    private static String fmtSci(double value) {
        return String.format(Locale.ROOT, "%.16e", value);
    }


    private static void configureTimeSolver(Model model, String timeList, String rtol) {
        var time = model.study("std1").feature("time");
        time.set("tunit", "ns");
        time.set("tlist", timeList);
        time.set("usertol", "on");
        time.set("rtol", rtol);
        var solver = model.sol("sol1").feature("t1");
        solver.set("tunit", "ns");
        solver.set("tlist", timeList);
        solver.set("rtol", rtol);
        solver.set("tstepsgenalpha", "strict");
        solver.set("maxstepconstraintgenalpha", "const");
        solver.set("maxstepgenalpha", "0.05[ns]");
    }

    private static double[][] evaluate(Model model, int frames) throws IOException {
        String[] expr = {"xDW_dw", "vDW_dw", "mzAvg_mtj", "fP_mtj", "fAP_mtj",
                "Rnorm_mtj", "Rsw_mtj", "rdev_mtj", "Gnorm_mtj", "Gsw_mtj", "gdev_mtj",
                "p_sot1", "p_sot2", "int_dw((m1Z+m2Z)*dtang(m1Z,x)^2)/int_dw(dtang(m1Z,x)^2)"};
        String[] unit = new String[expr.length];
        Arrays.fill(unit, "1");
        unit[0] = "nm";
        unit[1] = "m/s";
        var numerical = model.result().numerical();
        String tag = numerical.uniquetag("gevSweep");
        var evaluation = numerical.create(tag, "EvalGlobal");
        try {
            evaluation.set("data", "dset1");
            evaluation.set("innerinput", "all");
            evaluation.set("expr", expr);
            evaluation.set("unit", unit);
            double[][] values = evaluation.getReal();
            if (values.length != expr.length) {
                throw new IOException("Expected " + expr.length + " EvalGlobal series, got " + values.length);
            }
            for (int j = 0; j < expr.length; j++) {
                if (values[j].length != frames || !Arrays.stream(values[j]).allMatch(Double::isFinite)) {
                    throw new IOException("Expected " + frames + " finite values for " + expr[j]);
                }
            }
            double xScale = Math.abs(values[0][0]) < 1e-3 ? 1e9 : 1;
            for (int i = 0; i < frames; i++) {
                values[0][i] *= xScale;
                if (!Double.isFinite(values[0][i])
                        || Math.abs(values[3][i] + values[4][i] - 1) >= 1e-12
                        || Math.abs(values[8][i] * values[5][i] - 1) >= 1e-12
                        || Math.abs(values[9][i] * values[6][i] - 1) >= 1e-12) {
                    throw new IOException("Observable consistency check failed at frame " + i);
                }
            }
            return values;
        } finally {
            numerical.remove(tag);
        }
    }


}
