import * as fs from "node:fs";
import { spawn } from "node:child_process";
import * as path from "node:path";
import * as vscode from "vscode";
import { SymbolContextController, type SymbolApi } from "./symbolContext";
import { KeryxEditArea, type EditSourceFile } from "./editArea";
import { registerQuickChat } from "./quickChat";

function uiText(zh: string, en: string): string {
  const language = vscode.workspace.getConfiguration("keryx").get<string>("uiLanguage", "zh");
  return language === "en" ? en : zh;
}

type Language = "python" | "java" | "javascript" | "cpp" | "verilog";
type Severity = "critical" | "high" | "medium" | "low" | "info";

interface ApiMeta {
  provider: "llm" | "offline";
  model: string;
  elapsed_ms: number;
  warnings: string[];
  fallback: boolean;
  requested_provider: string;
}

interface ApiEnvelope<T> {
  ok: boolean;
  data: T;
  meta: ApiMeta;
}

interface GenerateData {
  title: string;
  code: string;
  explanation: string;
  language: Language;
  follow_ups: string[];
}

interface CompleteSuggestion {
  label: string;
  text: string;
  detail: string;
}

interface CompleteData {
  completion: string;
  suggestions: CompleteSuggestion[];
  naming_tips: string[];
}

interface IndexData {
  root: string;
  files: number;
  chunks: number;
  symbols: number;
  import_edges: number;
  call_edges?: number;
  embedding: Record<string, unknown>;
  files_indexed: string[];
}

interface CompletionData {
  completion: string;
  mode: "fim" | "chat-fallback" | "offline";
  model: string;
  language: string;
  language_label: string;
  context_used: Array<{
    path: string;
    symbol: string;
    start_line: number;
    end_line: number;
    score: number;
    sources: string[];
  }>;
  context_chars: number;
  index: Record<string, unknown>;
}

interface ReviewIssue {
  severity: Severity;
  line: number;
  category: string;
  title: string;
  message: string;
  suggestion: string;
  source: string;
}

interface ReviewData {
  score: number;
  summary: string;
  issues: ReviewIssue[];
  optimizations: string[];
  refactor_note: string;
}

interface TestsData {
  title: string;
  test_code: string;
  framework: string;
  cases: string[];
  how_to_run: string;
}

interface DocsData {
  title: string;
  doc_markdown: string;
}

interface AskData {
  answer: string;
  points: string[];
}

interface LocateFile {
  path: string;
  display_path?: string;
  is_test?: boolean;
  lines?: number[];
  functions?: string[];
  reason?: string;
  code?: string;
}

interface LocateData {
  files?: LocateFile[];
  combined_code?: string;
  message?: string;
}

interface ExplainData {
  summary: string;
  points: Array<{ line: number; text: string }>;
  complexity: string;
}

interface DiagnoseData {
  summary: string;
  likely_causes: Array<{ cause: string; confidence: number; explanation: string }>;
  error_path: Array<{ title: string; detail: string; evidence: string }>;
  fixes: string[];
  example: { before: string; after: string } | null;
  beginner_tip: string;
  verification: string[];
  checklist: string[];
  focus_line: number | null;
  focus_code: string | null;
}

interface HealthData {
  name: string;
  version: string;
  provider: "llm" | "offline";
  model: string;
  note: string;
  llm_ready: boolean;
  fim?: {
    enabled?: boolean;
    base_url?: string;
    model?: string;
    available?: boolean;
    error?: string;
  };
  routes?: Array<{ task: string; model: string; base_url: string }>;
}

interface WorkspaceFileInfo {
  path: string;
  language: string;
  language_label: string;
  role: string;
  lines: number;
  bytes: number;
  content: string;
  issue_count: number;
}

interface WorkspaceIssue {
  severity: Severity;
  file: string;
  line: number;
  column: number;
  category: string;
  rule_id: string;
  title: string;
  message: string;
  suggestion: string;
  source: string;
  scope: "project" | "file";
  related_files: string[];
}

interface FileIdentityData {
  path: string;
  extension: string;
  extension_language: string | null;
  vscode_language: string | null;
  detected_language: string | null;
  language_id: string;
  suggested_language_id: string;
  suggested_extension: string;
  confidence: number;
  mismatch: boolean;
  active_mismatch: boolean;
  language_id_matches: boolean;
  probes: Record<string, unknown>;
}

interface WorkspaceReviewData {
  summary: string;
  score: number;
  issues: WorkspaceIssue[];
  root_causes?: Array<Record<string, unknown>>;
  metrics: Record<string, number | string | string[]>;
  files: WorkspaceFileInfo[];
  notes: string;
  languages: string[];
  session_id?: string;
}

const LANGUAGE_NAMES: Record<Language, string> = {
  python: "Python",
  java: "Java",
  javascript: "JavaScript",
  cpp: "C++",
  verilog: "Verilog/SystemVerilog",
};

const LANGUAGE_ITEMS: Array<vscode.QuickPickItem & { language: Language }> = [
  { label: "Python", description: "python", language: "python" },
  { label: "Java", description: "java", language: "java" },
  { label: "JavaScript", description: "javascript", language: "javascript" },
  { label: "C++", description: "cpp", language: "cpp" },
  { label: "Verilog/SystemVerilog", description: "verilog", language: "verilog" },
];

class KeryxClient {
  constructor(private readonly endpoint: string) {}

  async get<T>(path: string, timeoutMs = 120000): Promise<ApiEnvelope<T>> {
    return this.request<T>("GET", path, undefined, timeoutMs);
  }

  async post<T>(
    path: string,
    body: unknown,
    timeoutMs = 120000,
    signal?: AbortSignal
  ): Promise<ApiEnvelope<T>> {
    return this.request<T>("POST", path, body, timeoutMs, signal);
  }

  private async request<T>(
    method: string,
    path: string,
    body: unknown,
    timeoutMs: number,
    signal?: AbortSignal
  ): Promise<ApiEnvelope<T>> {
    const url = `${this.endpoint.replace(/\/+$/, "")}${path}`;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const onAbort = () => controller.abort();
    if (signal) {
      if (signal.aborted) controller.abort();
      else signal.addEventListener("abort", onAbort, { once: true });
    }

    let response: Response;
    try {
      const uiLanguage = vscode.workspace.getConfiguration("keryx").get<string>("uiLanguage", "zh");
      const headers: Record<string, string> = {};
      if (body !== undefined) headers["Content-Type"] = "application/json";
      if (uiLanguage === "en") headers["X-Keryx-UI-Language"] = "en";
      response = await fetch(url, {
        method,
        headers: Object.keys(headers).length ? headers : undefined,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
      });
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") {
        throw new Error(uiText("Keryx 请求已取消或超时。", "Keryx request was cancelled or timed out."));
      }
      throw new Error(
        uiText(
          `无法连接 Keryx 后端（${this.endpoint}）。请在项目根目录运行 ./start.sh（Windows 用 start.bat），或激活环境后运行 python -m uvicorn app.main:app。`,
          `Cannot connect to the Keryx backend (${this.endpoint}). Start it with ./start.sh (start.bat on Windows), or run python -m uvicorn app.main:app after activating your environment.`
        )
      );
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener("abort", onAbort);
    }

    let payload: any = undefined;
    const text = await response.text();
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch (_error) {
        payload = undefined;
      }
    }

    if (!response.ok) {
      const detail = payload?.error?.message || payload?.detail || `HTTP ${response.status}`;
      throw new Error(Array.isArray(detail) ? JSON.stringify(detail) : String(detail));
    }
    if (!payload || payload.ok === false) {
      throw new Error(payload?.error?.message || "后端返回了无法识别的响应。");
    }
    return payload as ApiEnvelope<T>;
  }
}

function getEndpoint(): string {
  return vscode.workspace
    .getConfiguration("keryx")
    .get<string>("endpoint", "http://127.0.0.1:8000")
    .trim();
}

function configValue<T>(key: string, fallback: T): T {
  return vscode.workspace.getConfiguration("keryx").get<T>(key, fallback);
}

