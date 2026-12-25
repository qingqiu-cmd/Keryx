package com.keryx.plugin;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.intellij.ide.util.PropertiesComponent;
import com.intellij.openapi.actionSystem.ActionUpdateThread;
import com.intellij.openapi.actionSystem.AnAction;
import com.intellij.openapi.actionSystem.AnActionEvent;
import com.intellij.openapi.actionSystem.CommonDataKeys;
import com.intellij.openapi.command.WriteCommandAction;
import com.intellij.openapi.editor.Editor;
import com.intellij.openapi.fileEditor.FileDocumentManager;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.ui.Messages;
import com.intellij.openapi.vfs.VirtualFile;
import java.util.Locale;

/** Shared wiring for all editor actions. */
public abstract class KeryxAction extends AnAction {
    protected static final String DEFAULT_ENDPOINT = "http://127.0.0.1:8000";

    protected abstract void perform(Project project, Editor editor) throws Exception;

    @Override
    public void actionPerformed(AnActionEvent event) {
        Project project = event.getData(CommonDataKeys.PROJECT);
        Editor editor = event.getData(CommonDataKeys.EDITOR);
        if (project == null || editor == null) {
            return;
        }
        try {
            perform(project, editor);
        } catch (Exception exception) {
            Messages.showErrorDialog(
                    project,
                    "Keryx 请求失败：" + messageOf(exception),
                    "Keryx"
            );
        }
    }

    @Override
    public ActionUpdateThread getActionUpdateThread() {
        return ActionUpdateThread.BGT;
    }

    public static String endpointOf(Project project) {
        String value = PropertiesComponent.getInstance(project)
                .getValue("keryx.endpoint", DEFAULT_ENDPOINT);
        return value == null || value.isBlank() ? DEFAULT_ENDPOINT : value.trim();
    }

    protected String endpoint(Project project) {
        return endpointOf(project);
    }

    protected KeryxClient client(Project project) {
        return new KeryxClient(endpoint(project));
    }

    protected String selectedText(Editor editor) {
        String selected = editor.getSelectionModel().getSelectedText();
        return selected == null || selected.isBlank() ? "" : selected;
    }

    protected String code(Editor editor) {
        String selected = selectedText(editor);
        return selected.isEmpty() ? editor.getDocument().getText() : selected;
    }

    protected void insertAtCaret(Project project, Editor editor, String text) {
        WriteCommandAction.runWriteCommandAction(project, () -> {
            editor.getDocument().insertString(editor.getCaretModel().getOffset(), text);
        });
    }

    protected String language(Editor editor) {
        VirtualFile file = FileDocumentManager.getInstance().getFile(editor.getDocument());
        if (file == null) {
            return "python";
        }
        String extension = file.getExtension();
        if (extension == null) {
            return "python";
        }
        switch (extension.toLowerCase(Locale.ROOT)) {
            case "java":
                return "java";
            case "js":
            case "jsx":
            case "ts":
            case "tsx":
                return "javascript";
            case "cpp":
            case "cc":
            case "cxx":
            case "h":
            case "hpp":
                return "cpp";
            case "v":
            case "sv":
            case "vh":
            case "svh":
                return "verilog";
            default:
                return "python";
        }
    }

    protected static JsonObject data(JsonObject payload) {
        return payload.getAsJsonObject("data");
    }

    protected static JsonObject meta(JsonObject payload) {
        return payload.has("meta") && payload.get("meta").isJsonObject()
                ? payload.getAsJsonObject("meta")
                : new JsonObject();
    }

    protected static String string(JsonObject object, String key, String fallback) {
        if (object == null || !object.has(key) || object.get(key).isJsonNull()) {
            return fallback;
        }
        return object.get(key).getAsString();
    }

    protected static int integer(JsonObject object, String key, int fallback) {
        try {
            return object != null && object.has(key) ? object.get(key).getAsInt() : fallback;
        } catch (RuntimeException exception) {
            return fallback;
        }
    }

    protected static String warnings(JsonObject payload) {
        JsonObject meta = meta(payload);
        if (!meta.has("warnings") || !meta.get("warnings").isJsonArray()) {
            return "";
        }
        JsonArray warnings = meta.getAsJsonArray("warnings");
        StringBuilder builder = new StringBuilder();
        for (JsonElement warning : warnings) {
            if (builder.length() > 0) {
                builder.append('\n');
            }
            builder.append("· ").append(warning.getAsString());
        }
        return builder.toString();
    }

    protected static String messageOf(Throwable throwable) {
        String message = throwable.getMessage();
        return message == null || message.isBlank() ? throwable.getClass().getSimpleName() : message;
    }

    protected static String severityLabel(String severity) {
        return switch (severity == null ? "" : severity) {
            case "critical" -> "严重";
            case "high" -> "高";
            case "medium" -> "中";
            case "low" -> "低";
            default -> "提示";
        };
    }

    protected static String formatReview(JsonObject payload) {
        JsonObject data = data(payload);
        StringBuilder builder = new StringBuilder();
        builder.append("评分：").append(integer(data, "score", 0)).append("/100\n\n");
        builder.append(string(data, "summary", "没有总结。")).append("\n");
        JsonArray issues = data.has("issues") && data.get("issues").isJsonArray()
                ? data.getAsJsonArray("issues")
                : new JsonArray();
        if (issues.size() > 0) {
            builder.append("\n发现问题：\n");
            for (JsonElement element : issues) {
                if (!element.isJsonObject()) {
                    continue;
                }
                JsonObject issue = element.getAsJsonObject();
                builder.append("\n[").append(severityLabel(string(issue, "severity", "info"))).append("] ");
                int line = integer(issue, "line", 0);
                if (line > 0) {
                    builder.append("第 ").append(line).append(" 行 ");
                }
                builder.append(string(issue, "title", "问题")).append("\n");
                builder.append(string(issue, "message", "")).append("\n");
                String suggestion = string(issue, "suggestion", "");
                if (!suggestion.isBlank()) {
                    builder.append("建议：").append(suggestion).append("\n");
                }
            }
        } else {
            builder.append("\n静态规则没有发现问题。\n");
        }
        JsonArray optimizations = data.has("optimizations") && data.get("optimizations").isJsonArray()
                ? data.getAsJsonArray("optimizations")
                : new JsonArray();
        if (optimizations.size() > 0) {
            builder.append("\n优化建议：\n");
            for (JsonElement optimization : optimizations) {
                builder.append("· ").append(optimization.getAsString()).append("\n");
            }
        }
        String warningText = warnings(payload);
        if (!warningText.isBlank()) {
            builder.append("\n运行提示：\n").append(warningText);
        }
        return builder.toString();
    }
}
