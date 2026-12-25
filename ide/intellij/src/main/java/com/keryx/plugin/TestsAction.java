package com.keryx.plugin;

import com.google.gson.JsonObject;
import com.intellij.openapi.editor.Editor;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;

public final class TestsAction extends KeryxAction {
    @Override
    protected void perform(Project project, Editor editor) throws Exception {
        String source = code(editor);
        if (source.isBlank()) {
            Messages.showInfoMessage(project, "没有可生成测试的代码。", "Keryx");
            return;
        }

        JsonObject body = new JsonObject();
        body.addProperty("code", source);
        body.addProperty("language", language(editor));
        body.addProperty("requirement", "");

        JsonObject payload = client(project).post("/api/tests", body);
        JsonObject data = data(payload);
        StringBuilder message = new StringBuilder();
        message.append("框架：").append(string(data, "framework", "")).append("\n\n");
        message.append(string(data, "test_code", "")).append("\n\n");
        message.append("运行方式：").append(string(data, "how_to_run", "")).append("\n");
        String notes = string(data, "notes", "");
        if (!notes.isBlank()) {
            message.append("\n说明：").append(notes).append("\n");
        }
        String warningText = warnings(payload);
        if (!warningText.isBlank()) {
            message.append("\n运行提示：\n").append(warningText).append("\n");
        }
        Messages.showMessageDialog(
                project,
                message.toString(),
                "Keryx · 单元测试",
                Messages.getInformationIcon()
        );
    }
}
