import * as fs from "node:fs";
import * as path from "node:path";
import * as vscode from "vscode";

interface ApiMeta {
  provider: string;
  model: string;
  elapsed_ms: number;
  warnings: string[];
  fallback: boolean;
  requested_provider?: string;
}

interface ApiResult {
  data: any;
  meta: ApiMeta;
}

export interface SymbolApi {
  post(
    path: string,
    body: unknown,
    timeoutMs?: number,
    signal?: AbortSignal
  ): Promise<ApiResult>;
}

interface SymbolInfo {
  name: string;
  kind: string;
  path?: string;
  signature?: string;
  doc?: string;
  type?: string;
  code?: string;
  start_line: number;
  start_column?: number;
  end_line: number;
  end_column?: number;
  resolution?: string;
  is_definition?: boolean;
}

interface SymbolRef {
  name: string;
  kind: string;
  path: string;
  signature?: string;
  start_line: number;
  end_line: number;
  start_column?: number;
  end_column?: number;
}

interface DiagnosticIssue {
  severity: string;
  line: number;
  category?: string;
  title: string;
  message?: string;
  suggestion?: string;
  source?: string;
}

interface FileDiagnostic {
  severity: string;
  line: number;
  column: number;
  message: string;
  source: string;
  code: string;
}

interface SymbolContextData {
  found: boolean;
  path: string;
  language: string;
  language_label?: string;
  cursor: { line: number; column: number };
  word: string;
  word_range: {
    start_line: number;
    start_column: number;
    end_line: number;
    end_column: number;
  } | null;
  symbol: SymbolInfo | null;
  candidates: SymbolRef[];
  enclosing: SymbolInfo | null;
  callers: SymbolRef[];
  callees: SymbolRef[];
  callers_total: number;
  callees_total: number;
  imports: string[];
  related_files: string[];
  file_diagnostics?: FileDiagnostic[];
  relations_trusted?: boolean;
  diagnostics: {
    issues: DiagnosticIssue[];
    summary?: string;
    sources?: string[];
    tools?: Record<string, boolean>;
    file_issue_count?: number;
    focus_line?: number;
    notes?: string;
  } | null;
  context: {
    blocks: Array<{
      path: string;
      symbol: string;
      kind?: string;
      start_line: number;
      end_line: number;
      code?: string;
    }>;
    text?: string;
    chars?: number;
    indexed?: boolean;
  } | null;
  ai: {
    summary?: string;
    risks?: Array<{ severity: string; title: string; detail?: string }>;
    suggestions?: string[];
    test_ideas?: string[];
    model?: string;
  } | null;
  notes: string[];
}

interface SymbolTarget {
  uri: vscode.Uri;
  line: number;
  column: number;
  version?: number;
  symbol?: string;
}

interface SymbolTargetArgs {
  path?: unknown;
  line?: unknown;
  column?: unknown;
  symbol?: unknown;
}

interface SymbolOutlineItem {
  name: string;
  kind: string;
  path?: string;
  signature?: string;
  start_line: number;
  start_column?: number;
  end_line: number;
  end_column?: number;
}

interface SymbolOutlineData {
  path: string;
  language: string;
  language_label?: string;
  items: SymbolOutlineItem[];
  parser?: string;
  notes?: string[];
}

interface SymbolContextDeps {
  extensionUri: vscode.Uri;
  output: vscode.OutputChannel;
  context: vscode.ExtensionContext;
  api: SymbolApi;
  theme: () => "dark" | "light";
}

interface WebMessage {
  type?: string;
  value?: unknown;
  path?: unknown;
  line?: unknown;
  column?: unknown;
  ai?: unknown;
  meta?: unknown;
}

const SYMBOL_LANGUAGE_IDS = [
  "python",
  "javascript",
  "javascriptreact",
  "typescript",
  "typescriptreact",
  "java",
  "c",
  "cpp",
];
const SUPPORTED_LANGUAGE_IDS = new Set(SYMBOL_LANGUAGE_IDS);
const MAX_HOVER_CHARS = 200_000;
const MAX_PANEL_CHARS = 500_000;
const HOVER_CACHE_LIMIT = 80;

