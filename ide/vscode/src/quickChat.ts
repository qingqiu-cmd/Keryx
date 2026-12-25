import * as fs from "node:fs";
import * as vscode from "vscode";

/**
 * Inline / quick chat front-end for the Keryx assistant.
 *
 * The heavy workspace UI lives in the web workbench; this module is the
 * low-friction layer: a native VS Code chat participant plus commands that can
 * be invoked from the editor context menu, CodeLens/CodeActions, and the
 * keyboard. It reuses the same backend endpoints through a host adapter so the
 * business logic is not duplicated.
 */

export interface QuickChatMeta {
  provider: string;
  model: string;
  elapsed_ms: number;
  warnings?: string[];
  fallback?: boolean;
  requested_provider?: string;
}

export interface QuickChatEnvelope<T> {
  ok: boolean;
  data: T;
  meta: QuickChatMeta;
}

export interface QuickChatSource {
  document: vscode.TextDocument;
  selection: vscode.Selection;
}

interface AskData {
  answer: string;
  points: string[];
}

interface ExplainData {
  summary: string;
  points: Array<{ line: number; text: string }>;
  complexity: string;
}

interface ReviewIssue {
  severity: string;
  line: number;
  title: string;
  message: string;
  suggestion: string;
}

interface ReviewData {
  score: number;
  summary: string;
  issues: ReviewIssue[];
  optimizations: string[];
  notes: string;
}

interface TestsData {
  title: string;
  test_code: string;
  framework: string;
  how_to_run: string;
  notes: string;
  language: string;
}

interface DocsData {
  title: string;
  doc_markdown: string;
  notes: string;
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
}

interface GenerateData {
  title: string;
  code: string;
  explanation: string;
  language: string;
}

export interface QuickChatHost {
  extensionUri: vscode.Uri;
  output: vscode.OutputChannel;
  source: () => QuickChatSource | undefined;
  language: (document: vscode.TextDocument) => string | undefined;
  fileContext: (source: QuickChatSource) => Record<string, string>;
  post: <T>(
    path: string,
    body: unknown,
    timeoutMs?: number,
    signal?: AbortSignal
  ) => Promise<QuickChatEnvelope<T>>;
  errorMessage: (error: unknown) => string;
  openInlineEdit: (payload: {
    sourcePath: string;
    code: string;
    title?: string;
  }) => Promise<void>;
}

type QuickMode = "ask" | "explain" | "fix" | "test" | "doc" | "review" | "rewrite";
const QUICK_MODES: QuickMode[] = ["ask", "explain", "fix", "test", "doc", "review", "rewrite"];

function debugLog(message: string): void {
  const file = process.env.KERYX_QUICK_DEBUG_FILE;
  if (!file) return;
  try {
    fs.appendFileSync(file, `${new Date().toISOString()} ${message}\n`, "utf8");
  } catch {
    // Debug logging must never affect chat handling.
  }
}

function isQuickMode(value: string): value is QuickMode {
  return (QUICK_MODES as string[]).includes(value);
}

function codeFor(source: QuickChatSource | undefined): { code: string; truncated: boolean } {
  if (!source) return { code: "", truncated: false };
  const raw = source.selection.isEmpty
    ? source.document.getText()
    : source.document.getText(source.selection);
  if (raw.length <= 20000) return { code: raw, truncated: false };
  return { code: raw.slice(0, 20000), truncated: true };
}

function diagnosticLines(source: QuickChatSource): string[] {
  const diagnostics = vscode.languages
    .getDiagnostics(source.document.uri)
    .filter((diagnostic) => diagnostic.severity <= vscode.DiagnosticSeverity.Warning)
    .sort((left, right) => left.range.start.line - right.range.start.line);
  if (!diagnostics.length) return [];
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
  return selected.slice(0, 5).map((diagnostic) => {
    const line = diagnostic.range.start.line + 1;
    const origin = [diagnostic.source, diagnostic.code].filter(Boolean).join(" ");
    return `[第 ${line} 行] ${diagnostic.message}${origin ? `（${origin}）` : ""}`;
  });
}

function formatAsk(data: AskData): string {
  const points = data.points?.length
    ? `\n\n**要点**\n\n${data.points.map((point) => `- ${point}`).join("\n")}`
    : "";
  return `${data.answer}${points}`;
}

