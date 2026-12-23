import com.comsol.model.Model;
import com.comsol.model.util.ModelUtil;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Arrays;
import java.util.Locale;

public class RunStage3Final10Cyc {
    private static final Path ROOT = Path.of("C:/Users/28960/COMSOL_Workspaces/Micromagnetics");
    private static final int FRAME_COUNT = 581;
    private static final double DT_OUT = 0.05;
    private static final String TIME_LIST = "range(0,0.05,29)";
    private static final String[] PARAMETER_GROUPS = {"par7", "par8", "par9"};
    private static final String[] MTJ = {
        "time", "mzAvg_mtj", "fP_mtj", "fAP_mtj", "Rnorm_mtj", "Rsw_mtj", "rdev_mtj"
    };
    private static final String[] DW = {"time", "xDW_dw [nm]", "vDW_dw [m/s]"};
    private static final String CSV_HEADER =
            "t_ns,xDW_nm,vDW_ms,mzAvg_mtj,fP_mtj,fAP_mtj,Rnorm_mtj,Rsw_mtj,rdev_mtj";

    public static void main(String[] args) throws IOException {
        Path templates = ROOT.resolve("models/templates");
        Path target = templates.resolve("Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph");
        Path temporary = templates.resolve("_tmp_stage3.mph");
        String[] plotGroups;
        String[][] parameterGroups;

        Model model = ModelUtil.load("Stage3", target.toString());
        try {
            plotGroups = model.result().tags().clone();
            System.out.println("Existing plot groups = " + Arrays.toString(plotGroups));
            configurePulses(model);
            configureTimeSolver(model);
            model.component("comp1").geom("geom1").run();
            model.component("comp1").mesh("mesh1").run();
            model.sol("sol1").clearSolutionData();
            model.sol("sol1").runFromTo("st1", "v1", false);
            configureTimeSolver(model);
            long t0 = System.currentTimeMillis();
            model.study("std1").run();
            double solveSec = (System.currentTimeMillis() - t0) / 1000.0;
            verifySolution(model);

            calibrateMtj(model);
            model.sol("sol1").updateSolution();
            verifySolution(model);
            model.result().numerical("gev1").setResult();
            model.result().numerical("gev2").setResult();
            double[][] mtj = model.result().table("tbl1").getReal();
            double[][] dw = model.result().table("tbl2").getReal();
            verifyTables(mtj, dw);
            verifyPulses(evaluate(model, "p_sot1", "p_sot2"));
            require(Arrays.equals(plotGroups, model.result().tags()), "Plot group tags changed");
            parameterGroups = Arrays.stream(PARAMETER_GROUPS)
                    .map(tag -> snapshotParameters(model, tag)).toArray(String[][]::new);

            var calibration = model.param().group("par9");
            System.out.printf(Locale.ROOT,
                    "Solve time = %.3f s, fPmin_mtj = %s, fPmax_mtj = %s, TMRsw_mtj = %.12g%n",
                    solveSec, calibration.get("fPmin_mtj"), calibration.get("fPmax_mtj"),
                    model.param().evaluate("TMRsw_mtj"));
            printExtrema("tbl1", MTJ, mtj);
            printExtrema("tbl2", DW, dw);
            printStability(mtj, dw);
            writeCsv(mtj, dw);
            model.save(temporary.toString());
        } finally {
            ModelUtil.remove("Stage3");
        }

        require(Files.size(temporary) > 900_000_000L, "Incomplete model save: " + temporary);
        Model saved = ModelUtil.load("Stage3Verify", temporary.toString());
        try {
            verifySolution(saved);
            for (int i = 0; i < PARAMETER_GROUPS.length; i++) {
                String tag = PARAMETER_GROUPS[i];
                require(Arrays.equals(parameterGroups[i], snapshotParameters(saved, tag)),
                        "Saved parameters changed in " + tag);
            }
            verifyTables(saved.result().table("tbl1").getReal(), saved.result().table("tbl2").getReal());
            require(Arrays.equals(plotGroups, saved.result().tags()), "Saved plot group tags changed");
        } finally {
            ModelUtil.remove("Stage3Verify");
        }
        Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        System.out.println("Verified and saved " + Files.size(target) + " bytes");
    }

    private static void configurePulses(Model model) {
        var sot1 = model.param().group("par7");
        sot1.set("ton_sot1", "1[ns]", "Start time of first local SOT 1 pulse");
        sot1.set("Tp_sot1", "1.35[ns]", "Pulse duration of local SOT 1");
        sot1.set("Tgap_sot1", "0.05[ns]", "Relaxation gap between alternating local SOT pulses");
        sot1.set("T_sot1", "2*(Tp_sot1+Tgap_sot1)", "Repetition period of local SOT 1 pulse train");
        sot1.set("N_sot1", "10", "Number of pulses in local SOT 1 train");

        var sot2 = model.param().group("par8");
        sot2.set("ton_sot2", "ton_sot1+Tp_sot1+Tgap_sot1", "Start time of first local SOT 2 pulse");
        sot2.set("Tp_sot2", "Tp_sot1", "Pulse duration of local SOT 2");
        sot2.set("T_sot2", "T_sot1", "Repetition period of local SOT 2 pulse train");
        sot2.set("N_sot2", "N_sot1", "Number of pulses in local SOT 2 train");
    }