const KIND_LABELS: Record<string, string> = {
  function: "函数",
  method: "方法",
  class: "类",
  interface: "接口",
  type: "类型",
  enum: "枚举",
  variable: "变量",
  parameter: "参数",
  field: "字段",
  reference: "引用",
};

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function workspaceRootFor(uri: vscode.Uri): string {
  const folder = vscode.workspace.getWorkspaceFolder(uri);
  if (folder) return folder.uri.fsPath;
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath || "";
}

function isWordCharacter(character: string): boolean {
  return /[\p{L}\p{N}_$]/u.test(character);
}

function wordRangeAt(
  document: vscode.TextDocument,
  position: vscode.Position
): vscode.Range | undefined {
  const line = document.lineAt(position.line).text;
  let character = Math.max(0, Math.min(position.character, line.length));
  if (
    !isWordCharacter(line.charAt(character)) &&
    character > 0 &&
    isWordCharacter(line.charAt(character - 1))
  ) {
    character -= 1;
  }
  if (!isWordCharacter(line.charAt(character))) return undefined;
  let start = character;
  while (start > 0 && isWordCharacter(line.charAt(start - 1))) start -= 1;
  let end = character + 1;
  while (end < line.length && isWordCharacter(line.charAt(end))) end += 1;
  return new vscode.Range(position.line, start, position.line, end);
}

function relativePathFor(uri: vscode.Uri): string {
  return vscode.workspace.asRelativePath(uri, false).replace(/\\/g, "/");
}

function targetFromPosition(
  document: vscode.TextDocument,
  position: vscode.Position
): SymbolTarget | undefined {
  const range = wordRangeAt(document, position);
  if (!range) return undefined;
  return {
    uri: document.uri,
    line: range.start.line,
    column: range.start.character,
    version: document.version,
  };
}

function sameTarget(left: SymbolTarget | undefined, right: SymbolTarget): boolean {
  return Boolean(
    left &&
      left.uri.toString() === right.uri.toString() &&
      left.line === right.line &&
      left.column === right.column &&
      left.version === right.version &&
      (left.symbol || "") === (right.symbol || "")
  );
}

function codeFence(language: string): string {
  switch (language) {
    case "python":
      return "python";
    case "javascript":
      return "javascript";
    case "typescript":
      return "typescript";
    case "java":
      return "java";
    case "cpp":
    case "c":
      return "cpp";
    default:
      return "";
  }
}

function kindLabel(kind: string): string {
  return KIND_LABELS[kind] || kind || "符号";
}

class SymbolCodeLensProvider implements vscode.CodeLensProvider, vscode.Disposable {
  private readonly emitter = new vscode.EventEmitter<void>();
  readonly onDidChangeCodeLenses = this.emitter.event;
  private readonly cache = new Map<string, { version: number; lenses: vscode.CodeLens[] }>();
  private readonly timers = new Map<string, NodeJS.Timeout>();
  private readonly inflight = new Map<string, AbortController>();
  private readonly disposables: vscode.Disposable[] = [];

  constructor(
    private readonly api: SymbolApi,
    private readonly output: vscode.OutputChannel
  ) {
    this.disposables.push(
      vscode.workspace.onDidCloseTextDocument((document) => {
        const key = document.uri.toString();
        this.clearKey(key);
      })
    );
  }

  dispose(): void {
    for (const timer of this.timers.values()) clearTimeout(timer);
    this.timers.clear();
    for (const controller of this.inflight.values()) controller.abort();
    this.inflight.clear();
    this.emitter.dispose();
    for (const disposable of this.disposables.splice(0)) disposable.dispose();
  }

  refresh(): void {
    this.emitter.fire();
  }

  private clearKey(key: string): void {
    const timer = this.timers.get(key);
    if (timer) clearTimeout(timer);
    this.timers.delete(key);
    this.inflight.get(key)?.abort();
    this.inflight.delete(key);
    this.cache.delete(key);
  }

  provideCodeLenses(document: vscode.TextDocument): vscode.CodeLens[] {
    if (!vscode.workspace.getConfiguration("keryx").get<boolean>("symbolCodeLens", false)) return [];
    if (document.uri.scheme !== "file") return [];
    if (!SUPPORTED_LANGUAGE_IDS.has(document.languageId)) return [];
    if (document.getText().length > MAX_PANEL_CHARS) return [];
    const key = document.uri.toString();
    const cached = this.cache.get(key);
    if (cached && cached.version === document.version) return cached.lenses;
    this.schedule(document, key);
    return [];
  }