function escapeFrameAttribute(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function keryxFrameHtml(url: string): string {
  let origin = "http://127.0.0.1:8000";
  try {
    origin = new URL(url).origin;
  } catch {
    // Keep the default CSP origin if a malformed endpoint is configured.
  }
  const nonce = Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
  return `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src ${origin}; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    html, body { margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; background: var(--vscode-editor-background); }
    #keryx-frame { width: 100%; height: 100%; border: 0; display: block; }
  </style>
</head>
<body>
  <iframe id="keryx-frame" title="Keryx 工作台" src="${escapeFrameAttribute(url)}"></iframe>
  <script nonce="${nonce}">
    const vscode = acquireVsCodeApi();
    window.addEventListener("message", (event) => {
      if (event.origin !== ${JSON.stringify(origin)}) return;
      const message = event.data || {};
      if (message.source !== "keryx-web") return;
      if (message.type === "editWorkspace") {
        vscode.postMessage({
          type: "editWorkspace",
          sessionId: typeof message.sessionId === "string" ? message.sessionId : "",
          files: Array.isArray(message.files) ? message.files : [],
        });
      } else if (message.type === "runTests") {
        vscode.postMessage({
          type: "runTests",
          sessionId: typeof message.sessionId === "string" ? message.sessionId : "",
        });
      }
    });
  </script>
</body>
</html>`;
}

class KeryxWorkbenchPanel {
  private panel: vscode.WebviewPanel | undefined;
  private currentUrl = "";

  open(url: string, title = "Keryx"): void {
    this.currentUrl = url;
    if (this.panel) {
      this.panel.title = title;
      this.panel.webview.html = keryxFrameHtml(url);
      this.panel.reveal(vscode.ViewColumn.Active, false);
      return;
    }
    this.panel = vscode.window.createWebviewPanel(
      "keryx.workbenchPanel",
      title,
      vscode.ViewColumn.Active,
      {
        enableScripts: true,
        retainContextWhenHidden: true,
        localResourceRoots: [],
      }
    );
    this.panel.webview.html = keryxFrameHtml(url);
    this.panel.webview.onDidReceiveMessage((message: Record<string, unknown>) => {
      if (!message) return;
      if (message.type === "editWorkspace") {
        void vscode.commands.executeCommand("keryx.editWorkspace", message);
      } else if (message.type === "runTests") {
        void vscode.commands.executeCommand("keryx.runProjectTestsForSession", message.sessionId);
      }
    });
    this.panel.onDidDispose(
      () => {
        this.panel = undefined;
      },
      undefined,
      []
    );
  }

  reload(): void {
    if (this.panel && this.currentUrl) {
      this.panel.webview.html = keryxFrameHtml(this.currentUrl);
    }
  }
}

class KeryxAgentSession {
  private selectedWorkspace = "";
  private initialMessages: unknown[] | undefined;
  private ready = false;
  private pendingRun: Record<string, unknown> | undefined;
  private pendingQuickPrompt: { mode: string; prompt: string } | undefined;

  constructor(
    private readonly webview: vscode.Webview,
    private readonly extensionUri: vscode.Uri,
    private readonly output: vscode.OutputChannel,
    private readonly large: boolean
  ) {}

  html(): string {
    const media = vscode.Uri.joinPath(this.extensionUri, "media");
    const nonce = Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
    const css = this.webview.asWebviewUri(vscode.Uri.joinPath(media, "agent.css")).toString();
    const js = this.webview.asWebviewUri(vscode.Uri.joinPath(media, "agent.js")).toString();
    const assistantIcon = this.webview
      .asWebviewUri(vscode.Uri.joinPath(media, "keryx-assistant.png"))
      .toString();
    const cspSource = this.webview.cspSource;
    let frameSource = "http://127.0.0.1:8000";
    try {
      frameSource = new URL(getEndpoint()).origin;
    } catch {
      // Keep the default origin for malformed endpoint values.
    }
    const template = fs.readFileSync(path.join(media.fsPath, "agent.html"), "utf8");
    return template
      .replace(/{{csp}}/g, cspSource)
      .replace(/{{nonce}}/g, nonce)
      .replace(/{{css}}/g, css)
      .replace(/{{js}}/g, js)
      .replace(/{{assistantIcon}}/g, assistantIcon)
      .replace(/{{frameSource}}/g, frameSource)
      .replace(/{{largeClass}}/g, this.large ? "large" : "");
  }

  setWorkspace(workspace: string): void {
    if (workspace) this.selectedWorkspace = workspace;
  }

  setMessages(messages: unknown[]): void {
    this.initialMessages = Array.isArray(messages) ? messages : [];
  }

  runWhenReady(message: Record<string, unknown>): void {
    if (this.ready) {
      void this.runAgent(message);
    } else {
      this.pendingRun = message;
    }
  }

  focusQuick(mode: string, prompt: string): void {
    const payload = { type: "quickPrompt", mode, prompt };
    if (this.ready) {
      void this.webview.postMessage(payload);
    } else {
      this.pendingQuickPrompt = { mode, prompt };
    }
  }

  sendEditor(): void {
    void this.webview.postMessage({ type: "editor", editor: this.editorInfo() });
  }

  sendWorkspaces(): void {
    void this.webview.postMessage({
      type: "workspaces",
      workspaces: this.workspaceItems(),
      workspace: this.currentWorkspace(),
    });
  }

  private workspaceItems(): Array<{ name: string; path: string }> {
    return (vscode.workspace.workspaceFolders || []).map((folder) => ({
      name: folder.name,
      path: folder.uri.fsPath,
    }));
  }

  private defaultWorkspace(): string {
    const editor = vscode.window.activeTextEditor;
    if (editor) {
      const folder = vscode.workspace.getWorkspaceFolder(editor.document.uri);
      if (folder) return folder.uri.fsPath;
    }
    return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath || "";
  }

  currentWorkspace(): string {
    const items = this.workspaceItems();
    if (this.selectedWorkspace && items.some((item) => item.path === this.selectedWorkspace)) {
      return this.selectedWorkspace;
    }
    this.selectedWorkspace = this.defaultWorkspace();
    return this.selectedWorkspace;
  }

  private editorInfo(): Record<string, unknown> | null {
    const source = currentCodeSource();
    if (!source) return null;
    const language = mapLanguage(source.document.languageId);
    return {
      file: path.basename(source.document.fileName),
      path: source.document.fileName,
      language: language || source.document.languageId,
      supported: Boolean(language),
      hasSelection: !source.selection.isEmpty,
    };
  }

  private async statusInfo(): Promise<Record<string, unknown> | null> {
    try {
      const response = await new KeryxClient(getEndpoint()).get<{ version?: string; provider?: string }>("/api/health");
      return {
        version: response.data.version || "",
        provider: response.data.provider || "",
      };
    } catch {
      return null;
    }
  }

  private currentTheme(): "dark" | "light" {
    const kind = vscode.window.activeColorTheme.kind;
    return kind === vscode.ColorThemeKind.Light || kind === vscode.ColorThemeKind.HighContrastLight
      ? "light"
      : "dark";
  }

  async sendInit(): Promise<void> {
    const endpoint = getEndpoint().replace(/\/+$/, "");
    const status = await this.statusInfo();
    const message: Record<string, unknown> = {
      type: "init",
      workspaces: this.workspaceItems(),
      workspace: this.currentWorkspace(),
      editor: this.editorInfo(),
      status,
      theme: this.currentTheme(),
      uiLanguage: vscode.workspace.getConfiguration("keryx").get<string>("uiLanguage", "zh"),
    };
    if (this.initialMessages !== undefined) message.messages = this.initialMessages;
    void this.webview.postMessage(message);
  }

  private postError(mode: string, error: string): void {
    void this.webview.postMessage({ type: "error", mode, error });
  }

  async handleMessage(message: Record<string, unknown>): Promise<void> {
    const type = String(message.type || "");
    if (type === "ready" || type === "refresh") {
      await this.sendInit();
      if (type === "ready") {
        this.ready = true;
        const pending = this.pendingRun;
        this.pendingRun = undefined;
        if (pending) await this.runAgent(pending);
        const quickPrompt = this.pendingQuickPrompt;
        this.pendingQuickPrompt = undefined;
        if (quickPrompt) {
          void this.webview.postMessage({
            type: "quickPrompt",
            mode: quickPrompt.mode,
            prompt: quickPrompt.prompt,
          });
        }
      }
    } else if (type === "selectWorkspace") {
      this.selectedWorkspace = String(message.workspace || "");
    } else if (type === "run") {
      await this.runAgent(message);
    } else if (type === "setUiLanguage") {
      const language = String(message.language || "").toLowerCase() === "en" ? "en" : "zh";
      await vscode.workspace
        .getConfiguration("keryx")
        .update("uiLanguage", language, vscode.ConfigurationTarget.Global);
      await this.sendInit();
    } else if (type === "copyCode") {
      const code = String(message.code || "");
      if (code) {
        try {
          await vscode.env.clipboard.writeText(code);
        } catch (error) {
          this.output.appendLine(`[copy-code] ${errorMessage(error)}`);
        }
      }
    } else if (type === "openCode") {
      const code = String(message.code || "");
      if (code) await openNewDocument(code, String(message.language || "python"));
    } else if (type === "openFull") {
      this.openFull(String(message.workspace || this.currentWorkspace()), String(message.mode || ""));
    } else if (type === "openVivado") {
      await this.openVivado(String(message.workspace || this.currentWorkspace()));
    } else if (type === "editWorkspace") {
      await vscode.commands.executeCommand("keryx.editWorkspace", message);
    } else if (type === "editFiles") {
      const files = Array.isArray(message.files) ? message.files : [];
      if (files.length) {
        await vscode.commands.executeCommand("keryx.editFiles", files);
      }
    }
  }

  private async runAgent(message: Record<string, unknown>): Promise<void> {
    const mode = String(message.mode || "generate");
    const prompt = String(message.prompt || "");
    const requestedLanguage = String(message.language || "python");
    const providedLanguage = requestedLanguage && requestedLanguage !== "auto" ? requestedLanguage : undefined;
    const workspace = String(message.workspace || this.currentWorkspace());
    const editor = currentCodeSource();
    const activeLanguage = editor ? mapLanguage(editor.document.languageId) : undefined;
    const requiresCode = ["review", "explain", "tests", "docs"].includes(mode);
    if (requiresCode && (!editor || !activeLanguage)) {
      this.postError(mode, "当前编辑器没有受支持的代码文件。请打开 Python/Java/JavaScript/C++/Verilog 文件，或切换到工作区布局。");
      return;
    }
    if (mode === "generate" && !prompt.trim()) {
      this.postError(mode, "请先描述要生成什么。");
      return;
    }
    if (mode === "diagnose" && !prompt.trim()) {
      this.postError(mode, "请先粘贴错误信息，或用“分析当前文件的错误”。");
      return;
    }
    if (mode === "ask" && !prompt.trim()) {
      this.postError(mode, "请先输入问题。");
      return;
    }
    const target = requiresCode && editor && activeLanguage ? getCodeTarget(editor) : undefined;
    const language = mode === "generate" ? requestedLanguage : providedLanguage || activeLanguage || requestedLanguage;
    const xprPath = await this.findXpr(workspace);
    const selection = editor && !editor.selection.isEmpty ? editor.document.getText(editor.selection) : "";
    const fullText = editor ? editor.document.getText() : "";
    const providedCode = typeof message.code === "string" ? message.code : undefined;
    const diagnosisCode =
      providedCode ??
      (fullText.length <= 20000 ? fullText : selection);
    const providedContext: Record<string, string> = {};
    if (typeof message.root === "string" && message.root) providedContext.root = message.root;
    if (typeof message.file_path === "string" && message.file_path) {
      providedContext.file_path = message.file_path;
    }
    const requestContext = { ...(editor ? fileContextFields(editor) : {}), ...providedContext };
    const client = new KeryxClient(getEndpoint());
    let locatedCode = "";
    let locatedFiles: Array<Record<string, string>> = [];
    try {
      if (mode === "diagnose" && prompt.trim()) {
        try {
          const located = await client.post<LocateData>("/api/diagnose/locate", {
            error: prompt,
            root: workspace,
          });
          locatedCode = String(located.data.combined_code || "");
          for (const file of located.data.files || []) {
            const filePath = String(file.display_path || file.path || "").trim();
            if (!filePath) continue;
            const root =
              vscode.workspace.getWorkspaceFolder(vscode.Uri.file(filePath))?.uri.fsPath ||
              workspace;
            locatedFiles.push({
              path: filePath,
              root,
              relative_path: path.relative(root, filePath).replace(/\\/g, "/"),
              language: "",
            });
          }
        } catch (locateError) {
          this.output.appendLine(`[locate] ${errorMessage(locateError)}`);
        }
      }
      const body: Record<string, unknown> = {};
      let payload: ApiEnvelope<unknown>;
      if (mode === "generate") {
        body.prompt = prompt;
        body.language = language;
        body.context = selection;
        Object.assign(body, requestContext);
        if (xprPath) body.xpr_path = xprPath;
        payload = await withProgress("Keryx 正在生成代码……", () => client.post<unknown>("/api/generate", body));
      } else if (mode === "review") {
        body.code = target?.code || "";
        body.language = language;
        Object.assign(body, requestContext);
        if (xprPath) body.xpr_path = xprPath;
        payload = await withProgress("Keryx 正在审查代码……", () => client.post<unknown>("/api/review", body));
      } else if (mode === "explain") {
        body.code = target?.code || "";
        body.language = language;
        Object.assign(body, requestContext);
        payload = await withProgress("Keryx 正在解释代码……", () => client.post<unknown>("/api/explain", body));
      } else if (mode === "tests") {
        body.code = target?.code || "";
        body.language = language;
        body.requirement = prompt;
        Object.assign(body, requestContext);
        payload = await withProgress("Keryx 正在生成测试……", () => client.post<unknown>("/api/tests", body));
      } else if (mode === "docs") {
        body.code = target?.code || "";
        body.language = language;
        Object.assign(body, requestContext);
        payload = await withProgress("Keryx 正在生成文档……", () => client.post<unknown>("/api/docs", body));
      } else if (mode === "ask") {
        body.question = prompt;
        body.code = diagnosisCode;
        body.language = language;
        Object.assign(body, requestContext);
        payload = await withProgress("Keryx 正在回答……", () => client.post<unknown>("/api/ask", body));
      } else if (mode === "diagnose") {
        body.error = prompt;
        body.code = locatedCode || diagnosisCode;
        body.language = language;
        Object.assign(body, requestContext);
        payload = await withProgress("Keryx 正在诊断错误……", () => client.post<unknown>("/api/diagnose", body));
      } else {
        this.postError(mode, "不支持的 Keryx 操作。");
        return;
      }
      logMeta(this.output, payload.meta, `agent-${mode}`);
      warnIfFallback(payload.meta);
      void this.webview.postMessage({
        type: "result",
        mode,
        data: payload.data,
        meta: payload.meta,
        sourceFiles: locatedFiles.length
          ? locatedFiles
          : this.sourceFilesFor(mode, message, editor, workspace),
      });
    } catch (error) {
      this.output.appendLine(`[agent-${mode}] ${errorMessage(error)}`);
      this.postError(mode, errorMessage(error));
    }
  }

  private sourceFilesFor(
    mode: string,
    message: Record<string, unknown>,
    editor: CodeSource | undefined,
    workspace: string
  ): Array<Record<string, string>> {
    if (!["diagnose", "review", "explain", "tests", "docs", "ask"].includes(mode)) return [];
    const files = new Map<string, Record<string, string>>();
    const add = (uri: vscode.Uri, language: string) => {
      if (uri.scheme !== "file") return;
      const root = vscode.workspace.getWorkspaceFolder(uri)?.uri.fsPath || "";
      const relative = root
        ? path.relative(root, uri.fsPath).replace(/\\/g, "/")
        : path.basename(uri.fsPath);
      files.set(uri.fsPath, {
        path: uri.fsPath,
        root,
        relative_path: relative,
        language,
      });
    };
    if (editor) {
      add(
        editor.document.uri,
        mapLanguage(editor.document.languageId) || editor.document.languageId
      );
    }
    const filePath = String(message.file_path || "").trim();
    if (filePath) {
      const root = String(message.root || workspace || "").trim();
      const absolute = path.isAbsolute(filePath)
        ? filePath
        : root
          ? path.resolve(root, filePath)
          : "";
      if (absolute) add(vscode.Uri.file(absolute), String(message.language || ""));
    }
    return [...files.values()];
  }

  private async findXpr(workspace: string): Promise<string | undefined> {
    if (workspace) {
      try {
        const found = await vscode.workspace.findFiles(
          new vscode.RelativePattern(workspace, "**/*.xpr"),
          "**/{node_modules,.venv,venv,__pycache__,dist,build,out,target,.git}/**",
          1
        );
        if (found[0]) return found[0].fsPath;
      } catch {
        // Fall back to the workspace-wide lookup.
      }
    }
    return findVivadoProject();
  }

  private openFull(workspace: string, mode: string): void {
    const endpoint = getEndpoint().replace(/\/+$/, "");
    const hash = ["generate", "review", "explain", "tests", "docs", "diagnose"].includes(mode)
      ? `#${mode}`
      : "";
    if (!activeWorkbenchPanel) {
      vscode.window.showWarningMessage("Keryx：完整工作台面板尚未初始化。");
      return;
    }
    activeWorkbenchPanel.open(`${endpoint}/?sidebar=open${hash}`, "Keryx · 工作区");
  }

  private async openVivado(workspace: string): Promise<void> {
    const xpr = await this.findXpr(workspace);
    if (!xpr) {
      vscode.window.showWarningMessage("Keryx：当前工作区没有找到 .xpr 工程。");
      this.postError("vivado", "当前工作区没有找到 .xpr 工程。");
      return;
    }
    const url = `${getEndpoint().replace(/\/+$/, "")}/?vivado=${encodeURIComponent(xpr)}&vivado_run=1&sidebar=open#vivado`;
    activeWorkbenchPanel?.open(url, "Keryx · Vivado");
  }
}

function currentDiagnosticText(): string {
  const source = currentCodeSource();
  if (!source) return "";
  const diagnostics = vscode.languages
    .getDiagnostics(source.document.uri)
    .filter((diagnostic) => diagnostic.severity <= vscode.DiagnosticSeverity.Warning)
    .sort((left, right) => left.range.start.line - right.range.start.line);
  if (!diagnostics.length) return "";
  let selected = diagnostics;
  if (!source.selection.isEmpty) {
    const intersecting = diagnostics.filter((diagnostic) =>
      Boolean(diagnostic.range.intersection(source.selection))
    );
    if (intersecting.length) selected = intersecting;
  } else {
    const line = source.selection.active.line;
    const local = diagnostics.filter(
      (diagnostic) => diagnostic.range.start.line <= line && line <= diagnostic.range.end.line
    );
    if (local.length) selected = local;
  }
  return selected
    .slice(0, 5)
    .map((diagnostic) => {
      const line = diagnostic.range.start.line + 1;
      const origin = [diagnostic.source, diagnostic.code].filter(Boolean).join(" ");
      return `[第 ${line} 行] ${diagnostic.message}${origin ? `（${origin}）` : ""}`;
    })
    .join("\n");
}

class KeryxAgentViewProvider implements vscode.WebviewViewProvider {
  private view: vscode.WebviewView | undefined;
  private session: KeryxAgentSession | undefined;
  private pendingDiagnose: Record<string, unknown> | undefined;
  private pendingQuick: { mode: string; prompt: string; workspace: string } | undefined;

  constructor(
    private readonly extensionUri: vscode.Uri,
    private readonly output: vscode.OutputChannel
  ) {}

  resolveWebviewView(webviewView: vscode.WebviewView): void {
    this.view = webviewView;
    const media = vscode.Uri.joinPath(this.extensionUri, "media");
    webviewView.webview.options = { enableScripts: true, localResourceRoots: [media] };
    this.session = new KeryxAgentSession(webviewView.webview, this.extensionUri, this.output, false);
    webviewView.webview.html = this.session.html();
    webviewView.webview.onDidReceiveMessage(async (message: Record<string, unknown>) => {
      if (message.type === "openLarge") {
        this.openLarge(message);
      } else {
        await this.session?.handleMessage(message);
      }
    });
    webviewView.onDidDispose(
      () => {
        this.view = undefined;
        this.session = undefined;
      },
      undefined,
      []
    );
    const pending = this.pendingDiagnose;
    this.pendingDiagnose = undefined;
    if (pending) this.session.runWhenReady(pending);
    const quick = this.pendingQuick;
    this.pendingQuick = undefined;
    if (quick) this.runQuick(quick.mode, quick.prompt, quick.workspace);
  }

  quickRun(mode: string, prompt: string, workspace: string): void {
    if (!this.session) {
      this.pendingQuick = { mode, prompt, workspace };
      void vscode.commands.executeCommand("workbench.view.extension.keryx");
      return;
    }
    this.runQuick(mode, prompt, workspace);
  }

  private runQuick(mode: string, prompt: string, workspace: string): void {
    this.session?.setWorkspace(workspace);
    this.view?.show(true);
    if (mode === "ask") {
      this.session?.focusQuick("ask", prompt);
      return;
    }
    if (mode === "rewrite") {
      this.session?.focusQuick(
        "generate",
        prompt || "按指令改写当前选区："
      );
      return;
    }
    const runMode =
      mode === "fix" ? "diagnose" : mode === "test" ? "tests" : mode === "doc" ? "docs" : mode;
    const runPrompt = mode === "fix" ? currentDiagnosticText() : prompt;
    if (runMode === "diagnose" && !runPrompt.trim()) {
      void vscode.window.showWarningMessage(
        "Keryx：当前光标或选区没有诊断信息。请把光标放到错误上再试。"
      );
      return;
    }
    this.session?.runWhenReady({
      type: "run",
      mode: runMode,
      prompt: runPrompt,
      language: "auto",
      workspace,
    });
  }

  diagnose(message: Record<string, unknown>): void {
    const payload = { type: "run", mode: "diagnose", ...message };
    this.session?.setWorkspace(String(message.workspace || ""));
    if (this.session) {
      this.session.runWhenReady(payload);
    } else {
      this.pendingDiagnose = payload;
    }
    void vscode.commands.executeCommand("workbench.view.extension.keryx");
  }

  refresh(): void {
    void this.session?.sendInit();
  }

  sendEditor(): void {
    this.session?.sendEditor();
  }

  sendWorkspaces(): void {
    this.session?.sendWorkspaces();
  }

  currentWorkspacePath(): string {
    return this.session?.currentWorkspace() || "";
  }

  private openLarge(message: Record<string, unknown>): void {
    const messages = Array.isArray(message.messages) ? message.messages : [];
    const workspace = String(message.workspace || this.currentWorkspacePath());
    if (!activeAssistantPanel) {
      activeAssistantPanel = new KeryxAssistantPanel(this.extensionUri, this.output);
    }
    activeAssistantPanel.open(messages, workspace);
  }
}

class KeryxAssistantPanel {
  private panel: vscode.WebviewPanel | undefined;
  private session: KeryxAgentSession | undefined;

  constructor(
    private readonly extensionUri: vscode.Uri,
    private readonly output: vscode.OutputChannel
  ) {}

  sendEditor(): void {
    this.session?.sendEditor();
  }

  open(messages: unknown[], workspace: string): void {
    if (!this.panel) {
      this.panel = vscode.window.createWebviewPanel(
        "keryx.assistantPanel",
        "Keryx 助手",
        vscode.ViewColumn.Active,
        { enableScripts: true, retainContextWhenHidden: true, localResourceRoots: [vscode.Uri.joinPath(this.extensionUri, "media")] }
      );
      this.session = new KeryxAgentSession(this.panel.webview, this.extensionUri, this.output, true);
      this.panel.webview.html = this.session.html();
      this.panel.webview.onDidReceiveMessage(async (message: Record<string, unknown>) => {
        await this.session?.handleMessage(message);
      });
      this.panel.onDidDispose(
        () => {
          this.panel = undefined;
          this.session = undefined;
        },
        undefined,
        []
      );
    }
    this.panel.reveal(vscode.ViewColumn.Active, false);
    this.session?.setWorkspace(workspace);
    this.session?.setMessages(Array.isArray(messages) ? messages : []);
    void this.session?.sendInit();
  }

  diagnose(
    errorText: string,
    workspace: string,
    context?: Record<string, string>
  ): void {
    const captured: Record<string, string> = {};
    const editor = currentCodeSource();
    if (editor && editor.document.uri.scheme === "file") {
      const full = editor.document.getText();
      const code = full.length <= 20000 ? full : editor.document.getText(editor.selection);
      if (code) captured.code = code;
      const language = mapLanguage(editor.document.languageId);
      if (language) captured.language = language;
      Object.assign(captured, fileContextFields(editor));
    }
    const finalContext = { ...captured, ...(context || {}) };
    this.open([], workspace);
    this.session?.runWhenReady({
      type: "run",
      mode: "diagnose",
      prompt: errorText,
      workspace,
      ...finalContext,
      language: String(finalContext.language || "auto"),
    });
  }
}

let activeWorkbenchPanel: KeryxWorkbenchPanel | undefined;
let activeWorkbenchView: KeryxAgentViewProvider | undefined;
let activeAssistantPanel: KeryxAssistantPanel | undefined;
let lastCodeSource: CodeSource | undefined;

function rememberCodeSource(editor: vscode.TextEditor | undefined): void {
  if (!editor || !languageForEditor(editor)) return;
  lastCodeSource = { document: editor.document, selection: editor.selection };
}

function currentCodeSource(): CodeSource | undefined {
  const active = vscode.window.activeTextEditor;
  if (active) return { document: active.document, selection: active.selection };
  return lastCodeSource && !lastCodeSource.document.isClosed ? lastCodeSource : undefined;
}
const workspaceReviewRoots = new Map<string, string>();

async function showStagingRunWarning(): Promise<void> {
  const action = await vscode.window.showWarningMessage(
    "这是 Keryx 暂存修改稿，不能直接运行。请先点击“将 Keryx 修改载入文件”把修改写回原文件，再重新运行原文件。",
    { modal: true },
    "写回修改稿"
  );
  if (action === "写回修改稿") {
    await vscode.commands.executeCommand("keryx.applyEditArea");
  }
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function showError(error: unknown): void {
  vscode.window.showErrorMessage(`Keryx：${errorMessage(error)}`);
}

function mapLanguage(languageId: string): Language | undefined {
  switch (languageId) {
    case "python":
      return "python";
    case "java":
      return "java";
    case "javascript":
    case "javascriptreact":
    case "typescript":
    case "typescriptreact":
      return "javascript";
    case "cpp":
    case "c":
      return "cpp";
    case "verilog":
    case "systemverilog":
    case "verilog-systemverilog":
      return "verilog";
    default:
      return undefined;
  }
}

function languageForEditor(editor: vscode.TextEditor): Language | undefined {
  return mapLanguage(editor.document.languageId);
}

async function pickLanguage(): Promise<Language | undefined> {
  const item = await vscode.window.showQuickPick(LANGUAGE_ITEMS, {
    placeHolder: "选择目标语言",
    ignoreFocusOut: true,
  });
  return item?.language;
}

async function resolveLanguage(editor?: vscode.TextEditor): Promise<Language | undefined> {
  if (editor) {
    const current = languageForEditor(editor);
    if (current) return current;
  }
  return pickLanguage();
}

function requireEditor(): vscode.TextEditor | undefined {
  const editor = vscode.window.activeTextEditor;
  if (!editor) {
    vscode.window.showErrorMessage("Keryx：请先打开一个代码文件。");
    return undefined;
  }
  return editor;
}

interface CodeSource {
  document: vscode.TextDocument;
  selection: vscode.Selection;
}

interface CodeTarget {
  code: string;
  /** Line offset used to map selection-relative line numbers back to the document. */
  offset: number;
}

function getCodeTarget(editor: CodeSource): CodeTarget | undefined {
  const selection = editor.selection;
  const code = selection.isEmpty
    ? editor.document.getText()
    : editor.document.getText(selection);
  if (!code.trim()) {
    vscode.window.showErrorMessage("Keryx：没有可处理的代码，请打开文件或选中一段代码。");
    return undefined;
  }
  if (code.length > 20000) {
    vscode.window.showErrorMessage(
      "Keryx：代码超过 20000 个字符。请选中较短的函数或模块，再试一次。"
    );
    return undefined;
  }
  return { code, offset: selection.isEmpty ? 0 : selection.start.line };
}

function withProgress<T>(title: string, task: () => Thenable<T>): Thenable<T> {
  return vscode.window.withProgress(
    {
      location: vscode.ProgressLocation.Notification,
      title,
      cancellable: false,
    },
    task
  );
}

function logMeta(output: vscode.OutputChannel, meta: ApiMeta, scope: string): void {
  output.appendLine(
    `[${scope}] provider=${meta.provider} model=${meta.model} elapsed=${meta.elapsed_ms}ms fallback=${meta.fallback}`
  );
  for (const warning of meta.warnings || []) {
    output.appendLine(`  warning: ${warning}`);
  }
}

function warnIfFallback(meta: ApiMeta): void {
  if (meta.fallback) {
    const warning =
      meta.warnings.find((item) => item.includes("失败") || item.includes("未配置")) ||
      "大模型不可用，已切换到离线演示结果。";
    vscode.window.showWarningMessage(`Keryx：${warning}`);
  }
}

async function insertCode(editor: vscode.TextEditor, code: string): Promise<void> {
  await editor.edit((builder) => {
    if (editor.selection.isEmpty) {
      builder.insert(editor.selection.active, code);
    } else {
      builder.replace(editor.selection, code);
    }
  });
}

async function openNewDocument(
  content: string,
  language: string
): Promise<vscode.TextEditor> {
  const document = await vscode.workspace.openTextDocument({ content, language });
  return vscode.window.showTextDocument(document, { preview: false });
}

async function findVivadoProject(): Promise<string | undefined> {
  try {
    const found = await vscode.workspace.findFiles(
      "**/*.xpr",
      "**/{node_modules,.venv,venv,__pycache__,dist,build,out,target,.git}/**",
      1
    );
    return found[0]?.fsPath;
  } catch {
    return undefined;
  }
}

async function runGenerate(output: vscode.OutputChannel): Promise<void> {
  const requirement = await vscode.window.showInputBox({
    prompt: "描述你想生成的代码",
    placeHolder: "例如：用 Python 实现二分查找，处理空数组并说明复杂度",
    ignoreFocusOut: true,
    validateInput: (value) => (value.trim() ? undefined : "请输入需求"),
  });
  if (!requirement) return;

  const editor = vscode.window.activeTextEditor;
  const language = await resolveLanguage(editor);
  if (!language) return;
  const context =
    editor && !editor.selection.isEmpty ? editor.document.getText(editor.selection) : "";

  const client = new KeryxClient(getEndpoint());
  const xprPath = await findVivadoProject();
  const payload = await withProgress("Keryx 正在生成并检查代码……", () =>
    client.post<GenerateData>("/api/generate", {
      prompt: requirement,
      language,
      context,
      ...fileContextFields(editor),
      ...(xprPath ? { xpr_path: xprPath } : {}),
    })
  );

  logMeta(output, payload.meta, "generate");
  warnIfFallback(payload.meta);
  output.appendLine(`[generate] ${payload.data.title}`);
  output.appendLine(payload.data.explanation);

  if (!payload.data.code.trim()) {
    vscode.window.showWarningMessage(
      "Keryx：模型没有返回代码。请查看输出面板中的说明。"
    );
    return;
  }

  const action = configValue<string>("generatedCodeAction", "openNew");
  if (action === "insertAtCursor" && vscode.window.activeTextEditor) {
    const target = vscode.window.activeTextEditor;
    await insertCode(target, payload.data.code);
    vscode.window.showInformationMessage(`Keryx：已插入“${payload.data.title}”。`);
  } else {
    await openNewDocument(payload.data.code, language);
    vscode.window.showInformationMessage(`Keryx：已生成“${payload.data.title}”。`);
  }
}

async function runComplete(output: vscode.OutputChannel, activeEditor?: vscode.TextEditor): Promise<void> {
  const editor = activeEditor || requireEditor();
  if (!editor) return;
  const language = languageForEditor(editor);
  if (!language) {
    const picked = await pickLanguage();
    if (!picked) return;
    return runCompleteWithLanguage(editor, picked, output);
  }
  return runCompleteWithLanguage(editor, language, output);
}

async function runCompleteWithLanguage(
  editor: vscode.TextEditor,
  language: Language,
  output: vscode.OutputChannel
): Promise<void> {
  const position = editor.selection.active;
  const range = new vscode.Range(new vscode.Position(0, 0), position);
  const prefix = editor.document.getText(range).slice(-6000);
  if (!prefix.trim()) {
    vscode.window.showInformationMessage("Keryx：光标前没有可用的代码。");
    return;
  }

  const client = new KeryxClient(getEndpoint());
  const payload = await withProgress("Keryx 正在补全……", () =>
    client.post<CompleteData>("/api/complete", { code: prefix, language })
  );
  logMeta(output, payload.meta, "complete");
  warnIfFallback(payload.meta);

  if (!payload.data.suggestions.length) {
    vscode.window.showInformationMessage("Keryx：当前上下文没有可靠补全。");
    return;
  }

  let chosen = payload.data.suggestions[0];
  if (payload.data.suggestions.length > 1) {
    const picked = await vscode.window.showQuickPick(
      payload.data.suggestions.map((suggestion) => ({
        label: suggestion.label || "补全",
        description: suggestion.detail || "",
        detail: suggestion.text,
        suggestion,
      })),
      {
        placeHolder: "选择要插入的补全",
        ignoreFocusOut: true,
      }
    );
    if (!picked) return;
    chosen = picked.suggestion;
  }

  const target = await insertTextAtPosition(editor, position, chosen.text, payload.data.completion);
  if (target) {
    output.appendLine(`[complete] inserted ${chosen.label}`);
  }
}

async function insertTextAtPosition(
  editor: vscode.TextEditor,
  position: vscode.Position,
  text: string,
  first?: string
): Promise<boolean> {
  return editor.edit((builder) => {
    builder.insert(position, text || first || "");
  });
}

async function runReview(output: vscode.OutputChannel, diagnostics: vscode.DiagnosticCollection): Promise<void> {
  const editor = requireEditor();
  if (!editor) return;
  const language = await resolveLanguage(editor);
  if (!language) return;
  const target = getCodeTarget(editor);
  if (!target) return;

  const client = new KeryxClient(getEndpoint());
  const xprPath = await findVivadoProject();
  const payload = await withProgress("Keryx 正在审查……", () =>
    client.post<ReviewData>("/api/review", {
      code: target.code,
      language,
      ...fileContextFields(editor),
      ...(xprPath ? { xpr_path: xprPath } : {}),
    })
  );
  logMeta(output, payload.meta, "review");
  warnIfFallback(payload.meta);

  const result = payload.data;
  const items: vscode.Diagnostic[] = [];
  for (const issue of result.issues) {
    const severity = mapSeverity(issue.severity);
    const lineNumber = Math.min(
      Math.max(0, target.offset + (issue.line > 0 ? issue.line - 1 : 0)),
      Math.max(0, editor.document.lineCount - 1)
    );
    const line = editor.document.lineAt(lineNumber);
    const range = new vscode.Range(lineNumber, 0, lineNumber, line.range.end.character);
    const diagnostic = new vscode.Diagnostic(
      range,
      `${issue.title}\n${issue.message}${issue.suggestion ? `\n建议：${issue.suggestion}` : ""}`,
      severity
    );
    diagnostic.source = "Keryx";
    diagnostic.code = issue.category;
    items.push(diagnostic);
  }

  if (items.length) {
    diagnostics.set(editor.document.uri, items);
  } else {
    diagnostics.delete(editor.document.uri);
  }

  output.appendLine(`[review] score=${result.score} issues=${result.issues.length}`);
  if (result.optimizations.length) {
    output.appendLine(`[review] optimizations: ${result.optimizations.join(" | ")}`);
  }
  if (result.refactor_note) {
    output.appendLine(`[review] refactor: ${result.refactor_note}`);
  }

  vscode.window.showInformationMessage(
    `Keryx 审查完成：评分 ${result.score}，发现 ${result.issues.length} 个问题。详情可在“问题”面板查看。`
  );
}

function mapSeverity(severity: Severity): vscode.DiagnosticSeverity {
  if (severity === "critical" || severity === "high") {
    return vscode.DiagnosticSeverity.Error;
  }
  if (severity === "medium") {
    return vscode.DiagnosticSeverity.Warning;
  }
  if (severity === "low") {
    return vscode.DiagnosticSeverity.Information;
  }
  return vscode.DiagnosticSeverity.Hint;
}

async function runTests(output: vscode.OutputChannel): Promise<void> {
  const editor = requireEditor();
  if (!editor) return;
  const language = await resolveLanguage(editor);
  if (!language) return;
  const target = getCodeTarget(editor);
  if (!target) return;

  const requirement = await vscode.window.showInputBox({
    prompt: "可选：补充函数契约/测试需求（留空则根据代码推断）",
    placeHolder: "例如：不存在时返回 -1；不能修改输入数组",
    ignoreFocusOut: true,
  });
  if (requirement === undefined) return;

  const client = new KeryxClient(getEndpoint());
  const payload = await withProgress("Keryx 正在生成单元测试……", () =>
    client.post<TestsData>("/api/tests", {
      code: target.code,
      language,
      requirement,
      ...fileContextFields(editor),
    })
  );
  logMeta(output, payload.meta, "tests");
  warnIfFallback(payload.meta);

  output.appendLine(`[tests] ${payload.data.how_to_run}`);
  await openNewDocument(payload.data.test_code, language);
  vscode.window.showInformationMessage(
    `Keryx：已生成 ${payload.data.framework} 测试。运行方式：${payload.data.how_to_run}`
  );
}

async function runDocs(output: vscode.OutputChannel): Promise<void> {
  const editor = requireEditor();
  if (!editor) return;
  const language = await resolveLanguage(editor);
  if (!language) return;
  const target = getCodeTarget(editor);
  if (!target) return;

  const client = new KeryxClient(getEndpoint());
  const payload = await withProgress("Keryx 正在生成 API 文档……", () =>
    client.post<DocsData>("/api/docs", { code: target.code, language, ...fileContextFields(editor) })
  );
  logMeta(output, payload.meta, "docs");
  warnIfFallback(payload.meta);
  await openNewDocument(payload.data.doc_markdown, "markdown");
  vscode.window.showInformationMessage(`Keryx：已生成“${payload.data.title}”。`);
}

async function runExplain(output: vscode.OutputChannel): Promise<void> {
  const editor = requireEditor();
  if (!editor) return;
  const language = await resolveLanguage(editor);
  if (!language) return;
  const target = getCodeTarget(editor);
  if (!target) return;

  const client = new KeryxClient(getEndpoint());
  const payload = await withProgress("Keryx 正在解释代码……", () =>
    client.post<ExplainData>("/api/explain", { code: target.code, language, ...fileContextFields(editor) })
  );
  logMeta(output, payload.meta, "explain");
  warnIfFallback(payload.meta);

  const points = payload.data.points
    .map((point) => `- ${point.line > 0 ? `第 ${point.line} 行` : "整体"}：${point.text}`)
    .join("\n");
  const markdown = [
    "# 代码解释",
    "",
    payload.data.summary,
    "",
    "## 复杂度",
    "",
    payload.data.complexity || "未提供",
    "",
    "## 关键点",
    "",
    points || "未提供",
    "",
  ].join("\n");
  await openNewDocument(markdown, "markdown");
}

async function runDiagnose(output: vscode.OutputChannel): Promise<void> {
  const editor = requireEditor();
  if (!editor) return;
  if (editor.selection.isEmpty) {
    vscode.window.showInformationMessage(
      "Keryx：请先选中错误信息或堆栈，再运行“诊断错误信息”。"
    );
    return;
  }
  const error = editor.document.getText(editor.selection);
  const code = editor.document.getText();
  if (code.length > 20000) {
    vscode.window.showErrorMessage("Keryx：当前文件超过 20000 个字符，请换一个更小的文件。");
    return;
  }
  const language = await resolveLanguage(editor);
  if (!language) return;

  const client = new KeryxClient(getEndpoint());
  const payload = await withProgress("Keryx 正在诊断……", () =>
    client.post<DiagnoseData>("/api/diagnose", { error, code, language, ...fileContextFields(editor) })
  );
  logMeta(output, payload.meta, "diagnose");
  warnIfFallback(payload.meta);

  const causes = payload.data.likely_causes
    .map(
      (cause) =>
        `- **${cause.cause}**（置信度 ${Math.round(cause.confidence * 100)}%）：${cause.explanation}`
    )
    .join("\n");
  const fixes = payload.data.fixes.map((fix, index) => `${index + 1}. ${fix}`).join("\n");
  const checklist = payload.data.checklist.map((item) => `- ${item}`).join("\n");
  const focus =
    payload.data.focus_line !== null && payload.data.focus_line !== undefined
      ? `优先检查第 ${payload.data.focus_line} 行${payload.data.focus_code ? `：\`${payload.data.focus_code}\`` : ""}`
      : "";
  const errorPath = (payload.data.error_path || [])
    .map(
      (step, index) =>
        `${index + 1}. **${step.title}**：${step.detail}${step.evidence ? `（证据：${step.evidence}）` : ""}`
    )
    .join("\n");
  const verification = payload.data.verification.map((item, index) => `${index + 1}. ${item}`).join("\n");
  const example = payload.data.example
    ? `\n## 修改前后对照\n\n错误写法：\n\n\`\`\`${language}\n${payload.data.example.before}\n\`\`\`\n\n修复写法：\n\n\`\`\`${language}\n${payload.data.example.after}\n\`\`\`\n`
    : "";

  const markdown = [
    "# 错误诊断",
    "",
    focus,
    "",
    payload.data.summary,
    "",
    payload.data.beginner_tip ? `> ${payload.data.beginner_tip}` : "",
    "",
    "## 错误路径",
    "",
    errorPath || "未提供",
    "",
    "## 可能原因",
    "",
    causes || "未提供",
    "",
    "## 修改方法",
    "",
    fixes || "未提供",
    "",
    example,
    "## 修改后验证",
    "",
    verification || "未提供",
    "",
    "## 接下来检查",
    "",
    checklist || "未提供",
    "",
  ].join("\n");
  await openNewDocument(markdown, "markdown");
}

interface KeryxDiagnosticDescriptor {
  uri: vscode.Uri;
  line: number;
  column: number;
  message: string;
  code: string;
  source: string;
}

function diagnosticCodeValue(code: vscode.Diagnostic["code"]): string {
  if (code === undefined || code === null) return "";
  if (typeof code === "string" || typeof code === "number") return String(code);
  return String(code.value ?? "");
}

function diagnosticWindow(
  document: vscode.TextDocument,
  line: number
): { code: string; startLine: number } {
  const full = document.getText();
  if (full.length <= 20000) return { code: full, startLine: 0 };
  const safeLine = Math.max(0, Math.min(document.lineCount - 1, line));
  const start = Math.max(0, safeLine - 80);
  const end = Math.min(document.lineCount, safeLine + 81);
  let code = "";
  for (let index = start; index < end; index += 1) {
    const text = document.lineAt(index).text;
    if (code.length + text.length + 1 > 19000) break;
    code += text + (index < end - 1 ? "\n" : "");
  }
  return { code, startLine: start };
}

function diagnosticErrorText(
  document: vscode.TextDocument,
  line: number,
  column: number,
  message: string,
  code: string,
  source: string,
  startLine: number
): string {
  const safeLine = Math.max(0, Math.min(document.lineCount - 1, line));
  const label = [source, code].filter(Boolean).join(" ");
  const parts = [
    `[${label || "VS Code 诊断"}] ${message}`,
    `文件: ${document.uri.fsPath}`,
    `位置: 第 ${safeLine + 1} 行，第 ${column + 1} 列`,
    `出错行: ${document.lineAt(safeLine).text.trim()}`,
  ];
  if (startLine > 0) parts.push(`附带代码片段从原文件第 ${startLine + 1} 行开始。`);
  return parts.join("\n");
}

async function diagnoseFromDiagnostic(
  descriptor: KeryxDiagnosticDescriptor,
  output: vscode.OutputChannel
): Promise<void> {
  const document = await vscode.workspace.openTextDocument(descriptor.uri);
  await vscode.window.showTextDocument(document, { preview: true });
  const window = diagnosticWindow(document, descriptor.line);
  const error = diagnosticErrorText(
    document,
    descriptor.line,
    descriptor.column,
    descriptor.message,
    descriptor.code,
    descriptor.source,
    window.startLine
  );
  const root = workspaceRootFor(document);
  const filePath = vscode.workspace.asRelativePath(document.uri, false).replace(/\\/g, "/");
  output.appendLine(
    `[diagnostic] ${descriptor.source}${descriptor.code ? " " + descriptor.code : ""} ${descriptor.message.split("\n")[0]}`
  );
  activeWorkbenchView?.diagnose({
    prompt: error,
    workspace: root,
    language: mapLanguage(document.languageId) || "auto",
    code: window.code,
    root,
    file_path: filePath,
  });
}

async function runDiagnoseFromDiagnostics(output: vscode.OutputChannel): Promise<void> {
  const editor = vscode.window.activeTextEditor;
  if (!editor) {
    vscode.window.showInformationMessage("Keryx：请先打开包含诊断的文件。");
    return;
  }
  const diagnostics = vscode.languages
    .getDiagnostics(editor.document.uri)
    .filter((diagnostic) => diagnostic.severity <= vscode.DiagnosticSeverity.Warning);
  if (!diagnostics.length) {
    vscode.window.showInformationMessage("Keryx：当前文件没有错误或警告。");
    return;
  }
  const items = diagnostics.map((diagnostic) => {
    const code = diagnosticCodeValue(diagnostic.code);
    const severity = diagnostic.severity === vscode.DiagnosticSeverity.Error ? "错误" : "警告";
    return {
      label: `${severity} · 第 ${diagnostic.range.start.line + 1} 行`,
      description: [diagnostic.source, code].filter(Boolean).join(" "),
      detail: diagnostic.message.split("\n")[0],
      diagnostic,
    };
  });
  const picked = items.length === 1 ? items[0] : await vscode.window.showQuickPick(items, {
    placeHolder: "选择要分析的 VS Code 诊断（包含 C/C++ 等扩展）",
  });
  if (!picked) return;
  const diagnostic = picked.diagnostic;
  await diagnoseFromDiagnostic(
    {
      uri: editor.document.uri,
      line: diagnostic.range.start.line,
      column: diagnostic.range.start.character,
      message: diagnostic.message,
      code: diagnosticCodeValue(diagnostic.code),
      source: diagnostic.source || "",
    },
    output
  );
}

class KeryxDiagnosticCodeActionProvider implements vscode.CodeActionProvider {
  static readonly providedCodeActionKinds = [vscode.CodeActionKind.QuickFix];

  provideCodeActions(
    document: vscode.TextDocument,
    _range: vscode.Range,
    context: vscode.CodeActionContext,
    _token: vscode.CancellationToken
  ): vscode.CodeAction[] {
    const actions: vscode.CodeAction[] = [];
    const seen = new Set<string>();
    for (const diagnostic of context.diagnostics) {
      if (diagnostic.severity > vscode.DiagnosticSeverity.Warning) continue;
      const code = diagnosticCodeValue(diagnostic.code);
      const key = `${diagnostic.range.start.line}:${diagnostic.range.start.character}:${diagnostic.message}:${diagnostic.source || ""}:${code}`;
      if (seen.has(key)) continue;
      seen.add(key);
      const action = new vscode.CodeAction(
        uiText("Keryx：分析错误路径并给出修改方法", "Keryx: analyze the error path and suggest fixes"),
        vscode.CodeActionKind.QuickFix
      );
      action.diagnostics = [diagnostic];
      action.command = {
        command: "keryx.diagnoseDiagnostic",
        title: uiText("Keryx 错误路径分析", "Keryx error-path analysis"),
        arguments: [
          document.uri.toString(),
          diagnostic.range.start.line,
          diagnostic.range.start.character,
          diagnostic.message,
          code,
          diagnostic.source || "",
        ],
      };
      actions.push(action);
      const inline = new vscode.CodeAction(
        uiText("Keryx：在内联聊天中修复此问题", "Keryx: fix this in inline chat"),
        vscode.CodeActionKind.QuickFix
      );
      inline.diagnostics = [diagnostic];
      const windowStart = Math.max(0, diagnostic.range.start.line - 20);
      const windowEnd = Math.min(
        document.lineCount - 1,
        diagnostic.range.end.line + 20
      );
      inline.command = {
        command: "keryx.quickFix",
        title: uiText("Keryx 内联修复", "Keryx inline fix"),
        arguments: [
          {
            uri: document.uri.toString(),
            range: new vscode.Range(
              windowStart,
              0,
              windowEnd,
              document.lineAt(windowEnd).text.length
            ),
          },
        ],
      };
      actions.push(inline);
    }
    return actions;
  }
}

const WORKSPACE_SOURCE_GLOB =
  "**/*.{py,java,js,jsx,mjs,cjs,ts,tsx,c,cpp,cc,cxx,h,hh,hpp,hxx,v,sv,vh,svh}";
const WORKSPACE_MANIFEST_GLOB =
  "**/{requirements*.txt,pyproject.toml,package.json,pom.xml,build.gradle,build.gradle.kts}";
const WORKSPACE_EXCLUDE_GLOB =
  "**/{node_modules,.venv,venv,__pycache__,dist,build,out,target,.git,coverage}/**";

function workspaceLanguageForPath(uri: vscode.Uri): Language | undefined {
  const name = uri.path.toLowerCase();
  if (name.endsWith(".py")) return "python";
  if (name.endsWith(".java")) return "java";
  if (/\.(js|jsx|mjs|cjs|ts|tsx)$/.test(name)) return "javascript";
  if (/\.(c|cc|cpp|cxx|h|hh|hpp|hxx)$/.test(name)) return "cpp";
  if (/\.(v|sv|vh|svh)$/.test(name)) return "verilog";
  return undefined;
}

function isWorkspaceManifest(uri: vscode.Uri): boolean {
  const name = uri.path.split("/").pop()?.toLowerCase() || "";
  return (
    name.startsWith("requirements") && name.endsWith(".txt") ||
    ["pyproject.toml", "package.json", "pom.xml", "build.gradle", "build.gradle.kts"].includes(name)
  );
}

function workspaceRelativePath(uri: vscode.Uri): string {
  return vscode.workspace.asRelativePath(uri, false).replace(/\\/g, "/");
}

async function chooseWorkspaceFolder(): Promise<vscode.WorkspaceFolder | undefined> {
  const folders = vscode.workspace.workspaceFolders || [];
  if (!folders.length) {
    vscode.window.showErrorMessage("Keryx：请先打开一个项目文件夹。");
    return undefined;
  }
  if (folders.length === 1) return folders[0];
  return vscode.window.showWorkspaceFolderPick({
    placeHolder: "选择要检查的工作区",
  });
}

async function findWorkspaceUris(
  folder: vscode.WorkspaceFolder,
  limit = 200
): Promise<vscode.Uri[]> {
  const sources = await vscode.workspace.findFiles(
    new vscode.RelativePattern(folder, WORKSPACE_SOURCE_GLOB),
    WORKSPACE_EXCLUDE_GLOB,
    limit
  );
  const manifests = await vscode.workspace.findFiles(
    new vscode.RelativePattern(folder, WORKSPACE_MANIFEST_GLOB),
    WORKSPACE_EXCLUDE_GLOB,
    50
  );
  const unique = new Map<string, vscode.Uri>();
  for (const uri of [...sources, ...manifests]) {
    unique.set(uri.fsPath, uri);
  }
  return Array.from(unique.values()).sort((left, right) =>
    workspaceRelativePath(left).localeCompare(workspaceRelativePath(right))
  );
}

function collectOpenWorkspaceUris(folder: vscode.WorkspaceFolder): vscode.Uri[] {
  const seen = new Map<string, vscode.Uri>();
  for (const document of vscode.workspace.textDocuments) {
    if (document.uri.scheme !== "file") continue;
    const owner = vscode.workspace.getWorkspaceFolder(document.uri);
    if (!owner || owner.uri.toString() !== folder.uri.toString()) continue;
    const isCode = Boolean(mapLanguage(document.languageId));
    if (!isCode && !isWorkspaceManifest(document.uri)) continue;
    seen.set(document.uri.fsPath, document.uri);
  }
  return Array.from(seen.values());
}

async function pickWorkspaceUris(
  folder: vscode.WorkspaceFolder,
  output: vscode.OutputChannel
): Promise<vscode.Uri[] | undefined> {
  const candidates = await findWorkspaceUris(folder, 300);
  if (!candidates.length) {
    vscode.window.showInformationMessage(
      "Keryx：当前工作区没有找到受支持的源码或依赖清单。"
    );
    return undefined;
  }
  const openPaths = new Set(collectOpenWorkspaceUris(folder).map((uri) => uri.fsPath));
  const items = candidates.map((uri) => {
    const relative = workspaceRelativePath(uri);
    const language = isWorkspaceManifest(uri)
      ? "依赖清单"
      : LANGUAGE_NAMES[workspaceLanguageForPath(uri) || "python"];
    return {
      label: relative,
      description: language,
      picked: openPaths.has(uri.fsPath),
      uri,
    } as vscode.QuickPickItem & { uri: vscode.Uri; picked: boolean };
  });
  output.appendLine(`[workspace] candidates=${items.length}`);
  const picked = await vscode.window.showQuickPick(items, {
    placeHolder: "选择要一起检查的文件（可多选；已打开的代码文件已预选）",
    canPickMany: true,
    matchOnDescription: true,
    ignoreFocusOut: true,
  });
  return picked?.map((item) => item.uri);
}

async function readWorkspacePayload(
  folder: vscode.WorkspaceFolder,
  uris: vscode.Uri[],
  output: vscode.OutputChannel
): Promise<{
  files: Array<{ path: string; content: string; language: string }>;
  uriByPath: Map<string, vscode.Uri>;
  contentsByPath: Map<string, string>;
  skipped: number;
}> {
  const openDocuments = new Map(
    vscode.workspace.textDocuments.map((document) => [document.uri.fsPath, document])
  );
  const files: Array<{ path: string; content: string; language: string }> = [];
  const uriByPath = new Map<string, vscode.Uri>();
  const contentsByPath = new Map<string, string>();
  let total = 0;
  let skipped = 0;

  for (const uri of uris) {
    if (files.length >= 80) {
      vscode.window.showWarningMessage(
        "Keryx：单个项目会话最多载入 80 个文件，已停止读取剩余文件。"
      );
      break;
    }
    const relative = workspaceRelativePath(uri);
    if (!relative || relative.startsWith("../")) {
      skipped += 1;
      continue;
    }
    try {
      const open = openDocuments.get(uri.fsPath);
      let content: string;
      if (open) {
        content = open.getText();
      } else {
        const bytes = await vscode.workspace.fs.readFile(uri);
        content = new TextDecoder("utf-8").decode(bytes);
      }
      if (content.length > 200000) {
        skipped += 1;
        continue;
      }
      if (total + content.length > 600000) {
        vscode.window.showWarningMessage(
          "Keryx：总字符数超过 600000，已停止读取剩余文件。请减少文件或分批检查。"
        );
        break;
      }
      const document = openDocuments.get(uri.fsPath);
      const language = isWorkspaceManifest(uri)
        ? "auto"
        : document && mapLanguage(document.languageId)
          ? mapLanguage(document.languageId)!
          : workspaceLanguageForPath(uri) || "auto";
      total += content.length;
      files.push({ path: relative, content, language });
      uriByPath.set(relative, uri);
      contentsByPath.set(relative, content);
    } catch (error) {
      skipped += 1;
      output.appendLine(`[workspace] skipped ${relative}: ${errorMessage(error)}`);
    }
  }
  if (skipped) {
    output.appendLine(`[workspace] skipped=${skipped}`);
  }
  return { files, uriByPath, contentsByPath, skipped };
}

function setWorkspaceDiagnostics(
  collection: vscode.DiagnosticCollection,
  payload: WorkspaceReviewData,
  uriByPath: Map<string, vscode.Uri>,
  contentsByPath: Map<string, string>
): void {
  collection.clear();
  const groups = new Map<vscode.Uri, vscode.Diagnostic[]>();
  for (const issue of payload.issues || []) {
    const uri = uriByPath.get(issue.file);
    if (!uri) continue;
    const content = contentsByPath.get(issue.file) || "";
    const lines = content.split(/\r?\n/);
    const lineIndex = Math.max(
      0,
      Math.min(lines.length - 1, issue.line > 0 ? issue.line - 1 : 0)
    );
    const lineText = lines[lineIndex] || "";
    const column = Math.max(
      0,
      Math.min(lineText.length, issue.column > 0 ? issue.column - 1 : 0)
    );
    const range = new vscode.Range(lineIndex, column, lineIndex, lineText.length);
    const detail = [
      issue.title,
      issue.message,
      issue.suggestion ? `建议：${issue.suggestion}` : "",
    ]
      .filter(Boolean)
      .join("\n");
    const diagnostic = new vscode.Diagnostic(range, detail, mapSeverity(issue.severity));
    diagnostic.source = issue.source === "llm" ? "Keryx (LLM)" : "Keryx 项目检查";
    diagnostic.code = issue.rule_id || issue.category;
    const related: vscode.DiagnosticRelatedInformation[] = [];
    for (const relatedFile of issue.related_files || []) {
      const relatedUri = uriByPath.get(relatedFile);
      if (!relatedUri || relatedFile === issue.file) continue;
      related.push(
        new vscode.DiagnosticRelatedInformation(
          new vscode.Location(relatedUri, new vscode.Position(0, 0)),
          "相关文件"
        )
      );
    }
    if (related.length) diagnostic.relatedInformation = related;
    const list = groups.get(uri) || [];
    list.push(diagnostic);
    groups.set(uri, list);
  }
  for (const [uri, items] of groups) {
    collection.set(uri, items);
  }
}

async function openWorkspaceSession(sessionId: string): Promise<void> {
  const url = `${getEndpoint().replace(/\/+$/, "")}/?workspace=${encodeURIComponent(
    sessionId
  )}&keryx=${Date.now()}&sidebar=open#workspace`;
  if (!activeWorkbenchPanel) {
    vscode.window.showWarningMessage("Keryx：内置工作台面板尚未初始化。");
    return;
  }
  activeWorkbenchPanel.open(url, "Keryx · 项目检查");
}

interface TestPlan {
  root: string;
  command: string;
  args: string[];
  shell: boolean;
  label: string;
}

function detectTestPlan(root: string): TestPlan | undefined {
  const exists = (name: string) => fs.existsSync(path.join(root, name));
  const read = (name: string) => {
    try {
      return fs.readFileSync(path.join(root, name), "utf8");
    } catch {
      return "";
    }
  };
  if (exists("package.json")) {
    try {
      const pkg = JSON.parse(read("package.json"));
      if (pkg?.scripts?.test) {
        return {
          root,
          command: "npm",
          args: ["test"],
          shell: process.platform === "win32",
          label: "npm test",
        };
      }
    } catch {
      // Ignore malformed package.json; fall through to other detectors.
    }
  }
  if (exists("pom.xml")) {
    return { root, command: "mvn", args: ["test"], shell: process.platform === "win32", label: "mvn test" };
  }
  if (exists("build.gradle") || exists("build.gradle.kts")) {
    const wrapper = process.platform === "win32" ? "gradlew.bat" : "./gradlew";
    return {
      root,
      command: exists(process.platform === "win32" ? "gradlew.bat" : "gradlew") ? wrapper : "gradle",
      args: ["test"],
      shell: process.platform === "win32",
      label: "gradle test",
    };
  }
  const python = process.platform === "win32" ? "python" : "python3";
  const hasTests = exists("tests") || exists("test");
  const pyproject = read("pyproject.toml");
  const usesPytest =
    exists("pytest.ini") ||
    exists("tox.ini") ||
    pyproject.includes("[tool.pytest") ||
    pyproject.includes("pytest");
  if (usesPytest) {
    return { root, command: python, args: ["-m", "pytest", "-q"], shell: false, label: `${python} -m pytest -q` };
  }
  if (hasTests) {
    const testDir = exists("tests") ? "tests" : "test";
    return {
      root,
      command: python,
      args: ["-m", "unittest", "discover", "-s", testDir],
      shell: false,
      label: `${python} -m unittest discover -s ${testDir}`,
    };
  }
  return undefined;
}

async function runProjectTests(
  output: vscode.OutputChannel,
  explicitFolder?: vscode.WorkspaceFolder
): Promise<void> {
  const folder =
    explicitFolder ||
    (await vscode.window.showWorkspaceFolderPick({
      placeHolder: uiText("选择要运行测试的 Keryx 工作区", "Choose a Keryx workspace to run tests"),
    }));
  if (!folder) return;
  const root = folder.uri.fsPath;
  const plan = detectTestPlan(root);
  if (!plan) {
    vscode.window.showWarningMessage(
      uiText(
        "Keryx：没有识别到测试配置（package.json 的 test 脚本、tests 目录或 Maven/Gradle）。请在终端手动运行测试。",
        "Keryx: no test configuration detected (package.json test script, tests directory, or Maven/Gradle). Run tests manually in a terminal."
      )
    );
    return;
  }
  const runTestsLabel = uiText("运行测试", "Run tests");
  const confirmed = await vscode.window.showWarningMessage(
    uiText(
      `Keryx 将在本地运行项目测试。\n\n项目：${root}\n命令：${plan.label}\n\n这会执行项目代码，可能产生构建/数据副作用。请确认后运行。`,
      `Keryx will run project tests locally.\n\nProject: ${root}\nCommand: ${plan.label}\n\nThis executes project code and may cause build/data side effects. Confirm to continue.`
    ),
    { modal: true },
    runTestsLabel
  );
  if (confirmed !== runTestsLabel) return;

  output.appendLine(`[tests] ${uiText("项目", "project")}: ${root}`);
  output.appendLine(`[tests] ${uiText("命令", "command")}: ${plan.label}`);
  console.log(`[Keryx] run project tests ${plan.label} in ${root}`);
  const result = await new Promise<{ code: number; text: string }>((resolve) => {
    let text = "";
    let settled = false;
    const child = spawn(plan.command, plan.args, {
      cwd: root,
      shell: plan.shell,
      windowsHide: true,
      env: process.env,
    });
    const finish = (code: number) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve({ code, text });
    };
    const timer = setTimeout(() => {
      text += `\n[Keryx] ${uiText("测试超过 120 秒，已终止。", "Tests exceeded 120 seconds; terminated.")}\n`;
      output.appendLine(uiText("[tests] 超时，终止测试进程。", "[tests] timeout; test process terminated."));
      child.kill();
    }, 120_000);
    child.stdout?.on("data", (chunk) => {
      const value = chunk.toString();
      text += value;
      output.append(value);
    });
    child.stderr?.on("data", (chunk) => {
      const value = chunk.toString();
      text += value;
      output.append(value);
    });
    child.on("error", (error) => {
      text += `\n[Keryx] ${uiText("启动测试失败：", "Failed to start tests: ")}${errorMessage(error)}\n`;
      finish(-1);
    });
    child.on("close", (code) => finish(code ?? -1));
  });
  const clean = result.text.trim();
  output.appendLine(`[tests] ${uiText("退出码", "exit code")}: ${result.code}`);
  if (result.code === 0) {
    vscode.window.showInformationMessage(uiText("Keryx：项目测试通过。", "Keryx: project tests passed."));
    return;
  }
  const diagnoseLabel = uiText("用 Keryx 诊断", "Diagnose with Keryx");
  const action = await vscode.window.showWarningMessage(
    uiText(
      `Keryx：项目测试失败（退出码 ${result.code}）。完整输出已写入 Keryx 输出面板。`,
      `Keryx: project tests failed (exit code ${result.code}). Full output is in the Keryx output panel.`
    ),
    diagnoseLabel
  );
  if (action === diagnoseLabel) {
    await vscode.commands.executeCommand("workbench.view.extension.keryx");
    activeWorkbenchView?.quickRun("diagnose", clean.slice(0, 9000), root);
  }
}

