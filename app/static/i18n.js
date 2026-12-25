/* Keryx web workbench UI language layer. Loaded before app.js. */
(() => {
  "use strict";
  const STORAGE_KEY = "keryx-ui-language";
  const EN = {
    "工作台": "Workbench",
    "工具": "Tools",
    "搜索工具": "Search tools",
    "生成代码": "Generate code",
    "智能补全": "Completion",
    "代码审查": "Code review",
    "代码解释": "Code explain",
    "单元测试": "Unit tests",
    "API 文档": "API docs",
    "错误诊断": "Error diagnosis",
    "项目检查": "Project check",
    "硬件": "Hardware",
    "Vivado 工程": "Vivado project",
    "本机": "Local",
    "历史记录": "History",
    "语言": "Language",
    "运行": "Run",
    "清空": "Clear",
    "历史": "History",
    "项目": "Project",
    "Vivado": "Vivado",
    "属性": "Properties",
    "当前工具": "Current tool",
    "模型连接": "Model connection",
    "大模型已连接": "LLM connected",
    "离线模式": "Offline mode",
    "重新检测": "Recheck",
    "快捷链": "Shortcuts",
    "运行当前工具": "Run current tool",
    "命令行": "CLI",
    "输入": "Input",
    "输出": "Output",
    "示例": "Examples",
    "提示词": "Prompt",
    "上下文": "Context",
    "代码": "Code",
    "要求": "Requirements",
    "错误信息 / 堆栈": "Error / stack trace",
    "相关代码（可选；会自动读取堆栈中的文件）": "Related code (optional; traceback files are read automatically)",
    "定位报错文件": "Locate error files",
    "诊断错误": "Diagnose error",
    "生成设置": "Generation settings",
    "选择目录": "Choose folder",
    "载入文件": "Load files",
    "载入文件夹": "Load folder",
    "开始检查": "Start check",
    "错误路径": "Error path",
    "修复顺序": "Fixes",
    "修改后验证": "Verify",
    "最可能的原因": "Most likely cause",
    "对照示例": "Before / after",
    "错误写法": "Before",
    "修复写法": "After",
    "给初学者的提示": "Beginner tip",
    "摘要": "Summary",
    "问题": "Issues",
    "建议": "Suggestions",
    "复杂度": "Complexity",
    "建议：": "Suggestion: ",
    "复杂度：": "Complexity: ",
    "修改方法": "Fixes",
    "接下来检查": "Next checks",
    "错误路径分析": "Error-path analysis",
    "错误路径分析结果": "Error-path analysis",
    "生成结果": "Generation result",
    "代码审查结果": "Review result",
    "解释结果": "Explanation",
    "测试结果": "Test result",
    "API 文档结果": "API docs",
    "诊断结果": "Diagnosis result",
    "项目检查结果": "Project check result",
    "当前工作区": "Current workspace",
    "开始": "Start",
    "停止": "Stop",
    "取消": "Cancel",
    "确认": "Confirm",
    "关闭": "Close",
    "重新检查": "Recheck",
    "报告": "Report",
    "日志": "Logs",
    "时间": "Time",
    "模型": "Model",
    "状态": "Status",
    "结果": "Result",
    "文件": "Files",
    "全部": "All",
    "搜索": "Search",
    "刷新": "Refresh",
    "加载": "Load",
    "错误": "Error",
    "警告": "Warning",
    "通过": "Passed",
    "测试": "Tests",
    "离线": "Offline",
    "已复制": "Copied",
    "复制": "Copy",
    "展开": "Expand",
    "收起": "Collapse",
    "自动识别": "Auto detect",
    "运行测试": "Run tests",
    "运行测试（需确认）": "Run tests (confirmation required)",
    "请先在 VS Code 中运行项目检查，再从结果中运行测试；浏览器独立页面不能执行本地项目代码。": "Run the project check in VS Code first and then run tests from the result; the standalone browser page cannot execute local project code.",
    "运行测试需要在 VS Code 的 Keryx 工作台中进行。": "Running tests must be done in the Keryx workbench inside VS Code.",
    "已请求 VS Code 运行项目测试；请在弹窗中确认命令和项目路径。": "Requested project test run in VS Code; confirm the command and project path in the dialog.",
    "继续": "Continue",
    "已选": "Selected",
    "无": "None",
    "暂无": "None",
    "历史记录为空": "No history yet",
    "项目检查": "Project check",
    "检查": "Check",
    "目标语言": "Target language",
    "生成中…": "Generating…",
    "检查中…": "Checking…",
    "运行中…": "Running…",
    "关闭预览": "Close preview",
    "打开": "Open",
    "下载": "Download",
    "清空历史": "Clear history",
    "只保存操作记录，不保存代码正文。": "Only operation records are stored; code bodies are not stored.",
    "请求失败": "Request failed",
    "无法连接后端。请确认服务已启动，并在项目目录运行 python -m uvicorn app.main:app --reload --port 8000。": "Cannot connect to the backend. Start it with: python -m uvicorn app.main:app --reload --port 8000.",
    "后端返回了空响应。": "The backend returned an empty response.",
    "请求失败（HTTP ": "Request failed (HTTP ",
    "）。": ").",
    "错误信息 / 堆栈": "Error / stack trace",
    "复制完整代码": "Copy full code",
    "复制完整文档": "Copy full document",
    "已复制": "Copied",
    "展开": "Expand",
    "收起": "Collapse",
    "关闭": "Close",
    "工具目录": "Tool navigation",
    "调整工具导航宽度": "Resize tool navigation",
    "折叠工具导航": "Collapse tool navigation",
  };
  const PATTERNS = [
    [/^第 (\d+) 行$/, "Line $1"],
    [/^优先检查第 (\d+) 行(.*)$/, "Check line $1 first$2"],
    [/^置信度 (\d+)%$/, "Confidence $1%"],
    [/^请求失败（HTTP (\d+)）。$/, "Request failed (HTTP $1)."],
    [/^第 (\d+) 行 · /, "Line $1 · "],
  ];
  let language = "zh";
  try {
    language = localStorage.getItem(STORAGE_KEY) === "en" ? "en" : "zh";
  } catch (_error) { /* ignore */ }

  const textOriginals = new WeakMap();
  const attrOriginals = new WeakMap();
  const SKIP_TEXT = "pre, code, textarea, input, script, style";

  function translateCore(core) {
    if (language !== "en") return core;
    if (Object.prototype.hasOwnProperty.call(EN, core)) return EN[core];
    for (const [pattern, replacement] of PATTERNS) {
      if (pattern.test(core)) return core.replace(pattern, replacement);
    }
    if (core.startsWith("建议：")) return "Suggestion: " + core.slice(3);
    if (core.startsWith("复杂度：")) return "Complexity: " + core.slice(3);
    if (core.startsWith("错误信息")) return "Error information" + core.slice(4);
    return core.replace(/：/g, ": ");
  }
  function translatePhrase(value) {
    const leading = (value.match(/^\\s*/) || [""])[0];
    const trailing = (value.match(/\\s*$/) || [""])[0];
    const core = value.trim();
    if (!core) return value;
    return leading + translateCore(core) + trailing;
  }
  function translateDom(root = document.body) {
    if (!root) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (node.parentElement && node.parentElement.closest(SKIP_TEXT)) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      if (!textOriginals.has(node)) textOriginals.set(node, node.nodeValue || "");
      const source = textOriginals.get(node) || "";
      const next = language === "en" ? translatePhrase(source) : source;
      if (node.nodeValue !== next) node.nodeValue = next;
    }
    for (const element of root.querySelectorAll("*")) {
      for (const attr of ["title", "aria-label", "placeholder"]) {
        if (!element.hasAttribute(attr)) continue;
        let store = attrOriginals.get(element);
        if (!store) {
          store = {};
          attrOriginals.set(element, store);
        }
        if (!(attr in store)) store[attr] = element.getAttribute(attr);
        const source = store[attr] || "";
        const next = language === "en" ? translatePhrase(source) : source;
        if (element.getAttribute(attr) !== next) element.setAttribute(attr, next);
      }
    }
  }
  let installed = false;
  function install() {
    if (installed) return;
    installed = true;
    document.documentElement.lang = language === "en" ? "en" : "zh-CN";
    document.body.dataset.uiLanguage = language;
    document.title = language === "en" ? "Keryx Workbench" : "Keryx 工作台";
    translateDom(document.body);
    const observer = new MutationObserver(() => {
      translateDom(document.body);
    });
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  }
  function setLanguage(next) {
    language = next === "en" ? "en" : "zh";
    try { localStorage.setItem(STORAGE_KEY, language); } catch (_error) { /* ignore */ }
    document.documentElement.lang = language === "en" ? "en" : "zh-CN";
    document.body.dataset.uiLanguage = language;
    document.title = language === "en" ? "Keryx Workbench" : "Keryx 工作台";
    translateDom(document.body);
  }
  window.KeryxWebI18n = {
    get language() { return language; },
    setLanguage,
    install,
    translateDom,
  };
})();
