import * as fs from "node:fs";
import * as path from "node:path";
import * as vscode from "vscode";
import { notifyError, notifyInfo, notifyWarning } from "./uiI18n";
import { SymbolContextController, type SymbolApi } from "./symbolContext";
import { registerQuickChat, type QuickRewritePayload } from "./quickChat";

function uiText(zh: string, en: string): string {
  const language = vscode.workspace.getConfiguration("keryx").get<string>("uiLanguage", "zh");
  return language === "en" ? en : zh;
}

let apiToken = "";
let apiTokenReady: Promise<void> = Promise.resolve();
let extensionOutput: vscode.OutputChannel | undefined;
let activeKeryxBusyStatusBar: vscode.StatusBarItem | undefined;

type KeryxTheme = "dark" | "light";
let currentKeryxTheme: KeryxTheme = "dark";
let currentKeryxLanguage: "zh" | "en" = "zh";
let activeSymbolContext: SymbolContextController | undefined;

async function ensureApiToken(): Promise<string> {
  await apiTokenReady;
  return apiToken;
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
  context?: {
    vivado?: {
      included?: boolean;
      elapsed_ms?: number;
      report_cache_hit?: boolean;
      analysis_ms?: number;
      ranking_ms?: number;
      max_chars?: number;
      used_chars?: number;
      truncated?: boolean;
      reason?: string;
    };
    workspace?: {
      included?: boolean;
      elapsed_ms?: number;
      max_chars?: number;
    };
  };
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

interface VivadoContextData {
  used_chars: number;
  truncated: boolean;
  retrieval?: {
    cache_hit?: boolean;
    analysis_ms?: number;
    ranking_ms?: number;
  };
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
  example_files?: Array<{
    file: string;
    function: string;
    line: number;
    before: string;
    after: string;
  }>;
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

  async stream(
    path: string,
    body: unknown,
    onEvent: (event: string, payload: any) => void,
    timeoutMs = 120000,
    signal?: AbortSignal
  ): Promise<void> {
    const url = `${this.endpoint.replace(/\/+$/, "")}${path}`;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const onAbort = () => controller.abort();
    if (signal) {
      if (signal.aborted) controller.abort();
      else signal.addEventListener("abort", onAbort, { once: true });
    }
    const cleanup = () => {
      clearTimeout(timer);
      signal?.removeEventListener("abort", onAbort);
    };
    let response: Response;
    try {
      const uiLanguage = vscode.workspace.getConfiguration("keryx").get<string>("uiLanguage", "zh");
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (uiLanguage === "en") headers["X-Keryx-UI-Language"] = "en";
      const token = await ensureApiToken();
      if (token) headers["Authorization"] = `Bearer ${token}`;
      response = await fetch(url, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
        signal: controller.signal,
      });
    } catch (error) {
      cleanup();
      if (error instanceof Error && error.name === "AbortError") {
        throw new Error(uiText("Keryx 请求已取消或超时。", "Keryx request was cancelled or timed out."));
      }
      throw new Error(
        uiText(
          `无法连接 Keryx 后端（${this.endpoint}）。请在项目根目录运行 ./start.sh（Windows 用 start.bat），或激活环境后运行 python -m uvicorn app.main:app。`,
          `Cannot connect to the Keryx backend (${this.endpoint}). Start it with ./start.sh (start.bat on Windows), or run python -m uvicorn app.main:app after activating the environment.`
        )
      );
    }
    if (!response.ok) {
      const text = await response.text();
      cleanup();
      let payload: any = undefined;
      try {
        payload = text ? JSON.parse(text) : undefined;
      } catch (_error) {
        payload = undefined;
      }
      const detail = payload?.error?.message || payload?.detail || `HTTP ${response.status}`;
      throw new Error(Array.isArray(detail) ? JSON.stringify(detail) : String(detail));
    }
    const contentType = response.headers.get("content-type") || "";
    if (!contentType.includes("text/event-stream")) {
      let payload: any = undefined;
      try {
        payload = await response.json();
      } catch (_error) {
        payload = undefined;
      }
      cleanup();
      if (!payload || payload.ok === false) {
        throw new Error(payload?.error?.message || "后端返回了无法识别的响应。");
      }
      onEvent("result", payload);
      return;
    }
    if (!response.body) {
      cleanup();
      throw new Error("后端没有返回可读取的流。");
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let eventName = "message";
    let dataLines: string[] = [];
    const dispatch = () => {
      if (!dataLines.length) {
        eventName = "message";
        return;
      }
      const raw = dataLines.join("\n");
      dataLines = [];
      const name = eventName || "message";
      eventName = "message";
      let payload: any = raw;
      try {
        payload = JSON.parse(raw);
      } catch (_error) {
        // Keep the raw text for a diagnostic event.
      }
      onEvent(name, payload);
    };
    const processLine = (line: string) => {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        let data = line.slice(5);
        if (data.startsWith(" ")) data = data.slice(1);
        dataLines.push(data);
      } else if (line === "") {
        dispatch();
      }
    };
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let newline = buffer.indexOf("\n");
        while (newline >= 0) {
          const line = buffer.slice(0, newline).replace(/\r$/, "");
          buffer = buffer.slice(newline + 1);
          processLine(line);
          newline = buffer.indexOf("\n");
        }
      }
      buffer += decoder.decode();
      if (buffer) {
        for (const line of buffer.split("\n")) processLine(line.replace(/\r$/, ""));
      }
      if (dataLines.length) dispatch();
    } catch (error) {
      if (controller.signal.aborted) {
        throw new Error(uiText("Keryx 请求已取消或超时。", "Keryx request was cancelled or timed out."));
      }
      throw error;
    } finally {
      cleanup();
      try {
        await reader.cancel();
      } catch (_error) {
        // The stream may already be closed.
      }
    }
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
      const token = await ensureApiToken();
      if (token) headers["Authorization"] = `Bearer ${token}`;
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
      if (message.type === "selectWorkspace") {
        vscode.postMessage({ type: "selectWorkspace" });
      } else if (message.type === "loadCurrentWorkspace") {
        vscode.postMessage({ type: "loadCurrentWorkspace" });
      } else if (message.type === "workspaceCleared") {
        vscode.postMessage({ type: "workspaceCleared" });
      } else if (message.type === "theme") {
        vscode.postMessage({ type: "theme", value: message.value });
      } else if (message.type === "language") {
        vscode.postMessage({ type: "language", value: message.value });
      }
    });
    window.addEventListener("message", (event) => {
      const message = event.data || {};
      if (
        !message ||
        (message.type !== "theme" && message.type !== "language") ||
        message.source === "keryx-web"
      ) {
        return;
      }
      const frame = document.getElementById("keryx-frame");
      if (frame && frame.contentWindow) {
        frame.contentWindow.postMessage(
          { source: "keryx-host", type: message.type, value: message.value },
          ${JSON.stringify(origin)}
        );
      }
    });
  </script>
