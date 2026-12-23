import com.comsol.model.Model;
import com.comsol.model.util.ModelUtil;
import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.Arrays;
import java.util.Locale;

public class SweepPulseTiming {
    private static final String MODEL_PATH =
            "C:/Users/28960/COMSOL_Workspaces/Micromagnetics/models/templates/"
            + "Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph";
    private static final String SERIES_HEADER =
            "t_ns,xDW_nm,vDW_ms,mzAvg_mtj,fP_mtj,fAP_mtj,Rnorm_mtj,p_sot1,p_sot2,cant_dw";
    private static final String SUMMARY_HEADER =
            "Tp_ns,Tgap_ns,N_cyc,T_cyc_ns,t_end_ns,frames,solve_s,max_abs_v_off_ms,max_pos_err_nm,"
            + "worst_sot1_mz,worst_sot2_mz,spread_x_nm,spread_mz,max_cant_end,TMRsw_local,"
            + "c1_voff,c2_pos,c3_mz,c4_rep,verdict";

    public static void main(String[] args) throws IOException {
        if (args.length != 4 && args.length != 5) {
            throw new IllegalArgumentException("Usage: SweepPulseTiming Tp_ns Tgap_ns N_cyc outDir [dt_out_ns]");
        }
        double tp = Double.parseDouble(args[0]);
        double gap = Double.parseDouble(args[1]);
        int cycles = Integer.parseInt(args[2]);
        Path outDir = Path.of(args[3]);
        double dtOut = isGridAligned(tp, 0.1) && isGridAligned(gap, 0.1) ? 0.1 : 0.05;
        if (args.length == 5) {
            dtOut = Double.parseDouble(args[4]);
        }
        if (!(Double.isFinite(dtOut) && dtOut > 0 && dtOut <= 0.1 + 1e-12
                && isGridAligned(1.0, dtOut) && isGridAligned(tp, dtOut) && isGridAligned(gap, dtOut))) {
            throw new IllegalArgumentException("Expected dt_out_ns in (0, 0.1] aligned with 1 ns, Tp, and Tgap");
        }
        double period = 2.0 * (tp + gap);
        double ton2 = 1.0 + tp + gap;
        double end = 1.0 + cycles * period;
        if (!Double.isFinite(end) || tp <= 0 || gap < 0 || cycles < 1
                || end / dtOut >= Integer.MAX_VALUE || Math.round(end / dtOut) >= Integer.MAX_VALUE) {
            throw new IllegalArgumentException("Expected positive Tp and N, nonnegative Tgap, and a finite time grid");
        }
        int frames = (int) Math.round(end / dtOut) + 1;
        String timeList = "range(0," + fmt(dtOut) + "," + fmt(end) + ")";
        String tag = ModelUtil.uniquetag("SweepPulseTiming");
        Model model = ModelUtil.loadCopy(tag, MODEL_PATH);
        double solveSec;
        double[][] values;
        try {
            var par7 = model.param().group("par7");
            par7.set("ton_sot1", "1[ns]");
            par7.set("Tp_sot1", fmt(tp) + "[ns]");
            par7.set("Tgap_sot1", fmt(gap) + "[ns]");
            par7.set("T_sot1", fmt(period) + "[ns]");
            par7.set("N_sot1", String.valueOf(cycles));
            var par8 = model.param().group("par8");
            par8.set("ton_sot2", fmt(ton2) + "[ns]");
            par8.set("Tp_sot2", "Tp_sot1");
            par8.set("T_sot2", "T_sot1");
            par8.set("N_sot2", "N_sot1");

            configureTimeSolver(model, timeList);
            model.component("comp1").geom("geom1").run();
            model.component("comp1").mesh("mesh1").run();
            model.sol("sol1").clearSolutionData();
            model.sol("sol1").runFromTo("st1", "v1", false);
            configureTimeSolver(model, timeList);
            long t0 = System.currentTimeMillis();
            model.study("std1").run();
            solveSec = (System.currentTimeMillis() - t0) / 1000.0;

            int solvedFrames = model.sol("sol1").getPVals().length;
            if (solvedFrames != frames) {
                throw new IOException("Expected " + frames + " frames, got " + solvedFrames);
            }
            values = evaluate(model, frames);
        } finally {
            ModelUtil.remove(tag);
        }

        writeResults(outDir, tp, gap, cycles, period, end, dtOut, solveSec, values);
    }

