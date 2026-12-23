import com.comsol.model.*;
import com.comsol.model.util.ModelUtil;

import java.io.BufferedReader;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class AddLocalSot2 {
    // Set security.external.filepermission=full in the temporary COMSOL prefs for export validation and atomic save.
    private static final String[] QUANTITIES = {"m1X", "m1Z", "m2X", "m2Z", "w_sot1", "w_sot2"};
    private static final int TIME_COUNT = 65;

    public static void main(String[] args) throws IOException {
        Path root = Path.of("C:/Users/28960/COMSOL_Workspaces/Micromagnetics");
        Path templates = root.resolve("models/templates");
        Path target = templates.resolve("Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph");
        Path temporary = templates.resolve("_tmp_stepc.mph");

        Model model = ModelUtil.load("StepC", target.toString());
        try {
            configure(model);

            System.out.println("Step C: rebuilding geometry and mesh, then solving");
            model.component("comp1").geom("geom1").run();
            model.component("comp1").mesh("mesh1").run();
            model.sol("sol1").clearSolutionData();
            model.sol("sol1").runFromTo("st1", "v1", false);
            model.study("std1").run();

            System.out.println("Step C: refreshing plots and exporting Edge 3");
            for (String tag : new String[]{"pg1", "pg2", "pg3", "pg4", "pg5"}) {
                model.result(tag).run();
            }
            exportEdge(model, root.resolve("scripts/.verify_stepc.txt"));
            model.save(temporary.toString());
        } finally {
            ModelUtil.remove("StepC");
        }
        if (Files.size(temporary) == 0) {
            throw new IOException("Empty model save: " + temporary);
        }
        Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        System.out.println("Saved " + target);
    }

    private static void configure(Model model) {
        ModelParamGroup parameters = model.param().group().create("par8");
        parameters.label("Local SOT 2 Parameters");
        parameters.set("thSH_sot2", "thSH_sot1", "Spin Hall angle for local SOT 2");
        parameters.set("Je_sot2", "Je_sot1", "Charge current density for local SOT 2");
        parameters.set("d_sot2", "LZ", "Thickness of bottom FM layer receiving local SOT 2");
        parameters.set("sigX_sot2", "sigX_sot1", "x-component of spin polarization for local SOT 2");
        parameters.set("sigY_sot2", "sigY_sot1", "y-component of spin polarization for local SOT 2");
        parameters.set("sigZ_sot2", "sigZ_sot1", "z-component of spin polarization for local SOT 2");
        parameters.set("xc_sot2", "420[nm]", "Center x-position of local SOT window 2");
        parameters.set("L_sot2", "30[nm]", "Width of local SOT window 2");
        parameters.set("ds_sot2", "4[nm]", "Half smoothing width of local SOT window 2 edges");
        parameters.set("ton_sot2", "1.6[ns]", "Turn-on start time of local SOT 2 pulse");
        parameters.set("Tp_sot2", "1[ns]", "Pulse duration of local SOT 2");
        parameters.set("tr_sot2", "0.1[ns]", "Full rise time of local SOT 2 pulse");
        parameters.set("tf_sot2", "0.1[ns]", "Full fall time of local SOT 2 pulse");

        ModelNode component = model.component("comp1");
        Expr variables = component.variable().create("var7");
        variables.label("Local SOT 2 Config");
        variables.set("w_sot2", "flc2hs(x-(xc_sot2-L_sot2/2),ds_sot2)*flc2hs((xc_sot2+L_sot2/2)-x,ds_sot2)",
                "Smooth spatial window for local SOT 2");
        variables.set("toff_sot2", "ton_sot2+Tp_sot2", "Turn-off end time of local SOT 2 pulse");
        variables.set("p_sot2", "flc2hs(t-(ton_sot2+tr_sot2/2),tr_sot2/2)*flc2hs((toff_sot2-tf_sot2/2)-t,tf_sot2/2)",
                "Smooth temporal pulse envelope for local SOT 2");
        variables.set("mdots_sot2", "m2X*sigX_sot2+m2Y*sigY_sot2+m2Z*sigZ_sot2",
                "Dot product m2 \u00b7 sigma for local SOT 2");
        variables.set("c_sot2", "mm2.muB*abs(thSH_sot2)*Je_sot2/e_const/mm2.Ms/d_sot2",
                "Damping-like torque prefactor for local SOT 2");
        variables.set("tauX_sot2", "c_sot2*(sigX_sot2-mdots_sot2*m2X)*w_sot2*p_sot2",
                "x-component of local SOT 2 torque applied to mm2");
        variables.set("tauY_sot2", "c_sot2*(sigY_sot2-mdots_sot2*m2Y)*w_sot2*p_sot2",
                "y-component of local SOT 2 torque applied to mm2");
        variables.set("tauZ_sot2", "c_sot2*(sigZ_sot2-mdots_sot2*m2Z)*w_sot2*p_sot2",
                "z-component of local SOT 2 torque applied to mm2");

        component.physics("mm2").feature("LLG1").set("tau", new String[]{
                "en_gsot*tauX_gsot + en_sot1*tauX_sot1 + en_sot2*tauX_sot2",
                "en_gsot*tauY_gsot + en_sot1*tauY_sot1 + en_sot2*tauY_sot2",
                "en_gsot*tauZ_gsot + en_sot1*tauZ_sot1 + en_sot2*tauZ_sot2"
        });

        StudyFeature time = model.study("std1").feature("time");
        time.set("tunit", "ns");
        time.set("tlist", "range(0,0.05,3.2)");
        time.set("usertol", "on");
        time.set("rtol", "1e-3");

        ResultFeature windows = model.result("pg5");
        windows.label("Local SOT Windows in SAF");
        windows.feature("lngr1").label("w_sot1 with x-Pos");
        ResultFeature line = windows.feature().create("lngr2", "LineGraph");
        line.selection().geom("geom1", 1);
        line.selection().set(3);
        line.set("expr", "w_sot2");
        line.label("w_sot2 with x-Pos");
    }

    private static void exportEdge(Model model, Path file) throws IOException {
        String datasetTag = "stepcEdge";
        String exportTag = "stepcData";
        DatasetFeature edge = model.result().dataset().create(datasetTag, "Edge3D");
        try {
            edge.set("data", "dset1");
            edge.selection().geom("geom1", 1);
            edge.selection().set(3);
            ExportFeature export = model.result().export().create(exportTag, datasetTag, "Data");
            try {
                export.set("expr", QUANTITIES);
                export.set("innerinput", "all");
                export.set("struct", "spreadsheet");
                export.set("header", "on");
                export.set("fullprec", "on");
                export.set("sort", "on");
                export.set("filename", file.toString());
                export.run();
                verifyExport(file);
            } finally {
                model.result().export().remove(exportTag);
            }
        } finally {
            model.result().dataset().remove(datasetTag);
        }
    }

    private static void verifyExport(Path file) throws IOException {
        try (BufferedReader reader = Files.newBufferedReader(file)) {
            String header = "";
            String row;
            while ((row = reader.readLine()) != null) {
                if (row.contains("m1X") && row.contains("w_sot2")) {
                    header = row;
                }
                if (!row.isBlank() && !row.startsWith("%")) {
                    break;
                }
            }
            if (row == null || row.trim().split("[\\s,]+").length != 3 + QUANTITIES.length * TIME_COUNT) {
                throw new IOException("Unexpected Edge 3 export columns: " + file);
            }
            for (String quantity : QUANTITIES) {
                Matcher headings = Pattern.compile("\\b" + quantity
                        + "(?:\\s+\\([^)]*\\))?\\s*@\\s*t\\s*=\\s*([-+\\d.eE]+)").matcher(header);
                boolean[] found = new boolean[TIME_COUNT];
                int count = 0;
                while (headings.find()) {
                    double time = Double.parseDouble(headings.group(1));
                    double step = time * (Math.abs(time) < 1e-6 ? 2e10 : 20);
                    int index = (int) Math.round(step);
                    if (index < 0 || index >= TIME_COUNT || Math.abs(step - index) > 1e-7 || found[index]) {
                        throw new IOException("Unexpected " + quantity + " time: " + time);
                    }
                    found[index] = true;
                    count++;
                }
                if (count != TIME_COUNT) {
                    throw new IOException("Expected " + TIME_COUNT + " times for " + quantity + ", found " + count);
                }
            }
        }
    }
}
