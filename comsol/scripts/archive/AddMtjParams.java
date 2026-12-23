import com.comsol.model.Model;
import com.comsol.model.ModelParamGroup;
import com.comsol.model.util.ModelUtil;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Arrays;

public class AddMtjParams {
    private static final String GROUP = "par9";
    private static final String LABEL = "MTJ Readout Parameters";
    private static final String CENTER_DESCRIPTION = "Center x-position of MTJ readout window";
    private static final String WIDTH_DESCRIPTION = "Width of MTJ readout window";

    public static void main(String[] args) throws IOException {
        Path templates = Path.of("C:/Users/28960/COMSOL_Workspaces/Micromagnetics/models/templates");
        Path target = templates.resolve("Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph");
        Path temporary = templates.resolve("_tmp_mtj_step1.mph");

        Model model = ModelUtil.load("MtjStep1", target.toString());
        try {
            verifySolution(model);
            ModelParamGroup parameters = Arrays.asList(model.param().group().tags()).contains(GROUP)
                    ? model.param().group(GROUP)
                    : model.param().group().create(GROUP);
            parameters.label(LABEL);
            parameters.set("xc_mtj", "400[nm]", CENTER_DESCRIPTION);
            parameters.set("L_mtj", "30[nm]", WIDTH_DESCRIPTION);
            verifySolution(model);
            model.save(temporary.toString());
        } finally {
            ModelUtil.remove("MtjStep1");
        }

        if (Files.size(temporary) <= 100_000_000L) {
            throw new IOException("Incomplete model save: " + temporary);
        }

        Model saved = ModelUtil.load("MtjStep1Verify", temporary.toString());
        try {
            verifySolution(saved);
            ModelParamGroup parameters = saved.param().group(GROUP);
            if (!LABEL.equals(parameters.label())
                    || !"400[nm]".equals(parameters.get("xc_mtj"))
                    || !CENTER_DESCRIPTION.equals(parameters.descr("xc_mtj"))
                    || !"30[nm]".equals(parameters.get("L_mtj"))
                    || !WIDTH_DESCRIPTION.equals(parameters.descr("L_mtj"))) {
                throw new IOException("Saved MTJ parameter group did not match the expected values");
            }
        } finally {
            ModelUtil.remove("MtjStep1Verify");
        }

        Files.move(temporary, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        System.out.println("Verified and saved par9 and 65 solution values: " + Files.size(target) + " bytes");
    }

    private static void verifySolution(Model model) throws IOException {
        int count = model.sol("sol1").getPVals().length;
        if (count != 65) {
            throw new IOException("Expected 65 sol1 parameter values, found " + count);
        }
    }
}