async function runWorkspaceReview(
  output: vscode.OutputChannel,
  diagnostics: vscode.DiagnosticCollection
): Promise<void> {
  const folder = await chooseWorkspaceFolder();
  if (!folder) return;

  const scopeItem = await vscode.window.showQuickPick(
    [
      {
        label: "选择文件（可多选）",
        description: "从工作区源码和依赖清单中选择几个文件",
        scope: "select" as const,
      },
      {
        label: "当前打开的文件",
        description: "检查当前编辑器里打开的相关文件",
        scope: "open" as const,
      },
      {
        label: "整个工作区",
        description: "扫描完整工作区（最多 80 个文件）",
        scope: "all" as const,
      },
    ],
    {
      placeHolder: "检查哪些文件之间的跨文件问题？",
      ignoreFocusOut: true,
    }
  );
  if (!scopeItem) return;

  let uris: vscode.Uri[] | undefined;
  if (scopeItem.scope === "select") {
    uris = await pickWorkspaceUris(folder, output);
  } else if (scopeItem.scope === "open") {
    uris = collectOpenWorkspaceUris(folder);
    if (!uris.length) {
      vscode.window.showInformationMessage(
        "Keryx：当前没有打开受支持的代码文件。请打开文件或改用“选择文件”。"
      );
      return;
    }
  } else {
    uris = await findWorkspaceUris(folder, 200);
    if (!uris.length) {
      vscode.window.showInformationMessage(
        "Keryx：当前工作区没有找到受支持的源码或依赖清单。"
      );
      return;
    }
    if (uris.length > 80) {
      vscode.window.showWarningMessage(
        "Keryx：工作区超过 80 个候选文件，将只检查前 80 个。可改用“选择文件”分批检查。"
      );
      uris = uris.slice(0, 80);
    }
  }
  if (!uris || !uris.length) return;
  if (uris.length > 80) {
    vscode.window.showErrorMessage("Keryx：一次最多检查 80 个文件，请减少选择数量。");
    return;
  }

  const client = new KeryxClient(getEndpoint());
  const payload = await withProgress("Keryx 正在读取项目文件……", async () => {
    const prepared = await readWorkspacePayload(folder, uris!, output);
    if (!prepared.files.length) {
      throw new Error("没有读取到可检查的源码或依赖清单。");
    }
    return prepared;
  });

  if (!payload.files.length) {
    vscode.window.showWarningMessage("Keryx：没有可检查的文件。");
    return;
  }

  const response = await withProgress("Keryx 正在检查跨文件问题……", () =>
    client.post<WorkspaceReviewData>("/api/workspace/review", {
      files: payload.files,
    })
  );
  logMeta(output, response.meta, "workspace");
  warnIfFallback(response.meta);
  setWorkspaceDiagnostics(
    diagnostics,
    response.data,
    payload.uriByPath,
    payload.contentsByPath
  );

  const projectCount = response.data.issues.filter((item) => item.scope === "project").length;
  const fileCount = response.data.issues.length - projectCount;
  output.appendLine(
    `[workspace] files=${payload.files.length} project_issues=${projectCount} file_issues=${fileCount}`
  );
  output.appendLine(`[workspace] ${response.data.summary}`);
  output.appendLine(`[workspace] notes=${response.data.notes}`);

  const message = uiText(
    `Keryx 项目检查完成：${projectCount} 个跨文件问题，${fileCount} 个单文件问题。请查看“问题”面板。`,
    `Keryx project check finished: ${projectCount} cross-file issues and ${fileCount} single-file issues. See the Problems panel.`
  );
  const sessionId = response.data.session_id;
  if (sessionId) workspaceReviewRoots.set(sessionId, folder.uri.fsPath);
  const openBrowser = configValue<boolean>("workspaceOpenBrowser", true);
  if (sessionId && openBrowser) {
    await openWorkspaceSession(sessionId);
    const action = await vscode.window.showInformationMessage(
      uiText(`${message} 已尝试在工作台打开项目结果。`, `${message} The project result was opened in the workbench.`),
      uiText("运行测试", "Run tests")
    );
    if (action === "运行测试") await runProjectTests(output, folder);
  } else if (sessionId) {
    const action = await vscode.window.showInformationMessage(
      uiText(`${message} 项目结果已生成。`, `${message} Project result generated.`),
      uiText("打开工作台", "Open workbench"),
      uiText("运行测试", "Run tests")
    );
    if (action === uiText("打开工作台", "Open workbench")) await openWorkspaceSession(sessionId);
    if (action === uiText("运行测试", "Run tests")) await runProjectTests(output, folder);
  } else {
    const action = await vscode.window.showInformationMessage(message, uiText("运行测试", "Run tests"));
    if (action === uiText("运行测试", "Run tests")) await runProjectTests(output, folder);
  }
}

