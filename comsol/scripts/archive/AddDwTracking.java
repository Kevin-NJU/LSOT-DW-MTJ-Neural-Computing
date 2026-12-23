import com.comsol.model.Model;
import com.comsol.model.util.ModelUtil;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Arrays;
import java.util.Locale;
import java.util.Set;

public class AddDwTracking {
    private static final int FRAME_COUNT = 331;
    private static final String POSITION = "int_dw(x*dtang(m1Z,x)^2)/int_dw(dtang(m1Z,x)^2)";
    private static final String VELOCITY = "-int_dw(d(m1Z,t)*dtang(m1Z,x))/int_dw(dtang(m1Z,x)^2)";
    private static final String[] EXPRESSIONS = {"xDW_dw", "vDW_dw"};
    private static final String[] UNITS = {"nm", "m/s"};
    private static final String[] DESCRIPTIONS = {
        "Domain wall center x-position (gradient-squared weighted)",
        "Domain wall instantaneous velocity (Thiele projection)"
    };

    public static void main(String[] args) throws IOException {
        Path templates = Path.of("C:/Users/28960/COMSOL_Workspaces/Micromagnetics/models/templates");
        Path target = templates.resolve("Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph");
        Path temporary = templates.resolve("_tmp_dw_track.mph");
        String[] plotGroups;
        String[] mtjExpressions;
        double[][] mtjRows;

        Model model = ModelUtil.load("DwTrack", target.toString());
        try {
            verifySolution(model);
            plotGroups = model.result().tags();
            require(Set.of(plotGroups).equals(Set.of("pg1", "pg2", "pg3", "pg4", "pg5", "pg8")),
                    "Unexpected plot groups: " + Arrays.toString(plotGroups));
            mtjExpressions = model.result().numerical("gev1").getStringArray("expr");
            mtjRows = model.result().table("tbl1").getReal();
            verifyExisting(model, plotGroups, mtjExpressions, mtjRows);

            var component = model.component("comp1");
            if (!Arrays.asList(component.cpl().tags()).contains("intop2")) {
                component.cpl().create("intop2", "Integration");
            }
            var integration = component.cpl("intop2");
            integration.label("DW Line Integration");
            integration.set("opname", "int_dw");
            integration.selection().geom("geom1", 1);
            integration.selection().set(3);

            if (!Arrays.asList(component.variable().tags()).contains("var9")) {
                component.variable().create("var9");
            }
            var variables = component.variable("var9");
            variables.label("DW Tracking Config");
            variables.set(EXPRESSIONS[0], POSITION, DESCRIPTIONS[0]);
            variables.set(EXPRESSIONS[1], VELOCITY, DESCRIPTIONS[1]);

            model.sol("sol1").updateSolution();
            verifySolution(model);

            if (!Arrays.asList(model.result().table().tags()).contains("tbl2")) {
                model.result().table().create("tbl2", "Table");
            }
            model.result().table("tbl2").label("DW Tracking Table");
            if (!Arrays.asList(model.result().numerical().tags()).contains("gev2")) {
                model.result().numerical().create("gev2", "EvalGlobal");
            }
            var evaluation = model.result().numerical("gev2");
            evaluation.label("DW Position and Velocity");
            evaluation.set("data", "dset1");
            evaluation.set("table", "tbl2");
            evaluation.set("innerinput", "all");
            evaluation.set("expr", EXPRESSIONS);
            evaluation.set("unit", UNITS);
            evaluation.set("descr", DESCRIPTIONS);
            evaluation.setResult();

            verifyTable(model.result().table("tbl2").getReal(), true);
            verifyExisting(model, plotGroups, mtjExpressions, mtjRows);
            model.save(temporary.toString());
        } finally {
            ModelUtil.remove("DwTrack");
        }

        require(Files.size(temporary) > 600_000_000L, "Incomplete model save: " + temporary);
        Model saved = ModelUtil.load("DwTrackVerify", temporary.toString());
        try {
            verifySolution(saved);
            verifyExisting(saved, plotGroups, mtjExpressions, mtjRows);
            var component = saved.component("comp1");
            var integration = component.cpl("intop2");
            var variables = component.variable("var9");
            var evaluation = saved.result().numerical("gev2");
            var table = saved.result().table("tbl2");
            require("DW Line Integration".equals(integration.label())
                    && "int_dw".equals(integration.getString("opname"))
                    && Arrays.equals(new int[]{3}, integration.selection().entities(1))
                    && "DW Tracking Config".equals(variables.label())
                    && POSITION.equals(variables.get(EXPRESSIONS[0]))
                    && VELOCITY.equals(variables.get(EXPRESSIONS[1]))
                    && "DW Position and Velocity".equals(evaluation.label())
                    && "dset1".equals(evaluation.getString("data"))
                    && "tbl2".equals(evaluation.getString("table"))
                    && "all".equals(evaluation.getString("innerinput"))
                    && Arrays.equals(EXPRESSIONS, evaluation.getStringArray("expr"))
                    && Arrays.equals(UNITS, evaluation.getStringArray("unit"))
                    && Arrays.equals(DESCRIPTIONS, evaluation.getStringArray("descr"))
                    && "DW Tracking Table".equals(table.label()), "Saved DW definitions did not match");
            verifyTable(table.getReal(), false);
        } finally {
            ModelUtil.remove("DwTrackVerify");
        }

        Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        System.out.println("Verified and saved intop2, var9, gev2, tbl2 and 331 solution values: "
                + Files.size(target) + " bytes");
        System.out.println("Unchanged plot groups: " + Arrays.toString(plotGroups) + "; gev1 and tbl1 verified");
    }

