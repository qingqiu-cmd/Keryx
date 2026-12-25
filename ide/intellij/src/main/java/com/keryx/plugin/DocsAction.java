package com.keryx.plugin;

import com.google.gson.JsonObject;
import com.intellij.openapi.editor.Editor;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;

public final class DocsAction extends KeryxAction {
    @Override
    protected void perform(Project project, Editor editor) throws Exception {
        String source = code(editor);
        if (source.isBlank()) {
            Messages.showInfoMessage(project, "没有可生成文档的代码。", "Keryx");
            return;
        }

        JsonObject body = new JsonObject();
        body.addProperty("code", source);
        body.addProperty("language", language(editor));

        JsonObject payload = client(project).post("/api/docs", body);
        JsonObject data = data(payload);
        StringBuilder message = new StringBuilder();
        message.append(string(data, "title", "API 文档")).append("\n\n");
        message.append(string(data, "doc_markdown", ""));
        String warningText = warnings(payload);
        if (!warningText.isBlank()) {
            message.append("\n\n运行提示：\n").append(warningText);
        }
        Messages.showMessageDialog(
                project,
                message.toString(),
                "Keryx · API 文档",
                Messages.getInformationIcon()
        );
    }
}