    private static boolean isGridAligned(double v, double step) {
        return Math.abs(v / step - Math.round(v / step)) < 1e-9;
    }

    private static String fmt(double v) {
        return String.format(Locale.ROOT, "%.6f", v).replaceAll("0+$", "").replaceAll("\\.$", "");
    }

    private static void configureTimeSolver(Model model, String timeList) {
        var time = model.study("std1").feature("time");
        time.set("tunit", "ns");
        time.set("tlist", timeList);
        time.set("usertol", "on");
        time.set("rtol", "1e-3");
        var solver = model.sol("sol1").feature("t1");
        solver.set("tunit", "ns");
        solver.set("tlist", timeList);
        solver.set("rtol", "1e-3");
        solver.set("tstepsgenalpha", "strict");
        solver.set("maxstepconstraintgenalpha", "const");
        solver.set("maxstepgenalpha", "0.05[ns]");
    }

    private static double[][] evaluate(Model model, int expectedFrames) throws IOException {
        String[] expr = {"xDW_dw", "vDW_dw", "mzAvg_mtj", "fP_mtj", "fAP_mtj", "Rnorm_mtj",
                "p_sot1", "p_sot2", "int_dw((m1Z+m2Z)*dtang(m1Z,x)^2)/int_dw(dtang(m1Z,x)^2)"};
        String[] unit = {"nm", "m/s", "1", "1", "1", "1", "1", "1", "1"};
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
                throw new IOException("Expected nine EvalGlobal series, got " + values.length);
            }
            for (int j = 0; j < expr.length; j++) {
                if (values[j].length != expectedFrames || !Arrays.stream(values[j]).allMatch(Double::isFinite)) {
                    throw new IOException("Expected " + expectedFrames + " finite values for " + expr[j]);
                }
            }
            if (Math.abs(values[0][0]) < 1e-3) {
                for (int i = 0; i < expectedFrames; i++) {
                    values[0][i] *= 1e9;
                    if (!Double.isFinite(values[0][i])) {
                        throw new IOException("Nonfinite xDW after conversion at frame " + i);
                    }
                }
            }
            return values;
        } finally {
            numerical.remove(tag);
        }
    }

    private static void writeResults(Path outDir, double tp, double gap, int cycles, double period,
            double end, double dtOut, double solveSec, double[][] values) throws IOException {
        double[] x = values[0];
        double[] v = values[1];
        double[] mz = values[2];
        double[] cant = values[8];
        double maxAbsVoff = 0;
        double maxPosErr = 0;
        double maxCantEnd = 0;
        double[] minX = {Double.POSITIVE_INFINITY, Double.POSITIVE_INFINITY};
        double[] maxX = {Double.NEGATIVE_INFINITY, Double.NEGATIVE_INFINITY};
        double[] minMz = minX.clone();
        double[] maxMz = maxX.clone();
        String[] labels = {"sot1_off", "rel1_end", "sot2_off", "rel2_end"};
        StringBuilder table = new StringBuilder("cycle,checkpoint," + SERIES_HEADER);
        table.append(System.lineSeparator());
        for (int k = 0; k < cycles; k++) {
            double start = 1.0 + k * period;
            int i1off = (int) Math.round((start + tp) / dtOut);
            int i1end = (int) Math.round((start + tp + gap) / dtOut);
            int i2off = (int) Math.round((start + 2.0 * tp + gap) / dtOut);
            int i2end = (int) Math.round((1.0 + (k + 1) * period) / dtOut);
            maxAbsVoff = Math.max(maxAbsVoff, Math.max(Math.abs(v[i1off]), Math.abs(v[i2off])));
            maxPosErr = Math.max(maxPosErr, Math.max(Math.abs(x[i1end] - 380.0), Math.abs(x[i2end] - 420.0)));
            maxCantEnd = Math.max(maxCantEnd, Math.max(Math.abs(cant[i1end]), Math.abs(cant[i2end])));
            int[] checkpoints = {i1off, i1end, i2off, i2end};
            for (int j = 0; j < checkpoints.length; j++) {
                table.append(k + 1).append(',').append(labels[j]).append(',');
                table.append(seriesRow(values, checkpoints[j], dtOut)).append(System.lineSeparator());
            }
            for (int j = 0; j < 2; j++) {
                int frame = checkpoints[2 * j + 1];
                minX[j] = Math.min(minX[j], x[frame]);
                maxX[j] = Math.max(maxX[j], x[frame]);
                minMz[j] = Math.min(minMz[j], mz[frame]);
                maxMz[j] = Math.max(maxMz[j], mz[frame]);
            }
        }
        double worstSot1Mz = maxMz[0];
        double worstSot2Mz = minMz[1];
        double spreadX = Math.max(maxX[0] - minX[0], maxX[1] - minX[1]);
        double spreadMz = Math.max(maxMz[0] - minMz[0], maxMz[1] - minMz[1]);
        double fPmin = Arrays.stream(values[3]).min().orElseThrow();
        double fPmax = Arrays.stream(values[3]).max().orElseThrow();
        double tmrSw = (fPmax - fPmin) * 1.5 / (1.0 + fPmin * 1.5);
        boolean c1 = maxAbsVoff < 5.0;
        boolean c2 = maxPosErr <= 3.0;
        // Steady-state 20 nm DW pinned at 381/419 nm saturates around |mzAvg_mtj| ~ 0.67.
        boolean c3 = worstSot1Mz <= -0.65 && worstSot2Mz >= 0.65;
        boolean c4 = spreadX < 1.5 && spreadMz < 0.03;
        String verdict = c1 && c2 && c3 && c4 ? "PASS" : "FAIL";
        String row = String.join(",", fmt(tp), fmt(gap), String.valueOf(cycles), fmt(period), fmt(end),
                String.valueOf(x.length), Double.toString(solveSec), Double.toString(maxAbsVoff),
                Double.toString(maxPosErr), Double.toString(worstSot1Mz), Double.toString(worstSot2Mz),
                Double.toString(spreadX), Double.toString(spreadMz), Double.toString(maxCantEnd),
                Double.toString(tmrSw), Boolean.toString(c1), Boolean.toString(c2), Boolean.toString(c3),
                Boolean.toString(c4), verdict);

        Path seriesDir = outDir.resolve("sweeps");
        Files.createDirectories(seriesDir);
        Path series = seriesDir.resolve("sweep_Tp" + fmt(tp) + "_Tgap" + fmt(gap) + "_N" + cycles + ".csv");
        try (BufferedWriter writer = Files.newBufferedWriter(series)) {
            writer.write(SERIES_HEADER);
            writer.newLine();
            for (int i = 0; i < x.length; i++) {
                writer.write(seriesRow(values, i, dtOut));
                writer.newLine();
            }
        }
        Path summary = outDir.resolve("summary.csv");
        try (BufferedWriter writer = Files.newBufferedWriter(summary, StandardOpenOption.CREATE,
                StandardOpenOption.APPEND)) {
            if (Files.size(summary) == 0) {
                writer.write(SUMMARY_HEADER);
                writer.newLine();
            }
            writer.write(row);
            writer.newLine();
        }
        System.out.printf(Locale.ROOT, "%s Tp=%s ns Tgap=%s ns N=%d frames=%d solve=%.3f s "
                + "c1=%b c2=%b c3=%b c4=%b%n", verdict, fmt(tp), fmt(gap), cycles, x.length,
                solveSec, c1, c2, c3, c4);
        System.out.print(table);
    }

    private static String seriesRow(double[][] values, int frame, double dtOut) {
        StringBuilder row = new StringBuilder(Double.toString(Math.round(frame * dtOut * 1e6) / 1e6));
        for (double[] expression : values) {
            row.append(',').append(expression[frame]);
        }
        return row.toString();
    }
}
