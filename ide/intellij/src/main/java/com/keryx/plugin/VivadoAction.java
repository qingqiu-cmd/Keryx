package com.keryx.plugin;

import com.intellij.openapi.actionSystem.ActionUpdateThread;
import com.intellij.openapi.actionSystem.AnAction;
import com.intellij.openapi.actionSystem.AnActionEvent;
import com.intellij.openapi.actionSystem.CommonDataKeys;
import com.intellij.openapi.fileChooser.FileChooser;
import com.intellij.openapi.fileChooser.FileChooserDescriptor;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.project.ProjectRootManager;
import com.intellij.openapi.ui.Messages;
import com.intellij.openapi.vfs.VirtualFile;
import com.intellij.openapi.roots.ProjectFileIndex;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/** Show a Vivado project check in the embedded Keryx tool window. */
public abstract class VivadoAction extends AnAction {
    protected abstract boolean runReports();

    @Override
    public void actionPerformed(AnActionEvent event) {
        Project project = event.getProject();
        if (project == null) {
            return;
        }
        VirtualFile selected = event.getData(CommonDataKeys.VIRTUAL_FILE);
        VirtualFile xpr = isXpr(selected) ? selected : findXpr(project);
        if (xpr == null) {
            return;
        }
        String endpoint = KeryxAction.endpointOf(project);
        String url = endpoint + "/?vivado="
                + URLEncoder.encode(xpr.getPath(), StandardCharsets.UTF_8)
                + "&vivado_run=1"
                + (runReports() ? "&vivado_reports=1" : "")
                + "#vivado";
        KeryxToolWindowFactory.show(project, url);
    }

    private static boolean isXpr(VirtualFile file) {
        return file != null && "xpr".equalsIgnoreCase(file.getExtension());
    }

    private static VirtualFile findXpr(Project project) {
        List<VirtualFile> found = new ArrayList<>();
        ProjectFileIndex.getInstance(project).iterateContent(file -> {
            if (isXpr(file)) {
                found.add(file);
            }
            return found.size() < 50;
        });
        if (found.isEmpty()) {
            FileChooserDescriptor descriptor = new FileChooserDescriptor(
                    true, false, false, false, false, false
            )
                    .withTitle("选择 Vivado 工程")
                    .withFileFilter(file -> "xpr".equalsIgnoreCase(file.getExtension()));
            VirtualFile[] roots = ProjectRootManager.getInstance(project).getContentRoots();
            return FileChooser.chooseFile(descriptor, project, roots.length > 0 ? roots[0] : null);
        }
        if (found.size() == 1) {
            return found.get(0);
        }
        String[] choices = found.stream().map(VirtualFile::getPath).toArray(String[]::new);
        int selected = Messages.showChooseDialog(
                project,
                "选择要检查的 .xpr 工程",
                "Keryx",
                choices,
                0,
                Messages.getQuestionIcon()
        );
        return selected >= 0 && selected < found.size() ? found.get(selected) : null;
    }

    @Override
    public ActionUpdateThread getActionUpdateThread() {
        return ActionUpdateThread.BGT;
    }
}
