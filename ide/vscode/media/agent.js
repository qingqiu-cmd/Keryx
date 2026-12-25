(function () {
  const vscode = acquireVsCodeApi();
  const large = document.body.classList.contains("large");
  const PROMPT_MIN = 28;
  const PROMPT_DEFAULT = large ? 40 : 30;
  const PROMPT_STORAGE_KEY = `keryx-agent-prompt-height-${large ? "large" : "compact"}`;
  const state = {
    workspaces: [],
    workspace: "",
    status: null,
    editor: null,
    messages: [],
    busy: false,
    theme: localStorage.getItem("keryx-agent-theme") || "dark",
    promptHeight: PROMPT_DEFAULT,
  };

  const $ = (id) => document.getElementById(id);
  const esc = (value) => String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

  const modeLabels = {
    ask: "快捷问答",
    generate: "生成代码",
    review: "审查代码",
    explain: "解释代码",
    tests: "生成测试",
    docs: "API 文档",
    diagnose: "诊断错误",
  };

  let uiLanguage = "zh";
  try {
    uiLanguage = localStorage.getItem("keryx-agent-language") === "en" ? "en" : "zh";
  } catch (_error) {
    uiLanguage = "zh";
  }

  const UI_EN = {
    "连接中…": "Connecting…",
    "LLM 已连接": "LLM connected",
    "离线模式": "Offline mode",
    "切换深色/浅色": "Toggle dark/light",
    "切换主题": "Toggle theme",
    "切换语言": "Switch language",
    "在编辑器里打开大助手": "Open large assistant in editor",
    "打开大助手": "Open large assistant",
    "在编辑器里打开完整工作台": "Open full workbench in editor",
    "打开完整工作台": "Open full workbench",
    "工作区": "Workspace",
    "当前工作区": "Current workspace",
    "当前文件": "Current file",
    "当前编辑器文件": "Current editor file",
    "未打开文件": "No file open",
    "未打开支持的代码文件": "No supported code file open",
    "已选": "Selected",
    "当前有选区": "Selection active",
    "编辑当前文件": "Edit current file",
    "把当前编辑器文件载入 Keryx 编辑区": "Load the current editor file into the Keryx edit area",
    "折叠工作区": "Collapse workspace",
    "展开工作区": "Expand workspace",
    "本次对话": "This conversation",
    "清空本次对话": "Clear conversation",
    "当前对话（不保存）": "Current conversation (not saved)",
    "开始和 Keryx 聊天": "Start chatting with Keryx",
    "选择工作区，审查当前代码、生成测试和 API 文档；结果可以回到 VS Code 查看。": "Choose a workspace to review code, generate tests and API docs; results can be viewed back in VS Code.",
    "审查当前代码": "Review current code",
    "解释当前代码": "Explain current code",
    "生成代码": "Generate code",
    "Vivado 工程": "Vivado project",
    "调整输入框高度": "Resize composer",
    "拖动调整输入框高度，双击恢复默认": "Drag to resize; double-click to reset",
    "描述你想让 Keryx 做什么": "Describe what you want Keryx to do",
    "当前文件会自动作为上下文": "The current file is included as context",
    "快捷问答": "Quick Q&A",
    "审查代码": "Review code",
    "解释代码": "Explain code",
    "生成测试": "Generate tests",
    "API 文档": "API docs",
    "诊断错误": "Diagnose error",
    "发送": "Send",
    "操作": "Action",
    "处理中…": "Working…",
    "请先描述要生成什么。": "Describe what to generate first.",
    "请先输入问题。": "Enter a question first.",
    "请先粘贴错误信息。": "Paste an error first.",
    "在 VS Code 打开": "Open in VS Code",
    "编辑错误文件": "Edit error files",
    "在工作区编辑": "Edit in workspace",
    "复制完整代码": "Copy full code",
    "复制完整文档": "Copy full document",
    "已复制": "Copied",
    "给初学者的提示": "Beginner tip",
    "错误路径": "Error path",
    "最可能的原因": "Most likely cause",
    "错误路径分析": "Error-path analysis",
    "修改方法": "Fixes",
    "修改前后对照": "Before / after",
    "修改前": "Before",
    "修改后": "After",
    "修改后验证": "Verify",
    "接下来检查": "Next checks",
    "优化建议": "Suggestions",
    "置信度": "Confidence",
    "建议：": "Suggestion: ",
    "复杂度：": "Complexity: ",
    "涉及文件：": "Files involved: ",
  };

  const UI_PATTERNS = [
    [/^第 (\d+) 行 · /, "Line $1 · "],
    [/^优先检查第 (\d+) 行$/, "Check line $1 first"],
    [/^置信度 (\d+)%$/, "Confidence $1%"],
    [/^把 (.+) 载入 Keryx 编辑区$/, "Load $1 into the Keryx edit area"],
    [/^（(.+)当前编辑器代码）$/, "($1 current editor code)"],
    [/^第 (\d+) 行$/, "Line $1"],
  ];

  function translateCore(core) {
    if (uiLanguage !== "en") return core;
    if (Object.prototype.hasOwnProperty.call(UI_EN, core)) return UI_EN[core];
    for (const [pattern, replacement] of UI_PATTERNS) {
      if (pattern.test(core)) return core.replace(pattern, replacement);
    }
    if (core.startsWith("建议：")) return "Suggestion: " + core.slice(3);
    if (core.startsWith("复杂度：")) return "Complexity: " + core.slice(3);
    if (core.startsWith("涉及文件：")) return "Files involved: " + core.slice(5);
    return core;
  }

  function translatePhrase(value) {
    const leading = (value.match(/^\s*/) || [""])[0];
    const trailing = (value.match(/\s*$/) || [""])[0];
    const core = value.trim();
    if (!core) return value;
    return leading + translateCore(core) + trailing;
  }

  const textOriginals = new WeakMap();
  const attrOriginals = new WeakMap();
  const SKIP_TEXT = ".msg.user .bubble, pre, code, textarea, script, style";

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
      const next = uiLanguage === "en" ? translatePhrase(source) : source;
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
        const next = uiLanguage === "en" ? translatePhrase(source) : source;
        if (element.getAttribute(attr) !== next) element.setAttribute(attr, next);
      }
    }
  }

  function applyLanguage() {
    document.documentElement.lang = uiLanguage === "en" ? "en" : "zh-CN";
    document.body.dataset.uiLanguage = uiLanguage;
    const button = $("language-toggle");
    if (button) {
      const title = uiLanguage === "en" ? "切换到中文 / Switch to Chinese" : "切换到 English / Switch to English";
      button.title = title;
      button.setAttribute("aria-label", title);
    }
    translateDom(document.body);
  }

  function applyTheme(theme) {
    state.theme = theme === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = state.theme;
    const button = $("theme-toggle");
    if (button) button.textContent = state.theme === "dark" ? "☀" : "☾";
    localStorage.setItem("keryx-agent-theme", state.theme);
  }

  function setStatus(status) {
    const node = $("status");
    if (!node) return;
    if (!status) {
      node.textContent = "连接中…";
      node.className = "top-status";
      return;
    }
    const connected = status.provider === "llm";
    node.textContent = connected ? "LLM 已连接" : "离线模式";
    node.className = "top-status " + (connected ? "ok" : "bad");
    node.title = status.version ? `Keryx ${status.version} · ${status.provider}` : "";
    translateDom(document.body);
  }

  function setEditor(editor) {
    state.editor = editor;
    const label = $("editor-label");
    const chipName = $("file-chip-name");
    const selection = $("file-selection");
    if (editor && editor.file) {
      if (label) {
        label.textContent = `${editor.file}${editor.language ? " · " + editor.language : ""}`;
        label.title = editor.path || editor.file;
      }
      if (chipName) {
        chipName.textContent = editor.file;
        if (editor.path) chipName.title = editor.path;
      }
      if (selection) {
        selection.textContent = editor.hasSelection ? "已选" : "";
        selection.title = editor.hasSelection ? "当前有选区" : "";
      }
    } else {
      if (label) label.textContent = "未打开支持的代码文件";
      if (chipName) chipName.textContent = "未打开文件";
      if (selection) selection.textContent = "";
    }
    const editCurrent = $("edit-current");
    if (editCurrent) {
      const supported = Boolean(editor?.supported && editor?.path);
      editCurrent.hidden = !supported;
      editCurrent.disabled = !supported;
      editCurrent.title = supported
        ? `把 ${editor.file} 载入 Keryx 编辑区`
        : "请先在编辑器中打开受支持的代码文件";
    }
  }

  function setWorkspaces(workspaces, selected) {
    state.workspaces = Array.isArray(workspaces) ? workspaces : [];
    if (selected) state.workspace = selected;
    const select = $("workspace-select");
    if (select) {
      select.innerHTML = state.workspaces.length
        ? state.workspaces.map((workspace) => `<option value="${esc(workspace.path)}">${esc(workspace.name)}</option>`).join("")
        : `<option value="">当前文件</option>`;
      if (state.workspace && state.workspaces.some((workspace) => workspace.path === state.workspace)) {
        select.value = state.workspace;
      } else if (state.workspaces.length) {
        state.workspace = state.workspaces[0].path;
        select.value = state.workspace;
      }
    }
    const label = $("session-workspace");
    if (label) {
      const selectedWorkspace = state.workspaces.find((workspace) => workspace.path === state.workspace);
      label.textContent = selectedWorkspace ? selectedWorkspace.name : "当前工作区";
    }
  }

  function actionButtons(message, index, options) {
    const buttons = [];
    if (options.code) {
      buttons.push(`<button class="btn" data-action="open-code" data-index="${index}">在 VS Code 打开</button>`);
    }
    if (options.edit) {
      buttons.push(`<button class="btn primary" data-action="edit-files" data-index="${index}">编辑错误文件</button>`);
    }
    if (!large) {
      buttons.push(`<button class="btn" data-action="workspace" data-index="${index}">在工作区编辑</button>`);
    }
    buttons.push(`<button class="btn" data-action="open-full" data-index="${index}">打开完整工作台</button>`);
    return `<div class="actions">${buttons.join("")}</div>`;
  }


  function contentBlock(content, kind = "code", label = "复制完整代码") {
    const source = String(content || "");
    if (!source) return "";
    const bodyClass = kind === "markdown" ? "markdown" : "code";
    return `<div class="code-block">
      <div class="code-block-head">
        <button type="button" class="copy-code" data-action="copy-code" data-label="${esc(label)}" data-code="${esc(source)}" title="${esc(label)}">${esc(label)}</button>
      </div>
      <div class="code-scroll"><pre class="${bodyClass}">${esc(source)}</pre></div>
    </div>`;
  }

  function renderIssue(issue) {
    const line = issue.line ? `第 ${esc(issue.line)} 行 · ` : "";
    return `<div class="issue ${esc(issue.severity || "info")}">
      <div class="issue-title">${line}${esc(issue.title || "")}</div>
      <div class="issue-message">${esc(issue.message || "")}</div>
      ${issue.suggestion ? `<div class="issue-suggestion">建议：${esc(issue.suggestion)}</div>` : ""}
    </div>`;
  }

  function renderDiffBlock(code, label, kind) {
    const lines = String(code || "").replace(/\r\n/g, "\n").split("\n");
    return `<div class="diff-block ${kind}">
      <div class="diff-head">${esc(label)}</div>
      <div class="diff-lines">${lines.map((line) => `<div class="diff-line ${kind}"><span class="diff-gutter">${kind === "before" ? "-" : "+"}</span><code>${esc(line)}</code></div>`).join("")}</div>
    </div>`;
  }

  function renderDiagnose(data) {
    const causes = Array.isArray(data.likely_causes) ? data.likely_causes : [];
    const path = Array.isArray(data.error_path) ? data.error_path : [];
    const fixes = Array.isArray(data.fixes) ? data.fixes : [];
    const verification = Array.isArray(data.verification) ? data.verification : [];
    const checklist = Array.isArray(data.checklist) ? data.checklist : [];
    const example = data.example && data.example.before && data.example.after ? data.example : null;
    return `
      <div class="diag-summary">${esc(data.summary || "")}</div>
      ${data.focus_line ? `<div class="diag-focus"><span>优先检查第 ${esc(data.focus_line)} 行</span>${data.focus_code ? `<code>${esc(data.focus_code)}</code>` : ""}</div>` : ""}
      ${data.beginner_tip ? `<div class="diag-tip"><span class="diag-tip-label">给初学者的提示</span><span>${esc(data.beginner_tip)}</span></div>` : ""}
      ${path.length ? `<div class="diag-section"><div class="diag-section-title">错误路径</div><ol class="diag-path">${path.map((step, index) => `<li class="diag-step">
        <div class="diag-step-head"><span class="diag-step-num">${index + 1}</span><span class="diag-step-title">${esc(step.title || "")}</span></div>
        <div class="diag-step-detail">${esc(step.detail || "")}</div>
        ${step.evidence ? `<div class="diag-evidence">${esc(step.evidence)}</div>` : ""}
      </li>`).join("")}</ol></div>` : ""}
      ${causes.length ? `<div class="diag-section"><div class="diag-section-title">最可能的原因</div>${causes.map((cause) => `<div class="diag-cause">
        <div class="diag-cause-head"><b>${esc(cause.cause || "")}</b><span>置信度 ${Math.round(Number(cause.confidence || 0) * 100)}%</span></div>
        <div class="diag-cause-detail">${esc(cause.explanation || "")}</div>
      </div>`).join("")}</div>` : ""}
      ${fixes.length ? `<div class="diag-section diag-section-important"><div class="diag-section-title">修改方法</div><ol class="diag-fixes">${fixes.map((item) => `<li>${esc(item)}</li>`).join("")}</ol></div>` : ""}
      ${example ? `<div class="diag-section"><div class="diag-section-title">修改前后对照</div><div class="diff">${renderDiffBlock(example.before, "修改前", "before")}${renderDiffBlock(example.after, "修改后", "after")}</div></div>` : ""}
      ${verification.length ? `<div class="diag-section diag-section-important"><div class="diag-section-title">修改后验证</div><ul class="diag-verify">${verification.map((item) => `<li>${esc(item)}</li>`).join("")}</ul></div>` : ""}
      ${checklist.length ? `<div class="diag-section"><div class="diag-section-title">接下来检查</div><ul class="diag-verify">${checklist.map((item) => `<li>${esc(item)}</li>`).join("")}</ul></div>` : ""}
    `;
  }

  function renderAssistant(message, index) {
    if (message.error) {
      return `<div class="msg assistant"><div class="error-box">${esc(message.error)}</div><div class="msg-meta">${esc(modeLabels[message.mode] || message.mode || "")}</div></div>`;
    }
    const data = message.data || {};
    const mode = message.mode || "";
    let body = "";
    let code = "";
    let title = data.title || (mode === "diagnose" ? "错误路径分析" : modeLabels[mode]) || "Keryx";
    const warnings = message.meta && Array.isArray(message.meta.warnings) ? message.meta.warnings : [];
    const sourceFiles = Array.isArray(message.sourceFiles) ? message.sourceFiles : [];
    if (mode === "review") {
      const issues = Array.isArray(data.issues) ? data.issues : [];
      const optimizations = Array.isArray(data.optimizations) ? data.optimizations : [];
      body = `<div class="score">${esc(data.score ?? "?")}/100</div>
        <p>${esc(data.summary || "")}</p>
        ${issues.map(renderIssue).join("")}
        ${optimizations.length ? `<p><b>优化建议</b></p><ul>${optimizations.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>` : ""}`;
    } else if (mode === "generate") {
      code = data.code || "";
      body = `<p>${esc(data.explanation || "")}</p>
        ${contentBlock(code)}`;
    } else if (mode === "tests") {
      code = data.test_code || "";
      const cases = Array.isArray(data.cases) ? data.cases : [];
      body = `<p>${esc(data.title || "")}</p>
        ${cases.length ? `<ul>${cases.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>` : ""}
        ${contentBlock(code)}
        ${data.how_to_run ? `<p class="meta-line">${esc(data.how_to_run)}</p>` : ""}`;
    } else if (mode === "docs") {
      body = contentBlock(data.doc_markdown || "", "markdown", "复制完整文档");
    } else if (mode === "explain") {
      const points = Array.isArray(data.points) ? data.points : [];
      body = `<p>${esc(data.summary || "")}</p>
        ${points.length ? `<ul>${points.map((point) => `<li>${esc(point.text || "")}</li>`).join("")}</ul>` : ""}
        ${data.complexity ? `<p class="meta-line">复杂度：${esc(data.complexity)}</p>` : ""}`;
    } else if (mode === "diagnose") {
      body = renderDiagnose(data);
    } else if (mode === "ask") {
      const points = Array.isArray(data.points) ? data.points : [];
      body = `<p>${esc(data.answer || "")}</p>
        ${points.length ? `<ul>${points.map((point) => `<li>${esc(point)}</li>`).join("")}</ul>` : ""}`;
    } else {
      body = `<pre class="markdown">${esc(JSON.stringify(data, null, 2))}</pre>`;
    }
    return `<div class="msg assistant">
      <div class="card">
        <div class="card-head"><span class="card-title">${esc(title)}</span><span class="mode-badge">${esc(modeLabels[mode] || mode)}</span></div>
        <div class="card-body">${body}${sourceFiles.length ? `<div class="file-refs">涉及文件：${sourceFiles.map((file) => `<code>${esc(file.relative_path || file.path || "")}</code>`).join(" ")}</div>` : ""}${actionButtons(message, index, { code: Boolean(code), edit: sourceFiles.length > 0 })}${warnings.length ? `<div class="warn">${esc(warnings.join("\n"))}</div>` : ""}<div class="meta-line">${esc(message.meta && message.meta.provider ? `${message.meta.provider} · ${message.meta.model || ""}` : "")}</div></div>
      </div>
    </div>`;
  }

  function renderMessages() {
    const container = $("messages");
    const empty = $("empty");
    if (!container) return;
    container.querySelectorAll(".msg").forEach((node) => node.remove());
    if (!state.messages.length) {
      empty?.classList.remove("hidden");
      return;
    }
    empty?.classList.add("hidden");
    const html = state.messages.map((message, index) => {
      if (message.role === "user") {
        return `<div class="msg user"><div class="bubble">${esc(message.text)}</div><div class="msg-meta">${esc(modeLabels[message.mode] || message.mode)}</div></div>`;
      }
      if (message.role === "assistant") return renderAssistant(message, index);
      return `<div class="msg assistant"><div class="error-box">${esc(message.error || message.text || "")}</div></div>`;
    }).join("");
    container.insertAdjacentHTML("beforeend", html);
    container.scrollTop = container.scrollHeight;
    translateDom(document.body);
  }

  function setBusy(busy) {
    state.busy = Boolean(busy);
    const send = $("send");
    if (send) {
      send.disabled = state.busy;
      send.textContent = state.busy ? "·" : "↑";
    }
    const hint = $("toolbar-hint");
    if (hint) hint.textContent = state.busy ? "处理中…" : "Ctrl+Enter";
    translateDom(document.body);
  }

  function needsPrompt(mode) {
    return mode === "generate" || mode === "diagnose" || mode === "ask";
  }

  function run(mode) {
    if (state.busy) return;
    const promptNode = $("prompt");
    const prompt = promptNode ? promptNode.value.trim() : "";
    if (needsPrompt(mode) && !prompt) {
      promptNode?.focus();
      state.messages.push({
        role: "assistant",
        mode,
        error:
          mode === "generate"
            ? "请先描述要生成什么。"
            : mode === "ask"
              ? "请先输入问题。"
              : "请先粘贴错误信息。",
      });
      renderMessages();
      return;
    }
    const language = "auto";
    state.messages.push({ role: "user", mode, text: prompt || `（${modeLabels[mode] || mode}当前编辑器代码）` });
    renderMessages();
    if (promptNode) promptNode.value = "";
    setBusy(true);
    vscode.postMessage({ type: "run", mode, prompt, language, workspace: state.workspace });
  }

  function promptMaxHeight() {
    const panel = $("assistant-panel");
    const panelHeight = panel && panel.clientHeight > 0 ? panel.clientHeight : window.innerHeight;
    return Math.max(PROMPT_MIN + 24, Math.min(420, Math.round(panelHeight * 0.42)));
  }

  function applyPromptHeight(height, options = {}) {
    const prompt = $("prompt");
    if (!prompt) return;
    const max = promptMaxHeight();
    const numeric = Number(height);
    const value = Math.max(
      PROMPT_MIN,
      Math.min(max, Math.round(Number.isFinite(numeric) ? numeric : PROMPT_DEFAULT))
    );
    prompt.style.height = `${value}px`;
    prompt.style.maxHeight = `${max}px`;
    state.promptHeight = value;
    const resizer = $("composer-resizer");
    if (resizer) {
      resizer.setAttribute("aria-valuenow", String(value));
      resizer.setAttribute("aria-valuemin", String(PROMPT_MIN));
      resizer.setAttribute("aria-valuemax", String(max));
    }
    if (options.persist) localStorage.setItem(PROMPT_STORAGE_KEY, String(value));
    return value;
  }

  function initPromptResize() {
    const prompt = $("prompt");
    const resizer = $("composer-resizer");
    if (!prompt || !resizer) return;
    const saved = Number(localStorage.getItem(PROMPT_STORAGE_KEY));
    applyPromptHeight(Number.isFinite(saved) && saved > 0 ? saved : PROMPT_DEFAULT);
    window.addEventListener("resize", () => applyPromptHeight(state.promptHeight));
    let pointerId = null;
    let startY = 0;
    let startHeight = 0;
    const move = (event) => {
      if (pointerId === null || event.pointerId !== pointerId) return;
      applyPromptHeight(startHeight + startY - event.clientY);
      event.preventDefault();
    };
    const stop = (event) => {
      if (pointerId === null) return;
      pointerId = null;
      resizer.classList.remove("dragging");
      document.body.classList.remove("resizing-composer");
      if (event && event.pointerId !== undefined && resizer.hasPointerCapture?.(event.pointerId)) {
        resizer.releasePointerCapture(event.pointerId);
      }
      localStorage.setItem(PROMPT_STORAGE_KEY, String(state.promptHeight));
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", stop);
      window.removeEventListener("pointercancel", stop);
    };
    resizer.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      pointerId = event.pointerId;
      startY = event.clientY;
      startHeight = prompt.getBoundingClientRect().height;
      resizer.classList.add("dragging");
      document.body.classList.add("resizing-composer");
      resizer.setPointerCapture?.(event.pointerId);
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", stop);
      window.addEventListener("pointercancel", stop);
      event.preventDefault();
    });
    resizer.addEventListener("dblclick", () => applyPromptHeight(PROMPT_DEFAULT, { persist: true }));
    resizer.addEventListener("keydown", (event) => {
      let next = state.promptHeight;
      if (event.key === "ArrowUp") next += event.shiftKey ? 40 : 16;
      else if (event.key === "ArrowDown") next -= event.shiftKey ? 40 : 16;
      else if (event.key === "Home") next = PROMPT_MIN;
      else if (event.key === "End") next = promptMaxHeight();
      else return;
      event.preventDefault();
      applyPromptHeight(next, { persist: true });
    });
  }

  function bind() {
    document.querySelectorAll("[data-mode]").forEach((button) => {
      button.addEventListener("click", () => {
        const mode = button.dataset.mode;
        if ($("mode")) $("mode").value = mode;
        if (mode === "generate") $("prompt")?.focus();
        else run(mode);
      });
    });
    document.querySelectorAll("[data-action='vivado']").forEach((button) => {
      button.addEventListener("click", () => vscode.postMessage({ type: "openVivado", workspace: state.workspace }));
    });
    $("theme-toggle")?.addEventListener("click", () => applyTheme(state.theme === "dark" ? "light" : "dark"));
    $("language-toggle")?.addEventListener("click", () => {
      uiLanguage = uiLanguage === "en" ? "zh" : "en";
      try {
        localStorage.setItem("keryx-agent-language", uiLanguage);
      } catch (_error) {
        // Storage can be unavailable in restricted webviews.
      }
      applyLanguage();
      renderMessages();
      vscode.postMessage({ type: "setUiLanguage", language: uiLanguage });
    });
    $("open-large")?.addEventListener("click", () => vscode.postMessage({
      type: "openLarge",
      messages: state.messages,
      workspace: state.workspace,
    }));
    $("open-full")?.addEventListener("click", () => vscode.postMessage({ type: "openFull", workspace: state.workspace }));
    $("session-workbench")?.addEventListener("click", () => vscode.postMessage({ type: "openFull", workspace: state.workspace }));
    $("new-session")?.addEventListener("click", () => {
      state.messages = [];
      renderMessages();
    });
    $("send")?.addEventListener("click", () => run($("mode")?.value || "generate"));
    $("prompt")?.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        run($("mode")?.value || "generate");
      }
    });
    $("edit-current")?.addEventListener("click", () => {
      const editor = state.editor;
      if (!editor?.path) return;
      vscode.postMessage({
        type: "editFiles",
        files: [{ path: editor.path }],
        workspace: state.workspace,
      });
    });
    $("workspace-select")?.addEventListener("change", (event) => {
      state.workspace = event.target.value;
      vscode.postMessage({ type: "selectWorkspace", workspace: state.workspace });
      setWorkspaces(state.workspaces, state.workspace);
    });
    $("messages")?.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-action]");
      if (!button) return;
      const index = Number(button.dataset.index || "-1");
      const message = state.messages[index];
      const action = button.dataset.action;
      if (action === "copy-code") {
        const code = button.dataset.code || "";
        if (code) {
          vscode.postMessage({ type: "copyCode", code });
          const label = button.dataset.label || "复制完整代码";
          button.textContent = "已复制";
          window.setTimeout(() => {
            button.textContent = label;
          }, 1400);
        }
        return;
      }
      if (action === "edit-files") {
        const files = Array.isArray(message?.sourceFiles) ? message.sourceFiles : [];
        if (files.length) vscode.postMessage({ type: "editFiles", files, workspace: state.workspace });
        return;
      }
      if (action === "workspace") {
        vscode.postMessage({ type: "openFull", workspace: state.workspace });
        return;
      }
      if (action === "open-full") {
        vscode.postMessage({ type: "openFull", workspace: state.workspace, mode: message?.mode || "" });
        return;
      }
      if (action === "open-code" && message && message.data) {
        const data = message.data;
        const code = message.mode === "tests" ? data.test_code || "" : data.code || "";
        if (code) {
          vscode.postMessage({
            type: "openCode",
            code,
            language: data.language || "auto",
            title: data.title || modeLabels[message.mode] || "Keryx",
          });
        }
      }
    });
  }

  window.addEventListener("message", (event) => {
    const message = event.data || {};
    switch (message.type) {
      case "quickPrompt":
        if ($("mode")) $("mode").value = message.mode || "ask";
        if ($("prompt")) {
          $("prompt").value = message.prompt || "";
          $("prompt").focus();
        }
        break;
      case "init":
        if (message.uiLanguage === "en") {
          uiLanguage = "en";
        } else if (message.uiLanguage === "zh") {
          uiLanguage = "zh";
        }
        try {
          localStorage.setItem("keryx-agent-language", uiLanguage);
        } catch (_error) {
          // Storage can be unavailable in restricted webviews.
        }
        applyLanguage();
        if (message.theme === "dark" || message.theme === "light") applyTheme(message.theme);
        setStatus(message.status);
        setWorkspaces(message.workspaces, message.workspace);
        setEditor(message.editor);
        if (Array.isArray(message.messages)) {
          state.messages = message.messages;
          renderMessages();
        }
        break;
      case "workspaces":
        setWorkspaces(message.workspaces, message.workspace);
        break;
      case "editor":
        setEditor(message.editor);
        break;
      case "status":
        setStatus(message.status);
        break;
      case "busy":
        setBusy(message.busy);
        break;
      case "result":
        state.messages.push({
          role: "assistant",
          mode: message.mode,
          data: message.data,
          meta: message.meta,
          sourceFiles: message.sourceFiles,
        });
        setBusy(false);
        renderMessages();
        break;
      case "error":
        state.messages.push({ role: "assistant", mode: message.mode, error: message.error });
        setBusy(false);
        renderMessages();
        break;
    }
  });

  // Respect the IDE theme on first open; the explicit toggle still wins afterward.
  if (!localStorage.getItem("keryx-agent-theme")) {
    const dark = document.body.classList.contains("vscode-dark")
      || document.body.classList.contains("vscode-high-contrast")
      || window.matchMedia("(prefers-color-scheme: dark)").matches;
    applyTheme(dark ? "dark" : "light");
  } else {
    applyTheme(state.theme);
  }
  function initSessionsCollapse() {
    const toggle = $("sessions-collapse");
    if (!toggle) return;
    const key = "keryx-sessions-collapsed";
    const apply = (collapsed) => {
      document.body.classList.toggle("sessions-collapsed", Boolean(collapsed));
      toggle.setAttribute("aria-expanded", String(!collapsed));
      const label = collapsed ? "展开工作区" : "折叠工作区";
      toggle.title = label;
      toggle.setAttribute("aria-label", label);
      translateDom(document.body);
      try {
        localStorage.setItem(key, collapsed ? "1" : "0");
      } catch {
        // Storage can be unavailable in restricted webviews.
      }
    };
    let collapsed = false;
    try {
      collapsed = localStorage.getItem(key) === "1";
    } catch {
      collapsed = false;
    }
    apply(collapsed);
    toggle.addEventListener("click", () => {
      apply(!document.body.classList.contains("sessions-collapsed"));
    });
  }

  initSessionsCollapse();
  initPromptResize();
  bind();
  renderMessages();
  setStatus(null);
  vscode.postMessage({ type: "ready" });
})();