    private static void verifySolution(Model model) throws IOException {
        int count = model.sol("sol1").getPVals().length;
        require(count == FRAME_COUNT, "Expected 331 sol1 parameter values, found " + count);
    }

    private static void verifyExisting(Model model, String[] plotGroups,
                                       String[] mtjExpressions, double[][] mtjRows) throws IOException {
        var readout = model.result().numerical("gev1");
        require(Arrays.equals(plotGroups, model.result().tags())
                && "tbl1".equals(readout.getString("table"))
                && Arrays.equals(mtjExpressions, readout.getStringArray("expr"))
                && Arrays.deepEquals(mtjRows, model.result().table("tbl1").getReal()),
                "Existing plot groups or MTJ readout changed");
    }

    private static void verifyTable(double[][] rows, boolean print) throws IOException {
        require(rows.length == FRAME_COUNT, "Expected 331 table rows, found " + rows.length);
        double[] min = {Double.POSITIVE_INFINITY, Double.POSITIVE_INFINITY};
        double[] max = {Double.NEGATIVE_INFINITY, Double.NEGATIVE_INFINITY};
        double nsPerUnit = rows[1].length == 3 && Math.abs(rows[1][0] - 0.1) <= 1e-9 ? 1 : 1e9;
        for (int i = 0; i < rows.length; i++) {
            double[] row = rows[i];
            require(row.length == 3 && Arrays.stream(row).allMatch(Double::isFinite)
                    && Math.abs(row[0] * nsPerUnit - i / 10.0) <= 1e-8,
                    "Invalid table row " + i + ": " + Arrays.toString(row));
            for (int j = 0; j < min.length; j++) {
                min[j] = Math.min(min[j], row[j + 1]);
                max[j] = Math.max(max[j], row[j + 1]);
            }
        }

        int interiorCount = rows.length - 2;
        double meanVelocity = 0;
        double meanCentral = 0;
        for (int i = 1; i <= interiorCount; i++) {
            meanVelocity += rows[i][2];
            meanCentral += centralVelocity(rows, i);
        }
        meanVelocity /= interiorCount;
        meanCentral /= interiorCount;
        double crossProduct = 0;
        double velocitySquares = 0;
        double centralSquares = 0;
        for (int i = 1; i <= interiorCount; i++) {
            double velocity = rows[i][2] - meanVelocity;
            double central = centralVelocity(rows, i) - meanCentral;
            crossProduct += velocity * central;
            velocitySquares += velocity * velocity;
            centralSquares += central * central;
        }
        double corr = crossProduct / Math.sqrt(velocitySquares * centralSquares);

        if (print) {
            System.out.printf(Locale.ROOT, "xDW_dw min/max (nm): %.9f / %.9f%n", min[0], max[0]);
            System.out.printf(Locale.ROOT, "vDW_dw min/max (m/s): %.9f / %.9f%n", min[1], max[1]);
            System.out.printf(Locale.ROOT, "Pearson corr(vDW_dw, central dx/dt) = %.9f%n", corr);
            System.out.println("t (ns) | xDW_dw (nm) | vDW_dw (m/s) | central dx/dt (m/s)");
            int[] checkpoints = {0, 10, 20, 36, 42, 50, 52, 148, 154, 162, 164, 212, 218, 228, 290, 292, 330};
            for (int i : checkpoints) {
                String central = i == 0 || i == rows.length - 1
                        ? "n/a" : String.format(Locale.ROOT, "%.9f", centralVelocity(rows, i));
                System.out.printf(Locale.ROOT, "%.1f | %.9f | %.9f | %s%n",
                        i / 10.0, rows[i][1], rows[i][2], central);
            }
        }

        checkPosition(rows, 0, 420.0, 0.5);
        checkPosition(rows, 42, 425.6, 1.0);
        checkPosition(rows, 218, 373.8, 1.0);
        require(corr > 0.90, "Velocity correlation must exceed 0.90: " + corr);
        checkVelocity(rows, 50, -20);
        checkVelocity(rows, 162, 20);
        checkVelocity(rows, 290, 20);
        checkVelocity(rows, 36, 15);
        checkVelocity(rows, 52, -10);
        checkVelocity(rows, 212, -15);
        checkVelocity(rows, 292, 20);
    }

    private static void checkPosition(double[][] rows, int i, double expected, double tolerance)
            throws IOException {
        require(Math.abs(rows[i][1] - expected) <= tolerance,
                "Position checkpoint failed at row " + i + ": " + rows[i][1]);
    }

    private static double centralVelocity(double[][] rows, int i) {
        return (rows[i + 1][1] - rows[i - 1][1]) / 0.2;
    }

    private static void checkVelocity(double[][] rows, int i, double threshold) throws IOException {
        double velocity = rows[i][2];
        require(threshold < 0 ? velocity < threshold : velocity > threshold,
                "Velocity checkpoint failed at row " + i + ": " + velocity + ", threshold " + threshold);
    }

    private static void require(boolean condition, String message) throws IOException {
        if (!condition) {
            throw new IOException(message);
        }
    }
}
