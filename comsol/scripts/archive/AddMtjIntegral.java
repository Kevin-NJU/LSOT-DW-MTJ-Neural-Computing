import com.comsol.model.Model;
import com.comsol.model.NumericalFeature;
import com.comsol.model.util.ModelUtil;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Arrays;

public class AddMtjIntegral {
    private static final String DESCRIPTION = "Normalized average m1Z inside MTJ window";
    private static final int FRAME_COUNT = 65;
    private static final double AREA = 30e-9 * 5e-9;

    public static void main(String[] args) throws IOException {
        Path templates = Path.of("C:/Users/28960/COMSOL_Workspaces/Micromagnetics/models/templates");
        Path target = templates.resolve("Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph");
        Path temporary = templates.resolve("_tmp_mtj_step2.mph");

        Model model = ModelUtil.load("MtjStep2", target.toString());
        String[] plotGroups;
        try {
            verifySolution(model);
            var parameters = model.param().group("par9");
            if (parameters.get("xc_mtj").isBlank() || parameters.get("L_mtj").isBlank()) {
                throw new IOException("Missing MTJ window parameters in par9");
            }
            plotGroups = model.result().tags();
            var component = model.component("comp1");
            if (!Arrays.asList(component.cpl().tags()).contains("intop1")) {
                component.cpl().create("intop1", "Integration");
            }
            var integration = component.cpl("intop1");
            integration.label("MTJ Readout Integration");
            integration.set("opname", "int_mtj");
            integration.selection().geom("geom1", 2);
            integration.selection().set(4);

            if (!Arrays.asList(component.variable().tags()).contains("var8")) {
                component.variable().create("var8");
            }
            var variables = component.variable("var8");
            variables.label("MTJ Readout Config");
            variables.set("mask_mtj", "if((x>=xc_mtj-L_mtj/2)&&(x<=xc_mtj+L_mtj/2),1,0)",
                    "Spatial readout mask for MTJ window (385-415 nm)");
            variables.set("mzAvg_mtj", "int_mtj(mask_mtj*m1Z)/int_mtj(mask_mtj)", DESCRIPTION);

            model.sol("sol1").updateSolution();
            verifySolution(model);

            if (!Arrays.asList(model.result().table().tags()).contains("tbl1")) {
                model.result().table().create("tbl1", "Table");
            }
            model.result().table("tbl1").label("MTJ Readout Table");
            if (!Arrays.asList(model.result().numerical().tags()).contains("gev1")) {
                model.result().numerical().create("gev1", "EvalGlobal");
            }
            NumericalFeature readout = model.result().numerical("gev1");
            readout.label("MTJ Readout m1Z");
            readout.set("data", "dset1");
            readout.set("table", "tbl1");
            readout.set("innerinput", "all");
            readout.set("expr", new String[]{"mzAvg_mtj"});
            readout.set("descr", new String[]{DESCRIPTION});
            readout.setResult();

            String areaTag = model.result().numerical().uniquetag("gevMtjArea");
            NumericalFeature area = model.result().numerical().create(areaTag, "EvalGlobal");
            try {
                area.set("data", "dset1");
                area.set("expr", new String[]{"int_mtj(mask_mtj)"});
                double[][] values = area.getReal();
                if (values.length != 1 || values[0].length != FRAME_COUNT) {
                    throw new IOException("Expected 65 integration area values");
                }
                for (double value : values[0]) {
                    if (!(value > 0 && Math.abs(value - AREA) <= 0.1 * AREA)) {
                        throw new IOException("Unexpected integration area in m^2: " + value);
                    }
                }
                System.out.println("int_mtj(mask_mtj) = " + values[0][0] + " m^2 at t = 0.0 ns");
            } finally {
                model.result().numerical().remove(areaTag);
            }

            verifyTable(model.result().table("tbl1").getReal(), true);
            model.save(temporary.toString());
        } finally {
            ModelUtil.remove("MtjStep2");
        }

        if (Files.size(temporary) <= 100_000_000L) {
            throw new IOException("Incomplete model save: " + temporary);
        }

        Model saved = ModelUtil.load("MtjStep2Verify", temporary.toString());
        try {
            verifySolution(saved);
            var component = saved.component("comp1");
            var integration = component.cpl("intop1");
            var variables = component.variable("var8");
            var readout = saved.result().numerical("gev1");
            var table = saved.result().table("tbl1");
            if (!"int_mtj".equals(integration.getString("opname"))
                    || !Arrays.equals(new int[]{4}, integration.selection().entities(2))
                    || !"int_mtj(mask_mtj*m1Z)/int_mtj(mask_mtj)".equals(variables.get("mzAvg_mtj"))
                    || !Arrays.equals(new String[]{"mzAvg_mtj"}, readout.getStringArray("expr"))
                    || !"tbl1".equals(readout.getString("table"))
                    || !"MTJ Readout Table".equals(table.label())
                    || !Arrays.equals(plotGroups, saved.result().tags())) {
                throw new IOException("Saved MTJ definitions or plot group tags did not match");
            }
            verifyTable(table.getReal(), false);
        } finally {
            ModelUtil.remove("MtjStep2Verify");
        }

        Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        System.out.println("Verified and saved intop1, var8, gev1, tbl1 and 65 solution values: "
                + Files.size(target) + " bytes");
    }

    private static void verifySolution(Model model) throws IOException {
        int count = model.sol("sol1").getPVals().length;
        if (count != FRAME_COUNT) {
            throw new IOException("Expected 65 sol1 parameter values, found " + count);
        }
    }

    private static void verifyTable(double[][] rows, boolean print) throws IOException {
        if (rows.length != FRAME_COUNT) {
            throw new IOException("Expected 65 table rows, found " + rows.length);
        }
        double secondsPerTableTimeUnit = Math.abs(rows[1][0] - 0.05) <= 1e-12 ? 1e-9 : 1.0;
        double min = Double.POSITIVE_INFINITY;
        double max = Double.NEGATIVE_INFINITY;
        for (int i = 0; i < rows.length; i++) {
            if (rows[i].length != 2 || !Double.isFinite(rows[i][0])
                    || Math.abs(rows[i][0] * secondsPerTableTimeUnit - i * 0.05e-9) > 1e-18) {
                throw new IOException("Unexpected time or column count at table row " + i
                        + ": " + Arrays.toString(rows[i]));
            }
            double value = rows[i][1];
            if (!(value >= -1.0001 && value <= 1.0001)) {
                throw new IOException("Unexpected mzAvg_mtj at table row " + i + ": " + value);
            }
            min = Math.min(min, value);
            max = Math.max(max, value);
        }
        if (print) {
            System.out.println("mzAvg_mtj min = " + min + ", max = " + max);
            int[] checkpoints = {0, 4, 24, 32, 52, 64};
            for (int i : checkpoints) {
                System.out.println("t = " + i / 20.0 + " ns: mzAvg_mtj = " + rows[i][1]);
            }
        }
    }
}
