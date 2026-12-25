package com.keryx.plugin;

import com.google.gson.JsonObject;
import com.intellij.openapi.actionSystem.ActionUpdateThread;
import com.intellij.openapi.actionSystem.AnAction;
import com.intellij.openapi.actionSystem.AnActionEvent;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;

/** Show whether the local Keryx backend is on the LLM or offline provider. */
public final class ShowProviderAction extends AnAction {
    @Override
    public void actionPerformed(AnActionEvent event) {
        Project project = event.getProject();
        if (project == null) {
            return;
        }
        try {
            JsonObject payload = new KeryxClient(KeryxAction.endpointOf(project)).get("/api/health");
            JsonObject data = KeryxAction.data(payload);
            String provider = "llm".equals(KeryxAction.string(data, "provider", ""))
                    ? "LLM 已连接"
                    : "离线演示";
            String message = KeryxAction.string(data, "name", "Keryx")
                    + " " + KeryxAction.string(data, "version", "")
                    + " · " + provider
                    + "\n模型：" + KeryxAction.string(data, "model", "")
                    + "\n" + KeryxAction.string(data, "note", "");
            Messages.showInfoMessage(project, message, "Keryx");
        } catch (Exception exception) {
            Messages.showErrorDialog(
                    project,
                    "无法连接 Keryx 后端：" + KeryxAction.messageOf(exception),
                    "Keryx"
            );
        }
    }

    @Override
    public ActionUpdateThread getActionUpdateThread() {
        return ActionUpdateThread.BGT;
    }
}