function formatStatus(statusBar: vscode.StatusBarItem, text: string, tooltip: string): void {
  statusBar.text = text;
  statusBar.tooltip = tooltip;
}

async function refreshStatus(
  statusBar: vscode.StatusBarItem,
  output: vscode.OutputChannel
): Promise<void> {
  const client = new KeryxClient(getEndpoint());
  try {
    const payload = await client.get<HealthData>("/api/health", 8000);
    const provider = payload.data.provider === "llm" ? "LLM" : uiText("离线", "offline");
    const fim = payload.data.fim;
    const fimNote = fim?.enabled
      ? `\nFIM=${fim.model || ""} ${fim.available ? uiText("可用", "available") : uiText("未就绪", "not ready")}`
      : `\nFIM=${uiText("关闭", "off")}`;
    formatStatus(
      statusBar,
      `$(code) Keryx: ${provider}`,
      `${payload.data.note}\nmodel=${payload.data.model}${fimNote}`
    );
    output.appendLine(`[health] ${payload.data.note}`);
  } catch (error) {
    formatStatus(
      statusBar,
      uiText("$(error) Keryx: 未连接", "$(error) Keryx: disconnected"),
      uiText(`无法连接 ${getEndpoint()}。点击查看。`, `Cannot connect to ${getEndpoint()}. Click for details.`)
    );
    output.appendLine(`[health] ${errorMessage(error)}`);
  }
}