</body>
</html>`;
}

class KeryxWorkbenchPanel {
  private panel: vscode.WebviewPanel | undefined;
  private currentUrl = "";
  private workspaceRoot = "";
  private loadedWorkspaceRoot = "";
  private loadedSessionId = "";

  setWorkspace(root: string): void {
    this.workspaceRoot = root || "";
  }

  selectedWorkspace(): string {
    return this.workspaceRoot;
  }

  markWorkspaceLoaded(root: string, sessionId: string): void {
    this.loadedWorkspaceRoot = root || "";
    this.loadedSessionId = sessionId || "";
  }

  clearLoadedWorkspace(): void {
    this.loadedWorkspaceRoot = "";
    this.loadedSessionId = "";
  }

  isWorkspaceLoaded(root: string): boolean {
    if (!this.panel || !this.loadedWorkspaceRoot || !this.loadedSessionId || !root) {
      return false;
    }
    try {
      return path.resolve(this.loadedWorkspaceRoot) === path.resolve(root);
    } catch {
      return this.loadedWorkspaceRoot === root;
    }
  }

  reveal(): void {
    this.panel?.reveal(vscode.ViewColumn.Active, false);
  }

  applyTheme(theme: string): void {
    this.currentUrl = withKeryxUiQuery(this.currentUrl);
    void this.panel?.webview.postMessage({ type: "theme", value: theme });
  }

  applyLanguage(language: string): void {
    this.currentUrl = withKeryxUiQuery(this.currentUrl);
    void this.panel?.webview.postMessage({
      type: "language",
      value: language === "en" ? "en" : "zh",
    });
  }

  open(url: string, title = "Keryx"): void {
    this.currentUrl = withKeryxUiQuery(url);
    if (this.panel) {
      this.panel.title = title;
      this.panel.webview.html = keryxFrameHtml(this.currentUrl);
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
    this.panel.webview.html = keryxFrameHtml(this.currentUrl);
    this.panel.webview.onDidReceiveMessage((message: Record<string, unknown>) => {
      if (!message) return;
      if (message.type === "selectWorkspace") {
        void chooseWorkspaceAndLoad();
      } else if (message.type === "loadCurrentWorkspace") {
        void loadCurrentWorkspaceFromPanel();
      } else if (message.type === "workspaceCleared") {
        activeWorkbenchPanel?.clearLoadedWorkspace();
      } else if (message.type === "theme") {
        setKeryxThemeFromUi(String(message.value || ""));
      } else if (message.type === "language") {
        setKeryxLanguageFromUi(String(message.value || ""));
      }
    });
    this.panel.onDidDispose(
      () => {
        this.panel = undefined;
        this.clearLoadedWorkspace();
      },
      undefined,
      []
    );
  }

  reload(): void {
    if (this.panel && this.currentUrl) {
      this.currentUrl = withKeryxUiQuery(this.currentUrl);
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
  private readyTimer: ReturnType<typeof setTimeout> | undefined;
  private activeAbort: AbortController | undefined;

  constructor(
    private readonly webview: vscode.Webview,
    private readonly extensionUri: vscode.Uri,
    private readonly output: vscode.OutputChannel,
    private readonly large: boolean
  ) {}

  html(): string {
    const media = vscode.Uri.joinPath(this.extensionUri, "media");
    const nonce = Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
    const cssPath = path.join(media.fsPath, "agent.css");
    const jsPath = path.join(media.fsPath, "agent.js");
    const cacheKey = `${Math.trunc(fs.statSync(cssPath).mtimeMs)}-${Math.trunc(fs.statSync(jsPath).mtimeMs)}`;
    const css = `${this.webview.asWebviewUri(vscode.Uri.file(cssPath)).toString()}?v=${cacheKey}`;
    const js = `${this.webview.asWebviewUri(vscode.Uri.file(jsPath)).toString()}?v=${cacheKey}`;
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

  isReady(): boolean {
    return this.ready;
  }

  clearPendingRun(): void {
    this.pendingRun = undefined;
    this.clearReadyTimer();
  }

  private clearReadyTimer(): void {
    if (this.readyTimer) {
      clearTimeout(this.readyTimer);
      this.readyTimer = undefined;
    }
  }

  private postBusy(mode: string, busy: boolean): void {
    void this.webview.postMessage({ type: "busy", busy, mode });
  }

  runWhenReady(message: Record<string, unknown>): void {
    if (this.ready) {
      void this.runAgent(message);
      return;
    }
    this.pendingRun = message;
    if (!this.readyTimer) {
      this.readyTimer = setTimeout(() => {
        this.readyTimer = undefined;
        if (!this.ready && this.pendingRun) {
          this.output.appendLine(
            "[quick] assistant webview is not ready; the request is still queued."
          );
          void vscode.window.showWarningMessage(
            uiText(
              "Keryx：助手侧栏还没有加载完成。请打开 Keryx 侧栏，或执行 Developer: Reload Window 后重试。",
              "Keryx: the assistant sidebar has not finished loading. Open the Keryx sidebar or run Developer: Reload Window and try again."
            )
          );
        }
      }, 5000);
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
    return currentKeryxTheme;
  }

  applyTheme(theme: string): void {
    void this.webview.postMessage({ type: "theme", value: theme === "light" ? "light" : "dark" });
  }

  applyLanguage(language: string): void {
    void this.webview.postMessage({ type: "language", value: language === "en" ? "en" : "zh" });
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
        this.clearReadyTimer();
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
    } else if (type === "setTheme") {
      setKeryxThemeFromUi(String(message.theme || ""));
    } else if (type === "run") {
      await this.runAgent(message);
    } else if (type === "cancel") {
      this.activeAbort?.abort();
    } else if (type === "setUiLanguage") {
      setKeryxLanguageFromUi(String(message.language || ""));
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
      void this.openFull(String(message.workspace || this.currentWorkspace()), String(message.mode || ""));
    } else if (type === "openVivado") {
      await this.openVivado(String(message.workspace || this.currentWorkspace()));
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
    const requiresCode = ["review", "explain", "tests", "docs", "complete"].includes(mode);
    const generateStyle = mode === "generate" || mode === "rewrite";
    if (requiresCode && (!editor || !activeLanguage)) {
      this.postError(mode, "当前编辑器没有受支持的代码文件。请打开 Python/Java/JavaScript/C++/Verilog 文件，或切换到工作区布局。");
      return;
    }
    if (generateStyle && !prompt.trim()) {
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
    const target = requiresCode && editor && activeLanguage && mode !== "complete" ? getCodeTarget(editor) : undefined;
    const language = generateStyle
      ? requestedLanguage
      : providedLanguage || activeLanguage || requestedLanguage;
    const wantsVivado =
      (generateStyle && shouldIncludeVivadoContext(language, prompt)) ||
      (mode === "review" && shouldIncludeVivadoContext(language, ""));
    const xprPath = wantsVivado ? await this.findXpr(workspace) : undefined;
    const selection = editor && !editor.selection.isEmpty ? editor.document.getText(editor.selection) : "";
    const fullText = editor ? editor.document.getText() : "";
    const providedCode = typeof message.code === "string" ? message.code : undefined;
    const suppliedScope = typeof message.contextScope === "string" ? message.contextScope : "";
    const contextScope =
      suppliedScope ||
      (selection && selection.trim() === fullText.trim()
        ? "file"
        : selection
          ? "selection"
          : "prompt");
    const selectionLabel = typeof message.selectionLabel === "string" ? message.selectionLabel : "";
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
    const abort = new AbortController();
    this.activeAbort = abort;
    let locatedCode = "";
    let locatedFiles: Array<Record<string, string>> = [];
    this.postBusy(mode, true);
    showKeryxBusy(mode);
    try {
      if (mode === "diagnose" && prompt.trim()) {
        try {
          const located = await client.post<LocateData>(
            "/api/diagnose/locate",
            { error: prompt, root: workspace },
            120000,
            abort.signal
          );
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
      if (mode === "complete") {
        if (!editor) return;
        const active = editor.selection.active;
        const fullText = editor.document.getText();
        const prefix = editor.document
          .getText(new vscode.Range(new vscode.Position(0, 0), active))
          .slice(-12000);
        const suffix = editor.document
          .getText(
            new vscode.Range(active, editor.document.positionAt(fullText.length))
          )
          .slice(0, 2000);
        body.prefix = prefix;
        body.suffix = suffix;
        body.language = language;
        Object.assign(body, requestContext);
        const sourceFiles = this.sourceFilesFor("complete", message, editor, workspace);
        await this.runCompletionStream(client, body, sourceFiles, abort.signal);
        return;
      } else if (generateStyle) {
        const rewriteScopeNote =
          mode === "rewrite" && contextScope !== "file"
            ? "只输出当前选区需要的替换代码（以及必要的新增辅助函数），不要重写整个文件。"
            : "";
        body.prompt = rewriteScopeNote ? `${prompt}\n\n${rewriteScopeNote}` : prompt;
        body.language = language;
        body.context = mode === "rewrite" ? providedCode ?? selection : selection;
        Object.assign(body, requestContext);
        if (xprPath) body.xpr_path = xprPath;
        payload = await withProgress(
          mode === "rewrite" ? "Keryx 正在改写代码……" : "Keryx 正在生成代码……",
          () => client.post<unknown>("/api/generate", body, 120000, abort.signal)
        );
      } else if (mode === "review") {
        body.code = target?.code || "";
        body.language = language;
        Object.assign(body, requestContext);
        if (xprPath) body.xpr_path = xprPath;
        payload = await withProgress("Keryx 正在审查代码……", () => client.post<unknown>("/api/review", body, 120000, abort.signal));
      } else if (mode === "explain") {
        body.code = target?.code || "";
        body.language = language;
        Object.assign(body, requestContext);
        payload = await withProgress("Keryx 正在解释代码……", () => client.post<unknown>("/api/explain", body, 120000, abort.signal));
      } else if (mode === "tests") {
        body.code = target?.code || "";
        body.language = language;
        body.requirement = prompt;
        Object.assign(body, requestContext);
        payload = await withProgress("Keryx 正在生成测试……", () => client.post<unknown>("/api/tests", body, 120000, abort.signal));
      } else if (mode === "docs") {
        body.code = target?.code || "";
        body.language = language;
        Object.assign(body, requestContext);
        payload = await withProgress("Keryx 正在生成文档……", () => client.post<unknown>("/api/docs", body, 120000, abort.signal));
      } else if (mode === "ask") {
        body.question = prompt;
        body.code = diagnosisCode;
        body.language = language;
        Object.assign(body, requestContext);
        const sourceFiles = locatedFiles.length
          ? locatedFiles
          : this.sourceFilesFor("ask", message, editor, workspace);
        await this.runAskStream(client, body, sourceFiles, abort.signal);
        return;
      } else if (mode === "diagnose") {
        body.error = prompt;
        body.code = locatedCode || diagnosisCode;
        body.language = language;
        Object.assign(body, requestContext);
        payload = await withProgress("Keryx 正在诊断错误……", () => client.post<unknown>("/api/diagnose", body, 120000, abort.signal));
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
        contextScope,
        selectionLabel,
        requestPrompt: mode === "rewrite" ? prompt : "",
        sourceFiles: locatedFiles.length
          ? locatedFiles
          : this.sourceFilesFor(mode, message, editor, workspace),
      });
    } catch (error) {
      if (abort.signal.aborted) {
        this.output.appendLine(`[agent-${mode}] cancelled`);
        void this.webview.postMessage({ type: "cancelled", mode });
      } else {
        this.output.appendLine(`[agent-${mode}] ${errorMessage(error)}`);
        this.postError(mode, errorMessage(error));
      }
    } finally {
      if (this.activeAbort === abort) this.activeAbort = undefined;
      hideKeryxBusy();
      this.postBusy(mode, false);
    }
  }

  private async runAskStream(
    client: KeryxClient,
    body: Record<string, unknown>,
    sourceFiles: Array<Record<string, string>>,
    signal: AbortSignal
  ): Promise<void> {
    let receivedResult = false;
    await client.stream(
      "/api/ask/stream",
      body,
      (event, payload) => {
        if (event === "delta") {
          void this.webview.postMessage({
            type: "stream",
            mode: "ask",
            text: String(payload?.text || ""),
          });
        } else if (event === "result") {
          const meta = (payload?.meta || {}) as ApiMeta;
          logMeta(this.output, meta, "agent-ask");
          warnIfFallback(meta);
          receivedResult = true;
          void this.webview.postMessage({
            type: "result",
            mode: "ask",
            data: payload?.data,
            meta,
            sourceFiles,
          });
        } else if (event === "error") {
          throw new Error(String(payload?.message || "流式回答失败。"));
        }
      },
      120000,
      signal
    );
    if (!receivedResult) {
      throw new Error("流式回答没有返回最终结果。");
    }
  }

  private async runCompletionStream(
    client: KeryxClient,
    body: Record<string, unknown>,
    sourceFiles: Array<Record<string, string>>,
    signal: AbortSignal
  ): Promise<void> {
    let receivedResult = false;
    await client.stream(
      "/api/completion/stream",
      body,
      (event, payload) => {
        if (event === "delta" || event === "replace") {
          void this.webview.postMessage({
            type: "stream",
            mode: "complete",
            text: String(payload?.text || ""),
            replace: event === "replace",
          });
        } else if (event === "result") {
          const meta = (payload?.meta || {}) as ApiMeta;
          logMeta(this.output, meta, "agent-complete");
          warnIfFallback(meta);
          receivedResult = true;
          void this.webview.postMessage({
            type: "result",
            mode: "complete",
            data: payload?.data,
            meta,
            sourceFiles,
          });
        } else if (event === "error") {
          throw new Error(String(payload?.message || "流式补全失败。"));
        }
      },
      120000,
      signal
    );
    if (!receivedResult) {
      throw new Error("流式补全没有返回最终结果。");
    }
  }

  private sourceFilesFor(
    mode: string,
    message: Record<string, unknown>,
    editor: CodeSource | undefined,
    workspace: string
  ): Array<Record<string, string>> {
    if (!["diagnose", "review", "explain", "tests", "docs", "ask", "complete"].includes(mode)) return [];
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

  private async openFull(workspace: string, mode: string): Promise<void> {
    const endpoint = getEndpoint().replace(/\/+$/, "");
    const view = ["generate", "review", "explain", "tests", "docs", "diagnose"].includes(mode)
      ? mode
      : "";
    if (!activeWorkbenchPanel) {
      notifyWarning("Keryx：完整工作台面板尚未初始化。");
      return;
    }
    activeWorkbenchPanel.setWorkspace(workspace);
    if (configValue<boolean>("workspaceAutoLoad", true)) {
      const folder = workspaceFolderForPath(workspace) || (!workspace ? preferredWorkspaceFolder() : undefined);
      if (folder && (await loadWorkspaceForFolder(folder, view))) {
        return;
      }
    }
    const hash = view ? `#${view}` : "";
    activeWorkbenchPanel.open(`${endpoint}/workspace/?sidebar=open${hash}`, "Keryx · 工作区");
  }

  private async openVivado(workspace: string): Promise<void> {
    const xpr = await this.findXpr(workspace);
    if (!xpr) {
      notifyWarning("Keryx：当前工作区没有找到 .xpr 工程。");
      this.postError("vivado", "当前工作区没有找到 .xpr 工程。");
      return;
    }
    const url = `${getEndpoint().replace(/\/+$/, "")}/workspace/?vivado=${encodeURIComponent(xpr)}&vivado_run=1&sidebar=open#vivado`;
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
  private pendingRewrite: { payload: QuickRewritePayload; workspace: string } | undefined;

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
    const rewrite = this.pendingRewrite;
    this.pendingRewrite = undefined;
    if (rewrite) this.runRewrite(rewrite.payload, rewrite.workspace);
  }

  rewriteRun(payload: QuickRewritePayload, workspace: string): void {
    if (!this.session) {
      this.pendingRewrite = { payload, workspace };
      void vscode.commands.executeCommand("workbench.view.extension.keryx");
      return;
    }
    this.runRewrite(payload, workspace);
  }

  async rewriteRunWithFallback(payload: QuickRewritePayload, workspace: string): Promise<void> {
    this.rewriteRun(payload, workspace);
    const deadline = Date.now() + 3500;
    while (Date.now() < deadline && !this.session?.isReady()) {
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    if (this.session?.isReady()) return;
    this.pendingRewrite = undefined;
    this.session?.clearPendingRun();
    this.output.appendLine("[quick] sidebar not ready after wait; opening rewrite in editor assistant.");
    activeAssistantPanel?.rewriteRun(payload, workspace);
  }

  private runRewrite(payload: QuickRewritePayload, workspace: string): void {
    this.session?.setWorkspace(workspace);
    this.view?.show(true);
    this.session?.runWhenReady({
      type: "run",
      mode: "rewrite",
      prompt: payload.instruction,
      language: payload.language,
      workspace,
      root: workspace,
      file_path: payload.filePath,
      code: payload.code,
      contextScope: payload.wholeFile ? "file" : "selection",
      selectionLabel: payload.scopeLabel,
      requestPrompt: payload.instruction,
    });
  }

  quickRun(mode: string, prompt: string, workspace: string): void {
    if (!this.session) {
      this.pendingQuick = { mode, prompt, workspace };
      void vscode.commands.executeCommand("workbench.view.extension.keryx");
      return;
    }
    this.runQuick(mode, prompt, workspace);
  }

  async quickRunWithFallback(
    mode: string,
    prompt: string,
    workspace: string
  ): Promise<void> {
    this.quickRun(mode, prompt, workspace);
    const deadline = Date.now() + 3500;
    while (Date.now() < deadline && !this.session?.isReady()) {
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    if (this.session?.isReady()) return;
    this.pendingQuick = undefined;
    this.session?.clearPendingRun();
    this.output.appendLine(
      `[quick] sidebar not ready after wait; opening editor assistant for mode=${mode}.`
    );
    void vscode.window.showWarningMessage(
      uiText(
        "Keryx：助手侧栏未能就绪，已在编辑器中打开 Keryx 助手。",
        "Keryx: the assistant sidebar did not become ready; opened the Keryx assistant in the editor."
      )
    );
    activeAssistantPanel?.quickRun(mode, prompt, workspace);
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
      void notifyWarning(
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

  applyTheme(theme: string): void {
    this.session?.applyTheme(theme);
  }

  applyLanguage(language: string): void {
    this.session?.applyLanguage(language);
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

  applyTheme(theme: string): void {
    this.session?.applyTheme(theme);
  }

  applyLanguage(language: string): void {
    this.session?.applyLanguage(language);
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

  rewriteRun(payload: QuickRewritePayload, workspace: string): void {
    if (!this.panel) {
      this.open([], workspace);
    } else {
      this.panel.reveal(vscode.ViewColumn.Active, false);
      this.session?.setWorkspace(workspace);
    }
    this.session?.runWhenReady({
      type: "run",
      mode: "rewrite",
      prompt: payload.instruction,
      language: payload.language,
      workspace,
      root: workspace,
      file_path: payload.filePath,
      code: payload.code,
      contextScope: payload.wholeFile ? "file" : "selection",
      selectionLabel: payload.scopeLabel,
      requestPrompt: payload.instruction,
    });
  }

  quickRun(mode: string, prompt: string, workspace: string): void {
    if (!this.panel) {
      this.open([], workspace);
    } else {
      this.panel.reveal(vscode.ViewColumn.Active, false);
      this.session?.setWorkspace(workspace);
    }
    if (mode === "ask") {
      this.session?.focusQuick("ask", prompt);
      return;
    }
    if (mode === "rewrite") {
      this.session?.focusQuick("generate", prompt || "按指令改写当前选区：");
      return;
    }
    const runMode =
      mode === "fix"
        ? "diagnose"
        : mode === "test"
          ? "tests"
          : mode === "doc"
            ? "docs"
            : mode;
    const runPrompt = mode === "fix" ? currentDiagnosticText() : prompt;
    if (runMode === "diagnose" && !runPrompt.trim()) {
      void notifyWarning(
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

function resolvedKeryxTheme(): KeryxTheme {
  const setting = vscode.workspace.getConfiguration("keryx").get<string>("uiTheme", "auto");
  if (setting === "light" || setting === "dark") return setting;
  const kind = vscode.window.activeColorTheme.kind;
  return kind === vscode.ColorThemeKind.Light || kind === vscode.ColorThemeKind.HighContrastLight
    ? "light"
    : "dark";
}

function resolvedKeryxLanguage(): "zh" | "en" {
  return vscode.workspace.getConfiguration("keryx").get<string>("uiLanguage", "zh") === "en"
    ? "en"
    : "zh";
}

function withKeryxUiQuery(url: string): string {
  if (!url) return url;
  try {
    const parsed = new URL(url);
    parsed.searchParams.set("keryx_theme", currentKeryxTheme);
    parsed.searchParams.set("keryx_language", currentKeryxLanguage);
    return parsed.toString();
  } catch {
    return url;
  }
}

function broadcastKeryxTheme(): void {
  activeWorkbenchView?.applyTheme(currentKeryxTheme);
  activeAssistantPanel?.applyTheme(currentKeryxTheme);
  activeWorkbenchPanel?.applyTheme(currentKeryxTheme);
  activeSymbolContext?.applyTheme(currentKeryxTheme);
}

function setKeryxThemeFromUi(theme: string): void {
  const normalized: KeryxTheme = theme === "light" ? "light" : "dark";
  currentKeryxTheme = normalized;
  broadcastKeryxTheme();
  void vscode.workspace
    .getConfiguration("keryx")
    .update("uiTheme", normalized, vscode.ConfigurationTarget.Global)
    .then(undefined, () => undefined);
}

function broadcastKeryxLanguage(language = resolvedKeryxLanguage()): void {
  activeWorkbenchView?.applyLanguage(language);
  activeAssistantPanel?.applyLanguage(language);
  activeWorkbenchPanel?.applyLanguage(language);
  activeSymbolContext?.applyLanguage(language);
}

function setKeryxLanguageFromUi(language: string): void {
  const normalized = String(language || "").toLowerCase() === "en" ? "en" : "zh";
  currentKeryxLanguage = normalized;
  broadcastKeryxLanguage(normalized);
  void vscode.workspace
    .getConfiguration("keryx")
    .update("uiLanguage", normalized, vscode.ConfigurationTarget.Global)
    .then(undefined, () => undefined);
}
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

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function showError(error: unknown): void {
  notifyError(`Keryx：${errorMessage(error)}`);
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
    notifyError("Keryx：请先打开一个代码文件。");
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
    notifyError("Keryx：没有可处理的代码，请打开文件或选中一段代码。");
    return undefined;
  }
  if (code.length > 20000) {
    notifyError(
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
  const vivado = meta.context?.vivado;
  if (vivado) {
    output.appendLine(
      `  context: vivado included=${vivado.included ? "yes" : "no"} ` +
        `elapsed=${vivado.elapsed_ms || 0}ms cache=${vivado.report_cache_hit ? "hit" : "miss"} ` +
        `analysis=${vivado.analysis_ms || 0}ms ranking=${vivado.ranking_ms || 0}ms ` +
        `chars=${vivado.used_chars || 0}/${vivado.max_chars || 0}`
    );
  }
  for (const warning of meta.warnings || []) {
    output.appendLine(`  warning: ${warning}`);
  }
}

function warnIfFallback(meta: ApiMeta): void {
  if (meta.fallback) {
    const warning =
      meta.warnings.find((item) => item.includes("失败") || item.includes("未配置")) ||
      "大模型不可用，已切换到离线演示结果。";
    notifyWarning(`Keryx：${warning}`);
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

function shouldIncludeVivadoContext(
  language: string | undefined,
  prompt: string
): boolean {
  if (String(language || "").toLowerCase() === "verilog") return true;
  return /(vivado|verilog|systemverilog|\bxpr\b|\brtl\b|\bfpga\b|\bxdc\b|\bmodule\b|\bport\b|\bsignal\b|\bclock\b|\bproject\b|\btop\b|工程|项目|模块|端口|信号|顶层|约束|时序|时钟|引脚)/i.test(
    prompt || ""
  );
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

async function warmVivadoContext(output: vscode.OutputChannel): Promise<void> {
  if (!configValue<boolean>("vivadoContextWarmOnStartup", true)) return;
  const xprPath = await findVivadoProject();
  if (!xprPath) return;
  const client = new KeryxClient(getEndpoint());
  try {
    const payload = await client.post<VivadoContextData>(
      "/api/vivado/context",
      {
        xpr_path: xprPath,
        query: "工程 模块 端口 信号 时钟 约束 top module port signal clock constraint",
        max_chars: 2500,
      },
      120000
    );
    const retrieval = payload.data.retrieval || {};
    output.appendLine(
      `[vivado-context] warm xpr=${xprPath} used=${payload.data.used_chars} ` +
        `analysis=${retrieval.analysis_ms || 0}ms ranking=${retrieval.ranking_ms || 0}ms`
    );
  } catch (error) {
    output.appendLine(`[vivado-context] warm ${errorMessage(error)}`);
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
  const xprPath = shouldIncludeVivadoContext(language, requirement)
    ? await findVivadoProject()
    : undefined;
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
    notifyWarning(
      "Keryx：模型没有返回代码。请查看输出面板中的说明。"
    );
    return;
  }

  const action = configValue<string>("generatedCodeAction", "openNew");
  if (action === "insertAtCursor" && vscode.window.activeTextEditor) {
    const target = vscode.window.activeTextEditor;
    await insertCode(target, payload.data.code);
    notifyInfo(`Keryx：已插入“${payload.data.title}”。`);
  } else {
    await openNewDocument(payload.data.code, language);
    notifyInfo(`Keryx：已生成“${payload.data.title}”。`);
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
    notifyInfo("Keryx：光标前没有可用的代码。");
    return;
  }

  const client = new KeryxClient(getEndpoint());
  const payload = await withProgress("Keryx 正在补全……", () =>
    client.post<CompleteData>("/api/complete", { code: prefix, language })
  );
  logMeta(output, payload.meta, "complete");
  warnIfFallback(payload.meta);

  if (!payload.data.suggestions.length) {
    notifyInfo("Keryx：当前上下文没有可靠补全。");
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
  const xprPath = shouldIncludeVivadoContext(language, "")
    ? await findVivadoProject()
    : undefined;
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

  notifyInfo(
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
  notifyInfo(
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
  notifyInfo(`Keryx：已生成“${payload.data.title}”。`);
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
    notifyInfo(
      "Keryx：请先选中错误信息或堆栈，再运行“诊断错误信息”。"
    );
    return;
  }
  const error = editor.document.getText(editor.selection);
  const code = editor.document.getText();
  if (code.length > 20000) {
    notifyError("Keryx：当前文件超过 20000 个字符，请换一个更小的文件。");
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
    notifyInfo("Keryx：请先打开包含诊断的文件。");
    return;
  }
  const diagnostics = vscode.languages
    .getDiagnostics(editor.document.uri)
    .filter((diagnostic) => diagnostic.severity <= vscode.DiagnosticSeverity.Warning);
  if (!diagnostics.length) {
    notifyInfo("Keryx：当前文件没有错误或警告。");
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

// Always compute paths against the workspace folder the user explicitly
// selected for this operation. With overlapping workspace folders,
// workspace.asRelativePath can otherwise resolve a file against the inner
// package folder and strip required path prefixes.
function workspaceRelativePathIn(folder: vscode.WorkspaceFolder, uri: vscode.Uri): string {
  return path.relative(folder.uri.fsPath, uri.fsPath).replace(/\\/g, "/");
}

async function chooseWorkspaceFolder(): Promise<vscode.WorkspaceFolder | undefined> {
  const folders = vscode.workspace.workspaceFolders || [];
  if (!folders.length) {
    notifyError("Keryx：请先打开一个项目文件夹。");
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
    workspaceRelativePathIn(folder, left).localeCompare(workspaceRelativePathIn(folder, right))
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
    notifyInfo(
      "Keryx：当前工作区没有找到受支持的源码或依赖清单。"
    );
    return undefined;
  }
  const openPaths = new Set(collectOpenWorkspaceUris(folder).map((uri) => uri.fsPath));
  const items = candidates.map((uri) => {
    const relative = workspaceRelativePathIn(folder, uri);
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
      notifyWarning(
        "Keryx：单个项目会话最多载入 80 个文件，已停止读取剩余文件。"
      );
      break;
    }
    const relative = workspaceRelativePathIn(folder, uri);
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
        notifyWarning(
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

async function openWorkspaceSession(sessionId: string, view = ""): Promise<void> {
  const safeView = ["generate", "review", "explain", "tests", "docs", "diagnose"].includes(view)
    ? view
    : "";
  const viewQuery = safeView ? `&view=${encodeURIComponent(safeView)}` : "";
  const hash = safeView ? `#${safeView}` : "#workspace";
  const url = `${getEndpoint().replace(/\/+$/, "")}/workspace/?workspace=${encodeURIComponent(
    sessionId
  )}&keryx=${Date.now()}${viewQuery}&sidebar=open${hash}`;
  if (!activeWorkbenchPanel) {
    notifyWarning("Keryx：内置工作台面板尚未初始化。");
    return;
  }
  activeWorkbenchPanel.open(url, safeView ? "Keryx · 工作台" : "Keryx · 项目检查");
}

function workspaceFolderForPath(root: string): vscode.WorkspaceFolder | undefined {
  if (!root) return undefined;
  let target = root;
  try {
    target = path.resolve(root);
  } catch {
    // Keep the original value for comparison.
  }
  return (vscode.workspace.workspaceFolders || []).find((folder) => {
    try {
      return path.resolve(folder.uri.fsPath) === target;
    } catch {
      return folder.uri.fsPath === root;
    }
  });
}

function preferredWorkspaceFolder(): vscode.WorkspaceFolder | undefined {
  const active = vscode.window.activeTextEditor?.document.uri;
  if (active) {
    const owner = vscode.workspace.getWorkspaceFolder(active);
    if (owner) return owner;
  }
  return vscode.workspace.workspaceFolders?.[0];
}

async function loadWorkspaceForFolder(
  folder: vscode.WorkspaceFolder,
  view = ""
): Promise<boolean> {
  const output = extensionOutput;
  if (!output) {
    notifyWarning("Keryx：无法载入工作区，输出通道尚未初始化。");
    return false;
  }
  if (activeWorkbenchPanel?.isWorkspaceLoaded(folder.uri.fsPath)) {
    notifyInfo(
      uiText(
        "当前文件夹、文件已载入",
        "The current folder and files are already loaded."
      )
    );
    activeWorkbenchPanel.reveal();
    return true;
  }
  try {
    const uris = await findWorkspaceUris(folder, 200);
    if (!uris.length) {
      notifyWarning("Keryx：当前工作区没有找到受支持的源码或依赖清单。");
      return false;
    }
    const prepared = await withProgress(
      uiText("Keryx 正在读取项目文件……", "Keryx is reading project files..."),
      () => readWorkspacePayload(folder, uris, output)
    );
    if (!prepared.files.length) {
      notifyWarning("Keryx：没有读取到可用的项目文件。");
      return false;
    }
    const client = new KeryxClient(getEndpoint());
    const response = await withProgress(
      uiText("Keryx 正在载入工作区……", "Keryx is loading the workspace..."),
      () => client.post<WorkspaceReviewData>("/api/workspace/load", {
        files: prepared.files,
        workspace_name: folder.name,
        workspace_path: folder.uri.fsPath,
      })
    );
    logMeta(output, response.meta, "workspace-load");
    warnIfFallback(response.meta);
    const sessionId = response.data.session_id;
    if (!sessionId) throw new Error("工作区会话缺少 session_id。");
    activeWorkbenchPanel?.setWorkspace(folder.uri.fsPath);
    activeWorkbenchPanel?.markWorkspaceLoaded(folder.uri.fsPath, sessionId);
    await openWorkspaceSession(sessionId, view);
    output.appendLine(
      `[workspace-load] root=${folder.uri.fsPath} files=${prepared.files.length} session=${sessionId}`
    );
    return true;
  } catch (error) {
    output.appendLine(`[workspace-load] failed: ${errorMessage(error)}`);
    notifyError(`Keryx：载入工作区失败：${errorMessage(error)}`);
    return false;
  }
}

async function chooseWorkspaceAndLoad(): Promise<void> {
  const folders = vscode.workspace.workspaceFolders || [];
  if (!folders.length) {
    notifyError("Keryx：请先在 VS Code 中打开一个项目文件夹。");
    return;
  }
  // Explicit selection always shows the picker, even when there is only one
  // workspace folder, so the user can see and confirm what will be loaded.
  const folder = await vscode.window.showWorkspaceFolderPick({
    placeHolder: uiText(
      "Keryx：选择要载入的工作区",
      "Keryx: Choose a workspace to load"
    ),
  });
  if (!folder) return;
  await loadWorkspaceForFolder(folder);
}

async function loadCurrentWorkspaceFromPanel(): Promise<void> {
  const stored = activeWorkbenchPanel?.selectedWorkspace() || "";
  const folder = workspaceFolderForPath(stored) || preferredWorkspaceFolder();
  if (!folder) {
    notifyError("Keryx：请先在 VS Code 中打开一个项目文件夹。");
    return;
  }
  await loadWorkspaceForFolder(folder);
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
      notifyInfo(
        "Keryx：当前没有打开受支持的代码文件。请打开文件或改用“选择文件”。"
      );
      return;
    }
  } else {
    uris = await findWorkspaceUris(folder, 200);
    if (!uris.length) {
      notifyInfo(
        "Keryx：当前工作区没有找到受支持的源码或依赖清单。"
      );
      return;
    }
    if (uris.length > 80) {
      notifyWarning(
        "Keryx：工作区超过 80 个候选文件，将只检查前 80 个。可改用“选择文件”分批检查。"
      );
      uris = uris.slice(0, 80);
    }
  }
  if (!uris || !uris.length) return;
  if (uris.length > 80) {
    notifyError("Keryx：一次最多检查 80 个文件，请减少选择数量。");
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
    notifyWarning("Keryx：没有可检查的文件。");
    return;
  }

  const response = await withProgress("Keryx 正在检查跨文件问题……", () =>
    client.post<WorkspaceReviewData>("/api/workspace/review", {
      files: payload.files,
      workspace_name: folder.name,
      workspace_path: folder.uri.fsPath,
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
  const openBrowser = configValue<boolean>("workspaceOpenBrowser", true);
  if (sessionId && openBrowser) {
    activeWorkbenchPanel?.markWorkspaceLoaded(folder.uri.fsPath, sessionId);
    await openWorkspaceSession(sessionId);
    await notifyInfo(
      uiText(`${message} 已尝试在工作台打开项目结果。`, `${message} The project result was opened in the workbench.`)
    );
  } else if (sessionId) {
    const openLabel = uiText("打开工作台", "Open workbench");
    const action = await notifyInfo(
      uiText(`${message} 项目结果已生成。`, `${message} Project result generated.`),
      openLabel
    );
    if (action === openLabel) {
      activeWorkbenchPanel?.markWorkspaceLoaded(folder.uri.fsPath, sessionId);
      await openWorkspaceSession(sessionId);
    }
  } else {
    await notifyInfo(message);
  }
}

function formatStatus(statusBar: vscode.StatusBarItem, text: string, tooltip: string): void {
  statusBar.text = text;
  statusBar.tooltip = tooltip;
}

function busyAction(mode: string): string {
  switch (mode) {
    case "complete":
      return uiText("正在补全…", "Completing…");
    case "generate":
      return uiText("正在生成代码…", "Generating code…");
    case "rewrite":
      return uiText("正在改写代码…", "Rewriting code…");
    case "review":
      return uiText("正在审查代码…", "Reviewing code…");
    case "explain":
      return uiText("正在解释代码…", "Explaining code…");
    case "tests":
      return uiText("正在生成测试…", "Generating tests…");
    case "docs":
      return uiText("正在生成文档…", "Generating docs…");
    case "ask":
      return uiText("正在回答…", "Answering…");
    case "diagnose":
      return uiText("正在诊断错误…", "Diagnosing…");
    default:
      return uiText("正在执行…", "Working…");
  }
}

function showKeryxBusy(mode: string): void {
  if (!activeKeryxBusyStatusBar) return;
  activeKeryxBusyStatusBar.text = `$(sync~spin) Keryx: ${busyAction(mode)}`;
  activeKeryxBusyStatusBar.tooltip = uiText(
    "Keryx 正在执行当前操作；完成后会自动恢复。",
    "Keryx is running the current operation; it will clear when finished."
  );
  activeKeryxBusyStatusBar.show();
}

function hideKeryxBusy(): void {
  activeKeryxBusyStatusBar?.hide();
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

async function runShowProvider(
  output: vscode.OutputChannel,
  statusBar?: vscode.StatusBarItem
): Promise<void> {
  const client = new KeryxClient(getEndpoint());
  const payload = await client.get<HealthData>("/api/health", 8000);
  const provider = payload.data.provider === "llm" ? "LLM 已连接" : "离线演示";
  const fim = payload.data.fim;
  const fimMessage = fim?.enabled
    ? `FIM ${fim.model} · ${fim.available ? "可用" : "未就绪"}`
    : "FIM 关闭";
  const message = `${payload.data.name} ${payload.data.version} · ${provider} · ${payload.data.model}\n${fimMessage}\n${payload.data.note}`;
  output.appendLine(`[provider] ${message}`);
  if (statusBar) {
    const fimNote = fim?.enabled
      ? `\nFIM=${fim.model || ""} ${fim.available ? uiText("可用", "available") : uiText("未就绪", "not ready")}`
      : `\nFIM=${uiText("关闭", "off")}`;
    formatStatus(
      statusBar,
      `$(code) Keryx: ${payload.data.provider === "llm" ? "LLM" : uiText("离线", "offline")}`,
      `${payload.data.note}\nmodel=${payload.data.model}${fimNote}`
    );
  }
  notifyInfo(message);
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
  const url = `${endpoint}/workspace/?vivado=${encodeURIComponent(xpr.fsPath)}${flags}&sidebar=open#vivado`;
  output.appendLine(`[vivado] ${xpr.fsPath} mode=${mode}`);
  if (!activeWorkbenchPanel) {
    notifyWarning("Keryx：内置工作台面板尚未初始化。");
    return;
  }
  activeWorkbenchPanel.open(url, mode === "reports" ? "Keryx · Vivado 报告" : "Keryx · Vivado 检查");
  notifyInfo(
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
      activeWorkbenchPanel.open(`${endpoint}/workspace/?sidebar=open`, "Keryx");
    } else {
      notifyWarning("Keryx：无法打开内置工作台视图。");
      return;
    }
  }
  output.appendLine(`[workbench] sidebar ${endpoint}/workspace/`);
}

async function runOpenWorkbenchPanel(output: vscode.OutputChannel): Promise<void> {
  const endpoint = getEndpoint().replace(/\/+$/, "");
  if (!activeWorkbenchPanel) {
    notifyWarning("Keryx：内置工作台面板尚未初始化。");
    return;
  }
  if (configValue<boolean>("workspaceAutoLoad", true)) {
    const folder = preferredWorkspaceFolder();
    if (folder && (await loadWorkspaceForFolder(folder))) {
      output.appendLine(`[workbench] editor auto-loaded ${folder.uri.fsPath}`);
      return;
    }
  }
  activeWorkbenchPanel.open(`${endpoint}/workspace/?sidebar=open`, "Keryx");
  output.appendLine(`[workbench] editor ${endpoint}/workspace/`);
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
    notifyError(`Keryx：目标文件已存在：${renamed}`);
    return;
  }
  const edit = new vscode.WorkspaceEdit();
  edit.renameFile(document.uri, target);
  const applied = await vscode.workspace.applyEdit(edit);
  if (!applied) {
    notifyError("Keryx：重命名失败，请手动修改文件名。");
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
    const choice = await notifyWarning(message, { modal: false }, ...choices);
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
  await vscode.window.withProgress(
    {
      location: vscode.ProgressLocation.Notification,
      title: uiText("Keryx：正在索引工作区…", "Keryx: indexing workspace…"),
      cancellable: false,
    },
    async (progress) => {
      const uris = await vscode.workspace.findFiles(INDEX_GLOB, INDEX_EXCLUDE, MAX_INDEX_FILES);
      const buckets = new Map<string, { files: Array<{ path: string; content: string; language: string }>; total: number }>();
      for (const [index, uri] of uris.entries()) {
        progress.report({ message: `${index + 1}/${uris.length}` });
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
        progress.report({ message: root });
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
  );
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
      const choice = await notifyWarning(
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
  extensionOutput = output;
  currentKeryxTheme = resolvedKeryxTheme();
  currentKeryxLanguage = resolvedKeryxLanguage();
  apiTokenReady = Promise.resolve(context.secrets.get("keryx.apiToken"))
    .then((value) => {
      apiToken = String(value || "").trim();
    })
    .catch(() => {
      apiToken = "";
    });
  context.subscriptions.push(
    vscode.commands.registerCommand("keryx.setApiToken", async () => {
      await apiTokenReady;
      const value = await vscode.window.showInputBox({
        prompt: uiText(
          "输入 Keryx API Token（保存到 VS Code SecretStorage，不写入设置；留空=清除）",
          "Enter the Keryx API token (stored in VS Code SecretStorage, not settings; empty=clear)"
        ),
        password: true,
        ignoreFocusOut: true,
      });
      if (value === undefined) return;
      const token = value.trim();
      if (!token) {
        await context.secrets.delete("keryx.apiToken");
        apiToken = "";
        notifyInfo(uiText("已清除 Keryx API Token。", "Keryx API token cleared."));
        return;
      }
      await context.secrets.store("keryx.apiToken", token);
      apiToken = token;
      notifyInfo(uiText("已保存 Keryx API Token。", "Keryx API token saved."));
    })
  );
  context.subscriptions.push(
    vscode.commands.registerCommand("keryx.selfTestSetApiToken", async (token: unknown) => {
      await apiTokenReady;
      const value = String(token || "").trim();
      if (value) await context.secrets.store("keryx.apiToken", value);
      else await context.secrets.delete("keryx.apiToken");
      apiToken = value;
      return apiToken;
    })
  );
  activeWorkbenchPanel = new KeryxWorkbenchPanel();
  activeAssistantPanel = new KeryxAssistantPanel(context.extensionUri, output);
  activeWorkbenchView = new KeryxAgentViewProvider(context.extensionUri, output);
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider(
      "keryx.workbench",
      activeWorkbenchView,
      { webviewOptions: { retainContextWhenHidden: true } }
    )
  );
  const statusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
  statusBar.command = "keryx.showProvider";
  statusBar.show();
  activeKeryxBusyStatusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 101);
  activeKeryxBusyStatusBar.hide();
  context.subscriptions.push(activeKeryxBusyStatusBar);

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
  register("keryx.vivadoReview", (target) =>
    runVivadoReview(output, target instanceof vscode.Uri ? target : undefined, "check")
  );
  register("keryx.vivadoReports", (target) =>
    runVivadoReview(output, target instanceof vscode.Uri ? target : undefined, "reports")
  );
  register("keryx.openWorkbench", () => runOpenWorkbench(output));
  register("keryx.openWorkbenchPanel", () => runOpenWorkbenchPanel(output));
  register("keryx.openAssistantPanel", async () => {
    const workspace = activeWorkbenchView?.currentWorkspacePath()
      || vscode.workspace.workspaceFolders?.[0]?.uri.fsPath
      || "";
    activeAssistantPanel?.open([], workspace);
  });
  register("keryx.showProvider", () => runShowProvider(output, statusBar));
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
      notifyInfo("Keryx：还没有捕获到终端错误。可先在终端运行会失败的命令。");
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
      notifyInfo("Keryx：请先打开一个文件。");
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
  activeSymbolContext = new SymbolContextController({
    extensionUri: context.extensionUri,
    output,
    context,
    api: symbolApi,
    theme: () => currentKeryxTheme,
  });
  context.subscriptions.push(activeSymbolContext);
  context.subscriptions.push(
    vscode.workspace.onDidChangeConfiguration((event) => {
      if (event.affectsConfiguration("keryx.uiTheme")) {
        currentKeryxTheme = resolvedKeryxTheme();
        broadcastKeryxTheme();
      }
      if (event.affectsConfiguration("keryx.uiLanguage")) {
        currentKeryxLanguage = resolvedKeryxLanguage();
        broadcastKeryxLanguage(currentKeryxLanguage);
      }
    }),
    vscode.window.onDidChangeActiveColorTheme(() => {
      const setting = vscode.workspace.getConfiguration("keryx").get<string>("uiTheme", "auto");
      if (setting !== "auto") return;
      currentKeryxTheme = resolvedKeryxTheme();
      broadcastKeryxTheme();
    })
  );
  void indexWorkspace(output);
  void warmVivadoContext(output);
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
        await activeWorkbenchView?.quickRunWithFallback(mode, prompt, workspace);
      },
      openRewrite: async (payload) => {
        const uri = vscode.Uri.file(payload.filePath);
        const workspace =
          vscode.workspace.getWorkspaceFolder(uri)?.uri.fsPath ||
          activeWorkbenchView?.currentWorkspacePath() ||
          "";
        await vscode.commands.executeCommand("workbench.view.extension.keryx");
        if (activeWorkbenchView) {
          await activeWorkbenchView.rewriteRunWithFallback(payload, workspace);
        } else {
          activeAssistantPanel?.rewriteRun(payload, workspace);
        }
      },
    })
  );
  context.subscriptions.push(
    vscode.commands.registerCommand(
      "keryx.selfTestAskStream",
      async (question: unknown) => {
        const client = new KeryxClient(getEndpoint());
        const deltas: string[] = [];
        let finalData: any;
        let finalMeta: any;
        await client.stream(
          "/api/ask/stream",
          {
            question: String(question || "用一个词回答：ok"),
            language: "python",
            code: "",
          },
          (event, payload) => {
            if (event === "delta") deltas.push(String(payload?.text || ""));
            else if (event === "result") {
              finalData = payload?.data;
              finalMeta = payload?.meta;
            } else if (event === "error") {
              throw new Error(String(payload?.message || "stream error"));
            }
          }
        );
        return JSON.stringify({
          deltas: deltas.length,
          answer: String(finalData?.answer || ""),
          provider: String(finalMeta?.provider || ""),
          model: String(finalMeta?.model || ""),
          warnings: Array.isArray(finalMeta?.warnings) ? finalMeta.warnings : [],
        });
      }
    )
  );
  registerTerminalCapture(context, output);
  output.appendLine("Keryx extension activated.");
}

export function deactivate(): void {
  // Resources are registered through context.subscriptions.
}
