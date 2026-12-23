import com.comsol.model.Model;
import com.comsol.model.NumericalFeature;
import com.comsol.model.util.ModelUtil;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Arrays;
import java.util.Locale;

public class RunMtj10Cycles {
    private static final int FRAME_COUNT = 331;
    private static final String TIME_LIST = "range(0,0.1,33)";
    private static final String MIN_DESCRIPTION =
            "Minimum P-state fraction inside MTJ over simulated cycle train";
    private static final String MAX_DESCRIPTION =
            "Maximum P-state fraction inside MTJ over simulated cycle train";
    private static final String[] READOUTS =
            {"mzAvg_mtj", "fP_mtj", "fAP_mtj", "Rnorm_mtj", "Rsw_mtj", "rdev_mtj"};
    private static final String[] READOUT_DESCRIPTIONS = {
        "Normalized average m1Z inside MTJ window",
        "Parallel (P) state fraction inside MTJ window",
        "Antiparallel (AP) state fraction inside MTJ window",
        "Normalized MTJ resistance R(t)/RP under nominal TMR0",
        "Normalized MTJ resistance R(t)/Rmin referenced to model extreme P state",
        "0-to-1 normalized resistance state between model extreme P (0) and AP (1) states"
    };

    public static void main(String[] args) throws IOException {
        Path templates = Path.of("C:/Users/28960/COMSOL_Workspaces/Micromagnetics/models/templates");
        Path target = templates.resolve("Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph");
        Path temporary = templates.resolve("_tmp_10cyc.mph");

        Model model = ModelUtil.load("Mtj10Cyc", target.toString());
        String[] plotGroups;
        String[][] parameterNames;
        String[][] parameterValues;
        String[][] variableNames;
        String[][] variableValues;
        try {
            plotGroups = model.result().tags();
            configurePulse(model, 1, "1[ns]", "3.2[ns]", "10");
            configurePulse(model, 2, "2.6[ns]", "T_sot1", "N_sot1");
            configureMtj(model);

            configureTimeSolver(model);
            model.component("comp1").geom("geom1").run();
            model.component("comp1").mesh("mesh1").run();
            model.sol("sol1").clearSolutionData();
            model.sol("sol1").runFromTo("st1", "v1", false);
            configureTimeSolver(model);
            long tStart = System.currentTimeMillis();
            model.study("std1").run();
            long elapsedMs = System.currentTimeMillis() - tStart;
            verifySolution(model);

            double[] fractions = evaluate(model, "fP_mtj")[0];
            double fPmin = Arrays.stream(fractions).min().orElseThrow();
            double fPmax = Arrays.stream(fractions).max().orElseThrow();
            require(fPmin >= 0 && fPmax <= 1 && fPmax > fPmin, "Invalid fP_mtj extrema");
            var parameters = model.param().group("par9");
            parameters.set("fPmin_mtj", String.format(Locale.ROOT, "%.12g", fPmin), MIN_DESCRIPTION);
            parameters.set("fPmax_mtj", String.format(Locale.ROOT, "%.12g", fPmax), MAX_DESCRIPTION);
            model.sol("sol1").updateSolution();
            verifySolution(model);

            configureReadout(model);
            double[][] rows = model.result().table("tbl1").getReal();
            double[][] extrema = verifyTable(rows);
            verifyPulses(evaluate(model, "p_sot1", "p_sot2"));
            require(Arrays.equals(plotGroups, model.result().tags()), "Plot group tags changed");

            parameterNames = new String[3][];
            parameterValues = new String[3][];
            variableNames = new String[3][];
            variableValues = new String[3][];
            for (int i = 0; i < 3; i++) {
                var group = model.param().group("par" + (7 + i));
                var variables = model.component("comp1").variable("var" + (6 + i));
                parameterNames[i] = group.varnames();
                parameterValues[i] = Arrays.stream(parameterNames[i]).map(group::get).toArray(String[]::new);
                variableNames[i] = variables.varnames();
                variableValues[i] = Arrays.stream(variableNames[i]).map(variables::get).toArray(String[]::new);
            }

            System.out.printf(Locale.ROOT, "Solve time = %d ms%n", elapsedMs);
            System.out.printf(Locale.ROOT, "fPmin_mtj = %s, fPmax_mtj = %s, TMRsw_mtj = %.12g%n",
                    parameters.get("fPmin_mtj"), parameters.get("fPmax_mtj"),
                    model.param().evaluate("TMRsw_mtj"));
            printReadout(rows, extrema);
            model.save(temporary.toString());
        } finally {
            ModelUtil.remove("Mtj10Cyc");
        }

        require(Files.size(temporary) > 300_000_000L, "Incomplete model save: " + temporary);
        Model saved = ModelUtil.load("Mtj10CycVerify", temporary.toString());
        try {
            verifySolution(saved);
            for (int i = 0; i < 3; i++) {
                String parameterTag = "par" + (7 + i);
                var group = saved.param().group(parameterTag);
                require(Arrays.equals(parameterNames[i], group.varnames())
                        && Arrays.equals(parameterValues[i],
                                Arrays.stream(parameterNames[i]).map(group::get).toArray(String[]::new)),
                        "Saved parameters changed in " + parameterTag);
                String variableTag = "var" + (6 + i);
                var variables = saved.component("comp1").variable(variableTag);
                require(Arrays.equals(variableNames[i], variables.varnames())
                        && Arrays.equals(variableValues[i],
                                Arrays.stream(variableNames[i]).map(variables::get).toArray(String[]::new)),
                        "Saved variables changed in " + variableTag);
            }
            var table = saved.result().table("tbl1");
            require("MTJ Readout Table".equals(table.label()), "Saved table label changed");
            verifyTable(table.getReal());
            require(Arrays.equals(plotGroups, saved.result().tags()), "Saved plot group tags changed");
        } finally {
            ModelUtil.remove("Mtj10CycVerify");
        }

        Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        System.out.println("Verified and saved 331 solution values: " + Files.size(target) + " bytes");
    }