  private schedule(document: vscode.TextDocument, key: string): void {
    const timerKey = document.uri.toString();
    const previous = this.timers.get(timerKey);
    if (previous) clearTimeout(previous);
    this.inflight.get(timerKey)?.abort();
    const timer = setTimeout(() => {
      this.timers.delete(timerKey);
      void this.load(document, key, timerKey);
    }, 600);
    this.timers.set(timerKey, timer);
  }

  private async load(document: vscode.TextDocument, key: string, timerKey: string): Promise<void> {
    const version = document.version;
    const controller = new AbortController();
    this.inflight.set(timerKey, controller);
    try {
      const body = {
        path: relativePathFor(document.uri),
        content: document.getText(),
        language: document.languageId,
        root: workspaceRootFor(document.uri),
        top_level: true,
      };
      const payload = await this.api.post("/api/symbol/outline", body, 10_000, controller.signal);
      if (controller.signal.aborted) return;
      if (document.version !== version) {
        this.schedule(document, key);
        return;
      }
      const data = payload.data as SymbolOutlineData;
      const lenses = (data.items || []).map((item) => {
        const line = Math.max(0, (item.start_line || 1) - 1);
        const column = Math.max(0, (item.start_column || 1) - 1);
        return new vscode.CodeLens(new vscode.Range(line, column, line, column), {
          title: "Keryx 上下文",
          command: "keryx.openSymbolInsight",
          arguments: [
            {
              path: document.uri.fsPath,
              line: item.start_line,
              column: item.start_column || 1,
              symbol: item.name,
            },
          ],
        });
      });
      this.cache.set(key, { version, lenses });
      this.emitter.fire();
    } catch (error) {
      if (!controller.signal.aborted) {
        this.output.appendLine(`[symbol-outline] ${errorMessage(error)}`);
      }
    } finally {
      if (this.inflight.get(timerKey) === controller) this.inflight.delete(timerKey);
    }
  }
}

export class SymbolContextController implements vscode.Disposable {
  private readonly disposables: vscode.Disposable[] = [];
  private readonly hoverCache = new Map<string, SymbolContextData>();
  private panel: vscode.WebviewPanel | undefined;
  private panelReady = false;
  private target: SymbolTarget | undefined;
  private lastInsight: SymbolContextData | undefined;
  private lastRoot = "";
  private requestSeq = 0;
  private requestAbort: AbortController | undefined;
  private aiSeq = 0;
  private aiAbort: AbortController | undefined;
  private follow = true;
  private followTimer: NodeJS.Timeout | undefined;

  constructor(private readonly deps: SymbolContextDeps) {
    this.follow = deps.context.globalState.get<boolean>("keryx.symbolFollow", true);
    this.registerCommand();
    this.registerHover();
    this.registerFollow();
    this.registerCodeLens();
    this.disposables.push(
      vscode.window.onDidChangeActiveColorTheme(() => {
        this.postToPanel({ type: "theme", value: this.currentTheme() });
      }),
      vscode.workspace.onDidChangeConfiguration((event) => {
        if (!event.affectsConfiguration("keryx.uiLanguage")) return;
        if (this.panel) this.panel.title = this.panelTitle();
        this.postToPanel({ type: "language", value: this.currentLanguage() });
      })
    );
  }

  dispose(): void {
    if (this.followTimer) clearTimeout(this.followTimer);
    this.requestAbort?.abort();
    this.aiAbort?.abort();
    this.panel?.dispose();
    this.panel = undefined;
    for (const disposable of this.disposables.splice(0)) disposable.dispose();
  }

  private registerCommand(): void {
    this.disposables.push(
      vscode.commands.registerCommand("keryx.openSymbolInsight", async (...args: unknown[]) => {
        const argument = (args[0] || undefined) as SymbolTargetArgs | undefined;
        try {
          await this.openFromCommand(argument);
        } catch (error) {
          this.deps.output.appendLine(`[symbol-command] ${errorMessage(error)}`);
          void vscode.window.showErrorMessage(`Keryx：无法打开光标上下文：${errorMessage(error)}`);
        }
      })
    );
  }