    private static void calibrateMtj(Model model) throws IOException {
        double[] fractions = evaluate(model, "fP_mtj")[0];
        var extrema = Arrays.stream(fractions).summaryStatistics();
        double fPmin = extrema.getMin();
        double fPmax = extrema.getMax();
        require(fPmin >= 0 && fPmax <= 1 && fPmax > fPmin, "Invalid fP_mtj extrema");
        var calibration = model.param().group("par9");
        calibration.set("fPmin_mtj", String.format(Locale.ROOT, "%.12g", fPmin),
                calibration.descr("fPmin_mtj"));
        calibration.set("fPmax_mtj", String.format(Locale.ROOT, "%.12g", fPmax),
                calibration.descr("fPmax_mtj"));
    }

    private static String[] snapshotParameters(Model model, String tag) {
        var group = model.param().group(tag);
        return Arrays.stream(group.varnames()).sorted()
                .flatMap(name -> java.util.stream.Stream.of(name, group.get(name), group.descr(name)))
                .toArray(String[]::new);
    }

    private static void verifyTables(double[][] mtj, double[][] dw) throws IOException {
        verifyTable(mtj, MTJ.length, "tbl1");
        verifyTable(dw, DW.length, "tbl2");
        double minRdev = Double.POSITIVE_INFINITY;
        double maxRdev = Double.NEGATIVE_INFINITY;
        for (int i = 0; i < FRAME_COUNT; i++) {
            double fP = mtj[i][2];
            double fAP = mtj[i][3];
            require(fP >= 0 && fP <= 1 && fAP >= 0 && fAP <= 1 && Math.abs(fP + fAP - 1) < 1e-12,
                    "Invalid state fractions at frame " + i);
            minRdev = Math.min(minRdev, mtj[i][6]);
            maxRdev = Math.max(maxRdev, mtj[i][6]);
        }
        require(Math.abs(minRdev) < 1e-6 && Math.abs(maxRdev - 1) < 1e-6,
                "Unexpected rdev_mtj extrema: " + minRdev + ", " + maxRdev);
        require(Math.abs(dw[0][1] - 420.0) < 0.5, "Unexpected initial DW position: " + dw[0][1]);
    }

    private static void verifyTable(double[][] rows, int columns, String tag) throws IOException {
        require(rows.length == FRAME_COUNT, tag + " must contain " + FRAME_COUNT + " rows");
        for (double[] row : rows) {
            require(row.length == columns && Arrays.stream(row).allMatch(Double::isFinite),
                    tag + " must contain " + columns + " finite columns per row");
        }
        double toNs = Math.abs(rows[1][0] - DT_OUT) <= 1e-12 ? 1.0 : 1e9;
        for (int i = 0; i < FRAME_COUNT; i++) {
            require(Math.abs(rows[i][0] * toNs - i * DT_OUT) <= 1e-9,
                    tag + " unexpected time at frame " + i + ": " + rows[i][0]);
        }
    }

    private static void verifyPulses(double[][] pulses) throws IOException {
        verifyPulseFrame(pulses, 10, 0);
        for (int k = 0; k < 10; k++) {
            int offset = 56 * k;
            verifyPulseFrame(pulses, 33 + offset, 1);
            verifyPulseFrame(pulses, 47 + offset, 0);
            verifyPulseFrame(pulses, 48 + offset, 0);
            verifyPulseFrame(pulses, 61 + offset, 2);
            verifyPulseFrame(pulses, 75 + offset, 0);
            verifyPulseFrame(pulses, 76 + offset, 0);
        }
    }

    private static void printExtrema(String tag, String[] columns, double[][] rows) {
        for (int j = 0; j < columns.length; j++) {
            int column = j;
            var extrema = Arrays.stream(rows).mapToDouble(row -> row[column]).summaryStatistics();
            System.out.printf(Locale.ROOT, "%s %s min = %.12g, max = %.12g%n",
                    tag, columns[j], extrema.getMin(), extrema.getMax());
        }
    }