    private static void configurePulse(Model model, int pulse, String start, String period, String count) {
        String suffix = "_sot" + pulse;
        String name = "local SOT " + pulse;
        var parameters = model.param().group("par" + (6 + pulse));
        parameters.set("ton" + suffix, start, "Start time of first " + name + " pulse");
        parameters.set("T" + suffix, period, "Repetition period of " + name + " pulse train");
        parameters.set("N" + suffix, count, "Number of pulses in " + name + " train");

        var variables = model.component("comp1").variable("var" + (5 + pulse));
        variables.set("toff" + suffix, "ton@+(N@-1)*T@+Tp@".replace("@", suffix),
                "End time of last " + name + " pulse");
        variables.set("tau" + suffix, "mod(t-ton@,T@)".replace("@", suffix),
                "Local phase within " + name + " repetition period");
        String envelope = "if((t>=ton@)&&(t<=ton@+N@*T@),"
                + "flc2hs(tau@-tr@/2,tr@/2)*flc2hs((Tp@-tf@/2)-tau@,tf@/2),0)";
        variables.set("p" + suffix, envelope.replace("@", suffix),
                "Periodic smooth temporal pulse train for " + name);
    }

    private static void configureMtj(Model model) throws IOException {
        var parameters = model.param().group("par9");
        require("400[nm]".equals(parameters.get("xc_mtj")) && "30[nm]".equals(parameters.get("L_mtj")),
                "Unexpected MTJ window parameters");
        parameters.set("mrefZ_mtj", "1", "z-component of fixed reference layer magnetization in MTJ (+1: +z, -1: -z)");
        parameters.set("TMR0_mtj", "1.5", "Nominal intrinsic TMR ratio of MTJ (1.5 = 150%)");
        parameters.set("fPmin_mtj", "0.122494", MIN_DESCRIPTION);
        parameters.set("fPmax_mtj", "0.903057", MAX_DESCRIPTION);
        parameters.set("TMRsw_mtj", "(fPmax_mtj-fPmin_mtj)*TMR0_mtj/(1+fPmin_mtj*TMR0_mtj)",
                "Effective maximum switching TMR between model extreme AP/P states");

        var variables = model.component("comp1").variable("var8");
        require(!variables.get("mask_mtj").isBlank() && !variables.get("mzAvg_mtj").isBlank(),
                "Missing MTJ mask or average");
        variables.set("fP_mtj", "(1+mrefZ_mtj*mzAvg_mtj)/2", READOUT_DESCRIPTIONS[1]);
        variables.set("fAP_mtj", "1-fP_mtj", READOUT_DESCRIPTIONS[2]);
        variables.set("Rnorm_mtj", "(1+TMR0_mtj)/(1+fP_mtj*TMR0_mtj)", READOUT_DESCRIPTIONS[3]);
        variables.set("Rsw_mtj", "(1+fPmax_mtj*TMR0_mtj)/(1+fP_mtj*TMR0_mtj)", READOUT_DESCRIPTIONS[4]);
        variables.set("rdev_mtj", "(Rsw_mtj-1)/TMRsw_mtj", READOUT_DESCRIPTIONS[5]);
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
        String tag = numerical.uniquetag("gevMtjCheck");
        NumericalFeature evaluation = numerical.create(tag, "EvalGlobal");
        try {
            evaluation.set("data", "dset1");
            evaluation.set("innerinput", "all");
            evaluation.set("expr", expressions);
            double[][] values = evaluation.getReal();
            require(values.length == expressions.length, "Unexpected EvalGlobal expression count");
            for (double[] series : values) {
                require(series.length == FRAME_COUNT && Arrays.stream(series).allMatch(Double::isFinite),
                        "Expected 331 finite values in each EvalGlobal series");
            }
            return values;
        } finally {
            numerical.remove(tag);
        }
    }