  private registerHover(): void {
    const selector = SYMBOL_LANGUAGE_IDS.map((language) => ({ scheme: "file", language }));
    this.disposables.push(
      vscode.languages.registerHoverProvider(selector, {
        provideHover: (document, position, token) =>
          this.provideHover(document, position, token),
      })
    );
  }

  private registerCodeLens(): void {
    const provider = new SymbolCodeLensProvider(this.deps.api, this.deps.output);
    this.disposables.push(provider);
    this.disposables.push(
      vscode.languages.registerCodeLensProvider(
        SYMBOL_LANGUAGE_IDS.map((language) => ({ scheme: "file", language })),
        provider
      )
    );
    this.disposables.push(
      vscode.workspace.onDidChangeConfiguration((event) => {
        if (event.affectsConfiguration("keryx.symbolCodeLens")) provider.refresh();
      })
    );
  }

  private registerFollow(): void {
    this.disposables.push(
      vscode.window.onDidChangeTextEditorSelection((event) => {
        this.scheduleFollow(event.textEditor);
      })
    );
  }

  private currentLanguage(): "zh" | "en" {
    return vscode.workspace.getConfiguration("keryx").get<string>("uiLanguage", "zh") === "en"
      ? "en"
      : "zh";
  }

  private panelTitle(): string {
    return this.currentLanguage() === "en" ? "Keryx Symbol Context" : "Keryx 光标上下文";
  }

  private currentTheme(): "dark" | "light" {
    return this.deps.theme();
  }

  applyTheme(theme: string): void {
    this.postToPanel({ type: "theme", value: theme === "light" ? "light" : "dark" });
  }

  applyLanguage(language: string): void {
    const value = language === "en" ? "en" : "zh";
    this.postToPanel({ type: "language", value });
    if (this.panel) this.panel.title = this.panelTitle();
  }

  private postToPanel(message: Record<string, unknown>): void {
    if (this.panel) void this.panel.webview.postMessage(message);
  }

  private async openFromCommand(argument?: SymbolTargetArgs): Promise<void> {
    let target: SymbolTarget | undefined;
    if (argument && typeof argument.path === "string") {
      const line = Math.max(1, Number(argument.line || 1));
      const column = Math.max(1, Number(argument.column || 1));
      try {
        const document = await vscode.workspace.openTextDocument(vscode.Uri.file(argument.path));
        const position = new vscode.Position(line - 1, Math.max(0, column - 1));
        const requestedSymbol =
          typeof argument.symbol === "string" ? argument.symbol.trim() : "";
        target = requestedSymbol
          ? {
              uri: document.uri,
              line: position.line,
              column: position.character,
              version: document.version,
              symbol: requestedSymbol,
            }
          : targetFromPosition(document, position) || {
              uri: document.uri,
              line: position.line,
              column: position.character,
              version: document.version,
            };
      } catch (error) {
        void vscode.window.showWarningMessage(`Keryx：无法打开目标文件：${errorMessage(error)}`);
        return;
      }
    } else {
      const editor = vscode.window.activeTextEditor;
      if (!editor) {
        void vscode.window.showInformationMessage("Keryx：请先把光标放到一个符号上。");
        return;
      }
      if (!SUPPORTED_LANGUAGE_IDS.has(editor.document.languageId)) {
        void vscode.window.showInformationMessage(
          "Keryx：当前文件类型暂不支持光标上下文（支持 Python、JavaScript/TypeScript、Java、C/C++）。"
        );
        return;
      }
      target = targetFromPosition(editor.document, editor.selection.active);
      if (!target) {
        void vscode.window.showInformationMessage("Keryx：当前光标下没有可分析的符号。");
        return;
      }
    }
    if (!target) return;
    await this.openTarget(target);
  }

