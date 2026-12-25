package com.keryx.plugin;

import com.intellij.openapi.actionSystem.ActionUpdateThread;
import com.intellij.openapi.actionSystem.AnAction;
import com.intellij.openapi.actionSystem.AnActionEvent;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;
import com.intellij.ide.util.PropertiesComponent;

public final class SettingsAction extends AnAction {
    @Override
    public void actionPerformed(AnActionEvent event) {
        Project project = event.getProject();
        if (project == null) {
            return;
        }
        PropertiesComponent properties = PropertiesComponent.getInstance(project);
        String current = properties.getValue("keryx.endpoint", KeryxAction.DEFAULT_ENDPOINT);
        String value = Messages.showInputDialog(
                project,
                "Keryx 后端地址",
                "Keryx · 设置",
                Messages.getQuestionIcon(),
                current == null ? KeryxAction.DEFAULT_ENDPOINT : current,
                null
        );
        if (value == null) {
            return;
        }
        value = value.trim();
        if (!value.startsWith("http://") && !value.startsWith("https://")) {
            Messages.showErrorDialog(project, "地址必须以 http:// 或 https:// 开头。", "Keryx");
            return;
        }
        properties.setValue("keryx.endpoint", value);
        Messages.showInfoMessage(project, "后端地址已保存：" + value, "Keryx");
    }

    @Override
    public ActionUpdateThread getActionUpdateThread() {
        return ActionUpdateThread.BGT;
    }
}
