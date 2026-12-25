package com.keryx.plugin;

import com.intellij.ide.BrowserUtil;
import com.intellij.openapi.application.ApplicationManager;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.wm.ToolWindow;
import com.intellij.openapi.wm.ToolWindowFactory;
import com.intellij.openapi.wm.ToolWindowManager;
import com.intellij.ui.content.Content;
import com.intellij.ui.content.ContentFactory;
import com.intellij.ui.jcef.JBCefApp;
import com.intellij.ui.jcef.JBCefBrowser;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import org.jetbrains.annotations.NotNull;

/** Native IntelliJ tool window that embeds the Keryx workbench through JCEF. */
public final class KeryxToolWindowFactory implements ToolWindowFactory {
    public static final String TOOL_WINDOW_ID = "Keryx";
    private static final Map<Project, JBCefBrowser> BROWSERS = new ConcurrentHashMap<>();

    @Override
    public void createToolWindowContent(@NotNull Project project, @NotNull ToolWindow toolWindow) {
        if (!JBCefApp.isSupported()) {
            BrowserUtil.browse(KeryxAction.endpointOf(project));
            return;
        }
        JBCefBrowser browser = new JBCefBrowser();
        BROWSERS.put(project, browser);
        Content content = ContentFactory.getInstance().createContent(browser.getComponent(), "", false);
        content.setDisposer(browser);
        toolWindow.getContentManager().addContent(content);
        browser.loadURL(KeryxAction.endpointOf(project));
    }

    /** Show the tool window and navigate an already-created JCEF browser. */
    public static void show(@NotNull Project project, @NotNull String url) {
        ToolWindow toolWindow = ToolWindowManager.getInstance(project).getToolWindow(TOOL_WINDOW_ID);
        if (toolWindow == null) {
            BrowserUtil.browse(url);
            return;
        }
        toolWindow.show();
        ApplicationManager.getApplication().invokeLater(() -> {
            JBCefBrowser browser = BROWSERS.get(project);
            if (browser != null) {
                browser.loadURL(url);
            } else {
                BrowserUtil.browse(url);
            }
        });
    }
}