  private async openTarget(target: SymbolTarget): Promise<void> {
    this.target = target;
    this.lastRoot = workspaceRootFor(target.uri);
    if (!this.panel) {
      const media = vscode.Uri.joinPath(this.deps.extensionUri, "media");
      this.panel = vscode.window.createWebviewPanel(
        "keryx.symbolContext",
        this.panelTitle(),
        vscode.ViewColumn.Beside,
        {
          enableScripts: true,
          retainContextWhenHidden: true,
          localResourceRoots: [media],
        }
      );
      this.panel.iconPath = vscode.Uri.joinPath(media, "keryx-assistant.png");
      this.panel.webview.html = this.renderHtml();
      this.panel.reveal(vscode.ViewColumn.Beside, true);
      this.panel.webview.onDidReceiveMessage((message: WebMessage) => {
        void this.handleMessage(message);
      });
      this.panel.onDidDispose(
        () => {
          if (this.followTimer) clearTimeout(this.followTimer);
          this.followTimer = undefined;
          this.requestAbort?.abort();
          this.aiAbort?.abort();
          this.panel = undefined;
          this.panelReady = false;
        },
        undefined,
        []
      );
      this.panelReady = false;
      return;
    }
    this.panel.reveal(vscode.ViewColumn.Beside, true);
    if (this.panelReady) await this.refreshDeterministic();
  }

  private renderHtml(): string {
    if (!this.panel) return "";
    const media = vscode.Uri.joinPath(this.deps.extensionUri, "media");
    const nonce = Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
    const agentCss = this.panel.webview
      .asWebviewUri(vscode.Uri.joinPath(media, "agent.css"))
      .toString();
    const symbolCss = this.panel.webview
      .asWebviewUri(vscode.Uri.joinPath(media, "symbol.css"))
      .toString();
    const js = this.panel.webview
      .asWebviewUri(vscode.Uri.joinPath(media, "symbol.js"))
      .toString();
    const assistantIcon = this.panel.webview
      .asWebviewUri(vscode.Uri.joinPath(media, "keryx-assistant.png"))
      .toString();
    const template = fs.readFileSync(path.join(media.fsPath, "symbol.html"), "utf8");
    return template
      .replace(/{{csp}}/g, this.panel.webview.cspSource)
      .replace(/{{nonce}}/g, nonce)
      .replace(/{{agentCss}}/g, agentCss)
      .replace(/{{symbolCss}}/g, symbolCss)
      .replace(/{{js}}/g, js)
      .replace(/{{assistantIcon}}/g, assistantIcon);
  }

  private async handleMessage(message: WebMessage): Promise<void> {
    const type = String(message.type || "");
    if (type === "ready") {
      this.panelReady = true;
      this.postToPanel({
        type: "init",
        theme: this.currentTheme(),
        follow: this.follow,
        language: this.currentLanguage(),
      });
      if (this.target) await this.refreshDeterministic();
      return;
    }
    if (type === "follow") {
      this.follow = Boolean(message.value);
      await this.deps.context.globalState.update("keryx.symbolFollow", this.follow);
      this.postToPanel({ type: "follow", value: this.follow });
      return;
    }
    if (type === "refresh") {
      await this.refreshDeterministic();
      return;
    }
    if (type === "ai") {
      await this.loadAI();
      return;
    }
    if (type === "cancel-ai") {
      this.aiAbort?.abort();
      this.aiAbort = undefined;
      this.aiSeq += 1;
      this.postToPanel({ type: "ai-cancelled" });
      return;
    }
    if (type === "locate") {
      await this.locate(message);
      return;
    }
    if (type === "close") {
      this.panel?.dispose();
      return;
    }
    if (type === "openBeside") {
      this.panel?.reveal(vscode.ViewColumn.Beside, true);
      return;
    }
    if (type === "openAssistant") {
      await vscode.commands.executeCommand("keryx.openAssistantPanel");
      return;
    }
    if (type === "generateTests") {
      await this.generateTestsForCurrentSymbol();
    }
    if (type === "diagnoseFile") {
      await this.diagnoseCurrentFile();
    }
  }

