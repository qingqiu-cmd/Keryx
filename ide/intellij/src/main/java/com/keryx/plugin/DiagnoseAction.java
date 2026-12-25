package com.keryx.plugin;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.intellij.openapi.editor.Editor;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;

public final class DiagnoseAction extends KeryxAction {
    @Override
    protected void perform(Project project, Editor editor) throws Exception {
        String error = selectedText(editor);
        if (error.isBlank()) {
            Messages.showInfoMessage(
                    project,
                    "请先选中错误信息或堆栈，再运行“诊断错误信息”。",
                    "Keryx"
            );
            return;
        }

        JsonObject body = new JsonObject();
        body.addProperty("error", error);
        body.addProperty("code", editor.getDocument().getText());
        body.addProperty("language", language(editor));

        JsonObject payload = client(project).post("/api/diagnose", body);
        JsonObject data = data(payload);
        StringBuilder message = new StringBuilder();
        message.append("结论：").append(string(data, "summary", "")).append("\n\n");

        JsonArray causes = data.has("likely_causes") && data.get("likely_causes").isJsonArray()
                ? data.getAsJsonArray("likely_causes")
                : new JsonArray();
        if (causes.size() > 0) {
            message.append("可能原因：\n");
            for (JsonElement element : causes) {
                if (!element.isJsonObject()) {
                    continue;
                }
                JsonObject cause = element.getAsJsonObject();
                message.append("· ").append(string(cause, "cause", "原因")).append("：")
                        .append(string(cause, "explanation", "")).append("\n");
            }
            message.append("\n");
        }

        JsonArray fixes = data.has("fixes") && data.get("fixes").isJsonArray()
                ? data.getAsJsonArray("fixes")
                : new JsonArray();
        if (fixes.size() > 0) {
            message.append("修复顺序：\n");
            int index = 1;
            for (JsonElement fix : fixes) {
                message.append(index++).append(". ").append(fix.getAsString()).append("\n");
            }
            message.append("\n");
        }

        if (data.has("example") && data.get("example").isJsonObject()) {
            JsonObject example = data.getAsJsonObject("example");
            message.append("错误写法：\n")
                    .append(string(example, "before", ""))
                    .append("\n\n修复写法：\n")
                    .append(string(example, "after", ""))
                    .append("\n\n");
        }

        JsonArray checklist = data.has("checklist") && data.get("checklist").isJsonArray()
                ? data.getAsJsonArray("checklist")
                : new JsonArray();
        if (checklist.size() > 0) {
            message.append("接下来检查：\n");
            for (JsonElement item : checklist) {
                message.append("· ").append(item.getAsString()).append("\n");
            }
        }

        String warningText = warnings(payload);
        if (!warningText.isBlank()) {
            message.append("\n运行提示：\n").append(warningText);
        }
        Messages.showMessageDialog(
                project,
                message.toString(),
                "Keryx · 错误诊断",
                Messages.getInformationIcon()
        );
    }
}