    private static void printStability(double[][] mtj, double[][] dw) {
        int[] checkpoints = {47, 48, 75, 76};
        String[] labels = {"sot1_off", "rel1_end", "sot2_off", "rel2_end"};
        double[] targetX = {380.0, 420.0};
        var endX = new java.util.DoubleSummaryStatistics[]{
            new java.util.DoubleSummaryStatistics(), new java.util.DoubleSummaryStatistics()
        };
        var endMz = new java.util.DoubleSummaryStatistics[]{
            new java.util.DoubleSummaryStatistics(), new java.util.DoubleSummaryStatistics()
        };
        double maxAbsVoff = 0;
        double maxPosErr = 0;
        System.out.println("cycle,checkpoint," + CSV_HEADER);
        for (int k = 0; k < 10; k++) {
            for (int j = 0; j < checkpoints.length; j++) {
                int frame = checkpoints[j] + 56 * k;
                System.out.println((k + 1) + "," + labels[j] + "," + csvRow(mtj, dw, frame));
                if (j % 2 == 0) {
                    maxAbsVoff = Math.max(maxAbsVoff, Math.abs(dw[frame][2]));
                } else {
                    int pulse = j / 2;
                    double x = dw[frame][1];
                    maxPosErr = Math.max(maxPosErr, Math.abs(x - targetX[pulse]));
                    endX[pulse].accept(x);
                    endMz[pulse].accept(mtj[frame][1]);
                }
            }
        }
        double worstSot1Mz = endMz[0].getMax();
        double worstSot2Mz = endMz[1].getMin();
        double spreadX = Arrays.stream(endX).mapToDouble(s -> s.getMax() - s.getMin()).max().orElseThrow();
        double spreadMz = Arrays.stream(endMz).mapToDouble(s -> s.getMax() - s.getMin()).max().orElseThrow();
        boolean c1 = maxAbsVoff < 5.0;
        boolean c2 = maxPosErr <= 3.0;
        boolean c3 = worstSot1Mz <= -0.65 && worstSot2Mz >= 0.65;
        boolean c4 = spreadX < 1.5 && spreadMz < 0.03;
        System.out.printf(Locale.ROOT,
                "maxAbsVoff = %.12g m/s, maxPosErr = %.12g nm, worstSot1Mz = %.12g, "
                + "worstSot2Mz = %.12g, spreadX = %.12g nm, spreadMz = %.12g%n",
                maxAbsVoff, maxPosErr, worstSot1Mz, worstSot2Mz, spreadX, spreadMz);
        System.out.printf("Soft criteria: c1=%b, c2=%b, c3=%b, c4=%b, verdict=%s%n",
                c1, c2, c3, c4, c1 && c2 && c3 && c4 ? "PASS" : "FAIL");
    }

    private static void writeCsv(double[][] mtj, double[][] dw) throws IOException {
        Path csv = ROOT.resolve("exports/pulse_sweep/final/final_Tp1.35_Tgap0.05_N10.csv");
        Files.createDirectories(csv.getParent());
        try (var writer = Files.newBufferedWriter(csv)) {
            writer.write(CSV_HEADER);
            writer.newLine();
            for (int frame = 0; frame < FRAME_COUNT; frame++) {
                writer.write(csvRow(mtj, dw, frame));
                writer.newLine();
            }
        }
    }

    private static String csvRow(double[][] mtj, double[][] dw, int frame) {
        var row = new StringBuilder().append(Math.round(frame * DT_OUT * 1e6) / 1e6)
                .append(',').append(dw[frame][1]).append(',').append(dw[frame][2]);
        for (int j = 1; j < MTJ.length; j++) {
            row.append(',').append(mtj[frame][j]);
        }
        return row.toString();
    }

    private static void configureTimeSolver(Model model) {
        var timeStudy = model.study("std1").feature("time");
        timeStudy.set("tunit", "ns");
        timeStudy.set("tlist", TIME_LIST);
        timeStudy.set("usertol", "on");
        timeStudy.set("rtol", "1e-3");
        var timeSolver = model.sol("sol1").feature("t1");
        timeSolver.set("tunit", "ns");
        timeSolver.set("tlist", TIME_LIST);
        timeSolver.set("rtol", "1e-3");
        timeSolver.set("tstepsgenalpha", "strict");
        timeSolver.set("maxstepconstraintgenalpha", "const");
        timeSolver.set("maxstepgenalpha", "0.05[ns]");
    }

    private static double[][] evaluate(Model model, String... expressions) throws IOException {
        var numerical = model.result().numerical();
        String tag = numerical.uniquetag("gevStage3Check");
        var evaluation = numerical.create(tag, "EvalGlobal");
        try {
            evaluation.set("data", "dset1");
            evaluation.set("innerinput", "all");
            evaluation.set("expr", expressions);
            double[][] values = evaluation.getReal();
            require(values.length == expressions.length, "Unexpected EvalGlobal expression count");
            for (double[] series : values) {
                require(series.length == FRAME_COUNT && Arrays.stream(series).allMatch(Double::isFinite),
                        "Expected " + FRAME_COUNT + " finite values in each EvalGlobal series");
            }
            return values;
        } finally {
            numerical.remove(tag);
        }
    }

    private static void verifyPulseFrame(double[][] pulses, int frame, int activePulse) throws IOException {
        for (int pulse = 1; pulse <= 2; pulse++) {
            double value = pulses[pulse - 1][frame];
            require(pulse == activePulse ? value > 0.9999 : Math.abs(value) < 1e-9,
                    "Unexpected p_sot" + pulse + " at frame " + frame + ": " + value);
        }
    }

    private static void verifySolution(Model model) throws IOException {
        int count = model.sol("sol1").getPVals().length;
        require(count == FRAME_COUNT, "Expected " + FRAME_COUNT + " sol1 parameter values, found " + count);
    }

    private static void require(boolean condition, String message) throws IOException {
        if (!condition) {
            throw new IOException(message);
        }
    }

}