  private async refreshDeterministic(): Promise<void> {
    const target = this.target;
    if (!target) return;
    if (this.aiAbort) {
      this.aiAbort.abort();
      this.aiAbort = undefined;
    }
    this.aiSeq += 1;
    const sequence = ++this.requestSeq;
    this.requestAbort?.abort();
    const abort = new AbortController();
    this.requestAbort = abort;
    this.postToPanel({ type: "loading" });
    try {
      const document = await vscode.workspace.openTextDocument(target.uri);
      if (document.getText().length > MAX_PANEL_CHARS) {
        throw new Error("当前文件超过 500000 字符，符号上下文已跳过。");
      }
      const position = new vscode.Position(target.line, target.column);
      const body = this.buildBody(
        document,
        position,
        {
          diagnostics: true,
          context: true,
          ai: false,
        },
        target.symbol
      );
      const payload = await this.deps.api.post("/api/symbol/insight", body, 20_000, abort.signal);
      if (sequence !== this.requestSeq) return;
      const fileDiagnostics = this.collectFileDiagnostics(document.uri);
      this.lastInsight = {
        ...(payload.data as SymbolContextData),
        file_diagnostics: fileDiagnostics,
        relations_trusted: !fileDiagnostics.some((item) => item.severity === "error"),
      };
      this.postToPanel({
        type: "insight",
        data: this.lastInsight,
        meta: payload.meta,
      });
    } catch (error) {
      if (sequence !== this.requestSeq) return;
      this.deps.output.appendLine(`[symbol] ${errorMessage(error)}`);
      this.postToPanel({ type: "insight-error", error: errorMessage(error) });
    }
  }

  private collectFileDiagnostics(uri: vscode.Uri): FileDiagnostic[] {
    return vscode.languages
      .getDiagnostics(uri)
      .filter((diagnostic) => diagnostic.severity <= vscode.DiagnosticSeverity.Warning)
      .slice(0, 8)
      .map((diagnostic) => ({
        severity:
          diagnostic.severity === vscode.DiagnosticSeverity.Error
            ? "error"
            : diagnostic.severity === vscode.DiagnosticSeverity.Warning
              ? "warning"
              : "info",
        line: diagnostic.range.start.line + 1,
        column: diagnostic.range.start.character + 1,
        message: diagnostic.message,
        source: diagnostic.source || "",
        code: diagnosticCodeValue(diagnostic.code),
      }));
  }

  private async loadAI(): Promise<void> {
    const target = this.target;
    if (!target) return;
    const sequence = ++this.aiSeq;
    this.aiAbort?.abort();
    const abort = new AbortController();
    this.aiAbort = abort;
    this.postToPanel({ type: "ai-loading" });
    try {
      const document = await vscode.workspace.openTextDocument(target.uri);
      if (document.getText().length > MAX_PANEL_CHARS) {
        throw new Error("当前文件超过 500000 字符，AI 解读已跳过。");
      }
      const body = this.buildBody(
        document,
        new vscode.Position(target.line, target.column),
        {
          diagnostics: true,
          context: true,
          ai: true,
        },
        target.symbol
      );
      const payload = await this.deps.api.post("/api/symbol/insight", body, 90_000, abort.signal);
      if (sequence !== this.aiSeq) return;
      const data = payload.data as SymbolContextData;
      this.postToPanel({
        type: "ai",
        ai: data.ai,
        meta: payload.meta,
      });
    } catch (error) {
      if (sequence !== this.aiSeq) return;
      this.deps.output.appendLine(`[symbol-ai] ${errorMessage(error)}`);
      this.postToPanel({ type: "ai", ai: null, meta: null, error: errorMessage(error) });
    } finally {
      if (this.aiSeq === sequence) this.aiAbort = undefined;
    }
  }

  private buildBody(
    document: vscode.TextDocument,
    position: vscode.Position,
    flags: { diagnostics: boolean; context: boolean; ai: boolean },
    symbol?: string
  ): Record<string, unknown> {
    const root = workspaceRootFor(document.uri);
    return {
      path: relativePathFor(document.uri),
      content: document.getText(),
      language: document.languageId,
      line: position.line + 1,
      column: position.character + 1,
      root,
      symbol: symbol || "",
      include_diagnostics: flags.diagnostics,
      include_context: flags.context,
      include_ai: flags.ai,
    };
  }

