import com.comsol.model.*;
import com.comsol.model.util.ModelUtil;

import java.io.BufferedReader;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.regex.Pattern;

public class StandardizeMph {
    private static final String STEM = "Local-SOT-DWMTJ-Kevin(cover Lingchen)";
    private static final String[] QUANTITIES = {
        "m1X", "m1Y", "m1Z", "m2X", "m2Y", "m2Z", "mm1.alpha", "mm2.alpha"
    };

    public static void main(String[] args) throws IOException {
        Path root = Path.of("C:/Users/28960/COMSOL_Workspaces/Micromagnetics");
        Path templates = root.resolve("models/templates");
        Path scripts = root.resolve("scripts");
        String originalPath = templates.resolve(STEM + ".mph").toString();
        Path renamedPath = templates.resolve(STEM + "_renamed.mph");

        System.out.println("A: exporting the original solution");
        Model original = ModelUtil.load("Orig", originalPath);
        try {
            exportEdge(original, scripts.resolve(".verify_orig.txt"));
        } finally {
            ModelUtil.remove("Orig");
        }

        System.out.println("B: standardizing the model");
        Model model = ModelUtil.load("Renamed", originalPath);
        try {
            standardize(model);

            System.out.println("C: rebuilding geometry and mesh, then solving");
            model.component("comp1").geom("geom1").run();
            model.component("comp1").mesh("mesh1").run();
            model.sol("sol1").clearSolutionData();
            model.sol("sol1").runFromTo("st1", "v1", false);
            model.study("std1").run();

            System.out.println("C: refreshing plots and exporting the new solution");
            for (String tag : new String[]{"pg1", "pg2", "pg3", "pg4"}) {
                model.result(tag).run();
            }
            exportEdge(model, scripts.resolve(".verify_renamed.txt"));
            model.save(renamedPath.toString());
            System.out.println("Saved " + renamedPath);
        } finally {
            ModelUtil.remove("Renamed");
        }
    }

    private static void standardize(Model model) {
        setParameters(model, "par3", "Geometry Parameters", new String[][]{
            {"W", "LX", "800[nm]"}, {"D", "LY", "5[nm]"}, {"H", "LZ", "1[nm]"}
        });
        setParameters(model, "default", "DW Parameters", new String[][]{
            {"x0", "x0", "420[nm]"}
        });
        setParameters(model, "par4", "Alpha Parameters", new String[][]{
            {"L_alpha_abs", "L_abl", "250[nm]"},
            {"alpha_min", "alpha_min", "6e-2"}, {"alpha_max", "alpha_max", "1"},
            {"C_parabolic", "c_abl", "(alpha_max-alpha_min)/(L_abl^2)"}
        });
        setParameters(model, "par5", "Global SOT Parameters", new String[][]{
            {"theta_SH_global", "thSH_gsot", "0.1"}, {"J_e_global", "Je_gsot", "4e11[A/m^2]"},
            {"d_global_SOT", "d_gsot", "LZ"},
            {"sigmaX_glb", "sigX_gsot", "0"}, {"sigmaY_glb", "sigY_gsot", "1"},
            {"sigmaZ_glb", "sigZ_gsot", "0"},
            {"t_mid_global", "tmid_gsot", "0.25[ns]"}, {"t_rise_global", "tr_gsot", "0.1[ns]"}
        });

        ModelNode component = model.component("comp1");
        component.variable("var1").label("DW Config in Top Layer");
        component.variable("var2").label("DW Config in Bottom Layer");
        component.variable("var3").label("SAF Config");
        Expr alpha = component.variable("var4");
        alpha.label("Alpha Window Config");
        renameVariable(alpha, "alpha_win", "alpha_abl",
            "alpha_min+(c_abl*(x-L_abl)^2)*(x<L_abl)+(c_abl*(x-(LX-L_abl))^2)*(x>(LX-L_abl))");

        Expr sot = component.variable("var5");
        sot.label("Global SOT Config");
        renameVariable(sot, "m2dots_glb", "mdots_gsot", "m2X*sigX_gsot + m2Y*sigY_gsot + m2Z*sigZ_gsot");
        renameVariable(sot, "C_glbSOT", "c_gsot", "mm2.muB*abs(thSH_gsot)*Je_gsot/e_const/mm2.Ms/d_gsot");
        renameVariable(sot, "f_pulse_glbSOT", "p_gsot", "flc2hs(t-tmid_gsot, tr_gsot/2)");
        renameVariable(sot, "tauX_glbSOT", "tauX_gsot", "c_gsot*(sigX_gsot-mdots_gsot*m2X)*p_gsot");
        renameVariable(sot, "tauY_glbSOT", "tauY_gsot", "c_gsot*(sigY_gsot-mdots_gsot*m2Y)*p_gsot");
        renameVariable(sot, "tauZ_glbSOT", "tauZ_gsot", "c_gsot*(sigZ_gsot-mdots_gsot*m2Z)*p_gsot");

        component.geom("geom1").feature("blk1").set("size", new String[]{"LX", "LY", "LZ"});
        component.physics("mm1").feature("LLG1").set("alpha", "alpha_abl");
        component.physics("mm2").feature("LLG1").set("alpha", "alpha_abl");
        component.physics("mm2").feature("LLG1").set("tau", new String[]{"tauX_gsot", "tauY_gsot", "tauZ_gsot"});

        model.result("pg2").label("m of Top Layer");
        model.result("pg3").label("m of Bottom Layer");
        model.result("pg4").label("\u03b1 Window in SAF");
        model.result("pg4").feature("lngr1").label("Alpha of Top Layer");
        model.result("pg4").feature("lngr2").label("Alpha of Bottom Layer");

        StudyFeature time = model.study("std1").feature("time");
        time.set("tunit", "ns");
        time.set("tlist", "range(0,0.01,2)");
        time.set("usertol", "on");
        time.set("rtol", "1e-3");
    }

    private static void setParameters(Model model, String tag, String label, String[][] changes) {
        ModelParamGroup group = model.param().group(tag);
        group.label(label);
        for (String[] change : changes) {
            String description = group.descr(change[0]);
            if (!change[0].equals(change[1])) {
                group.remove(change[0]);
            }
            group.set(change[1], change[2], description);
        }
    }

    private static void renameVariable(Expr group, String oldName, String newName, String expression) {
        String description = group.descr(oldName);
        group.remove(oldName);
        group.set(newName, expression, description);
    }

    private static void exportEdge(Model model, Path file) throws IOException {
        String datasetTag = "standardizeEdge";
        String exportTag = "standardizeData";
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
            String columns = "";
            String line;
            while ((line = reader.readLine()) != null) {
                if (line.contains("m1X") && line.contains("mm2.alpha")) {
                    columns = line;
                }
                if (!line.isBlank() && !line.startsWith("%")) {
                    break;
                }
            }
            for (String quantity : QUANTITIES) {
                for (String time : new String[]{"0(?:\\.0+)?", "(?:2(?:\\.0+)?|0\\.000000002)"}) {
                    String heading = Pattern.quote(quantity) + "(?:\\s+\\([^)]*\\))?\\s*@\\s*t\\s*=\\s*";
                    if (!Pattern.compile(heading + time + "(?:[eE][+-]?0?9)?(?=\\s|,|$)").matcher(columns).find()) {
                        throw new IOException("Missing " + quantity + " at time " + time + " in " + file);
                    }
                }
            }
            if (line == null) {
                throw new IOException("Missing data rows in " + file);
            }
        }
    }
}