function formatExplain(data: ExplainData): string {
  const points = (data.points || [])
    .map((point) => `- ${point.line ? `第 ${point.line} 行：` : ""}${point.text}`)
    .join("\n");
  const complexity = data.complexity ? `\n\n**复杂度**\n\n${data.complexity}` : "";
  return `**摘要**\n\n${data.summary}${points ? `\n\n**要点**\n\n${points}` : ""}${complexity}`;
}

function formatReview(data: ReviewData): string {
  const issues = (data.issues || [])
    .map((issue) => {
      const line = issue.line ? `第 ${issue.line} 行` : "未定位";
      const suggestion = issue.suggestion ? `\n  - 建议：${issue.suggestion}` : "";
      return `- [${issue.severity || "info"}] ${line} · ${issue.title}\n  - ${issue.message}${suggestion}`;
    })
    .join("\n");
  const optimizations = (data.optimizations || []).map((item) => `- ${item}`).join("\n");
  return [
    `**评分** ${data.score}/100`,
    data.summary,
    issues ? `**问题**\n\n${issues}` : "",
    optimizations ? `**优化建议**\n\n${optimizations}` : "",
    data.notes ? `**说明**\n\n${data.notes}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");
}

function formatTests(data: TestsData): string {
  const language = data.language || "python";
  return [
    `**${data.title || "单元测试"}**`,
    data.framework ? `框架：${data.framework}` : "",
    data.how_to_run ? `运行：${data.how_to_run}` : "",
    `\`\`\`${language}\n${data.test_code}\n\`\`\``,
    data.notes ? `**说明**\n\n${data.notes}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");
}

function formatDocs(data: DocsData): string {
  return [data.doc_markdown, data.notes ? `**说明**\n\n${data.notes}` : ""]
    .filter(Boolean)
    .join("\n\n");
}

function formatDiagnose(data: DiagnoseData): string {
  const causes = (data.likely_causes || [])
    .map((cause) => `- ${cause.cause}（${Math.round(cause.confidence * 100)}%）：${cause.explanation}`)
    .join("\n");
  const path = (data.error_path || [])
    .map((step) => `- **${step.title}**：${step.detail}${step.evidence ? `（${step.evidence}）` : ""}`)
    .join("\n");
  const fixes = (data.fixes || []).map((fix, index) => `${index + 1}. ${fix}`).join("\n");
  const example = data.example
    ? `**修复前后**\n\n\`\`\`\n${data.example.before}\n\`\`\`\n\n\`\`\`\n${data.example.after}\n\`\`\``
    : "";
  const verification = (data.verification || []).map((item) => `- ${item}`).join("\n");
  const checklist = (data.checklist || []).map((item) => `- ${item}`).join("\n");
  return [
    `**${data.summary}**`,
    causes ? `**可能原因**\n\n${causes}` : "",
    path ? `**执行路径**\n\n${path}` : "",
    fixes ? `**修复顺序**\n\n${fixes}` : "",
    example,
    data.beginner_tip ? `**提示**\n\n${data.beginner_tip}` : "",
    verification ? `**验证**\n\n${verification}` : "",
    checklist ? `**检查清单**\n\n${checklist}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");
}

function formatGenerate(data: GenerateData): string {
  const code = data.code
    ? `\`\`\`${data.language || ""}\n${data.code}\n\`\`\``
    : "";
  return [data.title ? `**${data.title}**` : "", data.explanation, code]
    .filter(Boolean)
    .join("\n\n");
}

function formatMeta(meta: QuickChatMeta): string {
  if (meta.provider === "offline") {
    return meta.warnings?.[0] || "当前为离线演示结果。";
  }
  return meta.warnings?.length ? meta.warnings[0] : "";
}

function footer(stream: vscode.ChatResponseStream): void {
  stream.button({
    command: "keryx.openWorkbenchPanel",
    title: "在完整工作台继续",
    tooltip: "打开网页工作台进行项目级检查、多文件修改或历史查看",
  });
  stream.button({
    command: "keryx.openAssistantPanel",
    title: "打开 Keryx 助手",
    tooltip: "打开完整助手面板查看上下文和结果卡片",
  });
}

function inlineEditButton(
  stream: vscode.ChatResponseStream,
  source: QuickChatSource | undefined,
  data: { code?: string; title?: string }
): void {
  if (
    !source ||
    source.document.uri.scheme !== "file" ||
    !data.code ||
    !data.code.trim()
  ) {
    return;
  }
  stream.button({
    command: "keryx.openInlineEdit",
    title: "在 Keryx 编辑区查看修改",
    tooltip: "打开暂存稿，核对差异后显式写回；不会自动修改源文件",
    arguments: [
      {
        sourcePath: source.document.uri.fsPath,
        code: data.code,
        title: data.title || "内联修改稿",
      },
    ],
  });
}

async function post<T>(
  host: QuickChatHost,
  command: QuickMode,
  path: string,
  body: unknown,
  signal: AbortSignal
): Promise<QuickChatEnvelope<T>> {
  debugLog(`post start ${path}`);
  const envelope = await host.post<T>(path, body, 120000, signal);
  debugLog(`post done ${path}`);
  host.output.appendLine(
    `[quick-chat] ${command} provider=${envelope.meta.provider} model=${envelope.meta.model} elapsed=${envelope.meta.elapsed_ms}ms`
  );
  return envelope;
}

async function handleKeryxChat(
  host: QuickChatHost,
  request: vscode.ChatRequest,
  _context: vscode.ChatContext,
  stream: vscode.ChatResponseStream,
  token: vscode.CancellationToken
): Promise<vscode.ChatResult | void> {
  const requested = (request.command || "ask").trim().toLowerCase();
  const mode: QuickMode = isQuickMode(requested) ? requested : "ask";
  const prompt = request.prompt.trim();
  const source = host.source();
  const { code, truncated } = codeFor(source);
  const language = source ? host.language(source.document) || "auto" : "auto";
  const base: Record<string, unknown> = {
    language,
    ...(source ? host.fileContext(source) : {}),
  };
  debugLog(`enter mode=${mode} source=${Boolean(source)} codeChars=${code.length}`);
  const controller = new AbortController();
  const cancellation = token.onCancellationRequested(() => controller.abort());
  const needsCode: QuickMode[] = ["explain", "fix", "test", "doc", "review", "rewrite"];

  try {
    if (needsCode.includes(mode) && (!source || !code.trim())) {
      stream.markdown("请先在编辑器中打开受支持的代码文件，或选中一段代码。");
      return;
    }
    if (mode === "fix" && source) {
      const diagnostics = diagnosticLines(source);
      if (!diagnostics.length && !prompt) {
        stream.markdown(
          "当前光标或选区没有诊断信息。请把光标放到错误上、选中错误代码，或直接用 `/ask` 描述问题。"
        );
        return;
      }
      if (diagnostics.length) {
        debugLog(`fix diagnostics=${diagnostics.length} prompt=${prompt.length}`);
        stream.progress("Keryx 正在分析当前诊断……");
        const error = [...diagnostics, prompt].filter(Boolean).join("\n");
        debugLog("fix before diagnose post");
        const response = await post<DiagnoseData>(host, mode, "/api/diagnose", {
          error,
          code,
          ...base,
        }, controller.signal);
        debugLog("fix after diagnose post");
        const warning = formatMeta(response.meta);
        if (warning) stream.markdown(`> ${warning}\n\n`);
        if (truncated) stream.markdown("> 代码超过 20000 字符，已截取前面的部分。\n\n");
        stream.markdown(formatDiagnose(response.data));
        if (source.document.uri.scheme === "file") {
          stream.markdown(
            "\n\n> 需要写回时，请在“Keryx 编辑区”核对差异后点击“将 Keryx 修改载入文件”；本内联结果不会自动修改源码。"
          );
        }
        stream.button({
          command: "keryx.openEditArea",
          title: "打开 Keryx 编辑区",
          tooltip: "查看暂存修改并显式写回",
        });
        footer(stream);
        return;
      }
      stream.progress("Keryx 正在生成修复……");
      const response = await post<GenerateData>(host, mode, "/api/generate", {
        prompt: `修复以下代码中的问题。${prompt ? `具体要求：${prompt}` : "请保持原有行为，只修复可确认的问题。"}`,
        context: code,
        ...base,
      }, controller.signal);
      const warning = formatMeta(response.meta);
      if (warning) stream.markdown(`> ${warning}\n\n`);
      if (truncated) stream.markdown("> 代码超过 20000 字符，已截取前面的部分。\n\n");
      stream.markdown(formatGenerate(response.data));
      stream.markdown("\n\n> 这是建议修改，不会自动写入源文件。");
      inlineEditButton(stream, source, response.data);
      footer(stream);
      return;
    }

    if (mode === "ask") {
      if (!source && !prompt) {
        stream.markdown("请先在编辑器中打开代码，或在输入框里输入问题。");
        return;
      }
      stream.progress("Keryx 正在回答……");
      const question = prompt || "请解释当前代码的作用、关键步骤和注意事项。";
      const response = await post<AskData>(host, mode, "/api/ask", {
        question,
        code,
        ...base,
      }, controller.signal);
      const warning = formatMeta(response.meta);
      if (warning) stream.markdown(`> ${warning}\n\n`);
      if (truncated) stream.markdown("> 代码超过 20000 字符，已截取前面的部分。\n\n");
      stream.markdown(formatAsk(response.data));
      footer(stream);
      return;
    }

    if (mode === "explain") {
      stream.progress("Keryx 正在解释……");
      const response = await post<ExplainData>(host, mode, "/api/explain", {
        code,
        ...base,
      }, controller.signal);
      const warning = formatMeta(response.meta);
      if (warning) stream.markdown(`> ${warning}\n\n`);
      if (truncated) stream.markdown("> 代码超过 20000 字符，已截取前面的部分。\n\n");
      stream.markdown(formatExplain(response.data));
      footer(stream);
      return;
    }

    if (mode === "test") {
      stream.progress("Keryx 正在生成测试……");
      const response = await post<TestsData>(host, mode, "/api/tests", {
        code,
        requirement: prompt || "为当前代码生成覆盖正常、边界和异常情况的单元测试。",
        ...base,
      }, controller.signal);
      const warning = formatMeta(response.meta);
      if (warning) stream.markdown(`> ${warning}\n\n`);
      if (truncated) stream.markdown("> 代码超过 20000 字符，已截取前面的部分。\n\n");
      stream.markdown(formatTests(response.data));
      footer(stream);
      return;
    }

    if (mode === "doc") {
      stream.progress("Keryx 正在生成文档……");
      const response = await post<DocsData>(host, mode, "/api/docs", {
        code,
        ...base,
      }, controller.signal);
      const warning = formatMeta(response.meta);
      if (warning) stream.markdown(`> ${warning}\n\n`);
      if (truncated) stream.markdown("> 代码超过 20000 字符，已截取前面的部分。\n\n");
      stream.markdown(formatDocs(response.data));
      footer(stream);
      return;
    }

    if (mode === "review") {
      stream.progress("Keryx 正在审查……");
      const response = await post<ReviewData>(host, mode, "/api/review", {
        code,
        ...base,
      }, controller.signal);
      const warning = formatMeta(response.meta);
      if (warning) stream.markdown(`> ${warning}\n\n`);
      if (truncated) stream.markdown("> 代码超过 20000 字符，已截取前面的部分。\n\n");
      stream.markdown(formatReview(response.data));
      footer(stream);
      return;
    }

    if (mode === "rewrite") {
      stream.progress("Keryx 正在改写……");
      const response = await post<GenerateData>(host, mode, "/api/generate", {
        prompt: prompt || "改写这段代码，在不改变行为的前提下提升可读性和维护性。",
        context: code,
        ...base,
      }, controller.signal);
      const warning = formatMeta(response.meta);
      if (warning) stream.markdown(`> ${warning}\n\n`);
      if (truncated) stream.markdown("> 代码超过 20000 字符，已截取前面的部分。\n\n");
      stream.markdown(formatGenerate(response.data));
      stream.markdown("\n\n> 这是建议修改，不会自动写入源文件。");
      inlineEditButton(stream, source, response.data);
      footer(stream);
    }
  } catch (error) {
    if (controller.signal.aborted) {
      stream.markdown("已取消。");
      return;
    }
    stream.markdown(`**Keryx 无法完成**\n\n${host.errorMessage(error)}`);
  } finally {
    cancellation.dispose();
  }
}

async function openKeryxInlineChat(query: string, partial: boolean): Promise<void> {
  const commands = await vscode.commands.getCommands(true);
  const args = { query, isPartialQuery: partial };
  if (commands.includes("workbench.action.chat.openInEditor")) {
    await vscode.commands.executeCommand("workbench.action.chat.openInEditor", args);
    return;
  }
  if (commands.includes("workbench.action.chat.open")) {
    await vscode.commands.executeCommand("workbench.action.chat.open", args);
    return;
  }
  void vscode.window.showWarningMessage(
    "Keryx：当前 VS Code 版本没有可用的内联聊天命令。请使用命令面板中的“Keryx: 在此处询问”。"
  );
}

async function prepareQuickSelection(arg: unknown): Promise<void> {
  if (!arg || typeof arg !== "object") return;
  const payload = arg as {
    uri?: unknown;
    range?: {
      start?: { line?: unknown; character?: unknown };
      end?: { line?: unknown; character?: unknown };
    };
  };
  if (typeof payload.uri !== "string") return;
  try {
    const document = await vscode.workspace.openTextDocument(vscode.Uri.parse(payload.uri));
    const editor = await vscode.window.showTextDocument(document, {
      preview: true,
      preserveFocus: false,
    });
    if (payload.range?.start && payload.range?.end) {
      const start = new vscode.Position(
        Number(payload.range.start.line) || 0,
        Number(payload.range.start.character) || 0
      );
      const end = new vscode.Position(
        Number(payload.range.end.line) || 0,
        Number(payload.range.end.character) || 0
      );
      editor.selection = new vscode.Selection(start, end);
    }
  } catch {
    // The editor may have been closed between the lens and the command.
  }
}

async function askAtCursor(mode?: unknown, arg?: unknown): Promise<void> {
  await prepareQuickSelection(arg);
  const command =
    typeof mode === "string" && isQuickMode(mode) && mode !== "ask" ? mode : "";
  if (!command) {
    await openKeryxInlineChat("@keryx ", true);
    return;
  }
  const needsInput = command === "rewrite";
  await openKeryxInlineChat(
    needsInput ? `@keryx /${command} ` : `@keryx /${command}`,
    needsInput
  );
}

async function quickActions(): Promise<void> {
  interface ActionItem extends vscode.QuickPickItem {
    mode?: QuickMode;
    command?: string;
  }
  const actions: ActionItem[] = [
    { label: "询问此处", description: "打开内联聊天，输入你的问题", mode: "ask" },
    { label: "解释当前代码", description: "解释选区或当前文件", mode: "explain" },
    { label: "修复当前诊断", description: "读取光标处的诊断并给出修复", mode: "fix" },
    { label: "生成测试", description: "为当前函数或选区生成测试", mode: "test" },
    { label: "生成文档", description: "为当前函数或选区生成文档", mode: "doc" },
    { label: "审查当前代码", description: "静态工具 + 模型审查", mode: "review" },
    { label: "按指令改写选区", description: "输入改写要求，生成差异建议", mode: "rewrite" },
    { label: "在完整工作台继续", description: "打开网页工作台", command: "keryx.openWorkbenchPanel" },
    { label: "打开 Keryx 助手", description: "打开完整助手面板", command: "keryx.openAssistantPanel" },
  ];
  const picked = await vscode.window.showQuickPick(actions, {
    placeHolder: "Keryx 快捷操作",
    matchOnDescription: true,
  });
  if (!picked) return;
  if (picked.command) {
    await vscode.commands.executeCommand(picked.command);
    return;
  }
  await askAtCursor(picked.mode);
}

async function selfTestQuickChat(command: unknown, prompt: unknown): Promise<string> {
  const parts: string[] = [];
  const buttons: string[] = [];
  const stream = {
    markdown: (value: string | vscode.MarkdownString) => {
      parts.push(typeof value === "string" ? value : value.value);
    },
    button: (button: vscode.Command) => buttons.push(button.title || button.command),
    progress: () => undefined,
  } as unknown as vscode.ChatResponseStream;
  const request = {
    prompt: String(prompt || ""),
    command: String(command || "explain"),
    references: [],
    toolReferences: [],
  } as unknown as vscode.ChatRequest;
  const context = { history: [] } as unknown as vscode.ChatContext;
  const cancellation = new vscode.CancellationTokenSource();
  debugLog(`selftest start ${String(command)} prompt=${String(prompt).slice(0, 40)}`);
  try {
    await handleKeryxChat(
      selfTestHost,
      request,
      context,
      stream,
      cancellation.token
    );
  } finally {
    cancellation.dispose();
  }
  debugLog(`selftest end ${String(command)} chars=${parts.join("\n").trim().length}`);
  return `${parts.join("\n").trim()}${buttons.length ? `\n\nBUTTONS: ${buttons.join(", ")}` : ""}`;
}

interface OutlineItem {
  name: string;
  kind: string;
  start_line: number;
  end_line: number;
}

class QuickCodeLensProvider implements vscode.CodeLensProvider {
  constructor(private readonly host: QuickChatHost) {}

  async provideCodeLenses(document: vscode.TextDocument): Promise<vscode.CodeLens[]> {
    if (document.uri.scheme !== "file") return [];
    if (!vscode.workspace.getConfiguration("keryx").get<boolean>("quickCodeLens", true)) {
      return [];
    }
    if (!this.host.language(document)) return [];
    if (document.getText().length > 500000) return [];
    try {
      const root = vscode.workspace.getWorkspaceFolder(document.uri)?.uri.fsPath || "";
      const response = await this.host.post<{ items: OutlineItem[] }>(
        "/api/symbol/outline",
        {
          path: document.uri.fsPath,
          content: document.getText(),
          language: this.host.language(document) || "auto",
          root,
          top_level: true,
        },
        15000
      );
      const lenses: vscode.CodeLens[] = [];
      for (const item of (response.data.items || []).slice(0, 24)) {
        const startLine = Math.max(0, (item.start_line || 1) - 1);
        const endLine = Math.max(
          startLine,
          Math.min(document.lineCount - 1, (item.end_line || item.start_line || 1) - 1)
        );
        const endCharacter = document.lineAt(endLine).text.length;
        const argument = {
          uri: document.uri.toString(),
          range: {
            start: { line: startLine, character: 0 },
            end: { line: endLine, character: endCharacter },
          },
        };
        const range = new vscode.Range(startLine, 0, startLine, 0);
        lenses.push(
          new vscode.CodeLens(range, {
            title: "Keryx: 解释",
            command: "keryx.quickExplain",
            tooltip: `用 Keryx 解释 ${item.name}`,
            arguments: [argument],
          })
        );
        lenses.push(
          new vscode.CodeLens(range, {
            title: "Keryx: 生成测试",
            command: "keryx.quickTests",
            tooltip: `为 ${item.name} 生成测试`,
            arguments: [argument],
          })
        );
      }
      return lenses;
    } catch (error) {
      this.host.output.appendLine(
        `[quick-chat] codeLens ${this.host.errorMessage(error)}`
      );
      return [];
    }
  }
}

let selfTestHost: QuickChatHost;

export function registerQuickChat(host: QuickChatHost): vscode.Disposable[] {
  selfTestHost = host;
  const disposables: vscode.Disposable[] = [];
  const wrap = (
    command: string,
    handler: (...args: unknown[]) => Promise<unknown>
  ): vscode.Disposable =>
    vscode.commands.registerCommand(command, async (...args: unknown[]) => {
      try {
        return await handler(...args);
      } catch (error) {
        void vscode.window.showErrorMessage(`Keryx：${host.errorMessage(error)}`);
        return undefined;
      }
    });

  const participant = vscode.chat.createChatParticipant(
    "keryx.chat",
    (request, context, stream, token) =>
      handleKeryxChat(host, request, context, stream, token)
  );
  participant.iconPath = vscode.Uri.joinPath(
    host.extensionUri,
    "media",
    "keryx-assistant.png"
  );
  disposables.push(participant);

  disposables.push(wrap("keryx.askAtCursor", (mode) => askAtCursor(mode)));
  disposables.push(wrap("keryx.quickActions", () => quickActions()));
  disposables.push(
    wrap("keryx.quickExplain", (arg) => askAtCursor("explain", arg))
  );
  disposables.push(wrap("keryx.quickFix", (arg) => askAtCursor("fix", arg)));
  disposables.push(wrap("keryx.quickTests", (arg) => askAtCursor("test", arg)));
  disposables.push(wrap("keryx.quickDocs", (arg) => askAtCursor("doc", arg)));
  disposables.push(
    wrap("keryx.quickReview", (arg) => askAtCursor("review", arg))
  );
  disposables.push(
    wrap("keryx.quickRewrite", (arg) => askAtCursor("rewrite", arg))
  );
  disposables.push(
    wrap("keryx.openInlineEdit", (payload) => {
      if (!payload || typeof payload !== "object") return Promise.resolve();
      const data = payload as {
        sourcePath?: unknown;
        code?: unknown;
        title?: unknown;
      };
      if (typeof data.sourcePath !== "string" || typeof data.code !== "string") {
        return Promise.resolve();
      }
      return host.openInlineEdit({
        sourcePath: data.sourcePath,
        code: data.code,
        title: typeof data.title === "string" ? data.title : "内联修改稿",
      });
    })
  );
  disposables.push(
    vscode.languages.registerCodeLensProvider(
      { scheme: "file" },
      new QuickCodeLensProvider(host)
    )
  );
  disposables.push(
    vscode.commands.registerCommand(
      "keryx.selfTestQuickChat",
      async (command: unknown, prompt: unknown) => selfTestQuickChat(command, prompt)
    )
  );
  return disposables;
}