async function runShowProvider(output: vscode.OutputChannel): Promise<void> {
  const client = new KeryxClient(getEndpoint());
  const payload = await client.get<HealthData>("/api/health", 8000);
  const provider = payload.data.provider === "llm" ? "LLM 已连接" : "离线演示";
  const fim = payload.data.fim;
  const fimMessage = fim?.enabled
    ? `FIM ${fim.model} · ${fim.available ? "可用" : "未就绪"}`
    : "FIM 关闭";
  const message = `${payload.data.name} ${payload.data.version} · ${provider} · ${payload.data.model}\n${fimMessage}\n${payload.data.note}`;
  output.appendLine(`[provider] ${message}`);
  vscode.window.showInformationMessage(message);
}

class InlineCompletionProvider implements vscode.InlineCompletionItemProvider {
  constructor(private readonly output: vscode.OutputChannel) {}

  async provideInlineCompletionItems(
    document: vscode.TextDocument,
    position: vscode.Position,
    _context: vscode.InlineCompletionContext,
    token: vscode.CancellationToken
  ): Promise<vscode.InlineCompletionItem[]> {
    if (!configValue<boolean>("enableInlineCompletion", true)) return [];
    const language = mapLanguage(document.languageId);
    if (!language) return [];

    const prefix = document
      .getText(new vscode.Range(new vscode.Position(0, 0), position))
      .slice(-12000);
    if (prefix.trim().length < 3) return [];

    const documentText = document.getText();
    const suffixStart = document.offsetAt(position);
    const suffix = documentText
      .slice(suffixStart, Math.min(documentText.length, suffixStart + 2000));
    const root = workspaceRootFor(document);
    const filePath = vscode.workspace.asRelativePath(document.uri, false).replace(/\\/g, "/");

    const delay = Math.max(0, Math.min(5000, configValue<number>("inlineCompletionDelay", 300)));
    await new Promise((resolve) => setTimeout(resolve, delay));
    if (token.isCancellationRequested) return [];

    const timeout = Math.max(500, Math.min(30000, configValue<number>("inlineCompletionTimeout", 15000)));
    const client = new KeryxClient(getEndpoint());
    const abort = new AbortController();
    const cancellation = token.onCancellationRequested(() => abort.abort());
    try {
      const payload = await client.post<CompletionData>(
        "/api/completion",
        {
          prefix,
          suffix,
          language,
          file_path: filePath,
          root,
        },
        timeout,
        abort.signal
      );
      if (token.isCancellationRequested) return [];
      const completion = payload.data.completion;
      if (!completion) return [];
      if (payload.data.mode !== "fim") {
        this.output.appendLine(
          `[inline] mode=${payload.data.mode} model=${payload.data.model} ` +
            `warnings=${JSON.stringify(payload.meta.warnings)}`
        );
      }
      return [
        new vscode.InlineCompletionItem(
          completion,
          new vscode.Range(position, position),
          {
            title: "Keryx completion accepted",
            command: "keryx.completionAccepted",
            arguments: [
              {
                mode: payload.data.mode,
                model: payload.data.model,
                root,
                file_path: filePath,
              },
            ],
          }
        ),
      ];
    } catch (error) {
      this.output.appendLine(`[inline] ${errorMessage(error)}`);
      return [];
    } finally {
      cancellation.dispose();
    }
  }
}