  private async locate(message: WebMessage): Promise<void> {
    const filePath = typeof message.path === "string" ? message.path : "";
    if (!filePath) return;
    const line = Math.max(1, Number(message.line || 1));
    const column = Math.max(1, Number(message.column || 1));
    const uri = path.isAbsolute(filePath)
      ? vscode.Uri.file(filePath)
      : vscode.Uri.joinPath(vscode.Uri.file(this.lastRoot), filePath);
    try {
      const document = await vscode.workspace.openTextDocument(uri);
      const targetColumn = Math.max(0, column - 1);
      const visible = vscode.window.visibleTextEditors.find(
        (editor) => editor.document.uri.scheme === "file"
      );
      const editor = await vscode.window.showTextDocument(document, {
        viewColumn: visible?.viewColumn || vscode.ViewColumn.One,
        preview: true,
      });
      const position = new vscode.Position(line - 1, targetColumn);
      editor.selection = new vscode.Selection(position, position);
      editor.revealRange(new vscode.Range(position, position), vscode.TextEditorRevealType.InCenter);
    } catch (error) {
      this.deps.output.appendLine(`[symbol-locate] ${errorMessage(error)}`);
    }
  }

  private async diagnoseCurrentFile(): Promise<void> {
    const target = this.target;
    if (!target) return;
    await vscode.window.showTextDocument(target.uri, {
      viewColumn: vscode.ViewColumn.One,
      preview: true,
    });
    await vscode.commands.executeCommand("keryx.diagnoseFromDiagnostics");
  }

  private async generateTestsForCurrentSymbol(): Promise<void> {
    const insight = this.lastInsight;
    const target = this.target;
    if (!insight || !target) return;
    const symbol = insight.symbol;
    if (!symbol) return;
    try {
      const symbolPath = symbol.path || insight.path;
      const uri = path.isAbsolute(symbolPath)
        ? vscode.Uri.file(symbolPath)
        : vscode.Uri.joinPath(vscode.Uri.file(this.lastRoot), symbolPath);
      const document = await vscode.workspace.openTextDocument(uri);
      const blocking = vscode.languages
        .getDiagnostics(document.uri)
        .filter((diagnostic) => diagnostic.severity === vscode.DiagnosticSeverity.Error);
      if (blocking.length) {
        void vscode.window.showWarningMessage(
          `Keryx：当前文件有 ${blocking.length} 个错误，生成的测试可能无法编译；请先修复这些问题。`
        );
        return;
      }
      const visible = vscode.window.visibleTextEditors.find((editor) => editor.document.uri.scheme === "file");
      const editor = await vscode.window.showTextDocument(document, {
        viewColumn: visible?.viewColumn || vscode.ViewColumn.One,
        preview: true,
      });
      const start = new vscode.Position(
        Math.max(0, (symbol.start_line || 1) - 1),
        Math.max(0, (symbol.start_column || 1) - 1)
      );
      const endLineIndex = Math.max(0, (symbol.end_line || symbol.start_line || 1) - 1);
      const end = new vscode.Position(
        endLineIndex,
        symbol.end_column && symbol.end_column > 1
          ? symbol.end_column - 1
          : document.lineAt(Math.min(endLineIndex, document.lineCount - 1)).range.end.character
      );
      editor.selection = new vscode.Selection(start, end);
      await vscode.commands.executeCommand("keryx.tests");
    } catch (error) {
      this.deps.output.appendLine(`[symbol-tests] ${errorMessage(error)}`);
    }
  }

  private scheduleFollow(editor: vscode.TextEditor): void {
    if (!this.panel || !this.panelReady || !this.follow) return;
    if (!SUPPORTED_LANGUAGE_IDS.has(editor.document.languageId)) return;
    if (!editor.selection.isEmpty) return;
    if (this.followTimer) clearTimeout(this.followTimer);
    this.followTimer = setTimeout(() => {
      if (!this.panel || !this.panelReady || !this.follow) return;
      const position = editor.selection.active;
      const target = targetFromPosition(editor.document, position);
      if (!target) return;
      if (sameTarget(this.target, target)) return;
      this.target = target;
      this.lastRoot = workspaceRootFor(target.uri);
      void this.refreshDeterministic();
    }, 300);
  }

