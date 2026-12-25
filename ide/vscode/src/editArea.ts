/**
 * Keryx edit area: stage editable copies of workspace files, then write the
 * modified content back only after an explicit user action.
 *
 * The actual editing happens in ordinary VS Code text editors (untitled
 * copies), so the user keeps language support, undo and accessibility.  This
 * class manages the staged copy ↔ source-file mapping, conflict checks, diff
 * previews and the explicit write-back.
 */
import * as fs from "node:fs";
import * as path from "node:path";
import * as vscode from "vscode";

export interface EditSourceFile {
  path?: string;
  root?: string;
  relative_path?: string;
  language?: string;
}

interface StagedFile {
  id: string;
  sourceUri: vscode.Uri;
  sourcePath: string;
  root: string;
  relativePath: string;
  languageId: string;
  originalText: string;
  currentText: string;
  sourceVersion: number;
  stagingUri: vscode.Uri;
  stagingOpen: boolean;
  dirty: boolean;
  applied: boolean;
}

export class KeryxEditArea implements vscode.WebviewViewProvider, vscode.Disposable {
  public static readonly viewType = "keryx.editArea";

  private view?: vscode.WebviewView;
  private panel?: vscode.WebviewPanel;
  private readonly entries = new Map<string, StagedFile>();
  private readonly disposables: vscode.Disposable[] = [];
  private stateTimer: NodeJS.Timeout | undefined;
  private busy = false;

  constructor(
    private readonly extensionUri: vscode.Uri,
    private readonly output: vscode.OutputChannel
  ) {
    this.disposables.push(
      vscode.workspace.onDidChangeTextDocument((event) => {
        const entry = this.findByStagingUri(event.document.uri);
        if (!entry) return;
        entry.currentText = event.document.getText();
        entry.stagingOpen = true;
        entry.dirty = entry.currentText !== entry.originalText;
        if (entry.dirty) entry.applied = false;
        this.scheduleState();
      }),
      vscode.workspace.onDidCloseTextDocument((document) => {
        const entry = this.findByStagingUri(document.uri);
        if (!entry) return;
        entry.stagingOpen = false;
        this.scheduleState();
      })
    );
  }

  dispose(): void {
    if (this.stateTimer) clearTimeout(this.stateTimer);
    for (const disposable of this.disposables.splice(0)) disposable.dispose();
    this.panel?.dispose();
    this.panel = undefined;
    for (const entry of this.entries.values()) {
      void this.closeStagingTab(entry);
    }
    this.entries.clear();
  }

  async show(): Promise<void> {
    await this.openPanel();
  }

  isStagingUri(uri: vscode.Uri): boolean {
    const key = uri.toString();
    for (const entry of this.entries.values()) {
      if (entry.stagingUri.toString() === key) return true;
    }
    return false;
  }

  async openPanel(): Promise<void> {
    const media = vscode.Uri.joinPath(this.extensionUri, "media");
    if (!this.panel) {
      this.panel = vscode.window.createWebviewPanel(
        "keryx.editAreaPanel",
        "Keryx 编辑区",
        vscode.ViewColumn.Beside,
        {
          enableScripts: true,
          retainContextWhenHidden: true,
          localResourceRoots: [media],
        }
      );
      this.panel.webview.options = {
        enableScripts: true,
        localResourceRoots: [media],
      };
      this.panel.webview.onDidReceiveMessage((message: Record<string, unknown>) => {
        void this.handleViewMessage(message);
      });
      this.panel.webview.html = this.renderHtml(this.panel.webview);
      this.panel.onDidDispose(
        () => {
          this.panel = undefined;
        },
        undefined,
        []
      );
    } else {
      this.panel.reveal(vscode.ViewColumn.Beside, false);
    }
    this.postState();
  }