async function runVivadoReview(
  output: vscode.OutputChannel,
  target?: vscode.Uri,
  mode: "check" | "reports" = "check"
): Promise<void> {
  let xpr = target;
  if (!xpr || xpr.scheme !== "file" || !xpr.fsPath.toLowerCase().endsWith(".xpr")) {
    let candidates: vscode.Uri[] = [];
    for (const folder of vscode.workspace.workspaceFolders || []) {
      const found = await vscode.workspace.findFiles(
        new vscode.RelativePattern(folder, "**/*.xpr"),
        "**/{node_modules,.venv,venv,__pycache__,dist,build,out,target,.git}/**",
        100
      );
      candidates = candidates.concat(found);
    }
    const unique = Array.from(new Map(candidates.map((item) => [item.fsPath, item])).values());
    if (unique.length === 0) {
      const chosen = await vscode.window.showOpenDialog({
        canSelectMany: false,
        filters: { "Vivado Project": ["xpr"] },
        openLabel: "选择 Vivado 工程",
      });
      if (!chosen?.length) return;
      xpr = chosen[0];
    } else if (unique.length === 1) {
      xpr = unique[0];
    } else {
      const picked = await vscode.window.showQuickPick(
        unique.map((uri) => ({
          label: vscode.workspace.asRelativePath(uri, false),
          description: uri.fsPath,
          uri,
        })),
        { placeHolder: "选择要检查的 .xpr 工程", ignoreFocusOut: true }
      );
      if (!picked) return;
      xpr = picked.uri;
    }
  }
  if (!xpr) return;
  const endpoint = getEndpoint().replace(/\/+$/, "");
  const flags = mode === "reports" ? "&vivado_run=1&vivado_reports=1" : "&vivado_run=1";
  const url = `${endpoint}/?vivado=${encodeURIComponent(xpr.fsPath)}${flags}&sidebar=open#vivado`;
  output.appendLine(`[vivado] ${xpr.fsPath} mode=${mode}`);
  if (!activeWorkbenchPanel) {
    vscode.window.showWarningMessage("Keryx：内置工作台面板尚未初始化。");
    return;
  }
  activeWorkbenchPanel.open(url, mode === "reports" ? "Keryx · Vivado 报告" : "Keryx · Vivado 检查");
  vscode.window.showInformationMessage(
    mode === "reports"
      ? "Keryx：正在运行编译、规则和时序检查。"
      : "Keryx：正在运行编译检查（xvlog/xelab）。"
  );
}

