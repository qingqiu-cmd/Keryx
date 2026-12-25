import * as vscode from "vscode";

/** English strings for extension notifications and their action buttons. */
const EN: Record<string, string> = {
  "Keryx：完整工作台面板尚未初始化。": "Keryx: The full workbench panel is not initialized yet.",
  "Keryx：当前工作区没有找到 .xpr 工程。": "Keryx: No .xpr project was found in the current workspace.",
  "Keryx：当前光标或选区没有诊断信息。请把光标放到错误上再试。": "Keryx: No diagnostics at the current cursor or selection. Place the cursor on an error and try again.",
  "这是 Keryx 暂存修改稿，不能直接运行。请先点击“将 Keryx 修改载入文件”把修改写回原文件，再重新运行原文件。": "This is a Keryx staged draft and cannot be run directly. Click \"Apply Keryx changes to file\" to write the changes back to the original file, then run the original file again.",
  "Keryx：${errorMessage(error)}": "Keryx: ${errorMessage(error)}",
  "Keryx：请先打开一个代码文件。": "Keryx: Open a code file first.",
  "Keryx：没有可处理的代码，请打开文件或选中一段代码。": "Keryx: No code to process. Open a file or select a code snippet.",
  "Keryx：代码超过 20000 个字符。请选中较短的函数或模块，再试一次。": "Keryx: The code exceeds 20000 characters. Select a shorter function or module and try again.",
  "Keryx：${warning}": "Keryx: ${warning}",
  "Keryx：模型没有返回代码。请查看输出面板中的说明。": "Keryx: The model returned no code. See the Output panel for details.",
  "Keryx：已插入“${payload.data.title}”。": "Keryx: Inserted \"${payload.data.title}\".",
  "Keryx：已生成“${payload.data.title}”。": "Keryx: Generated \"${payload.data.title}\".",
  "Keryx：光标前没有可用的代码。": "Keryx: No usable code before the cursor.",
  "Keryx：当前上下文没有可靠补全。": "Keryx: No reliable completion for the current context.",
  "Keryx 审查完成：评分 ${result.score}，发现 ${result.issues.length} 个问题。详情可在“问题”面板查看。": "Keryx review complete: score ${result.score}, ${result.issues.length} issues found. See the Problems panel for details.",
  "Keryx：已生成 ${payload.data.framework} 测试。运行方式：${payload.data.how_to_run}": "Keryx: Generated ${payload.data.framework} tests. How to run: ${payload.data.how_to_run}",
  "Keryx：请先选中错误信息或堆栈，再运行“诊断错误信息”。": "Keryx: Select an error message or stack trace first, then run \"诊断错误信息\".",
  "Keryx：当前文件超过 20000 个字符，请换一个更小的文件。": "Keryx: The current file exceeds 20000 characters. Use a smaller file.",
  "Keryx：请先打开包含诊断的文件。": "Keryx: Open a file with diagnostics first.",
  "Keryx：当前文件没有错误或警告。": "Keryx: The current file has no errors or warnings.",
  "Keryx：请先打开一个项目文件夹。": "Keryx: Open a project folder first.",
  "Keryx：当前工作区没有找到受支持的源码或依赖清单。": "Keryx: No supported source files or dependency manifests were found in the current workspace.",
  "Keryx：单个项目会话最多载入 80 个文件，已停止读取剩余文件。": "Keryx: A project session can load at most 80 files. Stopped reading the remaining files.",
  "Keryx：总字符数超过 600000，已停止读取剩余文件。请减少文件或分批检查。": "Keryx: Total characters exceed 600000. Stopped reading the remaining files. Reduce the files or check in batches.",
  "Keryx：内置工作台面板尚未初始化。": "Keryx: The built-in workbench panel is not initialized yet.",
  "Keryx：当前没有打开受支持的代码文件。请打开文件或改用“选择文件”。": "Keryx: No supported code file is open. Open a file or use \"选择文件\" instead.",
  "Keryx：工作区超过 80 个候选文件，将只检查前 80 个。可改用“选择文件”分批检查。": "Keryx: The workspace has more than 80 candidate files; only the first 80 will be checked. Use \"选择文件\" to check in batches.",
  "Keryx：一次最多检查 80 个文件，请减少选择数量。": "Keryx: At most 80 files can be checked at once. Select fewer files.",
  "Keryx：没有可检查的文件。": "Keryx: No files to check.",
  "Keryx：无法打开内置工作台视图。": "Keryx: Unable to open the built-in workbench view.",
  "Keryx：目标文件已存在：${renamed}": "Keryx: The target file already exists: ${renamed}",
  "Keryx：重命名失败，请手动修改文件名。": "Keryx: Rename failed. Change the file name manually.",
  "Keryx 捕获到终端错误（退出码 ${event.exitCode}）：${command}": "Keryx captured a terminal error (exit code ${event.exitCode}): ${command}",
  "Keryx：无法读取项目检查会话：${errorMessage(error)}": "Keryx: Unable to read the project check session: ${errorMessage(error)}",
  "Keryx：当前项目检查没有可载入的文件。请先完成一次项目检查。": "Keryx: The current project check has no files to load. Complete a project check first.",
  "Keryx：还没有捕获到终端错误。可先在终端运行会失败的命令。": "Keryx: No terminal errors captured yet. Run a command that fails in the terminal first.",
  "Keryx：请先打开一个文件。": "Keryx: Open a file first.",
  "Keryx：${host.errorMessage(error)}": "Keryx: ${host.errorMessage(error)}",
  "写回修改稿": "Write Back Draft",
  "诊断": "Diagnose",
  "忽略": "Ignore"
};