  resolveWebviewView(webviewView: vscode.WebviewView): void {
    this.view = webviewView;
    const media = vscode.Uri.joinPath(this.extensionUri, "media");
    webviewView.webview.options = {
      enableScripts: true,
      localResourceRoots: [media],
    };
    webviewView.webview.onDidReceiveMessage((message: Record<string, unknown>) => {
      void this.handleViewMessage(message);
    });
    webviewView.webview.html = this.renderHtml(webviewView.webview);
    webviewView.onDidDispose(() => {
      this.view = undefined;
    });
    this.postState();
  }

  async loadGenerated(
    sourcePath: string,
    content: string,
    label = "内联修改稿"
  ): Promise<void> {
    const sourceUri = vscode.Uri.file(sourcePath);
    let source: vscode.TextDocument;
    try {
      source = await vscode.workspace.openTextDocument(sourceUri);
    } catch (error) {
      void vscode.window.showWarningMessage(
        `Keryx：无法打开源文件：${sourcePath}（${errorMessage(error)}）`
      );
      return;
    }
    const existing = [...this.entries.values()].find(
      (entry) => entry.sourceUri.fsPath === sourceUri.fsPath
    );
    if (existing) {
      this.entries.delete(existing.id);
      await this.closeStagingTab(existing);
    }
    const staging = await vscode.workspace.openTextDocument({
      language: source.languageId,
      content,
    });
    const root = vscode.workspace.getWorkspaceFolder(sourceUri)?.uri.fsPath || "";
    const relativePath = root
      ? path.relative(root, sourcePath).replace(/\\/g, "/")
      : path.basename(sourcePath);
    const id = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
    const entry: StagedFile = {
      id,
      sourceUri,
      sourcePath,
      root,
      relativePath,
      languageId: source.languageId,
      originalText: source.getText(),
      currentText: content,
      sourceVersion: source.version,
      stagingUri: staging.uri,
      stagingOpen: true,
      dirty: content !== source.getText(),
      applied: false,
    };
    this.entries.set(id, entry);
    await this.closeOtherStagingTabs(entry);
    await vscode.window.showTextDocument(staging, {
      preview: true,
      viewColumn: vscode.ViewColumn.Beside,
    });
    await this.revealView();
    this.postState();
    void vscode.window.showInformationMessage(
      `Keryx：已把${label}载入修改稿。请在编辑区核对差异后点击“将 Keryx 修改载入文件”，不会自动改原文件。`
    );
  }

  async loadFiles(
    files: EditSourceFile[],
    options: { open?: boolean; panel?: boolean } = {}
  ): Promise<void> {
    const open = options.open ?? files.length === 1;
    let loaded = 0;
    for (const file of files) {
      try {
        if (await this.addFile(file, open)) loaded += 1;
      } catch (error) {
        this.output.appendLine(`[edit-area] ${errorMessage(error)}`);
        void vscode.window.showWarningMessage(`Keryx：无法载入 ${file.path || "文件"}：${errorMessage(error)}`);
      }
    }
    if (loaded) {
      if (options.panel) {
        await this.openPanel();
      } else {
        await this.revealView();
      }
      void vscode.window.showInformationMessage(
        `Keryx：已载入 ${loaded} 个文件到修改稿。修改稿不能直接运行；编辑后点击“将 Keryx 修改载入文件”写回原文件，再运行原文件。`
      );
    } else if (options.panel) {
      await this.openPanel();
    }
    this.postState();
  }

  async loadFromDialog(): Promise<void> {
    const uris = await vscode.window.showOpenDialog({
      canSelectMany: true,
      openLabel: "载入到 Keryx 编辑区",
      defaultUri: vscode.workspace.workspaceFolders?.[0]?.uri,
      filters: {
        代码文件: [
          "py", "java", "js", "jsx", "mjs", "cjs", "ts", "tsx",
          "c", "cc", "cpp", "cxx", "h", "hh", "hpp", "hxx",
        ],
        所有文件: ["*"],
      },
    });
    if (!uris?.length) return;
    await this.loadFiles(uris.map((uri) => ({ path: uri.fsPath })), {
      panel: Boolean(this.panel),
    });
  }