async function runOpenWorkbench(output: vscode.OutputChannel): Promise<void> {
  const endpoint = getEndpoint().replace(/\/+$/, "");
  activeWorkbenchView?.refresh();
  try {
    await vscode.commands.executeCommand("workbench.view.extension.keryx");
  } catch {
    if (activeWorkbenchPanel) {
      activeWorkbenchPanel.open(`${endpoint}/?sidebar=open`, "Keryx");
    } else {
      vscode.window.showWarningMessage("Keryx：无法打开内置工作台视图。");
      return;
    }
  }
  output.appendLine(`[workbench] sidebar ${endpoint}/`);
}

async function runOpenWorkbenchPanel(output: vscode.OutputChannel): Promise<void> {
  const endpoint = getEndpoint().replace(/\/+$/, "");
  if (!activeWorkbenchPanel) {
    vscode.window.showWarningMessage("Keryx：内置工作台面板尚未初始化。");
    return;
  }
  activeWorkbenchPanel.open(`${endpoint}/?sidebar=open`, "Keryx");
  output.appendLine(`[workbench] editor ${endpoint}/`);
}

const formatChecked = new Set<string>();
const formatIgnored = new Set<string>();

function formatKey(document: vscode.TextDocument): string {
  return `${document.uri.toString()}:${document.version}`;
}

function isFormatMismatchDiagnostic(diagnostic: vscode.Diagnostic): boolean {
  return diagnostic.source === "Keryx 格式检查" && diagnostic.code === "file.format-mismatch";
}

async function renameFileForFormat(document: vscode.TextDocument, extension: string): Promise<void> {
  if (!extension || document.uri.scheme !== "file") return;
  const current = document.uri.fsPath;
  const oldExtension = path.extname(current);
  const renamed = path.join(path.dirname(current), path.basename(current, oldExtension) + extension);
  if (renamed === current) return;
  const target = vscode.Uri.file(renamed);
  let exists = false;
  try {
    await vscode.workspace.fs.stat(target);
    exists = true;
  } catch {
    exists = false;
  }
  if (exists) {
    vscode.window.showErrorMessage(`Keryx：目标文件已存在：${renamed}`);
    return;
  }
  const edit = new vscode.WorkspaceEdit();
  edit.renameFile(document.uri, target);
  const applied = await vscode.workspace.applyEdit(edit);
  if (!applied) {
    vscode.window.showErrorMessage("Keryx：重命名失败，请手动修改文件名。");
  }
}

async function checkFileIdentity(
  document: vscode.TextDocument,
  collection: vscode.DiagnosticCollection,
  output: vscode.OutputChannel
): Promise<void> {
  if (document.uri.scheme !== "file") return;
  if (document.getText().length > 200000) return;
  const key = formatKey(document);
  if (formatChecked.has(key)) return;
  formatChecked.add(key);
  try {
    const client = new KeryxClient(getEndpoint());
    const payload = await withProgress("Keryx 正在检查文件格式……", () =>
      client.post<FileIdentityData>("/api/file/identity", {
        path: document.fileName,
        content: document.getText(),
        language_id: document.languageId,
      }, 30000)
    );
    const data = payload.data;
    if (!data.active_mismatch) {
      collection.delete(document.uri);
      if (formatIgnored.has(key)) {
        // keep ignored state for this exact version
      }
      return;
    }
    const expected = data.detected_language || "?";
    const current = data.extension_language || document.languageId;
    const suggested = data.suggested_extension || "";
    const message = `文件内容更像 ${expected}，但当前按 ${current} 解析。这会让语言服务产生大量假错误。`;
    const line = document.lineAt(0);
    const diagnostic = new vscode.Diagnostic(
      new vscode.Range(0, 0, 0, Math.min(1, line.text.length)),
      `${message}${suggested ? ` 建议重命名为 *${suggested}，或` : " 建议"}用 ${expected} 语言模式重新打开。`,
      vscode.DiagnosticSeverity.Warning
    );
    diagnostic.source = "Keryx 格式检查";
    diagnostic.code = "file.format-mismatch";
    collection.set(document.uri, [diagnostic]);
    output.appendLine(`[format] ${document.fileName}: ${current} -> ${expected} (confidence=${data.confidence})`);
    if (formatIgnored.has(key)) return;
    const reopenLabel = `用 ${expected} 重新打开`;
    const renameLabel = suggested ? `重命名为 *${suggested}` : "";
    const choices = [reopenLabel];
    if (renameLabel) choices.push(renameLabel);
    choices.push("忽略");
    const choice = await vscode.window.showWarningMessage(message, { modal: false }, ...choices);
    if (choice === reopenLabel && data.suggested_language_id) {
      await vscode.languages.setTextDocumentLanguage(document, data.suggested_language_id);
      collection.delete(document.uri);
      formatIgnored.add(key);
    } else if (choice === renameLabel) {
      await renameFileForFormat(document, suggested);
      collection.delete(document.uri);
      formatIgnored.add(key);
    } else if (choice === "忽略") {
      collection.delete(document.uri);
      formatIgnored.add(key);
    }
  } catch (error) {
    formatChecked.delete(key);
    output.appendLine(`[format] ${document.fileName}: ${errorMessage(error)}`);
  }
}

const INDEX_GLOB = "**/*.{py,js,jsx,mjs,cjs,ts,tsx,java,c,cc,cpp,cxx,h,hh,hpp,hxx}";
const INDEX_EXCLUDE = "**/{node_modules,.venv,venv,__pycache__,dist,build,out,target,.git,vendor,third_party}/**";
const MAX_INDEX_FILES = 300;
const MAX_INDEX_FILE_BYTES = 200 * 1024;
const MAX_INDEX_TOTAL_BYTES = 4 * 1024 * 1024;

function workspaceRootFor(document?: vscode.TextDocument): string {
  if (document) {
    const folder = vscode.workspace.getWorkspaceFolder(document.uri);
    if (folder) return folder.uri.fsPath;
  }
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath || "";
}

function fileContextFields(editor?: CodeSource): Record<string, string> {
  if (!editor || editor.document.uri.scheme !== "file" || editor.document.isUntitled) return {};
  const root = workspaceRootFor(editor.document);
  const filePath = vscode.workspace.asRelativePath(editor.document.uri, false).replace(/\\/g, "/");
  return {
    ...(root ? { root } : {}),
    ...(filePath ? { file_path: filePath } : {}),
  };
}

function isIndexableDocument(document: vscode.TextDocument): boolean {
  if (document.uri.scheme !== "file" || document.isUntitled) return false;
  return /\.(py|js|jsx|mjs|cjs|ts|tsx|java|c|cc|cpp|cxx|h|hh|hpp|hxx)$/i.test(document.fileName);
}

async function indexWorkspace(output: vscode.OutputChannel): Promise<void> {
  if (!configValue<boolean>("indexWorkspaceOnStartup", true)) return;
  const folders = vscode.workspace.workspaceFolders || [];
  if (!folders.length) return;
  const uris = await vscode.workspace.findFiles(INDEX_GLOB, INDEX_EXCLUDE, MAX_INDEX_FILES);
  const buckets = new Map<string, { files: Array<{ path: string; content: string; language: string }>; total: number }>();
  for (const uri of uris) {
    const folder = vscode.workspace.getWorkspaceFolder(uri);
    if (!folder) continue;
    const root = folder.uri.fsPath;
    let bucket = buckets.get(root);
    if (!bucket) {
      bucket = { files: [], total: 0 };
      buckets.set(root, bucket);
    }
    try {
      const stat = await vscode.workspace.fs.stat(uri);
      if (stat.size > MAX_INDEX_FILE_BYTES || bucket.total + stat.size > MAX_INDEX_TOTAL_BYTES) continue;
      const bytes = await vscode.workspace.fs.readFile(uri);
      bucket.files.push({
        path: vscode.workspace.asRelativePath(uri, false).replace(/\\/g, "/"),
        content: Buffer.from(bytes).toString("utf8"),
        language: "",
      });
      bucket.total += stat.size;
    } catch {
      // A file can disappear during an index scan; skip it.
    }
  }
  const client = new KeryxClient(getEndpoint());
  for (const [root, bucket] of buckets) {
    if (!bucket.files.length) continue;
    try {
      const payload = await client.post<IndexData>(
        "/api/index",
        { root, files: bucket.files, replace: true },
        90000
      );
      output.appendLine(
        `[index] root=${root} files=${payload.data.files} chunks=${payload.data.chunks} ` +
          `symbols=${payload.data.symbols} import_edges=${payload.data.import_edges} ` +
            `call_edges=${payload.data.call_edges || 0}`
      );
    } catch (error) {
      output.appendLine(`[index] root=${root} ${errorMessage(error)}`);
    }
  }
}

async function updateWorkspaceIndex(
  document: vscode.TextDocument,
  output: vscode.OutputChannel
): Promise<void> {
  if (!configValue<boolean>("indexWorkspaceOnStartup", true)) return;
  if (!isIndexableDocument(document)) return;
  if (document.getText().length > MAX_INDEX_FILE_BYTES) return;
  const root = workspaceRootFor(document);
  if (!root) return;
  const client = new KeryxClient(getEndpoint());
  try {
    await client.post<IndexData>(
      "/api/index",
      {
        root,
        files: [
          {
            path: vscode.workspace.asRelativePath(document.uri, false).replace(/\\/g, "/"),
            content: document.getText(),
            language: document.languageId,
          },
        ],
        replace: false,
      },
      15000
    );
  } catch (error) {
    output.appendLine(`[index] ${errorMessage(error)}`);
  }
}