  private async provideHover(
    document: vscode.TextDocument,
    position: vscode.Position,
    token: vscode.CancellationToken
  ): Promise<vscode.Hover | undefined> {
    if (!vscode.workspace.getConfiguration("keryx").get<boolean>("symbolHover", true)) return undefined;
    if (document.uri.scheme !== "file") return undefined;
    if (!SUPPORTED_LANGUAGE_IDS.has(document.languageId)) return undefined;
    if (document.getText().length > MAX_HOVER_CHARS) return undefined;
    const range = wordRangeAt(document, position);
    if (!range) return undefined;
    const key = `${document.uri.toString()}|${document.version}|${range.start.line}:${range.start.character}:${range.end.character}`;
    let data = this.hoverCache.get(key);
    if (!data) {
      const abort = new AbortController();
      const cancellation = token.onCancellationRequested(() => abort.abort());
      try {
        const body = this.buildBody(document, new vscode.Position(range.start.line, range.start.character), {
          diagnostics: false,
          context: false,
          ai: false,
        });
        const payload = await this.deps.api.post("/api/symbol/insight", body, 2_500, abort.signal);
        data = payload.data as SymbolContextData;
        if (data.found) {
          this.hoverCache.set(key, data);
          if (this.hoverCache.size > HOVER_CACHE_LIMIT) {
            const first = this.hoverCache.keys().next().value;
            if (first) this.hoverCache.delete(first);
          }
        }
      } catch (error) {
        this.deps.output.appendLine(`[symbol-hover] ${errorMessage(error)}`);
        return undefined;
      } finally {
        cancellation.dispose();
      }
    }
    if (!data || !data.found || !data.symbol) return undefined;
    return this.buildHover(data, document, range);
  }

  private buildHover(
    data: SymbolContextData,
    document: vscode.TextDocument,
    fallbackRange: vscode.Range
  ): vscode.Hover {
    const symbol = data.symbol as SymbolInfo;
    const markdown = new vscode.MarkdownString();
    markdown.isTrusted = { enabledCommands: ["keryx.openSymbolInsight"] };
    markdown.supportThemeIcons = true;

    markdown.appendMarkdown(`**Keryx** · ${kindLabel(symbol.kind)} `);
    markdown.appendText(symbol.name);
    markdown.appendMarkdown("\n\n");
    markdown.appendCodeblock(symbol.signature || symbol.name, codeFence(data.language));
    if (symbol.type) {
      markdown.appendMarkdown("\n\n**类型** ");
      markdown.appendText(symbol.type);
    }
    if (symbol.doc) {
      markdown.appendMarkdown("\n\n");
      markdown.appendText(symbol.doc.length > 280 ? `${symbol.doc.slice(0, 279)}…` : symbol.doc);
    }
    const fileErrors = vscode.languages
      .getDiagnostics(document.uri)
      .filter((diagnostic) => diagnostic.severity === vscode.DiagnosticSeverity.Error);
    if (fileErrors.length) {
      markdown.appendMarkdown(
        `\n\n⚠ 当前文件有 ${fileErrors.length} 个诊断错误，调用关系可能不完整。`
      );
    }
    if (data.callers_total || data.callees_total) {
      markdown.appendMarkdown(
        `\n\n调用方 ${data.callers_total} · 被调用 ${data.callees_total}`
      );
    }
    if (symbol.path && symbol.path !== data.path) {
      markdown.appendMarkdown("\n\n定义于 ");
      markdown.appendText(`${symbol.path}:${symbol.start_line}`);
    }
    const startLine = data.word_range?.start_line || fallbackRange.start.line + 1;
    const startColumn = data.word_range?.start_column || fallbackRange.start.character + 1;
    const args = [
      {
        path: document.uri.fsPath,
        line: startLine,
        column: startColumn,
      },
    ];
    const href = `command:keryx.openSymbolInsight?${encodeURIComponent(JSON.stringify(args))}`;
    markdown.appendMarkdown(`\n\n[打开完整上下文](${href})`);
    const hoverRange = data.word_range
      ? new vscode.Range(
          data.word_range.start_line - 1,
          Math.max(0, data.word_range.start_column - 1),
          data.word_range.end_line - 1,
          Math.max(0, data.word_range.end_column - 1)
        )
      : fallbackRange;
    return new vscode.Hover(markdown, hoverRange);
  }
}

function diagnosticCodeValue(code: unknown): string {
  if (typeof code === "string" || typeof code === "number") return String(code);
  if (code && typeof code === "object" && "value" in (code as Record<string, unknown>)) {
    return String((code as Record<string, unknown>).value ?? "");
  }
  return "";
}