    private static void configureReadout(Model model) {
        var results = model.result();
        if (!Arrays.asList(results.table().tags()).contains("tbl1")) {
            results.table().create("tbl1", "Table");
        }
        results.table("tbl1").label("MTJ Readout Table");
        if (!Arrays.asList(results.numerical().tags()).contains("gev1")) {
            results.numerical().create("gev1", "EvalGlobal");
        }
        var readout = results.numerical("gev1");
        readout.label("MTJ Readout Observables");
        readout.set("data", "dset1");
        readout.set("table", "tbl1");
        readout.set("innerinput", "all");
        readout.set("expr", READOUTS);
        readout.set("descr", READOUT_DESCRIPTIONS);
        readout.setResult();
    }

    private static double[][] verifyTable(double[][] rows) throws IOException {
        require(rows.length == FRAME_COUNT, "Expected 331 table rows, found " + rows.length);
        for (double[] row : rows) {
            require(row.length == 7 && Arrays.stream(row).allMatch(Double::isFinite),
                    "Expected seven finite columns in each table row");
        }
        double secondsPerTableTimeUnit = Math.abs(rows[1][0] - 0.1) <= 1e-12 ? 1e-9 : 1.0;
        double[] min = Arrays.copyOfRange(rows[0], 1, 7);
        double[] max = min.clone();
        for (int i = 0; i < rows.length; i++) {
            double[] row = rows[i];
            require(Math.abs(row[0] * secondsPerTableTimeUnit - i * 1e-10) <= 1e-18,
                    "Unexpected time at table row " + i + ": " + row[0]);
            require(row[2] >= 0 && row[2] <= 1 && row[3] >= 0 && row[3] <= 1
                    && Math.abs(row[2] + row[3] - 1) < 1e-12, "Invalid state fractions at row " + i);
            for (int j = 0; j < READOUTS.length; j++) {
                min[j] = Math.min(min[j], row[j + 1]);
                max[j] = Math.max(max[j], row[j + 1]);
            }
        }
        require(Math.abs(min[5]) <= 1e-6 && Math.abs(max[5] - 1.0) <= 1e-6,
                "Unexpected rdev_mtj extrema: " + min[5] + ", " + max[5]);
        return new double[][]{min, max};
    }

    private static void verifyPulses(double[][] pulses) throws IOException {
        verifyPulseFrame(pulses, 5, 0);
        for (int k = 0; k < 10; k++) {
            int offset = 32 * k;
            verifyPulseFrame(pulses, 15 + offset, 1);
            verifyPulseFrame(pulses, 23 + offset, 0);
            verifyPulseFrame(pulses, 31 + offset, 2);
            verifyPulseFrame(pulses, 39 + offset, 0);
        }
    }

    private static void verifyPulseFrame(double[][] pulses, int frame, int activePulse) throws IOException {
        for (int pulse = 1; pulse <= 2; pulse++) {
            double value = pulses[pulse - 1][frame];
            require(pulse == activePulse ? value > 0.9999 : Math.abs(value) < 1e-9,
                    "Unexpected p_sot" + pulse + " at frame " + frame + ": " + value);
        }
    }

    private static void printReadout(double[][] rows, double[][] extrema) {
        for (int j = 0; j < READOUTS.length; j++) {
            System.out.printf(Locale.ROOT, "%s min = %.12g, max = %.12g%n",
                    READOUTS[j], extrema[0][j], extrema[1][j]);
        }
        System.out.println("Checkpoints: cycle, t [ns], " + String.join(", ", READOUTS));
        int[] checkpoints = {20, 26, 36, 42};
        for (int k = 0; k < 10; k++) {
            for (int checkpoint : checkpoints) {
                int frame = checkpoint + 32 * k;
                if (frame < FRAME_COUNT) {
                    System.out.printf(Locale.ROOT, "%d, %.1f", k + 1, frame / 10.0);
                    for (int column = 1; column < rows[frame].length; column++) {
                        System.out.printf(Locale.ROOT, ", %.12g", rows[frame][column]);
                    }
                    System.out.println();
                }
            }
        }
    }

    private static void verifySolution(Model model) throws IOException {
        int count = model.sol("sol1").getPVals().length;
        require(count == FRAME_COUNT, "Expected 331 sol1 parameter values, found " + count);
    }

    private static void require(boolean condition, String message) throws IOException {
        if (!condition) {
            throw new IOException(message);
        }
    }
}