let lastTerminalError = "";
let lastTerminalWorkspace = "";

function registerTerminalCapture(
  context: vscode.ExtensionContext,
  output: vscode.OutputChannel
): void {
  const windowAny = vscode.window as unknown as {
    onDidEndTerminalShellExecution?: (
      listener: (event: {
        exitCode?: number;
        execution?: {
          commandLine?: string;
          read?: () => AsyncIterable<string>;
        };
      }) => void
    ) => vscode.Disposable;
  };
  if (typeof windowAny.onDidEndTerminalShellExecution !== "function") {
    output.appendLine("[terminal] 当前 VS Code 不支持终端 shell execution 事件，需手动使用“诊断错误信息”。");
    return;
  }
  const disposable = windowAny.onDidEndTerminalShellExecution((event) => {
    void (async () => {
      if (!event || event.exitCode === 0 || event.exitCode === undefined) return;
      const execution = event.execution;
      if (!execution || typeof execution.read !== "function") return;
      let text = "";
      try {
        for await (const chunk of execution.read()) {
          text += String(chunk);
          if (text.length > 9000) text = text.slice(-9000);
        }
      } catch {
        return;
      }
      if (!text.trim()) return;
      lastTerminalError = text;
      lastTerminalWorkspace = workspaceRootFor();
      const command = String(execution.commandLine || "").slice(0, 160);
      output.appendLine(`[terminal] exit=${event.exitCode} command=${command}`);
      const choice = await vscode.window.showWarningMessage(
        `Keryx 捕获到终端错误（退出码 ${event.exitCode}）：${command}`,
        "诊断",
        "忽略"
      );
      if (choice === "诊断") {
        activeAssistantPanel?.diagnose(text, lastTerminalWorkspace);
      }
    })();
  });
  context.subscriptions.push(disposable);
}

export function activate(context: vscode.ExtensionContext): void {
  const output = vscode.window.createOutputChannel("Keryx");
  activeWorkbenchPanel = new KeryxWorkbenchPanel();
  activeAssistantPanel = new KeryxAssistantPanel(context.extensionUri, output);
  activeWorkbenchView = new KeryxAgentViewProvider(context.extensionUri, output);
  const editArea = new KeryxEditArea(context.extensionUri, output);
  context.subscriptions.push(
    editArea,
    vscode.window.registerWebviewViewProvider(
      "keryx.workbench",
      activeWorkbenchView,
      { webviewOptions: { retainContextWhenHidden: true } }
    ),
    vscode.window.registerWebviewViewProvider(
      KeryxEditArea.viewType,
      editArea,
      { webviewOptions: { retainContextWhenHidden: true } }
    )
  );
  const statusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
  statusBar.command = "keryx.showProvider";
  statusBar.show();

  const diagnostics = vscode.languages.createDiagnosticCollection("keryx");
  const workspaceDiagnostics = vscode.languages.createDiagnosticCollection("keryx-workspace");
  const formatDiagnostics = vscode.languages.createDiagnosticCollection("keryx-format");

  const register = (
    command: string,
    handler: (...args: unknown[]) => Promise<void>
  ): void => {
    context.subscriptions.push(
      vscode.commands.registerCommand(command, async (...args: unknown[]) => {
        try {
          await handler(...args);
        } catch (error) {
          showError(error);
        }
      })
    );
  };

  register("keryx.generate", () => runGenerate(output));
  register("keryx.complete", () => runComplete(output));
  register("keryx.review", () => runReview(output, diagnostics));
  register("keryx.tests", () => runTests(output));
  register("keryx.docs", () => runDocs(output));
  register("keryx.explain", () => runExplain(output));
  register("keryx.diagnose", () => runDiagnose(output));
  register("keryx.diagnoseFromDiagnostics", () => runDiagnoseFromDiagnostics(output));
  register("keryx.diagnoseDiagnostic", async (uri, line, column, message, code, source) => {
    if (typeof uri !== "string") return;
    await diagnoseFromDiagnostic(
      {
        uri: vscode.Uri.parse(uri),
        line: Number(line) || 0,
        column: Number(column) || 0,
        message: String(message || ""),
        code: String(code || ""),
        source: String(source || ""),
      },
      output
    );
  });
  register("keryx.workspaceReview", () => runWorkspaceReview(output, workspaceDiagnostics));
  register("keryx.runProjectTests", () => runProjectTests(output));
  register("keryx.runProjectTestsForSession", async (sessionId) => {
    const root = workspaceReviewRoots.get(String(sessionId || ""));
    if (!root) {
      vscode.window.showWarningMessage(
        uiText(
          "Keryx：这个网页项目检查无法关联到本地项目根目录。请在 VS Code 中先运行“检查多个文件（跨文件）”。",
          "Keryx: this web project check cannot be linked to a local project root. Run 'Check multiple files (cross-file)' in VS Code first."
        )
      );
      return;
    }
    const folder = vscode.workspace.workspaceFolders?.find((item) => item.uri.fsPath === root);
    if (!folder) {
      vscode.window.showWarningMessage(
        uiText(
          "Keryx：找不到对应的 VS Code 工作区文件夹，无法运行测试。",
          "Keryx: no matching VS Code workspace folder was found; tests cannot be run."
        )
      );
      return;
    }
    await runProjectTests(output, folder);
  });
  register("keryx.vivadoReview", (target) =>
    runVivadoReview(output, target instanceof vscode.Uri ? target : undefined, "check")
  );
  register("keryx.vivadoReports", (target) =>
    runVivadoReview(output, target instanceof vscode.Uri ? target : undefined, "reports")
  );
  register("keryx.openWorkbench", () => runOpenWorkbench(output));
  register("keryx.openEditArea", () => editArea.show());
  register("keryx.loadEditAreaFiles", () => editArea.loadFromDialog());
  register("keryx.applyEditArea", () => editArea.applyAll());
  register("keryx.editFiles", async (files: unknown) => {
    await editArea.loadFiles(Array.isArray(files) ? (files as EditSourceFile[]) : []);
  });
  context.subscriptions.push(
    vscode.tasks.onDidStartTask(async (event) => {
      const editor = vscode.window.activeTextEditor;
      if (!editor || !editArea.isStagingUri(editor.document.uri)) return;
      await event.execution.terminate();
      await showStagingRunWarning();
    }),
    vscode.debug.onDidStartDebugSession(async (session) => {
      const editor = vscode.window.activeTextEditor;
      if (!editor || !editArea.isStagingUri(editor.document.uri)) return;
      await vscode.debug.stopDebugging(session);
      await showStagingRunWarning();
    })
  );
  register("keryx.editWorkspace", async (input: unknown) => {
    const payload =
      input && typeof input === "object" ? (input as Record<string, unknown>) : {};
    const sessionId = String(payload.sessionId || "");
    let files = Array.isArray(payload.files)
      ? payload.files.map((item) => String(item)).filter(Boolean)
      : [];
    let root =
      workspaceReviewRoots.get(sessionId) ||
      vscode.workspace.workspaceFolders?.[0]?.uri.fsPath ||
      "";
    if (!files.length && sessionId) {
      try {
        const client = new KeryxClient(getEndpoint());
        const response = await client.get<{ files?: Array<{ path?: string }> }>(
          `/api/workspace/sessions/${encodeURIComponent(sessionId)}`
        );
        files = (response.data.files || [])
          .map((file) => String(file.path || ""))
          .filter(Boolean);
      } catch (error) {
        void vscode.window.showWarningMessage(
          `Keryx：无法读取项目检查会话：${errorMessage(error)}`
        );
        return;
      }
    }
    if (!files.length) {
      void vscode.window.showWarningMessage(
        "Keryx：当前项目检查没有可载入的文件。请先完成一次项目检查。"
      );
      return;
    }
    await editArea.loadFiles(files.map((file) => ({ path: file, root })), {
      open: false,
      panel: true,
    });
  });
  register("keryx.openWorkbenchPanel", () => runOpenWorkbenchPanel(output));
  register("keryx.openAssistantPanel", async () => {
    const workspace = activeWorkbenchView?.currentWorkspacePath()
      || vscode.workspace.workspaceFolders?.[0]?.uri.fsPath
      || "";
    activeAssistantPanel?.open([], workspace);
  });
  register("keryx.showProvider", () => runShowProvider(output));
  context.subscriptions.push(
    vscode.languages.registerCodeActionsProvider(
      { scheme: "file" },
      new KeryxDiagnosticCodeActionProvider(),
      { providedCodeActionKinds: KeryxDiagnosticCodeActionProvider.providedCodeActionKinds }
    )
  );
  register("keryx.reindexWorkspace", () => indexWorkspace(output));
  register("keryx.diagnoseTerminal", async () => {
    if (!lastTerminalError) {
      vscode.window.showInformationMessage("Keryx：还没有捕获到终端错误。可先在终端运行会失败的命令。");
      return;
    }
    activeAssistantPanel?.diagnose(lastTerminalError, lastTerminalWorkspace);
  });
  register("keryx.completionAccepted", async (arg) => {
    if (!arg || typeof arg !== "object") return;
    const client = new KeryxClient(getEndpoint());
    await client.post(
      "/api/completion/feedback",
      { ...(arg as Record<string, unknown>), accepted: true },
      5000
    );
  });
  register("keryx.checkFileFormat", async () => {
    const editor = vscode.window.activeTextEditor;
    if (!editor) {
      vscode.window.showInformationMessage("Keryx：请先打开一个文件。");
      return;
    }
    formatChecked.delete(formatKey(editor.document));
    formatIgnored.delete(formatKey(editor.document));
    await checkFileIdentity(editor.document, formatDiagnostics, output);
  });

  context.subscriptions.push(
    formatDiagnostics,
    vscode.workspace.onDidOpenTextDocument((document) => {
      void checkFileIdentity(document, formatDiagnostics, output);
      void updateWorkspaceIndex(document, output);
    }),
    vscode.workspace.onDidSaveTextDocument((document) => {
      formatChecked.delete(formatKey(document));
      void checkFileIdentity(document, formatDiagnostics, output);
      void updateWorkspaceIndex(document, output);
    }),
    vscode.window.onDidChangeActiveTextEditor((editor) => {
      if (editor) void checkFileIdentity(editor.document, formatDiagnostics, output);
    }),
  );

  context.subscriptions.push(
    vscode.languages.registerInlineCompletionItemProvider(
      [{ scheme: "file" }, { scheme: "untitled" }],
      new InlineCompletionProvider(output)
    )
  );

  context.subscriptions.push(
    vscode.window.onDidChangeActiveTextEditor((editor) => {
      rememberCodeSource(editor);
      activeWorkbenchView?.sendEditor();
      activeAssistantPanel?.sendEditor();
    }),
    vscode.window.onDidChangeTextEditorSelection((event) => {
      rememberCodeSource(event.textEditor);
      activeWorkbenchView?.sendEditor();
      activeAssistantPanel?.sendEditor();
    }),
    vscode.workspace.onDidChangeWorkspaceFolders(() => activeWorkbenchView?.sendWorkspaces()),
    vscode.workspace.onDidChangeConfiguration((event) => {
      if (event.affectsConfiguration("keryx.endpoint")) {
        activeWorkbenchView?.refresh();
        activeWorkbenchPanel?.reload();
        void refreshStatus(statusBar, output);
      }
    })
  );

  context.subscriptions.push(output, statusBar, diagnostics, workspaceDiagnostics);
  rememberCodeSource(vscode.window.activeTextEditor);
  void refreshStatus(statusBar, output);
  if (vscode.window.activeTextEditor) {
    void checkFileIdentity(vscode.window.activeTextEditor.document, formatDiagnostics, output);
  }
  const symbolApi: SymbolApi = {
    post: (path, body, timeoutMs, signal) =>
      new KeryxClient(getEndpoint()).post(path, body, timeoutMs, signal),
  };
  context.subscriptions.push(
    new SymbolContextController({
      extensionUri: context.extensionUri,
      output,
      context,
      api: symbolApi,
    })
  );
  void indexWorkspace(output);
  context.subscriptions.push(
    ...registerQuickChat({
      extensionUri: context.extensionUri,
      output,
      source: currentCodeSource,
      language: (document) => mapLanguage(document.languageId),
      fileContext: (source) => fileContextFields(source),
      post: (path, body, timeoutMs, signal) =>
        new KeryxClient(getEndpoint()).post(path, body, timeoutMs, signal),
      errorMessage,
      openQuick: async (mode, prompt) => {
        const source = currentCodeSource();
        const workspace = source
          ? vscode.workspace.getWorkspaceFolder(source.document.uri)?.uri.fsPath || ""
          : activeWorkbenchView?.currentWorkspacePath() || "";
        await vscode.commands.executeCommand("workbench.view.extension.keryx");
        activeWorkbenchView?.quickRun(mode, prompt, workspace);
      },
      openInlineEdit: (payload) =>
        editArea.loadGenerated(payload.sourcePath, payload.code, payload.title),
    })
  );
  registerTerminalCapture(context, output);
  output.appendLine("Keryx extension activated.");
}

export function deactivate(): void {
  // Resources are registered through context.subscriptions.
}
