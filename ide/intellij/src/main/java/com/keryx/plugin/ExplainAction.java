package com.keryx.plugin;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.intellij.openapi.editor.Editor;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;

public final class ExplainAction extends KeryxAction {
    @Override
    protected void perform(Project project, Editor editor) throws Exception {
        String source = code(editor);
        if (source.isBlank()) {
            Messages.showInfoMessage(project, "没有可解释的代码。", "Keryx");
            return;
        }

        JsonObject body = new JsonObject();
        body.addProperty("code", source);
        body.addProperty("language", language(editor));

        JsonObject payload = client(project).post("/api/explain", body);
        JsonObject data = data(payload);
        StringBuilder message = new StringBuilder();
        message.append(string(data, "summary", "")).append("\n\n");
        message.append("复杂度：").append(string(data, "complexity", "")).append("\n");

        if (data.has("points") && data.get("points").isJsonArray()) {
            JsonArray points = data.getAsJsonArray("points");
            if (points.size() > 0) {
                message.append("\n关键点：\n");
                for (JsonElement element : points) {
                    if (!element.isJsonObject()) {
                        continue;
                    }
                    JsonObject point = element.getAsJsonObject();
                    int line = integer(point, "line", 0);
                    message.append("· ");
                    if (line > 0) {
                        message.append("第 ").append(line).append(" 行：");
                    }
                    message.append(string(point, "text", "")).append("\n");
                }
            }
        }
        String warningText = warnings(payload);
        if (!warningText.isBlank()) {
            message.append("\n运行提示：\n").append(warningText);
        }
        Messages.showMessageDialog(
                project,
                message.toString(),
                "Keryx · 代码解释",
                Messages.getInformationIcon()
        );
    }
}