  async applyAll(): Promise<void> {
    if (this.busy) return;
    const candidates = [...this.entries.values()].filter((entry) => entry.dirty && !entry.applied);
    if (!candidates.length) {
      void vscode.window.showInformationMessage("Keryx：修改稿没有变化，不需要写回。");
      return;
    }
    this.busy = true;
    this.postState();
    let written = 0;
    let conflicts = 0;
    let closed = 0;
    try {
      for (const entry of candidates) {
        const staging = this.findStagingDocument(entry);
        if (!staging) {
          closed += 1;
          continue;
        }
        const nextText = staging.getText();
        if (nextText === entry.originalText) {
          entry.dirty = false;
          continue;
        }
        let source: vscode.TextDocument;
        try {
          source = await vscode.workspace.openTextDocument(entry.sourceUri);
        } catch (error) {
          void vscode.window.showErrorMessage(`Keryx：原文件无法打开：${entry.sourcePath}（${errorMessage(error)}）`);
          continue;
        }
        const currentText = source.getText();
        if (currentText !== entry.originalText) {
          const answer = await vscode.window.showWarningMessage(
            `${entry.relativePath} 在载入修改稿后又被修改。仍然用 Keryx 修改稿覆盖吗？`,
            { modal: true },
            "仍然覆盖"
          );
          if (answer !== "仍然覆盖") {
            conflicts += 1;
            continue;
          }
        }
        const edit = new vscode.WorkspaceEdit();
        edit.replace(
          entry.sourceUri,
          new vscode.Range(source.positionAt(0), source.positionAt(currentText.length)),
          nextText
        );
        const ok = await vscode.workspace.applyEdit(edit);
        if (!ok) {
          void vscode.window.showErrorMessage(`Keryx：无法写回 ${entry.relativePath}。`);
          continue;
        }
        const saved = await source.save();
        if (!saved) {
          void vscode.window.showWarningMessage(`Keryx：${entry.relativePath} 已修改但保存失败，请检查文件是否只读。`);
          continue;
        }
        entry.originalText = nextText;
        entry.currentText = nextText;
        entry.sourceVersion = source.version;
        entry.dirty = false;
        entry.applied = true;
        written += 1;
      }
    } finally {
      this.busy = false;
      this.postState();
    }
    if (written) {
      void vscode.window.showInformationMessage(`Keryx：已将 ${written} 个文件的修改写回原文件。`);
    }
    if (closed) {
      void vscode.window.showWarningMessage(
        `Keryx：有 ${closed} 个修改稿标签已关闭，未写回；请重新打开修改稿后再试。`
      );
    }
    if (!written && conflicts) {
      void vscode.window.showInformationMessage("Keryx：已取消覆盖；原文件没有改变。");
    }
  }

  async openEntry(id: string): Promise<void> {
    const entry = this.entries.get(id);
    if (!entry) return;
    const doc = await this.ensureStagingDocument(entry);
    await this.closeOtherStagingTabs(entry);
    await vscode.window.showTextDocument(doc, { preview: true, viewColumn: vscode.ViewColumn.Beside });
  }

  async openDiff(id: string): Promise<void> {
    const entry = this.entries.get(id);
    if (!entry) return;
    const doc = await this.ensureStagingDocument(entry);
    await this.closeKeryxDiffTabs();
    await vscode.commands.executeCommand(
      "vscode.diff",
      entry.sourceUri,
      doc.uri,
      `${entry.relativePath}（原文件 ↔ Keryx 修改稿）`,
      { preview: true, viewColumn: vscode.ViewColumn.Beside }
    );
  }

