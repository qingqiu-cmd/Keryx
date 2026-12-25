package com.keryx.plugin;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.intellij.openapi.actionSystem.ActionUpdateThread;
import com.intellij.openapi.actionSystem.AnAction;
import com.intellij.openapi.actionSystem.AnActionEvent;
import com.intellij.openapi.progress.ProgressIndicator;
import com.intellij.openapi.progress.Task;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.project.ProjectRootManager;
import com.intellij.openapi.ui.Messages;
import com.intellij.openapi.vfs.VfsUtilCore;
import com.intellij.openapi.vfs.VirtualFile;
import com.intellij.openapi.roots.ProjectFileIndex;
import java.io.IOException;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.jetbrains.annotations.NotNull;

/** Scan project files and send them to the local Keryx workspace checker. */
public final class WorkspaceReviewAction extends AnAction {
    private static final Set<String> EXTENSIONS = new HashSet<>(List.of(
            "py", "java", "js", "jsx", "ts", "tsx", "cpp", "cc", "cxx", "c", "h", "hpp",
            "json", "xml", "gradle", "kts", "toml", "txt", "md"
    ));

    @Override
    public void actionPerformed(AnActionEvent event) {
        Project project = event.getProject();
        if (project == null) {
            return;
        }
        new Task.Backgroundable(project, "Keryx 项目检查", true) {
            private String result;
            private String sessionId;

            @Override
            public void run(@NotNull ProgressIndicator indicator) {
                try {
                    result = collectAndCheck(project, indicator);
                } catch (Exception exception) {
                    throw new RuntimeException(exception);
                }
            }

            @Override
            public void onSuccess() {
                if (result != null && !result.isBlank()) {
                    Messages.showInfoMessage(project, result, "Keryx 项目检查");
                }
                if (sessionId != null && !sessionId.isBlank()) {
                    String url = KeryxAction.endpointOf(project)
                            + "/?workspace=" + URLEncoder.encode(sessionId, StandardCharsets.UTF_8)
                            + "#workspace";
                    KeryxToolWindowFactory.show(project, url);
                }
            }

            @Override
            public void onThrowable(@NotNull Throwable error) {
                Messages.showErrorDialog(
                        project,
                        "Keryx 项目检查失败：" + KeryxAction.messageOf(error),
                        "Keryx"
                );
            }
        }.queue();
    }

    private String collectAndCheck(Project project, ProgressIndicator indicator) throws Exception {
        List<VirtualFile> files = new ArrayList<>();
        ProjectFileIndex.getInstance(project).iterateContent(file -> {
            if (indicator.isCanceled()) {
                return false;
            }
            if (!file.isDirectory() && EXTENSIONS.contains(String.valueOf(file.getExtension()).toLowerCase())) {
                files.add(file);
            }
            return files.size() < 80;
        });
        if (files.isEmpty()) {
            return "当前项目中没有找到受支持的源码或依赖清单。";
        }
        VirtualFile[] roots = ProjectRootManager.getInstance(project).getContentRoots();
        VirtualFile root = roots.length > 0 ? roots[0] : project.getBaseDir();
        JsonArray payloadFiles = new JsonArray();
        int totalChars = 0;
        for (VirtualFile file : files) {
            if (indicator.isCanceled()) {
                break;
            }
            String relative = root == null ? null : VfsUtilCore.getRelativePath(file, root, '/');
            if (relative == null) {
                continue;
            }
            String content;
            try {
                content = VfsUtilCore.loadText(file);
            } catch (IOException exception) {
                continue;
            }
            if (content.length() > 200000 || totalChars + content.length() > 600000) {
                break;
            }
            JsonObject item = new JsonObject();
            item.addProperty("path", relative);
            item.addProperty("content", content);
            item.addProperty("language", "auto");
            payloadFiles.add(item);
            totalChars += content.length();
        }
        if (payloadFiles.size() == 0) {
            return "没有读取到可检查的源码或依赖清单。";
        }
        JsonObject body = new JsonObject();
        body.add("files", payloadFiles);
        JsonObject payload = new KeryxClient(KeryxAction.endpointOf(project))
                .post("/api/workspace/review", body);
        JsonObject data = KeryxAction.data(payload);
        sessionId = KeryxAction.string(data, "session_id", "");
        StringBuilder message = new StringBuilder();
        message.append(KeryxAction.string(data, "summary", "项目检查完成。"));
        JsonArray issues = data.has("issues") && data.get("issues").isJsonArray()
                ? data.getAsJsonArray("issues")
                : new JsonArray();
        int projectIssues = 0;
        int fileIssues = 0;
        for (JsonElement element : issues) {
            if (!element.isJsonObject()) {
                continue;
            }
            JsonObject issue = element.getAsJsonObject();
            if ("project".equals(KeryxAction.string(issue, "scope", "project"))) {
                projectIssues += 1;
            } else {
                fileIssues += 1;
            }
        }
        message.append("\n评分：").append(KeryxAction.integer(data, "score", 0)).append("/100");
        message.append("\n跨文件问题：").append(projectIssues)
                .append("，单文件问题：").append(fileIssues);
        int shown = 0;
        for (JsonElement element : issues) {
            if (!element.isJsonObject() || shown >= 12) {
                break;
            }
            JsonObject issue = element.getAsJsonObject();
            message.append("\n\n[").append(KeryxAction.severityLabel(
                    KeryxAction.string(issue, "severity", "info")
            )).append("] ");
            String file = KeryxAction.string(issue, "file", "");
            if (!file.isBlank()) {
                message.append(file).append(" ");
            }
            message.append(KeryxAction.string(issue, "title", "问题"));
            String suggestion = KeryxAction.string(issue, "suggestion", "");
            if (!suggestion.isBlank()) {
                message.append("\n建议：").append(suggestion);
            }
            shown += 1;
        }
        if (issues.size() > shown) {
            message.append("\n\n其余 ").append(issues.size() - shown).append(" 条问题请在网页工作台查看。");
        }
        return message.toString();
    }

    @Override
    public ActionUpdateThread getActionUpdateThread() {
        return ActionUpdateThread.BGT;
    }
}
