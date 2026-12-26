(function () {
  const vscode = acquireVsCodeApi();
  const $ = (id) => document.getElementById(id);
  const esc = (value) =>
    String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  const SECTION_KEY = "keryx-symbol-sections-v1";
  const KIND_LABELS_EN = {
    function: "Function",
    method: "Method",
    class: "Class",
    interface: "Interface",
    type: "Type",
    enum: "Enum",
    variable: "Variable",
    parameter: "Parameter",
    field: "Field",
    reference: "Reference",
  };
  const RESOLUTION_LABELS_EN = {
    definition: "Definition",
    current: "Current file",
    index: "Project index",
    local: "Local symbol",
    reference: "Reference",
  };
  const SEVERITY_LABELS_EN = {
    critical: "Critical",
    high: "High",
    medium: "Medium",
    low: "Low",
    info: "Info",
  };
  const KIND_LABELS = {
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
  const RESOLUTION_LABELS = {
    definition: "定义",
    current: "当前文件",
    index: "项目索引",
    local: "局部符号",
    reference: "引用",
  };
  const SEVERITY_LABELS = {
    critical: "严重",
    high: "高",
    medium: "中",
    low: "低",
    info: "提示",
  };
  const state = {
    data: null,
    meta: null,
    loading: false,
    error: "",
    aiLoading: false,
    aiError: "",
    aiMeta: null,
    aiNotice: "",
    follow: true,
    theme: "dark",
    language: "zh",
  };

  const UI_EN = {
    "准备中…": "Preparing…",
    "等待光标…": "Waiting for cursor…",
    "等待光标": "Waiting for cursor",
    "读取中…": "Loading…",
    "读取失败": "Failed to load",
    "已就绪": "Ready",
    "未选择": "Not selected",
    "符号": "Symbol",
    "未命名": "Unnamed",
    "当前光标": "current cursor",
    "重新检查": "Recheck",
    "生成测试": "Generate tests",
    "打开完整助手": "Open full assistant",
    "正在读取符号上下文…": "Loading symbol context…",
    "把光标放到一个符号上，或在编辑器中悬停后点击“打开完整上下文”。": "Place the cursor on a symbol, or hover in the editor and choose 'Open full context'.",
    "当前符号": "Current symbol",
    "调用关系": "Call relations",
    "诊断": "Diagnostics",
    "相关上下文": "Related context",
    "AI 解读": "AI explanation",
    "按需生成": "On demand",
    "生成 AI 解读": "Generate AI explanation",
    "取消": "Cancel",
    "函数": "Function",
    "方法": "Method",
    "类": "Class",
    "接口": "Interface",
    "类型": "Type",
    "枚举": "Enum",
    "变量": "Variable",
    "参数": "Parameter",
    "字段": "Field",
    "引用": "Reference",
    "定义": "Definition",
    "当前文件": "Current file",
    "项目索引": "Project index",
    "局部符号": "Local symbol",
    "严重": "Critical",
    "高": "High",
    "中": "Medium",
    "低": "Low",
    "提示": "Info",
    "位置": "Location",
    "来源": "Source",
    "代码片段": "Code snippet",
    "同名候选": "Same-name candidates",
    "所在：": "In: ",
    "调用关系暂不可信": "Call relations may be incomplete",
    "调用方 · 可能不完整": "Callers · possibly incomplete",
    "调用方 · 未完整解析": "Callers · not fully resolved",
    "被调用方 · 可能不完整": "Callees · possibly incomplete",
    "被调用方 · 未完整解析": "Callees · not fully resolved",
    "当前文件有诊断错误，不能确定是否存在更多调用方；这不是“没有调用方”。": "The current file has diagnostic errors, so there may be more callers; this does not mean there are none.",
    "没有找到调用方。": "No callers found.",
    "当前文件有诊断错误，不能确定是否存在更多被调用方。": "The current file has diagnostic errors, so there may be more callees.",
    "没有找到被调用方。": "No callees found.",
    "相关 import": "Related imports",
    "相关文件": "Related files",
    "当前文件有诊断错误，生成的测试可能无法编译；请先修复": "The current file has diagnostic errors; generated tests may not compile. Fix them first.",
    "为当前符号生成单元测试": "Generate unit tests for the current symbol",
    "调用关系可能不完整，生成的测试可能无法编译。请先处理这些诊断，再重新检查。": "Call relations may be incomplete and generated tests may not compile. Fix these diagnostics first, then recheck.",
    "分析当前文件错误": "Analyze current file errors",
    "未运行诊断。": "Diagnostics have not run.",
    "无问题": "No issues",
    "当前符号与光标行未发现确定性诊断问题。": "No deterministic diagnostics found for the current symbol or cursor line.",
    "建议：": "Suggestion: ",
    "当前工作区尚未建立索引，暂时没有跨文件上下文。": "The workspace is not indexed yet, so there is no cross-file context.",
    "没有额外的相关上下文块。": "No additional related context blocks.",
    "代码块": "Code block",
    "生成中…": "Generating…",
    "已生成": "Generated",
    "不可用": "Unavailable",
    "正在请求模型，可随时取消。": "Requesting the model; you can cancel at any time.",
    "风险": "Risks",
    "建议": "Suggestions",
    "测试建议": "Test ideas",
    "暂无 AI 解读。": "No AI explanation yet.",
    "模型未返回可用解读。": "The model returned no usable explanation.",
    "已取消": "Cancelled",
    "AI 解读失败。": "AI explanation failed.",
    "读取符号上下文失败。": "Failed to load symbol context.",
    "跟随光标（关闭即固定当前符号）": "Follow cursor (turn off to pin the current symbol)",
    "跟随光标": "Follow cursor",
    "折叠全部区块": "Collapse all sections",
    "在侧边打开": "Open to the side",
    "关闭光标上下文": "Close symbol context",
    "跟随光标（点击固定当前符号）": "Following cursor (click to pin the current symbol)",
    "已固定当前符号（点击恢复跟随）": "Current symbol pinned (click to follow again)",
    "关闭跟随光标": "Disable follow cursor",
    "开启跟随光标": "Enable follow cursor",
    "光标上下文": "Symbol context",
  };
  const UI_PATTERNS = [
    [/^第 (\d+) 行$/, "Line $1"],
    [/^第 (\d+)–(\d+) 行$/, "Lines $1–$2"],
    [/^1 个错误$/, "1 error"],
    [/^1 个警告$/, "1 warning"],
    [/^当前文件有 1 个诊断错误$/, "1 diagnostic error in this file"],
    [/^当前文件有 1 个诊断警告$/, "1 diagnostic warning in this file"],
    [/^(\d+) 个错误$/, "$1 errors"],
    [/^(\d+) 个警告$/, "$1 warnings"],
    [/^调用 (\d+) · 被调 (\d+)$/, "Callers $1 · Callees $2"],
    [/^调用方 · (\d+)$/, "Callers · $1"],
    [/^被调用方 · (\d+)$/, "Callees · $1"],
    [/^当前文件有 (\d+) 个诊断错误$/, "$1 diagnostic errors in this file"],
    [/^当前文件有 (\d+) 个诊断警告$/, "$1 diagnostic warnings in this file"],
    [/^还有 (\d+) 条，请查看“问题”面板。$/, "$1 more; see the Problems panel."],
    [/^文件中另有 (\d+) 个问题未被当前符号覆盖。$/, "$1 additional issues in this file are not covered by the current symbol."],
    [/^“(.+)” 未定位到本地符号。可使用项目索引、检查文件类型，或把光标放到函数、类、方法、变量上。$/, "$1 could not be resolved to a local symbol. Use the project index, check the file type, or place the cursor on a function, class, method, or variable."],
    [/^(.+) · 第 (\d+) 行：/, "$1 · line $2: "],
    [/^(.+) · 第 (\d+) 行(.*)$/, "$1 · line $2$3"],
    [/^(.+) · 光标 (.+)$/, "$1 · cursor $2"],
  ];
  const UI_SKIP = "pre, code, .symbol-name, .sym-ref-name, .symbol-doc, .context-title, .context-path, .symbol-code, .diag-title, .diag-message, .sym-ref-path, .ai-summary, .ai-risk-title, .ai-risk-detail, .ai-list";
  const textOriginals = new WeakMap();
  const attrOriginals = new WeakMap();

  function translateCore(core) {
    if (state.language !== "en") return core;
    if (Object.prototype.hasOwnProperty.call(UI_EN, core)) return UI_EN[core];
    for (const [pattern, replacement] of UI_PATTERNS) {
      if (pattern.test(core)) return core.replace(pattern, replacement);
    }
    if (core.startsWith("建议：")) return "Suggestion: " + core.slice(3);
    return core;
  }

  function translateText(value) {
    const leading = (value.match(/^\s*/) || [""])[0];
    const trailing = (value.match(/\s*$/) || [""])[0];
    const core = value.trim();
    if (!core) return value;
    return leading + translateCore(core) + trailing;
  }

  function translateDom(root = document.body) {
    if (!root) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (node.parentElement && node.parentElement.closest(UI_SKIP)) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      if (!textOriginals.has(node)) textOriginals.set(node, node.nodeValue || "");
      const source = textOriginals.get(node) || "";
      const next = state.language === "en" ? translateText(source) : source;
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
        const next = state.language === "en" ? translateText(source) : source;
        if (element.getAttribute(attr) !== next) element.setAttribute(attr, next);
      }
    }
  }

  function applyLanguage() {
    document.documentElement.lang = state.language === "en" ? "en" : "zh-CN";
    document.title = state.language === "en" ? "Keryx Symbol Context" : "Keryx 光标上下文";
    translateDom(document.body);
  }

  function setLanguage(language) {
    state.language = language === "en" ? "en" : "zh";
    applyLanguage();
  }

  function kindLabel(kind) {
    if (state.language === "en") return KIND_LABELS_EN[kind] || kind || "Symbol";
    return KIND_LABELS[kind] || kind || "符号";
  }

  function resolutionLabel(resolution) {
    if (state.language === "en") return RESOLUTION_LABELS_EN[resolution] || resolution || "Symbol";
    return RESOLUTION_LABELS[resolution] || resolution || "符号";
  }

  function severityLabel(severity) {
    if (state.language === "en") return SEVERITY_LABELS_EN[severity] || severity || "Info";
    return SEVERITY_LABELS[severity] || severity || "提示";
  }

  function applyTheme(theme) {
    state.theme = theme === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = state.theme;
  }

  function setFollow(value) {
    state.follow = Boolean(value);
    const button = $("follow-toggle");
    if (!button) return;
    button.setAttribute("aria-pressed", String(state.follow));
    button.title = state.follow ? "跟随光标（点击固定当前符号）" : "已固定当前符号（点击恢复跟随）";
    button.setAttribute("aria-label", state.follow ? "关闭跟随光标" : "开启跟随光标");
    translateDom(document.body);
  }

  function setStatus() {
    const node = $("status");
    if (!node) return;
    if (state.loading) {
      node.textContent = "读取中…";
      node.className = "top-status";
    } else if (state.error) {
      node.textContent = "读取失败";
      node.className = "top-status bad";
    } else if (state.data && state.data.found) {
      const fileDiagnostics = Array.isArray(state.data.file_diagnostics)
        ? state.data.file_diagnostics
        : [];
      const errorCount = fileDiagnostics.filter((item) => item.severity === "error").length;
      if (errorCount) {
        node.textContent = `${errorCount} 个错误`;
        node.className = "top-status bad";
      } else if (fileDiagnostics.length) {
        node.textContent = `${fileDiagnostics.length} 个警告`;
        node.className = "top-status";
      } else {
        node.textContent = "已就绪";
        node.className = "top-status ok";
      }
    } else {
      node.textContent = "等待光标";
      node.className = "top-status";
    }
    translateDom(document.body);
  }

  function setLoading(loading) {
    state.loading = Boolean(loading);
    if (state.loading) {
      state.error = "";
      const error = $("error");
      if (error) error.classList.add("hidden");
    }
    const node = $("loading");
    if (node) node.classList.toggle("hidden", !state.loading);
    if (state.loading && !state.data) {
      const empty = $("empty-note");
      if (empty) empty.classList.add("hidden");
      const sections = $("sections");
      if (sections) sections.hidden = true;
    }
    setStatus();
  }

  function readSectionState() {
    try {
      const raw = localStorage.getItem(SECTION_KEY);
      const parsed = raw ? JSON.parse(raw) : {};
      return parsed && typeof parsed === "object" ? parsed : {};
    } catch (_error) {
      return {};
    }
  }

  function saveSectionState() {
    const values = {};
    document.querySelectorAll("details.insight-section").forEach((details) => {
      const key = details.dataset.section;
      if (key) values[key] = Boolean(details.open);
    });
    try {
      localStorage.setItem(SECTION_KEY, JSON.stringify(values));
    } catch (_error) {
      // Webviews may disable storage; the current UI still works.
    }
  }

  function restoreSections() {
    const saved = readSectionState();
    document.querySelectorAll("details.insight-section").forEach((details) => {
      const key = details.dataset.section;
      if (key && typeof saved[key] === "boolean") details.open = saved[key];
    });
  }

  function symRef(item) {
    const name = item.name || item.symbol || (state.language === "en" ? "Unnamed" : "未命名");
    const path = item.path || "";
    return `<button class="sym-ref" type="button" data-locate-path="${esc(path)}" data-locate-line="${esc(item.start_line || 1)}" data-locate-column="${esc(item.start_column || 1)}">
      <span class="sym-ref-kind">${esc(kindLabel(item.kind))}</span>
      <span class="sym-ref-name">${esc(name)}</span>
      <span class="sym-ref-path">${esc(path ? `${path}:${item.start_line || 1}` : "")}</span>
    </button>`;
  }

  function renderEmpty() {
    const empty = $("empty-note");
    const sections = $("sections");
    const error = $("error");
    if (state.loading) {
      if (sections) sections.hidden = true;
      if (empty) empty.classList.add("hidden");
      if (error) error.classList.add("hidden");
      return;
    }
    if (state.error) {
      if (error) {
        error.textContent = state.error;
        error.classList.remove("hidden");
      }
      if (sections) sections.hidden = true;
      if (empty) empty.classList.add("hidden");
      return;
    }
    if (error) error.classList.add("hidden");
    if (!state.data || !state.data.found) {
      if (sections) sections.hidden = true;
      if (empty) {
        empty.classList.remove("hidden");
        const word = state.data && state.data.word ? `“${state.data.word}”` : "当前光标";
        empty.textContent = state.data
          ? `${word} 未定位到本地符号。可使用项目索引、检查文件类型，或把光标放到函数、类、方法、变量上。`
          : "把光标放到一个符号上，或在编辑器中悬停后点击“打开完整上下文”。";
      }
      return;
    }
    const sectionsNode = $("sections");
    if (sectionsNode) sectionsNode.hidden = false;
    if (empty) empty.classList.add("hidden");
  }

  function renderHeader() {
    const data = state.data;
    const symbol = data && data.found ? data.symbol : null;
    const name = $("symbol-name");
    const kind = $("kind-badge");
    const resolution = $("symbol-resolution");
    const location = $("symbol-location");
    if (name) name.textContent = symbol ? symbol.name : (state.language === "en" ? "Symbol context" : "光标上下文");
    if (kind) {
      kind.textContent = symbol ? kindLabel(symbol.kind) : (state.language === "en" ? "Not selected" : "未选择");
      kind.hidden = !symbol;
    }
    if (resolution) {
      const resolutionText = symbol ? resolutionLabel(symbol.resolution) : "";
      resolution.textContent = symbol
        ? symbol.is_definition && symbol.resolution !== "definition"
          ? `${resolutionText}${state.language === "en" ? " · Definition" : " · 定义"}`
          : resolutionText
        : "";
    }
    if (location) {
      if (symbol) {
        const target = `${symbol.path || data.path}:${symbol.start_line || 1}`;
        const cursor = `${data.path}:${data.cursor.line}`;
        location.textContent = target === cursor ? target : `${target}${state.language === "en" ? " · cursor " : " · 光标 "}${cursor}`;
      } else {
        location.textContent = state.language === "en" ? "Waiting for cursor…" : "等待光标…";
      }
    }
  }

  function renderSymbol() {
    const data = state.data;
    const symbol = data && data.symbol;
    const target = $("symbol-body");
    const meta = $("symbol-meta");
    if (!target || !symbol) {
      if (target) target.innerHTML = "";
      if (meta) meta.textContent = "";
      return;
    }
    if (meta) {
      meta.textContent = symbol.start_line
        ? (state.language === "en"
          ? `Line ${symbol.start_line}${symbol.end_line && symbol.end_line !== symbol.start_line ? `–${symbol.end_line}` : ""}`
          : `第 ${symbol.start_line}${symbol.end_line && symbol.end_line !== symbol.start_line ? `–${symbol.end_line}` : ""} 行`)
        : "";
    }
    const parts = [];
    parts.push(`<pre class="symbol-code"><code>${esc(symbol.signature || symbol.name)}</code></pre>`);
    if (symbol.type) {
      parts.push(`<p class="muted"><b>类型</b> <code>${esc(symbol.type)}</code></p>`);
    }
    if (symbol.doc) {
      parts.push(`<p class="symbol-doc">${esc(symbol.doc)}</p>`);
    }
    if (data.enclosing) {
      parts.push(
        `<p class="muted"><span>${state.language === "en" ? "In" : "所在"}：</span>${esc(kindLabel(data.enclosing.kind))} ${esc(data.enclosing.name)} · <span>${state.language === "en" ? `Line ${esc(data.enclosing.start_line)}` : `第 ${esc(data.enclosing.start_line)} 行`}</span></p>`
      );
    }
    const targetPath = symbol.path || data.path;
    parts.push(`<dl class="meta-grid">
      <dt>位置</dt><dd><button class="sym-link" type="button" data-locate-path="${esc(targetPath)}" data-locate-line="${esc(symbol.start_line || 1)}" data-locate-column="${esc(symbol.start_column || 1)}">${esc(targetPath)}:${esc(symbol.start_line || 1)}</button></dd>
      <dt>来源</dt><dd>${esc(resolutionLabel(symbol.resolution))}</dd>
    </dl>`);
    if (symbol.code) {
      parts.push(
        `<details class="code-details"><summary>代码片段</summary><pre class="symbol-code"><code>${esc(symbol.code)}</code></pre></details>`
      );
    }
    if (data.candidates && data.candidates.length > 1) {
      parts.push('<p class="ai-label">同名候选</p>');
      parts.push(
        `<div>${data.candidates
          .map((item) => symRef(item))
          .join("")}</div>`
      );
    }
    target.innerHTML = parts.join("");
  }

  function renderRelations() {
    const data = state.data;
    const target = $("relations-body");
    const meta = $("relations-meta");
    if (!target || !data) return;
    const untrusted = data.relations_trusted === false;
    if (meta) {
      meta.textContent = untrusted
        ? "调用关系暂不可信"
        : `调用 ${data.callers_total || 0} · 被调 ${data.callees_total || 0}`;
    }
    const parts = [];
    if (data.callers && data.callers.length) {
      const title = untrusted ? "调用方 · 可能不完整" : `调用方 · ${esc(data.callers_total)}`;
      parts.push(
        `<div class="relation-group"><p class="relation-title">${title}</p>${data.callers.map(symRef).join("")}</div>`
      );
    } else {
      const title = untrusted ? "调用方 · 未完整解析" : "调用方 · 0";
      const note = untrusted
        ? "当前文件有诊断错误，不能确定是否存在更多调用方；这不是“没有调用方”。"
        : "没有找到调用方。";
      parts.push(`<div class="relation-group"><p class="relation-title">${title}</p><p class="relations-none">${note}</p></div>`);
    }
    if (data.callees && data.callees.length) {
      const title = untrusted ? "被调用方 · 可能不完整" : `被调用方 · ${esc(data.callees_total)}`;
      parts.push(
        `<div class="relation-group"><p class="relation-title">${title}</p>${data.callees.map(symRef).join("")}</div>`
      );
    } else {
      const title = untrusted ? "被调用方 · 未完整解析" : "被调用方 · 0";
      const note = untrusted
        ? "当前文件有诊断错误，不能确定是否存在更多被调用方。"
        : "没有找到被调用方。";
      parts.push(`<div class="relation-group"><p class="relation-title">${title}</p><p class="relations-none">${note}</p></div>`);
    }
    if (data.imports && data.imports.length) {
      parts.push(
        `<div class="relation-group"><p class="relation-title">相关 import</p><div class="tag-row">${data.imports.slice(0, 20).map((item) => `<span class="tag">${esc(item)}</span>`).join("")}</div></div>`
      );
    }
    if (data.related_files && data.related_files.length) {
      parts.push(
        `<div class="relation-group"><p class="relation-title">相关文件</p><div class="tag-row">${data.related_files.slice(0, 12).map((item) => `<button class="sym-link" type="button" data-locate-path="${esc(item)}" data-locate-line="1" data-locate-column="1"><span class="tag">${esc(item)}</span></button>`).join("")}</div></div>`
      );
    }
    target.innerHTML = parts.join("");
  }

  function renderFileDiagnostics() {
    const data = state.data;
    const node = $("file-error-banner");
    if (!node) return;
    const diagnostics = Array.isArray(data && data.file_diagnostics) ? data.file_diagnostics : [];
    const generate = $("generate-tests");
    const errorCount = diagnostics.filter((item) => item.severity === "error").length;
    if (generate) {
      generate.disabled = errorCount > 0;
      generate.title = errorCount
        ? "当前文件有诊断错误，生成的测试可能无法编译；请先修复"
        : "为当前符号生成单元测试";
    }
    if (!diagnostics.length) {
      node.classList.add("hidden");
      node.innerHTML = "";
      return;
    }
    const title = errorCount
      ? `当前文件有 ${errorCount} 个诊断错误`
      : `当前文件有 ${diagnostics.length} 个诊断警告`;
    const items = diagnostics
      .slice(0, 4)
      .map(
        (item) =>
          `<li>${esc(item.source || "诊断")}${item.code ? `(${esc(item.code)})` : ""} · 第 ${esc(item.line)} 行：${esc(item.message)}</li>`
      )
      .join("");
    const extra = diagnostics.length > 4 ? `<p class="file-diag-copy">还有 ${diagnostics.length - 4} 条，请查看“问题”面板。</p>` : "";
    node.innerHTML = `<div class="file-diag-title">${esc(title)}</div>
      <p class="file-diag-copy">调用关系可能不完整，生成的测试可能无法编译。请先处理这些诊断，再重新检查。</p>
      <ul>${items}</ul>${extra}
      <button class="btn" type="button" data-diagnose-file>分析当前文件错误</button>`;
    node.querySelector("[data-diagnose-file]")?.addEventListener("click", () => send({ type: "diagnoseFile" }));
    node.classList.remove("hidden");
  }

  function renderDiagnostics() {
    const data = state.data;
    const target = $("diagnostics-body");
    const meta = $("diagnostics-meta");
    if (!target || !data) return;
    const diagnostics = data.diagnostics;
    if (!diagnostics) {
      if (meta) meta.textContent = "";
      target.innerHTML = '<p class="diag-empty">未运行诊断。</p>';
      return;
    }
    const issues = Array.isArray(diagnostics.issues) ? diagnostics.issues : [];
    if (meta) meta.textContent = `${issues.length}`;
    const sources = Array.isArray(diagnostics.sources) ? diagnostics.sources : ["static"];
    const parts = [];
    parts.push(
      `<div class="tag-row">${sources.map((item) => `<span class="tag ran">${esc(item)}</span>`).join("")}${issues.length ? "" : '<span class="tag">无问题</span>'}</div>`
    );
    if (diagnostics.summary) {
      parts.push(`<p class="muted">${esc(diagnostics.summary)}</p>`);
    }
    if (!issues.length) {
      parts.push('<p class="diag-empty">当前符号与光标行未发现确定性诊断问题。</p>');
      if (diagnostics.file_issue_count > 0) {
        parts.push(`<p class="muted">文件中另有 ${esc(diagnostics.file_issue_count)} 个问题未被当前符号覆盖。</p>`);
      }
    } else {
      for (const issue of issues) {
        const severity = String(issue.severity || "info").toLowerCase();
        parts.push(`<div class="diag-item ${esc(severity)}">
          <div class="diag-meta">${esc(severityLabel(severity))} · 第 ${esc(issue.line || 0)} 行${issue.source ? ` · ${esc(issue.source)}` : ""}</div>
          <div class="diag-title">${esc(issue.title || "")}</div>
          ${issue.message ? `<div class="diag-message">${esc(issue.message)}</div>` : ""}
          ${issue.suggestion ? `<div class="diag-suggestion">建议：${esc(issue.suggestion)}</div>` : ""}
        </div>`);
      }
    }
    target.innerHTML = parts.join("");
  }

  function renderContext() {
    const data = state.data;
    const target = $("context-body");
    const meta = $("context-meta");
    if (!target || !data) return;
    const context = data.context;
    const blocks = context && Array.isArray(context.blocks) ? context.blocks : [];
    if (meta) meta.textContent = `${blocks.length}`;
    const parts = [];
    if (context && context.indexed === false) {
      parts.push('<p class="muted">当前工作区尚未建立索引，暂时没有跨文件上下文。</p>');
    }
    if (!blocks.length) {
      parts.push('<p class="muted">没有额外的相关上下文块。</p>');
    } else {
      for (const block of blocks) {
        const code = block.code || "";
        parts.push(`<details class="context-block">
          <summary><span class="context-title">${esc(block.symbol || "代码块")}</span><span class="context-path">${esc(block.path || "")}:${esc(block.start_line || 1)}</span></summary>
          <pre class="symbol-code"><code>${esc(code)}</code></pre>
        </details>`);
      }
    }
    target.innerHTML = parts.join("");
  }

  function renderAI() {
    const data = state.data;
    const target = $("ai-content");
    const meta = $("ai-meta");
    const run = $("ai-run");
    const cancel = $("ai-cancel");
    if (!target) return;
    const ai = data && data.ai;
    if (meta) {
      const warnings = state.aiMeta && Array.isArray(state.aiMeta.warnings) ? state.aiMeta.warnings : [];
      meta.textContent = state.aiLoading
        ? "生成中…"
        : ai
          ? "已生成"
          : state.aiError || warnings.length
            ? "不可用"
            : state.aiNotice
              ? state.aiNotice
              : "按需生成";
    }
    if (run) run.disabled = state.aiLoading || !data || !data.found;
    if (cancel) cancel.hidden = !state.aiLoading;
    if (state.aiLoading) {
      target.innerHTML = '<p class="muted">正在请求模型，可随时取消。</p>';
      return;
    }
    const parts = [];
    if (state.aiError) {
      parts.push(`<div class="error-box">${esc(state.aiError)}</div>`);
    }
    if (ai) {
      if (ai.summary) parts.push(`<p class="ai-summary">${esc(ai.summary)}</p>`);
      if (Array.isArray(ai.risks) && ai.risks.length) {
        parts.push('<p class="ai-label">风险</p>');
        for (const risk of ai.risks) {
          parts.push(`<div class="ai-risk ${esc(String(risk.severity || "medium").toLowerCase())}">
            <div class="ai-risk-title">${esc(risk.title || "风险")}</div>
            ${risk.detail ? `<div class="ai-risk-detail">${esc(risk.detail)}</div>` : ""}
          </div>`);
        }
      }
      if (Array.isArray(ai.suggestions) && ai.suggestions.length) {
        parts.push('<p class="ai-label">建议</p>');
        parts.push(`<ul class="ai-list">${ai.suggestions.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>`);
      }
      if (Array.isArray(ai.test_ideas) && ai.test_ideas.length) {
        parts.push('<p class="ai-label">测试建议</p>');
        parts.push(`<ul class="ai-list">${ai.test_ideas.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>`);
      }
      if (ai.model) {
        parts.push(`<p class="muted">${state.language === "en" ? "Model: " : "模型："}${esc(ai.model)}</p>`);
      }
    }
    if (state.aiNotice && !ai && !state.aiError) {
      parts.push(`<p class="muted">${esc(state.aiNotice)}</p>`);
    }
    if (!parts.length) {
      parts.push('<p class="muted">暂无 AI 解读。</p>');
    }
    target.innerHTML = parts.join("");
    translateDom(document.body);
  }

  function render() {
    renderHeader();
    renderFileDiagnostics();
    renderEmpty();
    if (state.data && state.data.found && state.data.symbol) {
      renderSymbol();
      renderRelations();
      renderDiagnostics();
      renderContext();
    }
    renderAI();
    setStatus();
    translateDom(document.body);
  }

  function send(message) {
    vscode.postMessage(message);
  }

  function bind() {
    $("follow-toggle")?.addEventListener("click", () => {
      setFollow(!state.follow);
      send({ type: "follow", value: state.follow });
    });
    $("collapse-all")?.addEventListener("click", () => {
      document.querySelectorAll("details.insight-section").forEach((details) => {
        details.open = false;
      });
      saveSectionState();
    });
    $("open-beside")?.addEventListener("click", () => send({ type: "openBeside" }));
    $("close")?.addEventListener("click", () => send({ type: "close" }));
    $("refresh")?.addEventListener("click", () => send({ type: "refresh" }));
    $("generate-tests")?.addEventListener("click", () => send({ type: "generateTests" }));
    $("open-assistant")?.addEventListener("click", () => send({ type: "openAssistant" }));
    $("ai-run")?.addEventListener("click", () => send({ type: "ai" }));
    $("ai-cancel")?.addEventListener("click", () => send({ type: "cancel-ai" }));
    document.addEventListener("click", (event) => {
      const button = event.target.closest("[data-locate-path]");
      if (!button) return;
      send({
        type: "locate",
        path: button.dataset.locatePath || "",
        line: Number(button.dataset.locateLine || 1),
        column: Number(button.dataset.locateColumn || 1),
      });
    });
    document.addEventListener(
      "toggle",
      (event) => {
        if (event.target instanceof HTMLDetailsElement && event.target.classList.contains("insight-section")) {
          saveSectionState();
        }
      },
      true
    );
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !event.defaultPrevented) send({ type: "close" });
    });
  }

  window.addEventListener("message", (event) => {
    const message = event.data || {};
    switch (message.type) {
      case "init":
        if (message.theme === "dark" || message.theme === "light") applyTheme(message.theme);
        if (message.language === "en" || message.language === "zh") setLanguage(message.language);
        setFollow(Boolean(message.follow));
        break;
      case "language":
        if (message.value === "en" || message.value === "zh") {
          setLanguage(message.value);
          render();
        }
        break;
      case "theme":
        if (message.value === "dark" || message.value === "light") applyTheme(message.value);
        break;
      case "follow":
        setFollow(Boolean(message.value));
        break;
      case "loading":
        setLoading(true);
        break;
      case "insight":
        state.data = message.data;
        state.meta = message.meta || null;
        state.loading = false;
        state.error = "";
        state.aiLoading = false;
        state.aiError = "";
        state.aiMeta = null;
        state.aiNotice = "";
        setLoading(false);
        render();
        break;
      case "insight-error":
        state.loading = false;
        state.error = String(message.error || "读取符号上下文失败。");
        setLoading(false);
        render();
        break;
      case "ai-loading":
        state.aiLoading = true;
        state.aiError = "";
        state.aiNotice = "";
        renderAI();
        break;
      case "ai":
        state.aiLoading = false;
        state.aiMeta = message.meta || null;
        state.aiError = message.error ? String(message.error) : "";
        state.aiNotice = "";
        if (
          message.meta &&
          message.meta.fallback &&
          (!message.ai || !message.ai.summary) &&
          !(Array.isArray(message.meta.warnings) && message.meta.warnings.length)
        ) {
          state.aiError = "模型未返回可用解读。";
        }
        if (state.data) state.data.ai = message.ai || null;
        renderAI();
        renderHeader();
        break;
      case "ai-cancelled":
        state.aiLoading = false;
        state.aiError = "";
        state.aiNotice = "已取消";
        renderAI();
        break;
      case "ai-error":
        state.aiLoading = false;
        state.aiError = String(message.error || "AI 解读失败。");
        renderAI();
        break;
    }
  });

  bind();
  restoreSections();
  setFollow(state.follow);
  applyTheme(state.theme);
  render();
  setLoading(false);
  send({ type: "ready" });
})();
