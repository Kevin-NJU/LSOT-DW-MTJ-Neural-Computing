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

public class SweepAnalogDc {
    private static final String MODEL_PATH =
            "C:/Users/28960/COMSOL_Workspaces/Micromagnetics/models/runs/Local-SOT-DWMTJ_analog_lif_base.mph";
    private static final double J0 = 2.0e12;
    private static final String SERIES_HEADER =
            "t_ns,xDW_nm,vDW_ms,mzAvg_mtj,fP_mtj,fAP_mtj,Rnorm_mtj,Rsw_mtj,rdev_mtj,"
            + "Gnorm_mtj,Gsw_mtj,gdev_mtj,p_sot1,p_sot2,cant_dw";
    private static final String SUMMARY_HEADER =
            "j2_ratio,j1_ratio,j1_over_j2,Je_sot2_Am2,Je_sot1_Am2,t_pre_ns,t_end_ns,frames,solve_s,"
            + "xDW_end_nm,vDW_end_ms,max_abs_v_tail_ms,dx_tail_nm,converged,mzAvg_end,fP_end,fAP_end,"
            + "Gnorm_end,Gsw_end,gdev_end,Rnorm_end,Rsw_end,rdev_end,cant_end";

    public static void main(String[] args) throws IOException {
        // COMSOL Batch passes null to main. Read one CLI argument per line in that case.
        if (args == null) {
            args = Files.readAllLines(Path.of(
                    "C:/Users/28960/COMSOL_Workspaces/Micromagnetics/.comsol_tmp/SweepAnalogDc.args"))
                    .toArray(String[]::new);
        }
        if (args.length != 3 && args.length != 5 && args.length != 7) {
            throw new IllegalArgumentException(
                    "Usage: SweepAnalogDc j2_ratio j1_spec_list outDir [t_pre_ns dt_out_ns [t_sot2_on_ns rtol]]");
        }
        double j2 = nonnegative(args[0]);
        Path outDir = Path.of(args[2]);
        double tPre = args.length >= 5 ? nonnegative(args[3]) : 0.2;
        double dtOut = args.length >= 5 ? nonnegative(args[4]) : 0.1;
        double tSot2On = args.length == 7 ? nonnegative(args[5]) : 0.0;
        String rtol = args.length == 7 ? args[6] : "1e-3";
        if (nonnegative(rtol) == 0) {
            throw new IllegalArgumentException("Expected positive rtol");
        }
        if (dtOut == 0) {
            throw new IllegalArgumentException("Expected positive dt_out_ns");
        }
        String[] specs = args[1].split(",", -1);
        double[][] points = new double[specs.length][2];
        for (int i = 0; i < specs.length; i++) {
            String[] fields = specs[i].split(":", -1);
            if (fields.length != 2) {
                throw new IllegalArgumentException("Expected j1_ratio:t_end_ns, got " + specs[i]);
            }
            double j1 = nonnegative(fields[0]);
            double end = nonnegative(fields[1]);
            double steps = end / dtOut;
            if (end == 0 || steps >= Integer.MAX_VALUE - 1 || Math.abs(steps - Math.round(steps)) >= 1e-9) {
                throw new IllegalArgumentException("Expected positive t_end_ns aligned with dt_out_ns: " + specs[i]);
            }
            points[i] = new double[]{j1, end};
        }
        for (double[] point : points) {
            runPoint(j2, point[0], tPre, point[1], dtOut, tSot2On, rtol, outDir);
        }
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

    private static void runPoint(double j2, double j1, double tPre, double end, double dtOut,
            double tSot2On, String rtol, Path outDir) throws IOException {
        double je1 = j1 * J0;
        double je2 = j2 * J0;
        if (!Double.isFinite(je1) || !Double.isFinite(je2)) {
            throw new IllegalArgumentException("Current density exceeds numeric range");
        }
        int frames = (int) Math.round(end / dtOut) + 1;
        String timeList = "range(0," + fmt(dtOut) + "," + fmt(end) + ")";
        String tag = ModelUtil.uniquetag("SweepAnalogDc");
        double[][] values;
        double solveSec;
        try {
            Model model = ModelUtil.loadCopy(tag, MODEL_PATH);
            model.param().group("par7").set("Je_sot1", fmtSci(je1) + "[A/m^2]");
            model.param().group("par8").set("Je_sot2", fmtSci(je2) + "[A/m^2]");
            double evaluatedJe2 = model.param().evaluate("Je_sot2");
            if (!(Math.abs(evaluatedJe2 - je2) < 1.0)) {
                throw new IOException("Je_sot2 mismatch: expected " + je2 + ", got " + evaluatedJe2);
            }
            String sot1Midpoint = BigDecimal.valueOf(tPre).add(new BigDecimal("0.05")).stripTrailingZeros()
                    .toPlainString();
            model.component("comp1").variable("var6").set("p_sot1",
                    j1 == 0 ? "0" : "flc2hs(t-" + sot1Midpoint + "[ns],0.05[ns])");
            String sot2Midpoint = BigDecimal.valueOf(tSot2On).add(new BigDecimal("0.05")).stripTrailingZeros()
                    .toPlainString();
            model.component("comp1").variable("var7").set("p_sot2",
                    j2 == 0 ? "0" : "flc2hs(t-" + sot2Midpoint + "[ns],0.05[ns])");

            configureTimeSolver(model, timeList, rtol);
            model.component("comp1").geom("geom1").run();
            model.component("comp1").mesh("mesh1").run();
            model.sol("sol1").clearSolutionData();
            model.sol("sol1").runFromTo("st1", "v1", false);
            configureTimeSolver(model, timeList, rtol);
            long start = System.nanoTime();
            model.study("std1").run();
            solveSec = (System.nanoTime() - start) / 1e9;

            int solvedFrames = model.sol("sol1").getPVals().length;
            if (solvedFrames != frames) {
                throw new IOException("Expected " + frames + " frames, got " + solvedFrames);
            }
            values = evaluate(model, frames);
        } finally {
            ModelUtil.remove(tag);
        }

        writeResults(outDir, j2, j1, je2, je1, tPre, end, dtOut, solveSec, values);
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

    private static void writeResults(Path outDir, double j2, double j1, double je2, double je1, double tPre,
            double end, double dtOut, double solveSec, double[][] values) throws IOException {
        int frames = values[0].length;
        int last = frames - 1;
        int tailCount = (int) Math.min(frames, Math.round(0.5 / dtOut) + 1);
        double minX = Double.POSITIVE_INFINITY;
        double maxX = Double.NEGATIVE_INFINITY;
        double maxAbsV = 0;
        for (int i = frames - tailCount; i < frames; i++) {
            minX = Math.min(minX, values[0][i]);
            maxX = Math.max(maxX, values[0][i]);
            maxAbsV = Math.max(maxAbsV, Math.abs(values[1][i]));
        }
        double dx = maxX - minX;
        boolean converged = maxAbsV < 0.3 && dx < 0.2;

        Path seriesDir = Files.createDirectories(outDir.resolve("series"));
        Path series = seriesDir.resolve("dc_j2_" + fmt(j2) + "_j1_" + fmt(j1) + ".csv");
        BigDecimal outputStep = BigDecimal.valueOf(dtOut);
        try (BufferedWriter writer = Files.newBufferedWriter(series)) {
            writer.write(SERIES_HEADER);
            writer.newLine();
            for (int i = 0; i < frames; i++) {
                writer.write(outputStep.multiply(BigDecimal.valueOf(i)).stripTrailingZeros().toPlainString());
                for (double[] observable : values) {
                    writer.write("," + observable[i]);
                }
                writer.newLine();
            }
        }

        String row = String.format(Locale.ROOT, "%s,%s,%s,%s,%s,%s,%s,%d,%.3f,%s,%s,%s,%s,%b,"
                + "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s", fmt(j2), fmt(j1), j2 == 0 ? "" : j1 / j2,
                je2, je1, fmt(tPre), fmt(end), frames, solveSec, values[0][last], values[1][last], maxAbsV, dx,
                converged, values[2][last], values[3][last], values[4][last], values[8][last], values[9][last],
                values[10][last], values[5][last], values[6][last], values[7][last], values[13][last]);
        Path summary = outDir.resolve("summary_phase1a.csv");
        List<String> rows = Files.exists(summary) ? Files.readAllLines(summary)
                : new java.util.ArrayList<>(List.of(SUMMARY_HEADER));
        if (rows.isEmpty() || !SUMMARY_HEADER.equals(rows.get(0))) {
            throw new IOException("Unexpected summary header in " + summary);
        }
        int index = 1;
        for (; index < rows.size(); index++) {
            String[] existing = rows.get(index).split(",", 3);
            if (Math.abs(Double.parseDouble(existing[0]) - j2) <= 1e-9
                    && Math.abs(Double.parseDouble(existing[1]) - j1) <= 1e-9) {
                rows.set(index, row);
                break;
            }
        }
        if (index == rows.size()) {
            rows.add(row);
        }
        Files.write(summary, rows);
        System.out.printf(Locale.ROOT,
                "j2=%s j1=%s end=%s ns frames=%d solve=%.3f s xEnd=%.3f nm vTail=%.3f m/s dxTail=%.3f nm converged=%b%n",
                fmt(j2), fmt(j1), fmt(end), frames, solveSec, values[0][last], maxAbsV, dx, converged);
    }
}
