import com.comsol.model.Model;
import com.comsol.model.util.ModelUtil;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Arrays;

public class AddMtjConductanceAndLiteBase {
    private static final Path ROOT = Path.of("C:/Users/28960/COMSOL_Workspaces/Micromagnetics");
    private static final int FRAMES = 581;
    private static final String[] READOUTS = {
        "mzAvg_mtj", "fP_mtj", "fAP_mtj", "Rnorm_mtj", "Rsw_mtj", "rdev_mtj",
        "Gnorm_mtj", "Gsw_mtj", "gdev_mtj"
    };
    private static final String[] CONDUCTANCE_EXPRESSIONS = {
        "1/Rnorm_mtj", "1/Rsw_mtj", "(fP_mtj-fPmin_mtj)/(fPmax_mtj-fPmin_mtj)"
    };
    private static final String[] CONDUCTANCE_DESCRIPTIONS = {
        "Normalized MTJ conductance G(t)/GP under nominal TMR0",
        "Normalized MTJ conductance G(t)/Gmax referenced to model extreme P state",
        "0-to-1 normalized conductance state between model extreme AP (0) and P (1) states"
    };

    public static void main(String[] args) throws IOException {
        Path templates = ROOT.resolve("models/templates");
        Path target = templates.resolve("Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph");
        Path temporary = templates.resolve("_tmp_phase0_main.mph");
        String[] plots;
        String[] descriptions;
        Model model = ModelUtil.load("Phase0Main", target.toString());
        try {
            plots = model.result().tags().clone();
            verifyFrames(model);
            var parameters = model.param().group("par9");
            require(Arrays.asList(parameters.varnames()).containsAll(
                    Arrays.asList("TMR0_mtj", "fPmin_mtj", "fPmax_mtj")), "Incomplete par9");
            var variables = model.component("comp1").variable("var8");
            require(Arrays.asList(variables.varnames()).containsAll(
                    Arrays.asList("fP_mtj", "Rnorm_mtj", "Rsw_mtj", "rdev_mtj")), "Incomplete var8");
            for (int i = 0; i < CONDUCTANCE_EXPRESSIONS.length; i++) {
                variables.set(READOUTS[i + 6], CONDUCTANCE_EXPRESSIONS[i], CONDUCTANCE_DESCRIPTIONS[i]);
            }
            model.sol("sol1").updateSolution();
            verifyFrames(model);
            var gev = model.result().numerical("gev1");
            require(Arrays.equals(gev.getStringArray("expr"), Arrays.copyOf(READOUTS, 6)),
                    "Unexpected original gev1 expressions");
            String[] originalDescriptions = gev.getStringArray("descr");
            require(originalDescriptions.length == 6, "Expected six original gev1 descriptions");
            descriptions = Arrays.copyOf(originalDescriptions, READOUTS.length);
            System.arraycopy(CONDUCTANCE_DESCRIPTIONS, 0, descriptions, 6, CONDUCTANCE_DESCRIPTIONS.length);
            gev.set("expr", READOUTS);
            gev.set("descr", descriptions);
            gev.setResult();
            verifyMain(model, plots, descriptions, true);
            model.save(temporary.toString());
        } finally {
            ModelUtil.remove("Phase0Main");
        }
        require(Files.size(temporary) > 900_000_000L, "Main save too small");
        Model saved = ModelUtil.load("Phase0MainVerify", temporary.toString());
        try {
            verifyMain(saved, plots, descriptions, false);
        } finally {
            ModelUtil.remove("Phase0MainVerify");
        }
        Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        printSize("Main", target);

        Path runs = Files.createDirectories(ROOT.resolve("models/runs"));
        Path liteTarget = runs.resolve("Local-SOT-DWMTJ_analog_lif_base.mph");
        Path liteTemporary = runs.resolve("_tmp_lite_base.mph");
        Model lite = ModelUtil.loadCopy("Phase0Lite", target.toString());
        try {
            lite.sol("sol1").clearSolutionData();
            lite.result().table("tbl1").clearTableData();
            lite.result().table("tbl2").clearTableData();
            lite.save(liteTemporary.toString());
        } finally {
            ModelUtil.remove("Phase0Lite");
        }
        long liteSize = Files.size(liteTemporary);
        require(liteSize > 50_000L && liteSize < 50_000_000L, "Unexpected lite size: " + liteSize);
        Model liteSaved = ModelUtil.load("Phase0LiteVerify", liteTemporary.toString());
        try {
            require(liteSaved.sol("sol1").isEmpty(), "Lite solution contains data");
            for (String tag : new String[]{"par7", "par8", "par9"}) {
                require(liteSaved.param().group(tag).varnames().length > 0, "Empty group " + tag);
            }
            var component = liteSaved.component("comp1");
            verifyReadouts(liteSaved, descriptions);
            require(component.variable("var9").varnames().length > 0, "Empty var9");
            component.cpl("intop1");
            component.cpl("intop2");
            component.geom("geom1");
            component.mesh("mesh1");
            liteSaved.result().numerical("gev2");
            for (String tag : new String[]{"tbl1", "tbl2"}) {
                require(liteSaved.result().table(tag).getReal().length == 0, "Nonempty lite table " + tag);
            }
        } finally {
            ModelUtil.remove("Phase0LiteVerify");
        }
        Files.move(liteTemporary, liteTarget, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        printSize("Lite", liteTarget);
        System.out.println("Phase 0 PASS");
    }

    private static void verifyFrames(Model model) throws IOException {
        int count = model.sol("sol1").getPVals().length;
        require(count == FRAMES, "Expected 581 frames, found " + count);
    }

    private static void verifyReadouts(Model model, String[] descriptions) throws IOException {
        var variables = model.component("comp1").variable("var8");
        for (int i = 0; i < CONDUCTANCE_EXPRESSIONS.length; i++) {
            String name = READOUTS[i + 6];
            require(CONDUCTANCE_EXPRESSIONS[i].equals(variables.get(name))
                    && CONDUCTANCE_DESCRIPTIONS[i].equals(variables.descr(name)), "Invalid var8 entry " + name);
        }
        var gev = model.result().numerical("gev1");
        require(Arrays.equals(READOUTS, gev.getStringArray("expr"))
                && Arrays.equals(descriptions, gev.getStringArray("descr"))
                && "tbl1".equals(gev.getString("table")), "Invalid gev1");
    }

    private static void verifyMain(Model model, String[] plots, String[] descriptions, boolean print)
            throws IOException {
        verifyFrames(model);
        verifyReadouts(model, descriptions);
        require(Arrays.equals(plots, model.result().tags()), "Plot group tags changed");
        double[][] rows = model.result().table("tbl1").getReal();
        require(rows.length == FRAMES, "Unexpected tbl1 row count: " + rows.length);
        double[] min = new double[10];
        double[] max = new double[10];
        Arrays.fill(min, Double.POSITIVE_INFINITY);
        Arrays.fill(max, Double.NEGATIVE_INFINITY);
        for (int i = 0; i < rows.length; i++) {
            double[] row = rows[i];
            require(row.length == 10, "Unexpected tbl1 column count at row " + i);
            for (int j = 0; j < row.length; j++) {
                require(Double.isFinite(row[j]), "Nonfinite tbl1 value at row " + i + ", column " + j);
                min[j] = Math.min(min[j], row[j]);
                max[j] = Math.max(max[j], row[j]);
            }
            require(Math.abs(row[0] - i * 0.05) <= 1e-9, "Unexpected time at row " + i);
            require(Math.abs(row[2] + row[3] - 1) <= 1e-12, "P/AP identity failed at row " + i);
            require(Math.abs(row[7] * row[4] - 1) <= 1e-12, "Nominal G*R identity failed at row " + i);
            require(Math.abs(row[8] * row[5] - 1) <= 1e-12, "Switching G*R identity failed at row " + i);
        }
        for (int j : new int[]{6, 9}) {
            require(Math.abs(min[j]) <= 1e-6 && Math.abs(max[j] - 1) <= 1e-6,
                    "Invalid extrema for " + READOUTS[j - 1]);
        }
        for (int i = 0; i < rows.length; i++) {
            double normalized = (rows[i][7] - min[7]) / (max[7] - min[7]);
            require(Math.abs(rows[i][9] - normalized) <= 1e-9, "gdev identity failed at row " + i);
        }
        if (print) {
            for (int j : new int[]{7, 8, 9, 4, 5, 6}) {
                System.out.println(READOUTS[j - 1] + " min=" + min[j] + " max=" + max[j]);
            }
        }
    }

    private static void printSize(String label, Path file) throws IOException {
        long bytes = Files.size(file);
        System.out.println(label + " saved: " + bytes + " bytes, "
                + java.math.BigDecimal.valueOf(bytes).divide(java.math.BigDecimal.valueOf(1_048_576L)) + " MiB");
    }

    private static void require(boolean condition, String message) throws IOException {
        if (!condition) {
            throw new IOException(message);
        }
    }
}