  async removeEntry(id: string): Promise<void> {
    const entry = this.entries.get(id);
    if (!entry) return;
    if (entry.dirty && !entry.applied) {
      const answer = await vscode.window.showWarningMessage(
        `${entry.relativePath} 的修改还没有写回原文件，移除修改稿会丢弃这些修改。`,
        { modal: true },
        "移除修改稿"
      );
      if (answer !== "移除修改稿") return;
    }
    this.entries.delete(id);
    await this.closeStagingTab(entry);
    this.postState();
  }

  private async handleViewMessage(message: Record<string, unknown>): Promise<void> {
    const type = String(message.type || "");
    if (type === "ready") {
      this.postState();
    } else if (type === "load") {
      await this.loadFromDialog();
    } else if (type === "apply") {
      await this.applyAll();
    } else if (type === "open") {
      await this.openEntry(String(message.id || ""));
    } else if (type === "diff") {
      await this.openDiff(String(message.id || ""));
    } else if (type === "remove") {
      await this.removeEntry(String(message.id || ""));
    }
  }

  private async addFile(file: EditSourceFile, show = true): Promise<boolean> {
    const sourcePath = this.resolveSourcePath(file);
    if (!sourcePath) return false;
    const sourceUri = vscode.Uri.file(sourcePath);
    const existing = [...this.entries.values()].find(
      (entry) => entry.sourceUri.fsPath === sourceUri.fsPath
    );
    if (existing) {
      if (show) await this.openEntry(existing.id);
      return false;
    }
    try {
      await vscode.workspace.fs.stat(sourceUri);
    } catch {
      throw new Error("文件不存在");
    }
    const source = await vscode.workspace.openTextDocument(sourceUri);
    const staging = await vscode.workspace.openTextDocument({
      language: source.languageId,
      content: source.getText(),
    });
    const root = vscode.workspace.getWorkspaceFolder(sourceUri)?.uri.fsPath || String(file.root || "");
    const relativePath = root
      ? path.relative(root, sourcePath).replace(/\\/g, "/")
      : path.basename(sourcePath);
    const id = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
    const entry: StagedFile = {
      id,
      sourceUri,
      sourcePath,
      root,
      relativePath,
      languageId: source.languageId,
      originalText: source.getText(),
      currentText: source.getText(),
      sourceVersion: source.version,
      stagingUri: staging.uri,
      stagingOpen: true,
      dirty: false,
      applied: false,
    };
    this.entries.set(id, entry);
    if (show) {
      await this.closeOtherStagingTabs(entry);
      await vscode.window.showTextDocument(staging, {
        preview: true,
        viewColumn: vscode.ViewColumn.Beside,
      });
    }
    return true;
  }

  private async closeOtherStagingTabs(keep: StagedFile): Promise<void> {
    const keepUri = keep.stagingUri.toString();
    const stagingUris = new Set(
      [...this.entries.values()].map((entry) => entry.stagingUri.toString())
    );
    const tabs: vscode.Tab[] = [];
    for (const group of vscode.window.tabGroups.all) {
      for (const tab of group.tabs) {
        const input = tab.input;
        if (!(input instanceof vscode.TabInputText)) continue;
        const uri = input.uri.toString();
        if (uri !== keepUri && stagingUris.has(uri)) tabs.push(tab);
      }
    }
    if (tabs.length) await vscode.window.tabGroups.close(tabs);
  }

  private async closeKeryxDiffTabs(): Promise<void> {
    const tabs: vscode.Tab[] = [];
    for (const group of vscode.window.tabGroups.all) {
      for (const tab of group.tabs) {
        if (
          tab.input instanceof vscode.TabInputTextDiff &&
          tab.label.includes("Keryx 修改稿")
        ) {
          tabs.push(tab);
        }
      }
    }
    if (tabs.length) await vscode.window.tabGroups.close(tabs);
  }

