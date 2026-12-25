package com.keryx.plugin;

import com.google.gson.JsonObject;
import com.intellij.openapi.editor.Editor;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;

public final class ReviewAction extends KeryxAction {
    @Override
    protected void perform(Project project, Editor editor) throws Exception {
        String source = code(editor);
        if (source.isBlank()) {
            Messages.showInfoMessage(project, "没有可审查的代码。", "Keryx");
            return;
        }

        JsonObject body = new JsonObject();
        body.addProperty("code", source);
        body.addProperty("language", language(editor));

        JsonObject payload = client(project).post("/api/review", body);
        Messages.showMessageDialog(
                project,
                formatReview(payload),
                "Keryx · 审查结果",
                Messages.getInformationIcon()
        );
    }
}