const TEMPLATE_PATTERNS = Object.entries(EN)
  .filter(([key]) => key.includes("${"))
  .map(([key, value]) => {
    const names: string[] = [];
    const source = key
      .split(/(\$\{[^}]+\})/g)
      .map((part) => {
        if (part.startsWith("${") && part.endsWith("}")) {
          names.push(part);
          return "(.+?)";
        }
        return part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      })
      .join("");
    const valuePlaceholders = value.match(/\$\{[^}]+\}/g) || [];
    if (valuePlaceholders.length !== names.length) return null;
    return { regex: new RegExp("^" + source + "$"), value };
  })
  .filter(Boolean) as Array<{ regex: RegExp; value: string }>;

export function isEnglish(): boolean {
  return vscode.workspace.getConfiguration("keryx").get<string>("uiLanguage", "zh") === "en";
}

export function translateUiText(value: string): string {
  if (!isEnglish() || !value) return value;
  if (Object.prototype.hasOwnProperty.call(EN, value)) return EN[value];
  for (const template of TEMPLATE_PATTERNS) {
    const match = value.match(template.regex);
    if (!match) continue;
    let index = 0;
    return template.value.replace(/\$\{[^}]+\}/g, () => match[++index] || "");
  }
  return value;
}

function translateItems(items: unknown[]): unknown[] {
  return items.map((item) => (typeof item === "string" ? translateUiText(item) : item));
}

function restorePicked(picked: unknown, items: unknown[], translated: unknown[]): unknown {
  if (typeof picked === "string") {
    const index = translated.indexOf(picked);
    if (index >= 0) return items[index];
  }
  return picked;
}

export async function notifyInfo(message: string, ...items: any[]): Promise<any> {
  const translated = translateItems(items);
  const picked = await vscode.window.showInformationMessage(translateUiText(message), ...translated as any[]);
  return restorePicked(picked, items, translated);
}

export async function notifyWarning(message: string, ...items: any[]): Promise<any> {
  const translated = translateItems(items);
  const picked = await vscode.window.showWarningMessage(translateUiText(message), ...translated as any[]);
  return restorePicked(picked, items, translated);
}

export async function notifyError(message: string, ...items: any[]): Promise<any> {
  const translated = translateItems(items);
  const picked = await vscode.window.showErrorMessage(translateUiText(message), ...translated as any[]);
  return restorePicked(picked, items, translated);
}


const CHAT_LABELS: Record<string, string> = {
  "**摘要**": "**Summary**",
  "**要点**": "**Key points**",
  "**修复顺序**": "**Fix order**",
  "**检查清单**": "**Checklist**",
  "**说明**": "**Notes**",
  "**验证**": "**Verification**",
  "**优化建议**": "**Suggestions**",
  "**提示**": "**Tip**",
  "**可能原因**": "**Likely causes**",
  "**评分**": "**Score**",
  "**问题**": "**Issues**",
  "**复杂度**": "**Complexity**",
  "**修复前后**": "**Before / after**",
  "**执行路径**": "**Execution path**",
  "**单元测试**": "**Unit tests**",
  "运行：": "Run: ",
  "建议：": "Suggestion: ",
  "代码超过 20000 字符，已截取前面的部分。": "Code exceeds 20000 characters; the earlier portion was truncated.",
  "Keryx 正在分析当前诊断……": "Keryx is analyzing the current diagnostics...",
  "Keryx 正在改写……": "Keryx is rewriting...",
  "Keryx 正在生成……": "Keryx is generating...",
  "Keryx 正在审查……": "Keryx is reviewing...",
  "打开 Keryx 助手": "Open Keryx assistant",
};

export function localizeChatMarkdown(value: string): string {
  if (!isEnglish()) return value;
  let result = value;
  for (const [zh, en] of Object.entries(CHAT_LABELS)) {
    if (result.includes(zh)) result = result.split(zh).join(en);
  }
  result = result.replace(/\[第 (\d+) 行\]/g, "[Line $1]");
  return result;
}

export function localizeChatStream(stream: vscode.ChatResponseStream): vscode.ChatResponseStream {
  if (!isEnglish()) return stream;
  return new Proxy(stream, {
    get(target, property, receiver) {
      if (property === "markdown") {
        return (value: string | vscode.MarkdownString) => {
          if (typeof value === "string") return target.markdown(localizeChatMarkdown(value));
          return target.markdown(new vscode.MarkdownString(localizeChatMarkdown(value.value)));
        };
      }
      if (property === "button") {
        return (button: vscode.Command) =>
          target.button({ ...button, title: button.title ? translateUiText(button.title) : button.title });
      }
      if (property === "progress") {
        return (value: string) => target.progress(translateUiText(value));
      }
      return Reflect.get(target, property, receiver);
    },
  }) as vscode.ChatResponseStream;
}
