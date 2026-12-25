package com.keryx.plugin;

import com.google.gson.JsonObject;
import com.intellij.openapi.editor.Editor;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;

public final class GenerateAction extends KeryxAction {
    @Override
    protected void perform(Project project, Editor editor) throws Exception {
        String prompt = Messages.showInputDialog(
                project,
                "描述你想生成的代码（会使用当前文件的语言；选中代码会作为上下文）",
                "Keryx · 生成代码",
                Messages.getQuestionIcon()
        );
        if (prompt == null || prompt.isBlank()) {
            return;
        }

        JsonObject body = new JsonObject();
        body.addProperty("prompt", prompt.trim());
        body.addProperty("language", language(editor));
        body.addProperty("context", selectedText(editor));

        JsonObject payload = client(project).post("/api/generate", body);
        JsonObject data = data(payload);
        String code = string(data, "code", "");
        String title = string(data, "title", "生成结果");
        String explanation = string(data, "explanation", "");
        if (code.isBlank()) {
            Messages.showWarningDialog(
                    project,
                    "模型没有返回代码。\n\n" + explanation + "\n\n" + warnings(payload),
                    "Keryx · 未生成代码"
            );
            return;
        }

        insertAtCaret(project, editor, code);
        StringBuilder message = new StringBuilder();
        message.append("已插入：").append(title).append("\n\n");
        message.append(explanation);
        String warningText = warnings(payload);
        if (!warningText.isBlank()) {
            message.append("\n\n运行提示：\n").append(warningText);
        }
        Messages.showMessageDialog(
                project,
                message.toString(),
                "Keryx · 生成完成",
                Messages.getInformationIcon()
        );
    }
}