  private resolveSourcePath(file: EditSourceFile): string {
    const raw = String(file.path || "").trim();
    if (!raw) return "";
    if (path.isAbsolute(raw)) return raw;
    const root = String(file.root || "").trim();
    if (root) return path.resolve(root, raw);
    const folder = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
    return folder ? path.resolve(folder, raw) : raw;
  }

  private findByStagingUri(uri: vscode.Uri): StagedFile | undefined {
    const key = uri.toString();
    for (const entry of this.entries.values()) {
      if (entry.stagingUri.toString() === key) return entry;
    }
    return undefined;
  }

  private findStagingDocument(entry: StagedFile): vscode.TextDocument | undefined {
    return vscode.workspace.textDocuments.find(
      (document) => document.uri.toString() === entry.stagingUri.toString()
    );
  }

  private async ensureStagingDocument(entry: StagedFile): Promise<vscode.TextDocument> {
    const existing = this.findStagingDocument(entry);
    if (existing) {
      entry.stagingOpen = true;
      return existing;
    }
    const document = await vscode.workspace.openTextDocument({
      language: entry.languageId,
      content: entry.currentText,
    });
    entry.stagingUri = document.uri;
    entry.stagingOpen = true;
    return document;
  }

  private async closeStagingTab(entry: StagedFile): Promise<void> {
    const key = entry.stagingUri.toString();
    const tabs = vscode.window.tabGroups.all.flatMap((group) => group.tabs);
    for (const tab of tabs) {
      if (
        tab.input instanceof vscode.TabInputText &&
        tab.input.uri.toString() === key
      ) {
        try {
          await vscode.window.tabGroups.close(tab);
        } catch {
          // Dirty untitled tabs can prompt; leave them for the user.
        }
        return;
      }
    }
  }

  private async revealView(): Promise<void> {
    try {
      await vscode.commands.executeCommand("workbench.view.extension.keryx");
    } catch {
      // The view may already be resolved.
    }
    this.view?.show(true);
  }

  private scheduleState(): void {
    if (this.stateTimer) clearTimeout(this.stateTimer);
    this.stateTimer = setTimeout(() => {
      this.stateTimer = undefined;
      this.postState();
    }, 80);
  }

  private postState(): void {
    const files = [...this.entries.values()].map((entry) => ({
      id: entry.id,
      sourcePath: entry.sourcePath,
      relativePath: entry.relativePath,
      languageId: entry.languageId,
      dirty: entry.dirty,
      applied: entry.applied,
      stagingOpen: entry.stagingOpen,
      lines: entry.currentText.split("\n").length,
    }));
    const state = {
      type: "state",
      files,
      busy: this.busy,
      canApply: files.some((file) => file.dirty && file.stagingOpen && !file.applied),
    };
    if (this.view) {
      this.view.description = files.length ? `${files.length} 个修改稿` : "";
      void this.view.webview.postMessage(state);
    }
    if (this.panel) {
      void this.panel.webview.postMessage(state);
    }
  }

  private renderHtml(webview: vscode.Webview): string {
    const media = vscode.Uri.joinPath(this.extensionUri, "media");
    const nonce = Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
    const css = webview.asWebviewUri(vscode.Uri.joinPath(media, "agent.css")).toString();
    const editCss = webview.asWebviewUri(vscode.Uri.joinPath(media, "edit-area.css")).toString();
    const js = webview.asWebviewUri(vscode.Uri.joinPath(media, "edit-area.js")).toString();
    const icon = webview.asWebviewUri(vscode.Uri.joinPath(media, "keryx-assistant.png")).toString();
    const template = fs.readFileSync(
      path.join(media.fsPath, "edit-area.html"),
      "utf8"
    );
    return template
      .replace(/{{csp}}/g, webview.cspSource)
      .replace(/{{nonce}}/g, nonce)
      .replace(/{{css}}/g, css)
      .replace(/{{editCss}}/g, editCss)
      .replace(/{{js}}/g, js)
      .replace(/{{assistantIcon}}/g, icon);
  }
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
