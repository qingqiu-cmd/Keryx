/* Keryx front-end. No build step: plain DOM and fetch. */
(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  let vivadoAbort = null;

  const state = {
    view: "generate",
    health: null,
    lastGeneration: null,
    lastComplete: null,
    lastReview: null,
    lastExplain: null,
    lastTests: null,
    lastDocs: null,
    workspaceFiles: [],
    workspaceSessionId: "",
    workspacePreviewPath: "",
    copyStore: new Map(),
    codeCounter: 0,
    uiLanguage: (() => {
      try {
        return localStorage.getItem("keryx-ui-language") === "en" ? "en" : "zh";
      } catch (_error) {
        return "zh";
      }
    })(),
  };

  const VIEW_META = {
    generate: {
      title: "生成代码",
      subtitle: "输入需求，生成代码和解释。",
    },
    complete: {
      title: "代码补全",
      subtitle: "根据上下文生成补全建议。",
    },
    review: {
      title: "代码审查",
      subtitle: "检查问题，返回修改建议。",
    },
    explain: {
      title: "代码解释",
      subtitle: "解释结构、边界和复杂度。",
    },
    tests: {
      title: "单元测试",
      subtitle: "生成可运行的测试。",
    },
    docs: {
      title: "API 文档",
      subtitle: "生成 Markdown API 文档。",
    },
    diagnose: {
      title: "错误诊断",
      subtitle: "根据错误信息给出修复步骤。",
    },
    workspace: {
      title: "项目检查",
      subtitle: "检查多个文件之间的导入、导出和依赖。",
    },
    vivado: {
      title: "Vivado 工程",
      subtitle: "检查工程，查看日志、编译结果和修复步骤。",
    },
    history: {
      title: "历史记录",
      subtitle: "只保存操作记录，不保存代码正文。",
    },
  };

  const LANG_LABEL = {
    python: "Python",
    java: "Java",
    javascript: "JavaScript",
    cpp: "C++",
    auto: "自动识别",
    mixed: "多语言",
    text: "文本",
    verilog: "Verilog/SystemVerilog",
  };

  const EXT = {
    python: "py",
    java: "java",
    javascript: "js",
    cpp: "cpp",
  };

  const ACTION_LABEL = {
    generate: "生成代码",
    complete: "智能补全",
    review: "代码审查",
    explain: "代码解释",
    tests: "单元测试",
    docs: "API 文档",
    diagnose: "错误诊断",
    workspace: "项目检查",
    vivado: "Vivado 工程",
    vivado_bundle: "EGO1 打包",
  };

  const ACTION_ICON = {
    generate: "i-spark",
    complete: "i-complete",
    review: "i-review",
    explain: "i-explain",
    tests: "i-tests",
    docs: "i-docs",
    diagnose: "i-diagnose",
    workspace: "i-workspace",
    vivado: "i-chip",
    vivado_bundle: "i-chip",
  };

  const SEVERITY_LABEL = {
    critical: "严重",
    high: "高",
    medium: "中",
    low: "低",
    info: "提示",
  };

  const SEVERITY_PLAIN = {
    critical: "必须修复",
    high: "建议修复",
    medium: "需确认",
    low: "可选",
    info: "提示",
  };

  const CATEGORY_LABEL = {
    security: "安全",
    correctness: "正确性",
    performance: "性能",
    complexity: "复杂度",
    style: "风格",
    maintainability: "可维护性",
    syntax: "语法",
    general: "通用",
    imports: "导入",
    dependencies: "依赖",
    structure: "结构",
    symbols: "符号",
    includes: "头文件",
    project: "项目",
    log: "日志",
    tool: "真实工具",
    xdc: "XDC",
    rtl: "RTL",
    methodology: "方法学",
    timing: "时序",
    report: "报告",
  };

  const DEMO_BINARY = `from typing import List


def binary_search(nums: List[int], target: int) -> int:
    """在升序数组 nums 中查找 target，返回下标；不存在时返回 -1。"""
    left, right = 0, len(nums) - 1
    while left <= right:
        mid = left + (right - left) // 2
        if nums[mid] == target:
            return mid
        if nums[mid] < target:
            left = mid + 1
        else:
            right = mid - 1
    return -1


if __name__ == "__main__":
    assert binary_search([-1, 0, 3, 5, 9, 12], 9) == 4
    assert binary_search([-1, 0, 3, 5, 9, 12], 2) == -1
    print("binary_search: 示例通过")
`;

  const DEMO_LRU = `from collections import OrderedDict


class LRUCache:
    """容量有限的最近最少使用缓存。"""

    def __init__(self, capacity: int):
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._items: OrderedDict[int, int] = OrderedDict()

    def get(self, key: int) -> int:
        if key not in self._items:
            return -1
        self._items.move_to_end(key)
        return self._items[key]

    def put(self, key: int, value: int) -> None:
        if key in self._items:
            self._items.move_to_end(key)
            self._items[key] = value
            return
        self._items[key] = value
        if len(self._items) > self.capacity:
            self._items.popitem(last=False)


if __name__ == "__main__":
    cache = LRUCache(2)
    cache.put(1, 1)
    cache.put(2, 2)
    assert cache.get(1) == 1
    cache.put(3, 3)
    assert cache.get(2) == -1
    assert cache.get(3) == 3
    print("LRUCache: 示例通过")
`;

  const DEMO_REVIEW_BAD = `import sqlite3


def find_user(username, items=[]):
    conn = sqlite3.connect("app.db")
    query = f"SELECT * FROM users WHERE name = '{username}'"
    try:
        rows = conn.execute(query).fetchall()
    except:
        pass
    for row in items:
        items.append(row)
    return rows
`;

  const DEMO_REVIEW_CLEAN = `def add(a: int, b: int) -> int:
    """返回两个整数之和。"""
    return a + b
`;

  const DEMOS = {
    generate: {
      binary: {
        language: "python",
        prompt:
          "用 Python 实现二分查找。输入是升序整数数组和目标值，返回目标下标；不存在返回 -1。请处理空数组，并说明时间复杂度。",
      },
      lru: {
        language: "javascript",
        prompt:
          "用 JavaScript 实现一个固定容量的 LRU 缓存，提供 get(key) 和 put(key, value)，get 未命中返回 -1，请说明为什么操作是 O(1)。",
      },
      twosum: {
        language: "java",
        prompt:
          "用 Java 实现两数之和。输入整数数组 nums 和目标值 target，返回和为 target 的两个下标；如果不存在，返回空数组。",
      },
      quick: {
        language: "cpp",
        prompt:
          "用 C++ 实现快速排序。输入 std::vector<int>，原地排序并说明平均和最坏时间复杂度。",
      },
    },
    complete: {
      py: { language: "python", code: "def add(a, b):" },
      js: { language: "javascript", code: "function greet(name) {" },
      java: { language: "java", code: "public int add(int a, int b) {" },
      cpp: { language: "cpp", code: "int main() {" },
    },
    review: {
      issues: { language: "python", code: DEMO_REVIEW_BAD },
      clean: { language: "python", code: DEMO_REVIEW_CLEAN },
    },
    explain: {
      binary: { language: "python", code: DEMO_BINARY },
      lru: { language: "python", code: DEMO_LRU },
    },
    tests: {
      binary: {
        language: "python",
        code: DEMO_BINARY,
        requirement: "在升序数组中查找目标值；不存在时返回 -1。",
      },
      lru: {
        language: "python",
        code: DEMO_LRU,
        requirement: "容量有限的 LRU 缓存；淘汰最久未使用的键。",
      },
    },
    docs: {
      binary: { language: "python", code: DEMO_BINARY },
      lru: { language: "python", code: DEMO_LRU },
    },
    diagnose: {
      "py-name": {
        language: "python",
        error:
          'Traceback (most recent call last):\n  File "app.py", line 12, in <module>\n    print(total)\nNameError: name \'total\' is not defined',
        code: "print(total)",
      },
      "js-undef": {
        language: "javascript",
        error:
          "TypeError: Cannot read properties of undefined (reading 'name')\n    at getUser (app.js:8:21)",
        code: "const name = user.name;",
      },
      "java-npe": {
        language: "java",
        error:
          'Exception in thread "main" java.lang.NullPointerException: Cannot invoke "String.length()" because "name" is null\n    at Main.main(Main.java:5)',
        code: "int length = name.length();",
      },
      "cpp-segv": {
        language: "cpp",
        error: "Segmentation fault (core dumped)\nProgram terminated with signal SIGSEGV, Segmentation fault.",
        code: "int* value = nullptr;\n*value = 42;",
      },
    },
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function providerText(value) {
    return value === "llm" ? "LLM 已连接" : "离线演示";
  }

  function formatMs(value) {
    const number = Number(value || 0);
    if (number < 1000) return `${number} ms`;
    return `${(number / 1000).toFixed(1)} s`;
  }

  function formatDate(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value || "";
    return date.toLocaleString("zh-CN", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function toast(message, kind = "info") {
    const element = $("#toast");
    if (!element) return;
    element.textContent = message;
    element.classList.toggle("error", kind === "error");
    element.classList.add("show");
    window.clearTimeout(toast._timer);
    toast._timer = window.setTimeout(() => {
      element.classList.remove("show");
    }, 3000);
  }

  async function api(path, options = {}) {
    const config = {
      method: options.method || "GET",
      headers: {},
    };
    if (options.body !== undefined) {
      config.headers["Content-Type"] = "application/json";
      config.body = JSON.stringify(options.body);
    }
    if (state.uiLanguage === "en") config.headers["X-Keryx-UI-Language"] = "en";

    let response;
    try {
      response = await fetch(path, config);
    } catch (error) {
      throw new Error("无法连接后端。请确认服务已启动，并在项目目录运行 python -m uvicorn app.main:app --reload --port 8000。");
    }

    let payload = null;
    const text = await response.text();
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch (_error) {
        payload = null;
      }
    }

    if (!response.ok) {
      const message =
        payload?.error?.message ||
        payload?.detail ||
        `请求失败（HTTP ${response.status}）。`;
      throw new Error(message);
    }
    if (!payload) {
      throw new Error("后端返回了空响应。");
    }
    if (payload.ok === false) {
      throw new Error(payload?.error?.message || "请求失败。");
    }
    return payload;
  }

  // ------------------------------------------------------------------
  // Theme, navigation, health
  // ------------------------------------------------------------------
  function applyTheme(theme) {
    const normalized = theme === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = normalized;
    const use = $("#theme-icon use");
    if (use) {
      // In dark mode, show the sun (the action is "switch to light").
      use.setAttribute("href", normalized === "dark" ? "#i-sun" : "#i-moon");
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", normalized === "dark" ? "#1f2328" : "#f5f5f5");
    try {
      localStorage.setItem("keryx-theme-v3", normalized);
    } catch (_error) {
      /* private mode or file protocol: ignore */
    }
  }

  function initTheme() {
    let saved = "";
    try {
      saved = localStorage.getItem("keryx-theme-v3") || "";
    } catch (_error) {
      saved = "";
    }
    applyTheme(saved || "dark");
    const toggle = $("#theme-toggle");
    if (toggle) {
      toggle.addEventListener("click", () => {
        applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
      });
    }
  }

  function updateOfflineNotice() {
    const notice = $("#global-notice");
    const noticeText = $("#global-notice-text");
    if (!notice || !noticeText) return;
    const provider = state.health?.provider === "llm" ? "llm" : "offline";
    if (provider !== "offline") {
      notice.hidden = true;
      return;
    }
    notice.hidden = false;
    noticeText.textContent =
      state.view === "vivado"
        ? "Vivado 检查使用本地工程和 Vivado 工具链。模型不参与诊断。"
        : "当前为离线演示模式：在项目根目录 .env 中配置模型后重启。";
  }

  function renderHealth(health) {
    state.health = health;
    const provider = health.provider === "llm" ? "llm" : "offline";
    const dot = $("#provider-pill .status-dot");
    const pill = $("#provider-pill");
    const text = $("#provider-text");
    const statusDot = $("#status-dot");
    const statusTitle = $("#status-title");
    const statusNote = $("#status-note");
    const notice = $("#global-notice");
    const noticeText = $("#global-notice-text");
    const barMode = $("#statusbar-mode");
    const barDot = $("#statusbar-dot");

    if (pill) {
      pill.classList.remove("offline", "llm");
      pill.classList.add(provider);
      pill.title = health.note || "";
    }
    if (dot) {
      dot.classList.remove("offline", "llm");
      dot.classList.add(provider);
    }
    if (text) text.textContent = providerText(provider);
    if (statusDot) {
      statusDot.classList.remove("offline", "llm");
      statusDot.classList.add(provider);
    }
    if (statusTitle) {
      statusTitle.textContent = provider === "llm" ? "大模型已连接" : "离线演示模式";
    }
    if (statusNote) {
      statusNote.textContent = health.note || "";
    }
    if (barMode) barMode.textContent = provider === "llm" ? "LLM 已连接" : "离线演示";
    if (barDot) {
      barDot.classList.remove("offline", "llm");
      barDot.classList.add(provider);
    }
    updateOfflineNotice();
  }

  async function loadHealth() {
    try {
      const payload = await api("/api/health");
      renderHealth(payload.data);
      return true;
    } catch (error) {
      const statusTitle = $("#status-title");
      if (statusTitle) statusTitle.textContent = "后端未连接";
      const providerText = $("#provider-text");
      if (providerText) providerText.textContent = "未连接";
      const barMode = $("#statusbar-mode");
      if (barMode) barMode.textContent = "未连接";
      const providerPill = $("#provider-pill");
      if (providerPill) {
        providerPill.classList.add("offline");
        providerPill.title = error.message;
      }
      toast(error.message, "error");
      return false;
    }
  }

  function setView(name, options = {}) {
    const target = VIEW_META[name] ? name : "generate";
    state.view = target;

    $$(".nav-item").forEach((button) => {
      const active = button.dataset.nav === target;
      button.classList.toggle("active", active);
      if (active) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });

    $$(".view").forEach((section) => {
      section.classList.toggle("active", section.dataset.view === target);
    });

    const meta = VIEW_META[target];
    const title = $("#page-title");
    const subtitle = $("#page-subtitle");
    if (title) title.textContent = meta.title;
    if (subtitle) subtitle.textContent = meta.subtitle;
    document.title = `${meta.title} · Keryx`;
    const inspectorView = $("#inspector-view");
    if (inspectorView) inspectorView.textContent = meta.title;
    const hasForm = Boolean(document.querySelector(".view.active form"));
    const toolbarRun = $("#toolbar-run");
    const toolbarClear = $("#toolbar-clear");
    if (toolbarRun) toolbarRun.disabled = !hasForm;
    if (toolbarClear) toolbarClear.disabled = !hasForm;

    if (!options.silent) {
      window.history.replaceState(null, "", `#${target}`);
    }
    updateOfflineNotice();
    if (target === "history") {
      loadHistory();
    }
    if (!options.noScroll) {
      $("#main")?.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  // ------------------------------------------------------------------
  // Markdown + code panels
  // ------------------------------------------------------------------
  function renderMarkdown(text) {
    const value = String(text || "");
    if (window.marked && window.DOMPurify) {
      try {
        const html = window.marked.parse(value, { gfm: true, breaks: true });
        return window.DOMPurify.sanitize(html);
      } catch (_error) {
        /* fall through to a plain-text fallback */
      }
    }
    return `<p>${escapeHtml(value).replaceAll("\n", "<br>")}</p>`;
  }

  function highlight(container) {
    if (window.Prism && container) {
      try {
        window.Prism.highlightAllUnder(container);
      } catch (_error) {
        /* Syntax highlighting is a progressive enhancement. */
      }
    }
  }

  function codePanel(code, language, options = {}) {
    const key = `code-${++state.codeCounter}`;
    const resolvedLanguage = language || "python";
    const label = LANG_LABEL[resolvedLanguage] || resolvedLanguage;
    const name = options.name || "keryx-code";
    state.copyStore.set(key, { code: code || "", language: resolvedLanguage, name });

    return `
      <div class="code-panel ${options.compact ? "compact" : ""}" data-code-panel="${key}">
        <div class="code-toolbar">
          <div class="code-toolbar-left">
            <span class="code-dots" aria-hidden="true"><i></i><i></i><i></i></span>
            <span class="code-lang">${escapeHtml(label)}</span>
          </div>
          <div class="code-actions">
            <button class="code-button" type="button" data-copy-key="${key}" title="复制代码" aria-label="复制代码">
              <svg class="icon"><use href="#i-copy"></use></svg>
            </button>
            <button class="code-button" type="button" data-download-key="${key}" title="下载代码" aria-label="下载代码">
              <svg class="icon"><use href="#i-download"></use></svg>
            </button>
          </div>
        </div>
        <pre class="code-scroll"><code class="language-${escapeHtml(resolvedLanguage)}">${escapeHtml(code || "")}</code></pre>
      </div>
    `;
  }

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (_error) {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      textarea.setAttribute("readonly", "");
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      textarea.remove();
    }
  }

  function downloadText(filename, text, mime = "text/plain;charset=utf-8") {
    const blob = new Blob([text], { type: mime });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 500);
  }

  async function streamRequest(path, body, onEvent, signal) {
    let response;
    try {
      response = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal,
      });
    } catch (error) {
      if (error?.name === "AbortError") throw error;
      throw new Error("无法连接后端。请确认服务已启动。");
    }
    if (!response.ok) {
      let message = `请求失败（HTTP ${response.status}）。`;
      try {
        const payload = await response.json();
        message = payload?.error?.message || payload?.detail || message;
      } catch (_error) {
        // Keep the HTTP fallback.
      }
      throw new Error(message);
    }
    if (!response.body) {
      throw new Error("浏览器不支持流式响应。");
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let boundary;
      while ((boundary = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        let event = "message";
        const dataLines = [];
        for (const line of block.split("\n")) {
          if (line.startsWith("event:")) event = line.slice(6).trim();
          else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
        }
        if (!dataLines.length) continue;
        let payload;
        try {
          payload = JSON.parse(dataLines.join("\n"));
        } catch (_error) {
          continue;
        }
        onEvent(event, payload);
      }
    }
  }

  function renderWarnings(meta) {
    const warnings = meta?.warnings || [];
    if (!warnings.length) return "";
    return `
      <div class="warnings">
        <strong>运行提示</strong>
        <ul>${warnings.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
      </div>
    `;
  }

  function renderBadges(meta, data = {}, bare = false) {
    const badges = [];
    badges.push(
      `<span class="badge ${meta?.provider === "llm" ? "model" : "warn"}">${escapeHtml(
        meta?.provider === "llm" ? "LLM" : "离线演示"
      )}</span>`
    );
    if (data.language) badges.push(`<span class="badge">${escapeHtml(LANG_LABEL[data.language] || data.language)}</span>`);
    if (data.from_template) badges.push('<span class="badge accent">已验证模板</span>');
    if (meta?.fallback) badges.push('<span class="badge warn">已回退离线</span>');
    if (meta?.elapsed_ms !== undefined) badges.push(`<span class="badge">${formatMs(meta.elapsed_ms)}</span>`);
    return bare ? badges.join("") : `<div class="badge-row">${badges.join("")}</div>`;
  }

  function renderSteps(steps) {
    if (!Array.isArray(steps) || !steps.length) return "";
    return `
      <div class="result-section">
        <h4 class="section-label">Agent 执行轨迹</h4>
        <div class="steps">
          ${steps
            .map(
              (step, index) => `
                <div class="step">
                  <span class="step-num">${String(index + 1).padStart(2, "0")}</span>
                  <div>
                    <div class="step-title">${escapeHtml(step.title || "")}</div>
                    <div class="step-detail">${escapeHtml(step.detail || "")}</div>
                  </div>
                </div>
              `
            )
            .join("")}
        </div>
      </div>
    `;
  }

  function renderKnowledge(retrieval) {
    if (!Array.isArray(retrieval) || !retrieval.length) return "";
    return `
      <div class="result-section">
        <details class="details-card">
          <summary>参考规范（${retrieval.length} 条）</summary>
          <div style="margin-top:10px; display:grid; gap:9px;">
            ${retrieval
              .map(
                (item) => `
                  <div>
                    <div class="issue-title">${escapeHtml(item.title || "")}</div>
                    <div class="issue-message">${escapeHtml(item.content || "")}</div>
                  </div>
                `
              )
              .join("")}
          </div>
        </details>
      </div>
    `;
  }

  function skeleton(label, code = true) {
    return `
      <div class="result-loading" aria-busy="true">
        <p class="hint">${escapeHtml(label)}</p>
        <div class="skeleton h26 w45 space"></div>
        <div class="skeleton w30 space"></div>
        <div class="skeleton w75 space"></div>
        <div class="skeleton w60 space"></div>
        ${code ? '<div class="skeleton code"></div>' : ""}
      </div>
    `;
  }

  function revealResult(container) {
    if (!container) return;
    window.requestAnimationFrame(() => {
      if (container.hidden) return;
      const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      container.scrollIntoView({
        behavior: reduce ? "auto" : "smooth",
        block: "start",
      });
    });
  }

  function showError(container, error) {
    container.innerHTML = `
      <div class="result-error">
        <h3>检查失败</h3>
        <p>${escapeHtml(error?.message || String(error))}</p>
      </div>
    `;
    revealResult(container);
  }

  function setLoading(button, loading) {
    if (!button) return;
    button.disabled = loading;
    button.classList.toggle("is-loading", loading);
  }

  // ------------------------------------------------------------------
  // Generation
  // ------------------------------------------------------------------
  function transferActions() {
    return `
      <div class="result-actions">
        <button class="btn btn-mini" type="button" data-transfer="review">
          <svg class="icon"><use href="#i-review"></use></svg>审查这段代码
        </button>
        <button class="btn btn-mini" type="button" data-transfer="tests">
          <svg class="icon"><use href="#i-tests"></use></svg>生成单元测试
        </button>
        <button class="btn btn-mini" type="button" data-transfer="docs">
          <svg class="icon"><use href="#i-docs"></use></svg>生成 API 文档
        </button>
        <button class="btn btn-mini" type="button" data-transfer="explain">
          <svg class="icon"><use href="#i-explain"></use></svg>解释代码
        </button>
      </div>
    `;
  }

  function renderGeneration(data, meta) {
    const code = data.code || "";
    const hasCode = Boolean(code.trim());
    const followUps = Array.isArray(data.follow_ups) ? data.follow_ups : [];

    return `
      <div class="result-head">
        <div class="result-title-wrap">
          <h3>${escapeHtml(data.title || "生成结果")}</h3>
          <p class="result-subtitle">${escapeHtml(data.explanation ? "代码、思路和风险一起交付。" : "已生成结果。")}</p>
          ${renderBadges(meta, data)}
        </div>
      </div>
      ${renderWarnings(meta)}
      ${
        hasCode
          ? codePanel(code, data.language, { name: "keryx-generated" })
          : '<div class="note-box warn">未返回代码。查看 explanation；可能是安全拒绝或需求不完整。</div>'
      }
      ${hasCode ? transferActions() : ""}
      ${
        data.explanation
          ? `<div class="result-section"><h4 class="section-label">实现思路</h4><div class="markdown">${renderMarkdown(data.explanation)}</div></div>`
          : ""
      }
      ${renderSteps(data.steps)}
      ${renderKnowledge(data.retrieval)}
      ${
        followUps.length
          ? `<div class="result-section"><h4 class="section-label">可以继续追问</h4><div class="chip-row">${followUps
              .map(
                (item) =>
                  `<button class="chip" type="button" data-follow-up="${escapeHtml(item)}">${escapeHtml(item)}</button>`
              )
              .join("")}</div></div>`
          : ""
      }
    `;
  }

  function updatePromptCount() {
    const input = $("#generate-prompt");
    const count = $("#prompt-count");
    if (input && count) count.textContent = String(input.value.length);
  }

  function fillGenerate(key) {
    const demo = DEMOS.generate[key];
    if (!demo) return false;
    const prompt = $("#generate-prompt");
    const language = $("#generate-language");
    if (prompt) prompt.value = demo.prompt;
    if (language) language.value = demo.language;
    updatePromptCount();
    return true;
  }

  async function submitGenerate(event) {
    event.preventDefault();
    const prompt = $("#generate-prompt")?.value.trim() || "";
    const output = $("#generate-output");
    const button = $("#generate-submit");
    if (!prompt) {
      toast("输入需求。", "error");
      $("#generate-prompt")?.focus();
      return;
    }

    setLoading(button, true);
    output.innerHTML = skeleton("正在解析需求、检索规范、生成并做静态检查……");
    try {
      const payload = await api("/api/generate", {
        method: "POST",
        body: {
          prompt,
          language: $("#generate-language")?.value || "auto",
          context: $("#generate-context")?.value || "",
        },
      });
      state.lastGeneration = {
        code: payload.data.code || "",
        language: payload.data.language || "auto",
        prompt,
        title: payload.data.title || "生成结果",
      };
      output.innerHTML = renderGeneration(payload.data, payload.meta);
      highlight(output);
      revealResult(output);
      loadHealth();
      if (payload.data.task === "generic" && state.health?.provider === "offline") {
        toast("离线模式未识别该任务，已生成骨架。接入模型后生成完整实现。", "info");
      }
    } catch (error) {
      showError(output, error);
    } finally {
      setLoading(button, false);
    }
  }

  function transferFromGeneration(target) {
    const generation = state.lastGeneration;
    if (!generation || !generation.code) {
      toast("没有可复用代码。先生成一次。", "error");
      return;
    }
    const code = generation.code;
    const language = generation.language || "python";
    if (target === "review") {
      $("#review-code").value = code;
      $("#review-language").value = language;
      setView("review");
      toast("已填入代码，点击“开始审查”。");
    } else if (target === "explain") {
      $("#explain-code").value = code;
      $("#explain-language").value = language;
      setView("explain");
      toast("已填入代码，点击“解释代码”。");
    } else if (target === "tests") {
      $("#tests-code").value = code;
      $("#tests-requirement").value = generation.prompt;
      $("#tests-language").value = language;
      setView("tests");
      toast("已填入代码和需求，点击“生成单元测试”。");
    } else if (target === "docs") {
      $("#docs-code").value = code;
      $("#docs-language").value = language;
      setView("docs");
      toast("已填入代码，点击“生成 API 文档”。");
    }
  }

  // ------------------------------------------------------------------
  // Completion
  // ------------------------------------------------------------------
  function renderComplete(data, meta) {
    const suggestions = data.suggestions || [];
    return `
      <div class="result-head">
        <div class="result-title-wrap">
          <h3>补全建议</h3>
          <p class="result-subtitle">补全内容会追加到光标前代码的末尾；点击“应用到编辑区”即可插入。</p>
          ${renderBadges(meta, data)}
        </div>
      </div>
      ${renderWarnings(meta)}
      ${
        suggestions.length
          ? `<div class="result-section"><h4 class="section-label">候选补全</h4><div class="suggestion-list">${suggestions
              .map(
                (item, index) => `
                <div class="suggestion-card">
                  <div class="suggestion-top">
                    <div>
                      <div class="suggestion-label">${escapeHtml(item.label || "补全")}</div>
                      <div class="suggestion-detail">${escapeHtml(item.detail || "")}</div>
                    </div>
                    <button class="btn btn-mini" type="button" data-apply-suggestion="${index}">应用到编辑区</button>
                  </div>
                  <pre class="suggestion-preview">${escapeHtml(item.text || "")}</pre>
                </div>
              `
              )
              .join("")}</div></div>`
          : '<div class="note-box">当前上下文不足以推断补全。试着输入函数头或代码块开头，或配置大模型。</div>'
      }
      ${
        data.naming_tips?.length
          ? `<div class="result-section"><h4 class="section-label">命名建议</h4><ul class="naming-tips">${data.naming_tips
              .map((tip) => `<li>${escapeHtml(tip)}</li>`)
              .join("")}</ul></div>`
          : ""
      }
    `;
  }

  async function submitComplete(event) {
    event.preventDefault();
    const code = $("#complete-code")?.value || "";
    const output = $("#complete-output");
    const button = $("#complete-submit");
    if (!code.trim()) {
      toast("输入光标前的代码。", "error");
      $("#complete-code")?.focus();
      return;
    }

    setLoading(button, true);
    output.innerHTML = skeleton("正在根据当前代码块推测补全……", true);
    try {
      const payload = await api("/api/complete", {
        method: "POST",
        body: { code, language: $("#complete-language")?.value || "auto" },
      });
      state.lastComplete = payload.data;
      output.innerHTML = renderComplete(payload.data, payload.meta);
      highlight(output);
      revealResult(output);
    } catch (error) {
      showError(output, error);
    } finally {
      setLoading(button, false);
    }
  }

  function applySuggestion(index) {
    const suggestion = state.lastComplete?.suggestions?.[index];
    if (!suggestion) return;
    const textarea = $("#complete-code");
    if (!textarea) return;
    textarea.value += suggestion.text || "";
    textarea.selectionStart = textarea.selectionEnd = textarea.value.length;
    textarea.focus();
    toast("已插入补全内容。");
  }

  // ------------------------------------------------------------------
  // Review
  // ------------------------------------------------------------------
  function renderReview(data, meta) {
    const score = Math.max(0, Math.min(100, Number(data.score || 0)));
    const scoreClass = score >= 80 ? "high" : score >= 60 ? "mid" : "low";
    const issues = data.issues || [];
    const metrics = data.metrics || {};
    const metricParts = [];
    if (metrics.lines !== undefined) metricParts.push(`<span class="metric-pill"><b>${metrics.lines}</b> 行</span>`);
    if (metrics.functions) metricParts.push(`<span class="metric-pill"><b>${metrics.functions}</b> 函数</span>`);
    if (metrics.classes) metricParts.push(`<span class="metric-pill"><b>${metrics.classes}</b> 类</span>`);
    if (metrics.max_complexity) metricParts.push(`<span class="metric-pill"><b>${metrics.max_complexity}</b> 最大圈复杂度</span>`);

    return `
      <div class="result-head">
        <div class="result-title-wrap">
          <h3>审查报告</h3>
          <p class="result-subtitle">评分是启发式规则加权结果，不是安全认证；请结合测试和人工审查。</p>
          ${renderBadges(meta, data)}
        </div>
      </div>
      ${renderWarnings(meta)}
      <div class="review-summary-grid">
        <div class="score-ring ${scoreClass}" style="--score:${score}">
          <div class="score-value"><strong>${score}</strong><span>启发式评分</span></div>
        </div>
        <div class="review-summary-copy">
          <h4>整体判断</h4>
          <div class="markdown">${renderMarkdown(data.summary || "暂无总结。")}</div>
          <div class="metrics-row">${metricParts.join("")}</div>
        </div>
      </div>
      ${
        issues.length
          ? `<div class="result-section"><h4 class="section-label">发现问题（${issues.length} 个）</h4><div class="issue-list">${issues
              .map((issue) => {
                const severity = issue.severity || "info";
                const line = Number(issue.line || 0);
                return `
                  <article class="issue-card sev-${escapeHtml(severity)}">
                    <div class="issue-top">
                      <span class="severity-badge ${escapeHtml(severity)}">${escapeHtml(SEVERITY_LABEL[severity] || severity)}</span>
                      <span class="issue-title">${escapeHtml(issue.title || "问题")}</span>
                      ${line > 0 ? `<span class="issue-line">L${line}</span>` : '<span class="issue-line">整体</span>'}
                      <span class="issue-source">${escapeHtml(issue.source === "llm" ? "模型补充" : "静态规则")}</span>
                    </div>
                    <p class="issue-message">${escapeHtml(issue.message || "")}</p>
                    ${issue.suggestion ? `<p class="issue-suggestion"><b>建议：</b>${escapeHtml(issue.suggestion)}</p>` : ""}
                  </article>
                `;
              })
              .join("")}</div></div>`
          : '<div class="note-box success"><strong>静态规则未发现问题。</strong> 语义级问题仍需测试、类型检查和人工审查。</div>'
      }
      ${
        data.optimizations?.length
          ? `<div class="result-section"><h4 class="section-label">优化与重构建议</h4><ul class="optimizations">${data.optimizations
              .map((item) => `<li>${escapeHtml(item)}</li>`)
              .join("")}</ul></div>`
          : ""
      }
      ${data.refactor_note ? `<div class="note-box"><strong>优先重构：</strong>${escapeHtml(data.refactor_note)}</div>` : ""}
      ${data.notes ? `<div class="note-box">${escapeHtml(data.notes)}</div>` : ""}
    `;
  }

  async function submitReview(event) {
    event.preventDefault();
    const code = $("#review-code")?.value || "";
    const output = $("#review-output");
    const button = $("#review-submit");
    if (!code.trim()) {
      toast("粘贴待审查代码。", "error");
      $("#review-code")?.focus();
      return;
    }

    setLoading(button, true);
    output.innerHTML = skeleton("正在运行 AST/模式规则并生成审查报告……", false);
    try {
      const payload = await api("/api/review", {
        method: "POST",
        body: { code, language: $("#review-language")?.value || "auto" },
      });
      state.lastReview = { code, language: $("#review-language")?.value || "auto" };
      output.innerHTML = renderReview(payload.data, payload.meta);
      highlight(output);
      revealResult(output);
    } catch (error) {
      showError(output, error);
    } finally {
      setLoading(button, false);
    }
  }

  // ------------------------------------------------------------------
  // Explanation
  // ------------------------------------------------------------------
  function renderExplain(data, meta) {
    const points = data.points || [];
    return `
      <div class="result-head">
        <div class="result-title-wrap">
          <h3>代码解释</h3>
          <p class="result-subtitle">结构解释不等于业务理解；请结合调用方和需求确认。</p>
          ${renderBadges(meta, data)}
        </div>
      </div>
      ${renderWarnings(meta)}
      <div class="explain-summary markdown">${renderMarkdown(data.summary || "暂无摘要。")}</div>
      ${
        data.complexity
          ? `<div class="complexity-box"><svg class="icon"><use href="#i-diagnose"></use></svg><div>${escapeHtml(data.complexity)}</div></div>`
          : ""
      }
      ${
        points.length
          ? `<div class="result-section"><h4 class="section-label">关键点</h4><ul class="point-list">${points
              .map(
                (point) => `
                <li class="point-item">
                  <span class="point-line">${Number(point.line || 0) > 0 ? `L${point.line}` : "整体"}</span>
                  <span class="point-text">${escapeHtml(point.text || "")}</span>
                </li>
              `
              )
              .join("")}</ul></div>`
          : ""
      }
    `;
  }

  async function submitExplain(event) {
    event.preventDefault();
    const code = $("#explain-code")?.value || "";
    const output = $("#explain-output");
    const button = $("#explain-submit");
    if (!code.trim()) {
      toast("粘贴要解释的代码。", "error");
      $("#explain-code")?.focus();
      return;
    }

    setLoading(button, true);
    output.innerHTML = skeleton("正在提取结构、关键控制流和复杂度线索……", false);
    try {
      const payload = await api("/api/explain", {
        method: "POST",
        body: { code, language: $("#explain-language")?.value || "auto" },
      });
      state.lastExplain = { code, language: $("#explain-language")?.value || "auto" };
      output.innerHTML = renderExplain(payload.data, payload.meta);
      highlight(output);
      revealResult(output);
    } catch (error) {
      showError(output, error);
    } finally {
      setLoading(button, false);
    }
  }

  // ------------------------------------------------------------------
  // Tests
  // ------------------------------------------------------------------
  function renderTests(data, meta) {
    const cases = data.cases || [];
    return `
      <div class="result-head">
        <div class="result-title-wrap">
          <h3>${escapeHtml(data.title || "单元测试")}</h3>
          <p class="result-subtitle">测试应先失败、再通过。使用真实输入补充 TODO 断言。</p>
          <div class="badge-row">
            <span class="badge accent">${escapeHtml(data.framework || "测试框架")}</span>
            ${renderBadges(meta, data, true)}
          </div>
        </div>
      </div>
      ${renderWarnings(meta)}
      ${codePanel(data.test_code || "", data.language, { name: "keryx-test" })}
      ${
        cases.length
          ? `<div class="result-section"><h4 class="section-label">覆盖场景</h4><div class="case-chips">${cases
              .map((item) => `<span class="case-chip">${escapeHtml(item)}</span>`)
              .join("")}</div></div>`
          : ""
      }
      ${
        data.how_to_run
          ? `<div class="result-section"><h4 class="section-label">如何运行</h4><pre class="command-block">${escapeHtml(data.how_to_run)}</pre></div>`
          : ""
      }
      ${data.notes ? `<div class="note-box">${escapeHtml(data.notes)}</div>` : ""}
    `;
  }

  async function submitTests(event) {
    event.preventDefault();
    const code = $("#tests-code")?.value || "";
    const output = $("#tests-output");
    const button = $("#tests-submit");
    if (!code.trim()) {
      toast("粘贴被测代码。", "error");
      $("#tests-code")?.focus();
      return;
    }

    setLoading(button, true);
    output.innerHTML = skeleton("正在推断函数契约，生成正常/边界/错误路径测试……", true);
    try {
      const payload = await api("/api/tests", {
        method: "POST",
        body: {
          code,
          language: $("#tests-language")?.value || "auto",
          requirement: $("#tests-requirement")?.value || "",
        },
      });
      state.lastTests = { code, language: $("#tests-language")?.value || "auto" };
      output.innerHTML = renderTests(payload.data, payload.meta);
      highlight(output);
      revealResult(output);
    } catch (error) {
      showError(output, error);
    } finally {
      setLoading(button, false);
    }
  }

  // ------------------------------------------------------------------
  // API docs
  // ------------------------------------------------------------------
  function renderDocs(data, meta) {
    return `
      <div class="result-head">
        <div class="result-title-wrap">
          <h3>${escapeHtml(data.title || "API 文档")}</h3>
          <p class="result-subtitle">Markdown 预览。只记录代码中真实存在的符号。</p>
          ${renderBadges(meta, data)}
        </div>
      </div>
      ${renderWarnings(meta)}
      <div class="result-section">
        <h4 class="section-label">文档预览</h4>
        <div class="markdown" id="docs-preview">${renderMarkdown(data.doc_markdown || "")}</div>
      </div>
      <div class="result-actions">
        <button class="btn btn-mini" type="button" data-docs-copy>
          <svg class="icon"><use href="#i-copy"></use></svg>复制 Markdown
        </button>
        <button class="btn btn-mini" type="button" data-docs-download>
          <svg class="icon"><use href="#i-download"></use></svg>下载 .md
        </button>
      </div>
      ${data.notes ? `<div class="note-box">${escapeHtml(data.notes)}</div>` : ""}
    `;
  }

  async function submitDocs(event) {
    event.preventDefault();
    const code = $("#docs-code")?.value || "";
    const output = $("#docs-output");
    const button = $("#docs-submit");
    if (!code.trim()) {
      toast("粘贴源代码。", "error");
      $("#docs-code")?.focus();
      return;
    }

    setLoading(button, true);
    output.innerHTML = skeleton("正在解析公开声明的参数、返回值和依赖……", false);
    try {
      const payload = await api("/api/docs", {
        method: "POST",
        body: { code, language: $("#docs-language")?.value || "auto" },
      });
      state.lastDocs = {
        markdown: payload.data.doc_markdown || "",
        title: payload.data.title || "API 文档",
      };
      output.innerHTML = renderDocs(payload.data, payload.meta);
      highlight(output);
      revealResult(output);
    } catch (error) {
      showError(output, error);
    } finally {
      setLoading(button, false);
    }
  }

  // ------------------------------------------------------------------
  // Diagnosis
  // ------------------------------------------------------------------
  function renderDiagnose(data, meta) {
    const causes = data.likely_causes || [];
    const example = data.example;
    const confidenceValue = (value) => Math.max(0, Math.min(100, Number(value || 0) * 100));

    return `
      <div class="result-head">
        <div class="result-title-wrap">
          <h3>诊断结果</h3>
          <p class="result-subtitle">${escapeHtml(data.summary || "")}</p>
          ${renderBadges(meta, data)}
        </div>
      </div>
      ${renderWarnings(meta)}
      ${
        data.focus_line
          ? `<div class="diagnose-focus">
              <div class="focus-head">优先检查第 ${data.focus_line} 行${data.focus_code ? `：${escapeHtml(data.focus_code)}` : ""}</div>
              ${data.focus_code ? codePanel(data.focus_code, data.language, { compact: true, name: "keryx-focus" }) : ""}
            </div>`
          : ""
      }
      ${
        data.beginner_tip
          ? `<div class="beginner-tip"><span class="beginner-tip-label">给初学者的提示</span><span>${escapeHtml(data.beginner_tip)}</span></div>`
          : ""
      }
      ${
        data.error_path?.length
          ? `<div class="result-section"><h4 class="section-label">错误路径</h4><ol class="error-path">${data.error_path
              .map(
                (item, index) => `
                <li class="error-step">
                  <div class="error-step-head">
                    <span class="error-step-index">${index + 1}</span>
                    <span class="error-step-title">${escapeHtml(item.title || "")}</span>
                  </div>
                  <div class="error-step-detail">${escapeHtml(item.detail || "")}</div>
                  ${item.evidence ? `<div class="error-step-evidence">${escapeHtml(item.evidence)}</div>` : ""}
                </li>`
              )
              .join("")}</ol></div>`
          : ""
      }
      ${
        causes.length
          ? `<div class="result-section"><h4 class="section-label">最可能的原因</h4><div class="issue-list">${causes
              .map(
                (item) => `
                <div class="cause-card">
                  <div class="cause-head">
                    <span class="cause-title">${escapeHtml(item.cause || "")}</span>
                    <span class="cause-confidence">置信度 ${Math.round(confidenceValue(item.confidence))}%</span>
                  </div>
                  <div class="confidence-track"><div class="confidence-bar" style="width:${confidenceValue(item.confidence)}%"></div></div>
                  <p class="cause-explanation">${escapeHtml(item.explanation || "")}</p>
                </div>
              `
              )
              .join("")}</div></div>`
          : ""
      }
      ${
        data.fixes?.length
          ? `<div class="result-section result-section-important"><h4 class="section-label">修复顺序</h4><ol class="fix-list">${data.fixes
              .map((item) => `<li><span>${escapeHtml(item)}</span></li>`)
              .join("")}</ol></div>`
          : ""
      }
      ${
        example
          ? `<div class="result-section"><h4 class="section-label">对照示例</h4><div class="example-grid">
              <div class="example-card before"><div class="example-label">错误写法</div>${codePanel(example.before, data.language, { compact: true, name: "keryx-before" })}</div>
              <div class="example-card after"><div class="example-label">修复写法</div>${codePanel(example.after, data.language, { compact: true, name: "keryx-after" })}</div>
            </div></div>`
          : ""
      }
      ${
        data.verification?.length
          ? `<div class="result-section result-section-important"><h4 class="section-label">修改后验证</h4><ul class="verification-list">${data.verification
              .map((item) => `<li>${escapeHtml(item)}</li>`)
              .join("")}</ul></div>`
          : ""
      }
      ${
        data.checklist?.length
          ? `<div class="result-section"><h4 class="section-label">接下来检查</h4><ul class="checklist">${data.checklist
              .map((item) => `<li>${escapeHtml(item)}</li>`)
              .join("")}</ul></div>`
          : ""
      }
    `;
  }

  function renderDiagnoseLocations(data) {
    const box = $("#diagnose-locations");
    if (!box) return;
    const files = Array.isArray(data?.files) ? data.files : [];
    box.hidden = false;
    if (!files.length) {
      box.innerHTML = `<div class="locate-head">${escapeHtml(data?.message || "未定位到报错文件")}</div>`;
      return;
    }
    const items = files
      .map((file) => {
        const location = file.display_path || file.path || "";
        const lines = Array.isArray(file.lines) && file.lines.length ? `:${file.lines.join(", ")}` : "";
        const functions = Array.isArray(file.functions) && file.functions.length ? ` · ${file.functions.join(", ")}` : "";
        const tag = file.is_test ? `<span class="locate-tag test">测试文件</span>` : "";
        return `<li><code>${escapeHtml(location)}${escapeHtml(lines)}</code>${tag}${escapeHtml(functions)}<br><span class="locate-note">${escapeHtml(file.reason || "")}</span></li>`;
      })
      .join("");
    box.innerHTML = `<div class="locate-head">根据报错定位到这些文件</div>
      <ul class="locate-list">${items}</ul>
      <div class="locate-note">${escapeHtml(data?.message || "")} <span>需要打开文件时，可把路径复制到编辑器；下面的“相关代码”会自动填入已读取的内容。</span></div>`;
  }

  async function locateDiagnoseError({ fill = false, quiet = false } = {}) {
    const error = $("#diagnose-error")?.value || "";
    if (!error.trim()) {
      if (!quiet) toast("请先粘贴错误信息或堆栈。", "error");
      $("#diagnose-error")?.focus();
      return null;
    }
    try {
      const payload = await api("/api/diagnose/locate", {
        method: "POST",
        body: { error },
      });
      const data = payload.data || {};
      renderDiagnoseLocations(data);
      if (fill && data.combined_code && !$("#diagnose-code")?.value.trim()) {
        $("#diagnose-code").value = data.combined_code;
        if (!quiet) toast(`已读取 ${data.files?.length || 0} 个文件并填入相关代码。`);
      }
      return data;
    } catch (err) {
      if (!quiet) toast(`定位报错文件失败：${err?.message || err}`, "error");
      return null;
    }
  }

  async function submitDiagnose(event) {
    event.preventDefault();
    const error = $("#diagnose-error")?.value || "";
    const output = $("#diagnose-output");
    const button = $("#diagnose-submit");
    if (!error.trim()) {
      toast("粘贴错误信息或堆栈。", "error");
      $("#diagnose-error")?.focus();
      return;
    }

    setLoading(button, true);
    output.innerHTML = skeleton("正在匹配错误模式并检查相关代码……", false);
    try {
      await locateDiagnoseError({ fill: true, quiet: true });
      const payload = await api("/api/diagnose", {
        method: "POST",
        body: {
          error,
          code: $("#diagnose-code")?.value || "",
          language: $("#diagnose-language")?.value || "auto",
        },
      });
      output.innerHTML = renderDiagnose(payload.data, payload.meta);
      highlight(output);
      revealResult(output);
      loadHealth();
    } catch (err) {
      showError(output, err);
    } finally {
      setLoading(button, false);
    }
  }

  // ------------------------------------------------------------------
  // Multi-file workspace
  // ------------------------------------------------------------------
  const WORKSPACE_EXT_LANGUAGE = {
    ".py": "python",
    ".java": "java",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "javascript",
    ".tsx": "javascript",
    ".c": "cpp",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".v": "verilog",
    ".sv": "verilog",
    ".vh": "verilog",
    ".svh": "verilog",
    ".h": "cpp",
    ".hh": "cpp",
    ".hpp": "cpp",
    ".hxx": "cpp",
  };

  const WORKSPACE_MANIFEST_ROLES = {
    "pyproject.toml": "pyproject",
    "package.json": "package-json",
    "pom.xml": "pom",
    "build.gradle": "gradle",
    "build.gradle.kts": "gradle",
  };

  const WORKSPACE_ROLE_LABELS = {
    source: "源文件",
    requirements: "Python 依赖清单",
    pyproject: "Python 项目清单",
    "package-json": "JavaScript 依赖清单",
    pom: "Maven 构建清单",
    gradle: "Gradle 构建清单",
    other: "其他文件",
  };

  const WORKSPACE_EXCLUDED_DIRS = new Set([
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    "out",
    "target",
    "coverage",
    ".next",
    ".idea",
  ]);

  function workspaceRole(path) {
    const normalized = String(path || "").replaceAll("\\", "/").toLowerCase();
    const parts = normalized.split("/").filter(Boolean);
    const name = parts[parts.length - 1] || "";
    const suffix = name.includes(".") ? "." + name.split(".").pop() : "";
    if (suffix === ".txt" && (name.startsWith("requirements") || parts.includes("requirements"))) {
      return "requirements";
    }
    if (name === "pyproject.toml") return "pyproject";
    if (name === "package.json") return "package-json";
    if (name === "pom.xml") return "pom";
    if (name === "build.gradle" || name === "build.gradle.kts") return "gradle";
    if (WORKSPACE_EXT_LANGUAGE[suffix]) return "source";
    return "other";
  }

  function workspaceAllowed(path) {
    const normalized = String(path || "").replaceAll("\\", "/");
    const parts = normalized.split("/").filter(Boolean).map((part) => part.toLowerCase());
    if (parts.some((part) => WORKSPACE_EXCLUDED_DIRS.has(part))) return false;
    const role = workspaceRole(normalized);
    if (role !== "other") return true;
    const name = parts[parts.length - 1] || "";
    return name.startsWith("requirements") && name.endsWith(".txt");
  }

  function workspaceRequestLanguage(path) {
    const normalized = String(path || "").replaceAll("\\", "/");
    const suffix = "." + (normalized.split(".").pop() || "").toLowerCase();
    return WORKSPACE_EXT_LANGUAGE[suffix] || "auto";
  }

  function workspaceLanguageLabel(path) {
    const role = workspaceRole(path);
    if (role !== "source") return WORKSPACE_ROLE_LABELS[role] || "文本";
    const normalized = String(path || "").replaceAll("\\", "/");
    const suffix = "." + (normalized.split(".").pop() || "").toLowerCase();
    return LANG_LABEL[WORKSPACE_EXT_LANGUAGE[suffix]] || "文本";
  }

  function workspacePathForFile(file, folderMode) {
    let path = folderMode ? (file.webkitRelativePath || file.name) : file.name;
    path = String(path || "").replaceAll("\\", "/");
    if (folderMode) {
      const parts = path.split("/").filter(Boolean);
      if (parts.length > 1) path = parts.slice(1).join("/");
    }
    return path;
  }

  async function readWorkspaceFile(file, path) {
    const content = await file.text();
    const role = workspaceRole(path);
    const language = workspaceRequestLanguage(path);
    return {
      path,
      content,
      language,
      languageLabel: workspaceLanguageLabel(path),
      role,
      lines: content ? content.split(/\r?\n/).length : 0,
      issueCount: 0,
    };
  }

  function resetWorkspaceResult() {
    const output = $("#workspace-output");
    const empty = $("#workspace-empty");
    const loading = $("#workspace-loading");
    if (output) {
      output.innerHTML = "";
      output.hidden = true;
    }
    if (loading) loading.hidden = true;
    if (empty) empty.hidden = false;
  }

  function hideWorkspacePreview() {
    const preview = $("#workspace-preview");
    if (preview) preview.hidden = true;
    state.workspacePreviewPath = "";
  }

  function renderWorkspaceFiles() {
    const container = $("#workspace-file-list");
    if (!container) return;
    const files = state.workspaceFiles || [];
    if (!files.length) {
      container.innerHTML = `
        <div class="empty-state compact workspace-empty">
          <div class="empty-orb"><svg class="icon"><use href="#i-workspace"></use></svg></div>
          <h3>未载入文件</h3>
          <p>选择文件或文件夹；也可以从 VS Code 的命令面板运行项目检查。</p>
        </div>
      `;
      hideWorkspacePreview();
      updateWorkspaceSessionNote();
      return;
    }
    container.innerHTML = `
      <div class="workspace-file-list-head">
        <span>${files.length} 个文件</span>
        <span>点击文件预览</span>
      </div>
      ${files
        .map(
          (file) => `
            <button class="workspace-file-row" type="button" data-workspace-file="${escapeHtml(file.path)}">
              <span class="workspace-file-icon"><svg class="icon"><use href="#i-workspace"></use></svg></span>
              <span class="workspace-file-main">
                <strong>${escapeHtml(file.path.split("/").pop() || file.path)}</strong>
                <small>${escapeHtml(file.path)}</small>
              </span>
              <span class="workspace-file-role">${escapeHtml(file.languageLabel || workspaceLanguageLabel(file.path))}</span>
              <span class="workspace-file-lines">${Number(file.lines || 0)} 行</span>
              <span class="workspace-file-issues ${Number(file.issueCount || 0) ? "" : "muted"}">${Number(file.issueCount || 0)}</span>
            </button>
          `
        )
        .join("")}
    `;
    hideWorkspacePreview();
    updateWorkspaceSessionNote();
  }

  function updateWorkspaceSessionNote() {
    const note = $("#workspace-session-note");
    if (!note) return;
    if (!state.workspaceSessionId || !state.workspaceFiles.length) {
      note.hidden = true;
      note.textContent = "";
      return;
    }
    note.hidden = false;
    note.textContent = `工作区会话：${state.workspaceFiles.length} 个文件，由 VS Code 或当前浏览器载入；结果只在内存中临时保留 30 分钟。`;
  }

  async function addWorkspaceFiles(fileList, folderMode) {
    const incoming = Array.from(fileList || []);
    if (!incoming.length) return;
    const current = new Map((state.workspaceFiles || []).map((file) => [file.path, file]));
    let total = Array.from(current.values()).reduce((sum, file) => sum + (file.content || "").length, 0);
    let skipped = 0;
    let added = 0;
    let stopped = "";

    for (const raw of incoming) {
      const path = workspacePathForFile(raw, folderMode);
      if (!workspaceAllowed(path) || current.has(path)) continue;
      if (current.size + added >= 80) {
        stopped = "单个项目会话最多载入 80 个文件。";
        break;
      }
      let file;
      try {
        file = await readWorkspaceFile(raw, path);
      } catch (_error) {
        skipped += 1;
        continue;
      }
      if (file.content.length > 200000) {
        skipped += 1;
        continue;
      }
      if (total + file.content.length > 600000) {
        stopped = "载入文件的总字符数不能超过 600000，请减少文件。";
        break;
      }
      total += file.content.length;
      current.set(path, file);
      added += 1;
    }

    state.workspaceFiles = Array.from(current.values()).sort((left, right) =>
      left.path.localeCompare(right.path)
    );
    state.workspaceSessionId = "";
    state.workspacePreviewPath = "";
    resetWorkspaceResult();
    renderWorkspaceFiles();
    setWorkspaceUrl("");
    if (stopped) toast(stopped, "error");
    else if (added) toast(`已载入 ${added} 个文件。`);
    else if (skipped) toast("这些文件被跳过：文件过大或无法读取。", "error");
    else toast("没有可载入的受支持源码或依赖清单。", "error");
  }

  function showWorkspacePreview(path) {
    const file = (state.workspaceFiles || []).find((item) => item.path === path);
    if (!file) return;
    const preview = $("#workspace-preview");
    const pathLabel = $("#workspace-preview-path");
    const code = $("#workspace-preview-code");
    if (!preview || !pathLabel || !code) return;
    preview.hidden = false;
    pathLabel.textContent = file.path;
    code.textContent = file.content || "";
    code.className = `language-${file.language || "text"}`;
    if (window.Prism) {
      try {
        window.Prism.highlightElement(code);
      } catch (_error) {
        /* Syntax highlighting is a progressive enhancement. */
      }
    }
    state.workspacePreviewPath = file.path;
  }

  function renderWorkspaceIssues(issues) {
    return (issues || [])
      .map((issue) => {
        const severity = issue.severity || "info";
        const line = Number(issue.line || 0);
        const related = (issue.related_files || []).filter(
          (file) => file && file !== issue.file
        );
        return `
          <article class="issue-card sev-${escapeHtml(severity)}">
            <div class="issue-top">
              <span class="severity-badge ${escapeHtml(severity)}">${escapeHtml(SEVERITY_LABEL[severity] || severity)}</span>
              <span class="issue-title">${escapeHtml(issue.title || "问题")}</span>
              <span class="workspace-file-badge">${escapeHtml(issue.file || "项目")}${line > 0 ? `:${line}` : ""}</span>
            </div>
            <div class="issue-meta-line">
              <span>${escapeHtml(CATEGORY_LABEL[issue.category] || issue.category || "项目")}</span>
              ${issue.rule_id ? `<span>${escapeHtml(issue.rule_id)}</span>` : ""}
            </div>
            <p class="issue-message">${escapeHtml(issue.message || "")}</p>
            ${issue.suggestion ? `<p class="issue-suggestion"><b>建议：</b>${escapeHtml(issue.suggestion)}</p>` : ""}
            ${related.length ? `<p class="issue-related"><b>相关文件：</b>${escapeHtml(related.join("、"))}</p>` : ""}
          </article>
        `;
      })
      .join("");
  }

  function renderWorkspaceBadges(data, meta) {
    const badges = [];
    badges.push(
      `<span class="badge ${meta?.provider === "llm" ? "model" : "warn"}">${escapeHtml(
        meta?.provider === "llm" ? "LLM" : "离线演示"
      )}</span>`
    );
    badges.push(`<span class="badge">${Number(data.files?.length || 0)} 个文件</span>`);
    badges.push(`<span class="badge">${Number(data.metrics?.project_issue_count || 0)} 个跨文件问题</span>`);
    badges.push(`<span class="badge">${Number(data.metrics?.file_issue_count || 0)} 个单文件问题</span>`);
    if (meta?.fallback) badges.push('<span class="badge warn">已回退离线</span>');
    if (meta?.elapsed_ms !== undefined) badges.push(`<span class="badge">${formatMs(meta.elapsed_ms)}</span>`);
    return `<div class="badge-row">${badges.join("")}</div>`;
  }

  function isEmbeddedWorkspace() {
    try {
      return window.parent !== window;
    } catch (_error) {
      return true;
    }
  }

  function requestEditWorkspace() {
    if (!isEmbeddedWorkspace()) {
      toast("请在 VS Code 的 Keryx 侧边栏中使用“在 Keryx 编辑区打开”。", "info");
      return;
    }
    if (!state.workspaceSessionId) {
      toast("请先完成一次项目检查。", "error");
      return;
    }
    window.parent.postMessage(
      {
        source: "keryx-web",
        type: "editWorkspace",
        sessionId: state.workspaceSessionId,
        files: (state.workspaceFiles || []).map((file) => file.path),
      },
      "*"
    );
  }

  function renderWorkspaceResult(data, meta) {
    const issues = data.issues || [];
    const projectIssues = issues.filter((issue) => issue.scope !== "file");
    const fileIssues = issues.filter((issue) => issue.scope === "file");
    const score = Math.max(0, Math.min(100, Number(data.score || 0)));
    const scoreClass = score >= 80 ? "high" : score >= 60 ? "mid" : "low";
    const metrics = data.metrics || {};
    const metricParts = [
      `<span class="metric-pill"><b>${Number(data.files?.length || 0)}</b> 文件</span>`,
      `<span class="metric-pill"><b>${Number(metrics.project_issue_count || 0)}</b> 跨文件</span>`,
      `<span class="metric-pill"><b>${Number(metrics.file_issue_count || 0)}</b> 单文件</span>`,
      `<span class="metric-pill"><b>${Number(metrics.line_count || 0)}</b> 行</span>`,
    ];
    if (Number(metrics.dependency_declarations || 0)) {
      metricParts.push(`<span class="metric-pill"><b>${Number(metrics.dependency_declarations)}</b> 依赖声明</span>`);
    }
    const cycleCount =
      Number(metrics.python_import_cycles || 0) +
      Number(metrics.javascript_import_cycles || 0) +
      Number(metrics.cpp_include_cycles || 0);
    if (cycleCount) metricParts.push(`<span class="metric-pill"><b>${cycleCount}</b> 循环</span>`);

    return `
      <div class="result-head">
        <div class="result-title-wrap">
          <h3>项目检查报告</h3>
          <p class="result-subtitle">只分析已载入文件；不执行代码，不替代编译器与类型检查器。</p>
          ${renderWorkspaceBadges(data, meta)}
        </div>
        ${
          isEmbeddedWorkspace()
            ? `<div class="result-head-actions"><button class="btn btn-primary btn-mini" type="button" data-workspace-edit title="把本次检查的文件全部载入 Keryx 编辑区">在 Keryx 编辑区打开</button></div>`
            : ""
        }
      </div>
      ${renderWarnings(meta)}
      <div class="review-summary-grid">
        <div class="score-ring ${scoreClass}" style="--score:${score}">
          <div class="score-value"><strong>${score}</strong><span>项目评分</span></div>
        </div>
        <div class="review-summary-copy">
          <h4>整体判断</h4>
          <div class="markdown">${escapeHtml(data.summary || "暂无总结。")}</div>
          <div class="metrics-row">${metricParts.join("")}</div>
        </div>
      </div>
      ${projectIssues.length ? `<div class="result-section"><h4 class="section-label">跨文件问题（${projectIssues.length} 个）</h4><div class="issue-list">${renderWorkspaceIssues(projectIssues)}</div></div>` : ""}
      ${fileIssues.length ? `<div class="result-section"><h4 class="section-label">单文件问题（${fileIssues.length} 个）</h4><div class="issue-list">${renderWorkspaceIssues(fileIssues)}</div></div>` : ""}
      ${!issues.length ? '<div class="note-box success"><strong>未发现问题。</strong> 当前载入文件之间没有命中项目级规则，单文件规则也未发现明显问题。</div>' : ""}
      ${data.notes ? `<div class="note-box">${escapeHtml(data.notes)}</div>` : ""}
    `;
  }

  async function submitWorkspace(event) {
    event.preventDefault();
    const files = state.workspaceFiles || [];
    const button = $("#workspace-submit");
    const output = $("#workspace-output");
    const empty = $("#workspace-empty");
    const loading = $("#workspace-loading");
    if (!files.length) {
      toast("选择文件，或在 VS Code 中运行项目检查。", "error");
      return;
    }
    setLoading(button, true);
    if (loading) loading.hidden = false;
    if (empty) empty.hidden = true;
    if (output) {
      output.innerHTML = "";
      output.hidden = true;
    }
    try {
      const payload = await api("/api/workspace/review", {
        method: "POST",
        body: {
          files: files.map((file) => ({
            path: file.path,
            content: file.content,
            language: file.language || "auto",
          })),
        },
      });
      applyWorkspaceData(payload.data, payload.meta);
      toast("项目检查完成。");
    } catch (error) {
      if (loading) loading.hidden = true;
      if (output) {
        showError(output, error);
        output.hidden = false;
      }
    } finally {
      setLoading(button, false);
    }
  }

  function applyWorkspaceData(data, meta) {
    state.workspaceFiles = (data.files || []).map((file) => ({
      path: file.path,
      content: file.content || "",
      language: file.language || "auto",
      languageLabel: file.language_label || file.language || "文本",
      role: file.role || "other",
      lines: Number(file.lines || 0),
      issueCount: Number(file.issue_count || 0),
    }));
    state.workspaceSessionId = data.session_id || "";
    renderWorkspaceFiles();
    const output = $("#workspace-output");
    const empty = $("#workspace-empty");
    const loading = $("#workspace-loading");
    if (loading) loading.hidden = true;
    if (empty) empty.hidden = true;
    if (output) {
      output.innerHTML = renderWorkspaceResult(data, meta);
      output.hidden = false;
      highlight(output);
      revealResult(output);
    }
    updateWorkspaceSessionNote();
    setWorkspaceUrl(state.workspaceSessionId);
  }

  function setWorkspaceUrl(sessionId) {
    const url = new URL(window.location.href);
    if (sessionId) url.searchParams.set("workspace", sessionId);
    else url.searchParams.delete("workspace");
    url.hash = "#workspace";
    window.history.replaceState(null, "", url.toString());
  }

  function clearWorkspace() {
    state.workspaceFiles = [];
    state.workspaceSessionId = "";
    state.workspacePreviewPath = "";
    const fileInput = $("#workspace-files");
    const folderInput = $("#workspace-folder");
    if (fileInput) fileInput.value = "";
    if (folderInput) folderInput.value = "";
    resetWorkspaceResult();
    renderWorkspaceFiles();
    hideWorkspacePreview();
    setWorkspaceUrl("");
    toast("已清空项目文件。");
  }

  async function loadWorkspaceSession(sessionId) {
    setView("workspace", { silent: true, noScroll: true });
    const output = $("#workspace-output");
    const empty = $("#workspace-empty");
    const loading = $("#workspace-loading");
    if (loading) loading.hidden = false;
    if (empty) empty.hidden = true;
    if (output) output.hidden = true;
    try {
      const payload = await api(`/api/workspace/sessions/${encodeURIComponent(sessionId)}`);
      applyWorkspaceData(payload.data, payload.meta);
    } catch (error) {
      if (loading) loading.hidden = true;
      if (output) {
        showError(output, error);
        output.hidden = false;
      }
    }
  }

  function runWorkspaceTests() {
    if (!state.workspaceSessionId) {
      toast("请先在 VS Code 中运行项目检查，再从结果中运行测试；浏览器独立页面不能执行本地项目代码。", "error");
      return;
    }
    if (window.parent === window) {
      toast("运行测试需要在 VS Code 的 Keryx 工作台中进行。", "error");
      return;
    }
    window.parent.postMessage(
      {
        source: "keryx-web",
        type: "runTests",
        sessionId: state.workspaceSessionId,
      },
      "*"
    );
    toast("已请求 VS Code 运行项目测试；请在弹窗中确认命令和项目路径。");
  }

  function initWorkspace() {
    const form = $("#workspace-form");
    if (!form) return;
    form.addEventListener("submit", submitWorkspace);
    $("#workspace-run-tests")?.addEventListener("click", runWorkspaceTests);

    const fileInput = $("#workspace-files");
    const folderInput = $("#workspace-folder");
    fileInput?.addEventListener("change", async () => {
      const files = Array.from(fileInput.files || []);
      await addWorkspaceFiles(files, false);
      fileInput.value = "";
    });
    folderInput?.addEventListener("change", async () => {
      const files = Array.from(folderInput.files || []);
      await addWorkspaceFiles(files, true);
      folderInput.value = "";
    });

    const drop = $("#workspace-drop");
    if (drop) {
      ["dragenter", "dragover"].forEach((eventName) => {
        drop.addEventListener(eventName, (event) => {
          event.preventDefault();
          drop.classList.add("is-dragging");
        });
      });
      ["dragleave", "drop"].forEach((eventName) => {
        drop.addEventListener(eventName, (event) => {
          event.preventDefault();
          drop.classList.remove("is-dragging");
        });
      });
      drop.addEventListener("drop", async (event) => {
        const files = Array.from(event.dataTransfer?.files || []);
        await addWorkspaceFiles(files, false);
      });
    }

    $("#workspace-output")?.addEventListener("click", (event) => {
      if (event.target.closest("[data-workspace-edit]")) {
        requestEditWorkspace();
      }
    });
    $("#workspace-file-list")?.addEventListener("click", (event) => {
      const row = event.target.closest("[data-workspace-file]");
      if (row) showWorkspacePreview(row.dataset.workspaceFile);
    });
    $("#workspace-preview-close")?.addEventListener("click", hideWorkspacePreview);
    $("#workspace-clear")?.addEventListener("click", clearWorkspace);
  }

  // ------------------------------------------------------------------
  // Vivado project diagnosis
  // ------------------------------------------------------------------
  function renderVivadoIssue(issue) {
    const severity = issue.severity || "info";
    const lineNo = Number(issue.line || 0);
    const evidence = issue.evidence || [];
    const plain = issue.plain || {};
    const steps = Array.isArray(plain.steps) ? plain.steps : [];
    const title = plain.title || issue.title || "问题";
    const what = plain.what || issue.message || "";
    const why = plain.why || "";
    const ignore = plain.ignore || "";
    const rawTitle = issue.title || "";
    const rawMessage = issue.message || "";
    const rawSuggestion = issue.suggestion || "";
    const before = plain.before || "";
    const after = plain.after || "";
    const locationLabel = issue.scope === "report"
      ? "Vivado 检查"
      : issue.scope === "tool"
        ? "编译检查"
        : issue.scope === "log"
          ? "日志"
          : issue.file || "工程";
    return `
      <article class="issue-card sev-${escapeHtml(severity)}">
        <div class="issue-top">
          <span class="severity-badge ${escapeHtml(severity)}">${escapeHtml(SEVERITY_PLAIN[severity] || severity)}</span>
          <span class="issue-title">${escapeHtml(title)}</span>
          <span class="workspace-file-badge">${escapeHtml(locationLabel)}${lineNo > 0 ? `:${lineNo}` : ""}</span>
        </div>
        <div class="issue-analysis">
          <div class="issue-block">
            <span class="issue-block-label">说明</span>
            <p>${escapeHtml(what)}</p>
          </div>
          ${steps.length ? `<div class="issue-block"><span class="issue-block-label">解决步骤</span><div class="issue-fix">${before ? `<p class="issue-fix-note"><b>开始之前：</b>${escapeHtml(before)}</p>` : ""}<ol class="issue-steps">${steps.map((step) => `<li>${escapeHtml(step)}</li>`).join("")}</ol>${after ? `<p class="issue-fix-note"><b>完成后：</b>${escapeHtml(after)}</p>` : ""}</div></div>` : ""}
          ${ignore ? `<div class="issue-block"><span class="issue-block-label">忽略条件</span><p>${escapeHtml(ignore)}</p></div>` : ""}
          ${why ? `<div class="issue-block"><span class="issue-block-label">原因</span><p>${escapeHtml(why)}</p></div>` : ""}
        </div>
        ${evidence.length ? `<details class="vivado-evidence"><summary>证据（${evidence.length} 条原始信息）</summary><div class="vivado-evidence-list">${evidence.slice(0, 8).map((item) => `<div class="vivado-evidence-line"><span>${escapeHtml(item.file || "")}${item.line ? `:${item.line}` : ""}</span><code>${escapeHtml(item.text || "")}</code></div>`).join("")}</div></details>` : ""}
        <details class="technical-details">
          <summary>高级：原始信息</summary>
          <div class="technical-grid">
            <div><span>原始标题</span><code>${escapeHtml(rawTitle)}</code></div>
            <div><span>原始说明</span><code>${escapeHtml(rawMessage)}</code></div>
            ${rawSuggestion ? `<div><span>原始建议</span><code>${escapeHtml(rawSuggestion)}</code></div>` : ""}
            <div><span>规则 ID</span><code>${escapeHtml(issue.rule_id || "")}</code></div>
            <div><span>类别</span><code>${escapeHtml(CATEGORY_LABEL[issue.category] || issue.category || "")}</code></div>
            <div><span>可信度</span><code>${escapeHtml(issue.confidence || "")}</code></div>
            <div><span>原始位置</span><code>${escapeHtml(issue.file || "")}${lineNo > 0 ? `:${lineNo}` : ""}</code></div>
          </div>
        </details>
      </article>
    `;
  }

  function renderVivadoLogTerminal(logs) {
    if (!logs) return "";
    const roots = logs.root_causes || [];
    const cascades = logs.cascades || [];
    const noise = logs.noise || [];
    const rootHtml = roots
      .map((root) => {
        const evidence = root.evidence || [];
        const shown = evidence.slice(0, 4);
        const more = evidence.length - shown.length;
        const plain = root.plain || {};
        const steps = Array.isArray(plain.steps) ? plain.steps : [];
        return `
          <div class="term-line term-root">
            <span class="term-no">原因</span>
            <span class="term-sev">看这里</span>
            <span class="term-content"><b>${escapeHtml(plain.title || root.title || "")}</b><span class="term-meta"> ×${Number(root.count || 0)} · 首次第 ${Number(root.first_line || 0)} 行 · ${escapeHtml(root.code || "")}</span></span>
          </div>
          ${root.plain?.what ? `<div class="term-note"><b>说明：</b>${escapeHtml(root.plain.what)}</div>` : ""}
          ${shown.map((item) => `<div class="term-line"><span class="term-no">${String(Number(item.line || 0)).padStart(4, "0")}</span><span class="term-sev">日志</span><span class="term-content">${escapeHtml(item.text || "")}</span></div>`).join("")}
          ${more > 0 ? `<div class="term-line term-more"><span class="term-no">...</span><span class="term-sev"></span><span class="term-content">还有 ${more} 条相同日志</span></div>` : ""}
          ${steps.length ? `<div class="term-note"><b>解决步骤：</b>${plain.before ? `<p class="issue-fix-note"><b>开始之前：</b>${escapeHtml(plain.before)}</p>` : ""}<ol class="issue-steps">${steps.map((step) => `<li>${escapeHtml(step)}</li>`).join("")}</ol>${plain.after ? `<p class="issue-fix-note"><b>完成后：</b>${escapeHtml(plain.after)}</p>` : ""}</div>` : ""}
          ${plain.ignore ? `<div class="term-note"><b>忽略条件：</b>${escapeHtml(plain.ignore)}</div>` : ""}
          ${plain.why ? `<div class="term-note"><b>原因：</b>${escapeHtml(plain.why)}</div>` : ""}
        `;
      })
      .join("");
    const cascadeHtml = cascades
      .map(
        (item) => `
          <div class="term-line term-cascade">
            <span class="term-no">关联</span>
            <span class="term-sev">日志</span>
            <span class="term-content"><b>${escapeHtml(item.plain_title || item.title || item.message || "")}</b> ×${Number(item.count || 0)}<span class="term-meta">${item.likely_cause ? ` ← 由上面的原因引起` : ""}</span></span>
          </div>
        `
      )
      .join("");
    const noiseHtml = noise.length
      ? `<div class="term-line term-noise"><span class="term-no">忽略</span><span class="term-sev">警告</span><span class="term-content">${noise.map((item) => `[${escapeHtml(item.code || "")}] ×${Number(item.count || 0)}`).join("、")} 是重复警告</span></div>`
      : "";
    return `
      <div class="vivado-terminal">
        <div class="vivado-terminal-head">
          <span class="terminal-dots"><i></i><i></i><i></i></span>
          <span class="terminal-title">vivado.log</span>
          <span class="terminal-stats">Error ${Number(logs.error_count || 0)} · Critical ${Number(logs.critical_warning_count || 0)} · Warning ${Number(logs.warning_count || 0)}</span>
        </div>
        <div class="vivado-terminal-body">
          ${rootHtml || '<div class="term-line"><span class="term-no">正常</span><span class="term-sev">日志</span><span class="term-content">没有发现报错</span></div>'}
          ${cascadeHtml}
          ${noiseHtml}
        </div>
      </div>
    `;
  }

  function plainSkipReason(reason) {
    const text = String(reason || "");
    if (!text) return "未运行。";
    if (text.includes("KERYX_VIVADO_RUN_ENABLED")) return "本地设置已禁用工具检查。";
    if (text.includes("请求未启用")) return "未启用编译检查。";
    if (text.includes("synth") || text.includes("综合结果") || text.includes("synth run")) {
      return "没有可用综合结果。先在 Vivado 中运行综合（synth_1）。";
    }
    if (text.includes("settings64.bat")) return "找不到 Vivado 的 settings64.bat。检查安装路径。";
    if (text.includes("超时")) return "检查超时。超时不代表代码有误。";
    return "查看原始输出。";
  }

  function plainRunStatus(value) {
    if (value === "passed") return "通过";
    if (value === "failed") return "没通过";
    if (value === "skipped") return "已跳过";
    if (value === "not_run") return "还没运行";
    return value || "还没运行";
  }

  function renderVivadoReport(report, issues) {
    if (!report || report.status === "not_run") {
      return `<div class="note-box"><strong>规则/时序检查未运行。</strong> 在检查设置中启用“规则与时序检查”。检查使用已有综合结果，不重新综合。</div>`;
    }
    if (report.status === "skipped") {
      return `<div class="note-box"><strong>规则/时序检查已跳过：</strong>${escapeHtml(plainSkipReason(report.reason))}</div>`;
    }
    const method = report.methodology || {};
    const timing = report.check_timing || {};
    const rows = timing.checks || [];
    const checks = Number(method.checks_found || 0);
    const violations = Number((method.violations || []).length);
    const total = Number(timing.total || 0);
    const status = report.status === "passed" ? "通过" : "没通过";
    return `
      <div class="vivado-report-card ${escapeHtml(report.status || "")}">
        <div class="vivado-tool-head">
          <strong>检查结果</strong>
          <span class="badge ${report.status === "passed" ? "accent" : "warn"}">${escapeHtml(status)}</span>
        </div>
        <div class="vivado-report-grid">
          <div class="vivado-report-metric"><span>规则检查</span><strong>${checks}</strong><small>发现的问题 · ${violations} 类规则</small></div>
          <div class="vivado-report-metric"><span>时序检查</span><strong>${total}</strong><small>条提醒 · ${rows.length} 类</small></div>
        </div>
        ${rows.length ? `<div class="vivado-check-list">${rows
          .map(
            (item) => `<div class="vivado-check-row"><span class="severity-badge ${escapeHtml(item.severity || "medium")}">${escapeHtml(SEVERITY_PLAIN[item.severity] || SEVERITY_LABEL[item.severity] || "")}</span><strong>${escapeHtml(item.plain_name || item.name || "")}</strong><span>${Number(item.count || 0)} 条</span><small>查看下方条目。</small></div>`
          )
          .join("")}</div>` : '<div class="note-box success">时序检查没有发现提醒。</div>'}
        <p class="vivado-report-summary">${checks ? `规则检查发现 ${checks} 个问题。` : "规则检查通过。"}${total ? `时序检查：${total} 条提醒。多数为提醒，无需全部修改。` : "时序检查无提醒。"}</p>
        ${issues.length ? `<div class="issue-list">${issues.map(renderVivadoIssue).join("")}</div>` : ""}
        <details class="technical-details">
          <summary>高级：原始日志与命令输出</summary>
          <div class="technical-grid">
            <div><span>报告原文摘要</span><code>${escapeHtml(report.summary || "")}</code></div>
            <div><span>synth run</span><code>${escapeHtml(report.synth_run || "")}</code></div>
            <div><span>退出码</span><code>${escapeHtml(String(report.exit_code ?? ""))}</code></div>
          </div>
          ${report.stdout_tail ? `<pre class="command-block">${escapeHtml(report.stdout_tail)}</pre>` : ""}
        </details>
      </div>
    `;
  }

  function renderVivadoBundleForm(data) {
    const artifacts = data.artifacts || [];
    const bits = artifacts.filter((item) => item.kind === "bit");
    const hexes = artifacts.filter((item) => item.kind === "hex");
    const hwhs = artifacts.filter((item) => item.kind === "hwh");
    const xsas = artifacts.filter((item) => item.kind === "xsa");
    if (!bits.length || !hexes.length) {
      return '<div class="note-box"><strong>无法导出。</strong> 当前工程缺少 bit 或 hex。先在 Vivado 中生成。</div>';
    }
    const options = (items, placeholder) =>
      `<option value="">${escapeHtml(placeholder)}</option>${items
        .slice()
        .sort((left, right) => String(right.modified || "").localeCompare(String(left.modified || "")))
        .map(
          (item) =>
            `<option value="${escapeHtml(item.path)}">${escapeHtml(item.relative_path || item.path || "")} · ${Math.max(1, Math.round(Number(item.size || 0) / 1024))} KB</option>`
        )
        .join("")}`;
    return `
      <form id="vivado-bundle-form" class="vivado-bundle-form" data-xpr="${escapeHtml(data.xpr_path || "")}">
        <h4 class="section-label">导出文件</h4>
        <p class="hint">选择 bit 与 hex，勾选确认后导出。工具不会自动选择文件，也不会自动烧录。</p>
        <div class="bundle-grid">
          <label class="bundle-field"><span>bit 文件（硬件配置）</span><select name="bit">${options(bits, "请选择 .bit")}</select></label>
          <label class="bundle-field"><span>hex 文件（CPU 程序）</span><select name="hex">${options(hexes, "请选择 .hex")}</select></label>
          <label class="bundle-field"><span>hwh（可选）</span><select name="hwh">${options(hwhs, "无")}</select></label>
          <label class="bundle-field"><span>xsa（可选）</span><select name="xsa">${options(xsas, "无")}</select></label>
        </div>
        <label class="toggle-row">
          <input id="vivado-bundle-confirm" type="checkbox">
          <span><strong>确认选择</strong><small>bit 是硬件配置，hex 是 CPU 程序。每个文件记录 SHA256。</small></span>
        </label>
        <div class="form-actions">
          <button class="btn btn-primary" type="submit"><svg class="icon"><use href="#i-chip"></use></svg><span>导出 EGO1 包</span></button>
          <span class="hint" id="vivado-bundle-mode-hint">当前选择：标准模式（bit + hex）</span>
        </div>
        <div id="vivado-bundle-result"></div>
      </form>
    `;
  }

  function renderVivado(data, meta) {
    const project = data.project || {};
    const logs = data.logs;
    const report = data.report_run || {};
    const tool = data.tool_run || {};
    const xdc = data.xdc || {};
    const virtual = data.virtual_board || {};
    const issues = data.issues || [];
    const status = data.status || "warn";
    const statusLabel = status === "ok" ? "检查通过" : status === "error" ? "检查失败" : "有警告";
    const statusClass = status === "ok" ? "accent" : status === "error" ? "danger" : "warn";
    const rtlIssues = issues.filter((item) => item.scope === "rtl");
    const xdcIssues = issues.filter((item) => item.scope === "xdc");
    const reportIssues = issues.filter((item) => item.scope === "report");
    const projectIssues = issues.filter((item) => item.scope === "project");
    const toolIssues = issues.filter((item) => item.scope === "tool");
    const rootCauses = logs?.root_causes || [];
    const cascades = logs?.cascades || [];
    const timingChecks = report?.check_timing?.total ?? 0;
    const methodologyChecks = report?.methodology?.checks_found ?? 0;
    const verdictParts = [];
    if (rootCauses.length) {
      verdictParts.push(`日志根因候选是 [${rootCauses[0].code}] ${rootCauses[0].title}（${rootCauses[0].count} 次）。`);
      if (tool.status === "passed") {
        verdictParts.push("xvlog/xelab 已通过。优先处理日志原因，不修改 RTL。");
      }
    } else if (logs?.error_count) {
      verdictParts.push(`日志有 ${logs.error_count} 个 ERROR，但未匹配到已知根因；请结合原行证据判断。`);
    } else if (logs) {
      verdictParts.push("日志未发现 ERROR 或 CRITICAL WARNING。");
    } else {
      verdictParts.push("没有可用的 vivado.log，当前只做静态检查。");
    }
    verdictParts.push(rtlIssues.length ? `RTL 有 ${rtlIssues.length} 个诊断项。` : "RTL 静态检查未发现明显端口/模块问题。");
    verdictParts.push(xdcIssues.length ? `XDC 有 ${xdcIssues.length} 个诊断项。` : "XDC 未发现明显的引脚/时钟冲突。");
    if (report?.status === "passed") verdictParts.push(`report_methodology 检查到 ${methodologyChecks} 项，check_timing 有 ${timingChecks} 项提示。`);
    const displayVerdict = Array.isArray(data.plain?.verdict) && data.plain.verdict.length ? data.plain.verdict : verdictParts;

    return `
      <div class="result-head">
        <div class="result-title-wrap">
          <h3>检查结果</h3>
          <p class="result-subtitle">${escapeHtml(project.xpr_windows_path || project.xpr_path || data.xpr_path || "")}</p>
          <div class="badge-row">
            <span class="badge ${statusClass}">${escapeHtml(statusLabel)}</span>
            <span class="badge">芯片 ${escapeHtml(project.part || "未知")}</span>
            <span class="badge">顶层模块 ${escapeHtml(data.top_module || "未配置")}</span>
            <span class="badge">${Number(project.source_count || 0)} 个源码文件</span>
            <span class="badge">${Number(project.simulation_count || 0)} 个仿真文件</span>
            <span class="badge">${Number(project.constraint_count || 0)} 个约束文件</span>
          </div>
        </div>
      </div>
      ${renderWarnings(meta)}
      <div class="vivado-verdict"><span class="vivado-verdict-label">摘要</span><div class="vivado-verdict-copy">${displayVerdict.map((item) => `<p>${escapeHtml(item)}</p>`).join("")}</div></div>
      <div class="vivado-kpi-grid">
        <div class="vivado-kpi"><span>日志</span><strong>${Number(logs?.error_count || 0)}</strong><small>原因 ${rootCauses.length} · 关联 ${cascades.length} 类${logs?.noise_count ? ` · 重复警告 ${Number(logs.noise_count)}` : ""}</small></div>
        <div class="vivado-kpi"><span>静态检查</span><strong>${rtlIssues.length + xdcIssues.length}</strong><small>问题 ${rtlIssues.length + xdcIssues.length} · 模块 ${Number(data.modules?.length || 0)} · 引脚 ${Number(xdc.pins?.length || 0)}</small></div>
        <div class="vivado-kpi"><span>工具检查</span><strong>${escapeHtml(plainRunStatus(tool.status))}</strong><small>编译检查${report?.status && report.status !== "not_run" ? ` · 规则检查${plainRunStatus(report.status)}` : " · 规则检查还没跑"}</small></div>
        <div class="vivado-kpi"><span>产物</span><strong>${virtual.standard_ready ? "标准模式" : "缺少"}</strong><small>配置模式${virtual.configured_ready ? "可用" : "缺 hwh/xsa"} · bit ${virtual.has_bit ? "有" : "缺"} / hex ${virtual.has_hex ? "有" : "缺"}</small></div>
      </div>
      <div class="result-section">
        <h4 class="section-label">日志</h4>
        ${
          logs
            ? renderVivadoLogTerminal(logs)
            : '<div class="note-box"><strong>未找到 vivado.log。</strong> 当前仅检查源码和约束。可指定日志文件，或先在 Vivado 中运行一次。</div>'
        }
      </div>
      <div class="result-section">
        <h4 class="section-label">RTL 检查</h4>
        ${
          rtlIssues.length
            ? `<div class="issue-list">${rtlIssues.map(renderVivadoIssue).join("")}</div>`
            : '<div class="note-box success"><strong>未发现模块连接问题。</strong></div>'
        }
        ${
          (data.modules || []).length
            ? `<details class="details-card vivado-modules">
                <summary>项目索引：${Number(data.modules.length)} 个模块 · ${Number(data.metrics?.signal_count || 0)} 个信号 · ${Number(data.module_graph?.edges?.length || 0)} 条实例关系</summary>
                <div class="vivado-module-list">
                  ${data.modules
                    .map(
                      (module) =>
                        `<div class="vivado-module-row"><strong>${escapeHtml(module.name || "")}</strong><span>${escapeHtml(module.file || "")}</span><small>${Number(module.port_count || 0)} 个接口 · 用到 ${Number(module.instances?.length || 0)} 个子模块</small></div>`
                    )
                    .join("")}
                </div>
                <div class="vivado-edge-list">
                  ${(data.module_graph?.edges || [])
                    .map(
                      (edge) =>
                        `<div><code>${escapeHtml(edge.source || "")}</code><span>→</span><code>${escapeHtml(edge.target || "")}</code></div>`
                    )
                    .join("")}
                </div>
              </details>`
            : ""
        }
      </div>
      <div class="result-section">
        <h4 class="section-label">XDC 检查</h4>
        ${
          xdcIssues.length
            ? `<div class="issue-list">${xdcIssues.map(renderVivadoIssue).join("")}</div>`
            : `<div class="note-box success"><strong>未发现引脚和时钟冲突。</strong> ${Number(xdc.pins?.length || 0)} 条引脚约束，${Number(xdc.clocks?.length || 0)} 条时钟约束。</div>`
        }
        ${
          xdc.clocks?.length
            ? `<div class="vivado-clock-list">${xdc.clocks
                .map(
                  (clock) =>
                    `<span class="metric-pill"><b>${escapeHtml(clock.name || clock.port || "clock")}</b> · ${escapeHtml(clock.port || "")} · ${Number(clock.period || 0)} ns</span>`
                )
                .join("")}</div>`
            : ""
        }
      </div>
      <div class="result-section">
        <h4 class="section-label">Vivado 检查</h4>
        ${renderVivadoReport(report, reportIssues)}
      </div>
      <div class="result-section">
        <h4 class="section-label">编译检查</h4>
        <div class="vivado-tool-card ${escapeHtml(tool.status || "not_run")}">
          <div class="vivado-tool-head"><strong>编译检查</strong><span class="badge ${tool.status === "passed" ? "accent" : tool.status === "failed" ? "warn" : ""}">${escapeHtml(plainRunStatus(tool.status))}</span></div>
          ${
            tool.status === "not_run" || tool.status === "skipped"
              ? `<p>${escapeHtml(plainSkipReason(tool.reason))}</p>`
              : `<div class="metrics-row"><span class="metric-pill"><b>${Number(tool.source_count || 0)}</b> 个源码文件</span><span class="metric-pill"><b>${Number(tool.elapsed_ms || 0)}</b> 毫秒</span><span class="metric-pill"><b>${Number(tool.exit_code || 0) === 0 ? "正常结束" : `退出码 ${Number(tool.exit_code || 0)}`}</b></span></div>`
          }
          ${
            tool.stdout_tail
              ? `<details class="vivado-evidence"><summary>原始输出（高级）</summary><pre class="command-block">${escapeHtml(tool.stdout_tail)}</pre></details>`
              : ""
          }
        </div>
        ${toolIssues.length ? `<div class="issue-list">${toolIssues.map(renderVivadoIssue).join("")}</div>` : ""}
      </div>
      ${
        projectIssues.length
          ? `<div class="result-section"><h4 class="section-label">工程文件</h4><div class="issue-list">${projectIssues.map(renderVivadoIssue).join("")}</div></div>`
          : ""
      }
      <div class="result-section">
        <h4 class="section-label">产物</h4>
        <div class="vivado-artifact-status">
          <span class="badge ${virtual.standard_ready ? "accent" : "warn"}">标准模式（bit + hex）：${virtual.standard_ready ? "可用" : "缺少"}</span>
          <span class="badge ${virtual.configured_ready ? "accent" : "warn"}">配置模式（+ hwh/xsa）：${virtual.configured_ready ? "可用" : "缺少"}</span>
          <span class="badge">bit ${virtual.has_bit ? "有" : "缺"}</span>
          <span class="badge">hex ${virtual.has_hex ? "有" : "缺"}</span>
          <span class="badge">hwh ${virtual.has_hwh ? "有" : "缺"}</span>
          <span class="badge">xsa ${virtual.has_xsa ? "有" : "缺"}</span>
        </div>
        <p class="hint">${escapeHtml(virtual.note || "")}</p>
        ${
          data.artifacts?.length
            ? `<details class="details-card">
                <summary>文件清单（${data.artifacts.length} 个）</summary>
                <div class="vivado-artifact-list">
                  ${data.artifacts
                    .slice(0, 20)
                    .map(
                      (item) =>
                        `<div class="vivado-artifact-row"><span>${escapeHtml(item.kind)}</span><code>${escapeHtml(item.relative_path || "")}</code><small>${Math.round(Number(item.size || 0) / 1024)} KB</small></div>`
                    )
                    .join("")}
                </div>
              </details>`
            : ""
        }
        ${renderVivadoBundleForm(data)}
      </div>
      <div class="note-box">${escapeHtml(data.plain?.friendly_note || "检查由本地工程和 Vivado 工具生成。原始日志与命令输出见“高级”。")}</div>
      <details class="details-card"><summary>高级：完整文本摘要</summary><pre class="command-block">${escapeHtml(data.summary || "")}</pre></details>
      <details class="details-card"><summary>高级：检查规则</summary><pre class="command-block">${escapeHtml(data.notes || "")}</pre></details>
    `;
  }

  async function loadVivadoProjects() {
    const select = $("#vivado-project-select");
    const pathInput = $("#vivado-xpr-path");
    const hint = $("#vivado-config-hint");
    if (!select || !pathInput) return;
    try {
      const payload = await api("/api/vivado/projects");
      const data = payload.data || {};
      const projects = data.projects || [];
      select.innerHTML = projects.length
        ? `<option value="">选择已扫描的工程…</option>${projects
            .map(
              (project) =>
                `<option value="${escapeHtml(project.xpr_path)}">${escapeHtml(project.name)} · ${escapeHtml(project.part || "")} · ${Number(project.source_count || 0)} 个源码 · ${escapeHtml(String(project.xpr_path || "").split("/").slice(-2).join("/"))}</option>`
            )
            .join("")}`
        : '<option value="">未找到 .xpr 工程</option>';
      if (hint) {
        hint.textContent = `会在这些文件夹里找工程：${(data.roots || []).join("、") || "未配置"}。Vivado 安装位置：${data.vivado_home || "未配置"}。实际检查：${data.run_enabled ? "可以使用" : "已关闭"}`;
      }
      const current = pathInput.value.trim();
      if (current) {
        select.value = projects.some((project) => project.xpr_path === current) ? current : "";
      } else if (projects.length) {
        const preferred = projects
          .slice()
          .sort((left, right) => Number(right.source_count || 0) - Number(left.source_count || 0))[0];
        select.value = preferred.xpr_path;
        pathInput.value = preferred.xpr_path;
      }
    } catch (error) {
      if (hint) hint.textContent = `工程扫描失败：${error.message}`;
    }
  }

  async function submitVivado(event) {
    event.preventDefault();
    if (vivadoAbort) {
      toast("已有检查在运行。", "info");
      return;
    }
    const path = $("#vivado-xpr-path")?.value.trim() || "";
    const logPath = $("#vivado-log-path")?.value.trim() || "";
    const runTool = Boolean($("#vivado-run-tool")?.checked);
    const runReports = Boolean($("#vivado-run-reports")?.checked);
    const button = $("#vivado-submit");
    const output = $("#vivado-output");
    const empty = $("#vivado-empty");
    const loading = $("#vivado-loading");
    const progress = $("#vivado-progress");
    const progressTitle = $("#vivado-progress-title");
    const progressDetail = $("#vivado-progress-detail");
    const progressFill = $("#vivado-progress-fill");
    if (!path) {
      toast("选择工程，或填写 .xpr 路径。", "error");
      $("#vivado-xpr-path")?.focus();
      return;
    }
    const controller = new AbortController();
    vivadoAbort = controller;
    setLoading(button, true);
    if (loading) loading.hidden = true;
    if (progress) progress.hidden = false;
    if (progressTitle) progressTitle.textContent = "准备检查…";
    if (progressDetail) progressDetail.textContent = "";
    if (progressFill) progressFill.style.width = "4%";
    if (empty) empty.hidden = true;
    if (output) {
      output.hidden = true;
      output.innerHTML = "";
    }
    const phaseLabels = {
      project: "读取工程",
      log: "分析日志",
      rtl: "解析 RTL 与项目索引",
      xdc: "检查引脚和时钟",
      tool: "运行 xvlog / xelab",
      reports: "运行规则与时序检查",
      done: "整理结果",
    };
    const phasePercent = {
      project: 15,
      log: 30,
      rtl: 46,
      xdc: 58,
      tool: 72,
      reports: 90,
      done: 100,
    };
    let finished = false;
    try {
      await streamRequest(
        "/api/vivado/review/stream",
        { xpr_path: path, log_path: logPath, run_tool: runTool, run_reports: runReports },
        (event, payload) => {
          if (event === "progress") {
            const phase = payload?.phase || "";
            if (progressTitle) progressTitle.textContent = `${phaseLabels[phase] || "正在检查"}…`;
            if (progressFill) progressFill.style.width = `${phasePercent[phase] || 10}%`;
            if (progressDetail) {
              if (phase === "project") progressDetail.textContent = `${payload.name || "工程"} · ${Number(payload.source_count || 0)} 个源码文件`;
              else if (phase === "log") progressDetail.textContent = `${Number(payload.error_count || 0)} 个错误 · ${Number(payload.root_cause_count || 0)} 个原因`;
              else if (phase === "rtl") progressDetail.textContent = `${Number(payload.module_count || 0)} 个模块 · ${Number(payload.signal_count || 0)} 个信号 · ${payload.parser || ""}`;
              else if (phase === "xdc") progressDetail.textContent = `${Number(payload.pin_count || 0)} 条引脚约束 · ${Number(payload.clock_count || 0)} 条时钟约束`;
              else if (phase === "tool" || phase === "reports") progressDetail.textContent = `状态：${plainRunStatus(payload.status || "not_run")}`;
              else if (phase === "done") progressDetail.textContent = "检查完成。";
            }
          } else if (event === "partial") {
            if (output && payload) {
              output.innerHTML = renderVivado(payload, {
                provider: "offline",
                model: "vivado-project-doctor",
                elapsed_ms: 0,
                warnings: [],
                fallback: false,
                requested_provider: "auto",
              });
              output.hidden = false;
              highlight(output);
      revealResult(output);
              initVivadoBundle(payload);
            }
          } else if (event === "result") {
            finished = true;
            const data = payload?.data || {};
            if (loading) loading.hidden = true;
            if (progress) progress.hidden = true;
            if (output) {
              output.innerHTML = renderVivado(data, payload?.meta || {});
              output.hidden = false;
              highlight(output);
      revealResult(output);
              initVivadoBundle(data);
            }
            if (empty) empty.hidden = true;
            const select = $("#vivado-project-select");
            if (select) select.value = (data.project || {}).xpr_path || "";
            loadHistory();
          } else if (event === "cancelled") {
            finished = true;
            if (progressTitle) progressTitle.textContent = "检查已取消";
            if (progressDetail) progressDetail.textContent = payload?.message || "可以重新运行检查。";
            toast("检查已取消。");
          } else if (event === "error") {
            throw new Error(payload?.message || "检查失败。");
          }
        },
        controller.signal
      );
    } catch (error) {
      if (error?.name === "AbortError") {
        toast("检查已取消。");
      } else {
        if (output) {
          showError(output, error);
          output.hidden = false;
        }
      }
    } finally {
      if (loading) loading.hidden = true;
      if (progress) progress.hidden = true;
      if (empty) empty.hidden = Boolean(output && !output.hidden);
      if (vivadoAbort === controller) vivadoAbort = null;
      setLoading(button, false);
      if (!finished) {
        // The partial report remains visible after cancel/error.
      }
    }
  }

  function initVivadoBundle(data) {
    const form = $("#vivado-bundle-form");
    if (!form) return;
    const result = $("#vivado-bundle-result");
    const confirm = $("#vivado-bundle-confirm");
    const modeHint = $("#vivado-bundle-mode-hint");
    const updateMode = () => {
      const hasConfig = Boolean(form.elements.hwh?.value || form.elements.xsa?.value);
      if (modeHint) {
        modeHint.textContent = hasConfig
          ? "当前选择：配置模式（bit + hex + hwh/xsa）"
          : "当前选择：标准模式（bit + hex）";
      }
    };
    form.querySelectorAll("select").forEach((select) => select.addEventListener("change", updateMode));
    updateMode();
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const bit = form.elements.bit?.value || "";
      const hex = form.elements.hex?.value || "";
      const hwh = form.elements.hwh?.value || "";
      const xsa = form.elements.xsa?.value || "";
      const button = form.querySelector('button[type="submit"]');
      if (!bit || !hex) {
        toast("选择 bit 和 hex 文件。", "error");
        return;
      }
      if (!confirm?.checked) {
        toast("勾选“确认选择”。", "error");
        confirm?.focus();
        return;
      }
      setLoading(button, true);
      if (result) result.innerHTML = '<div class="note-box">正在打包…</div>';
      try {
        const payload = await api("/api/vivado/bundle", {
          method: "POST",
          body: {
            xpr_path: data.xpr_path,
            bit_path: bit,
            hex_path: hex,
            hwh_path: hwh,
            xsa_path: xsa,
            confirm: true,
          },
        });
        const bundle = payload.data;
        if (result) {
          result.innerHTML = `
            <div class="vivado-bundle-result-card">
              <strong>已生成${bundle.mode === "configured" ? "配置" : "标准"}模式包</strong>
              <div class="badge-row">
                <span class="badge accent">${bundle.mode === "configured" ? "配置模式" : "标准模式"}</span>
                <span class="badge">${Math.max(1, Math.round(Number(bundle.size || 0) / 1024))} KB</span>
                <span class="badge">${Number((bundle.manifest?.files || []).length)} 个文件</span>
                <span class="badge">已确认</span>
              </div>
              ${(bundle.warnings || []).length ? `<div class="note-box"><strong>打包时发现：</strong>${bundle.warnings.map((item) => escapeHtml(item)).join("；")}</div>` : ""}
              <div class="form-actions">
                <a class="btn btn-primary" href="${escapeHtml(bundle.download_url)}" download>下载 ZIP</a>
                <span class="hint">SHA256 ${escapeHtml((bundle.sha256 || "").slice(0, 16))}…</span>
              </div>
              <details class="details-card"><summary>manifest.json</summary><pre class="command-block">${escapeHtml(JSON.stringify(bundle.manifest || {}, null, 2))}</pre></details>
            </div>
          `;
        }
        toast("EGO1 包已经生成。");
        loadHistory();
      } catch (error) {
        if (result) result.innerHTML = `<div class="note-box"><strong>打包失败：</strong>${escapeHtml(error.message)}</div>`;
        toast(error.message, "error");
      } finally {
        setLoading(button, false);
      }
    });
  }

  function clearVivado() {
    if (vivadoAbort) {
      vivadoAbort.abort();
      vivadoAbort = null;
    }
    const pathInput = $("#vivado-xpr-path");
    const logInput = $("#vivado-log-path");
    const runTool = $("#vivado-run-tool");
    const output = $("#vivado-output");
    const empty = $("#vivado-empty");
    const loading = $("#vivado-loading");
    if (pathInput) pathInput.value = "";
    const projectSelect = $("#vivado-project-select");
    if (projectSelect) projectSelect.value = "";
    if (logInput) logInput.value = "";
    if (runTool) runTool.checked = false;
    if (output) {
      output.innerHTML = "";
      output.hidden = true;
    }
    if (loading) loading.hidden = true;
    if (empty) empty.hidden = false;
    toast("已经清空，可以重新选择。");
  }

  function initVivado() {
    const form = $("#vivado-form");
    if (!form) return;
    form.addEventListener("submit", submitVivado);
    $("#vivado-project-select")?.addEventListener("change", (event) => {
      const value = event.target.value;
      if (value) $("#vivado-xpr-path").value = value;
    });
    $("#vivado-clear")?.addEventListener("click", clearVivado);
    $("#vivado-cancel")?.addEventListener("click", () => {
      if (vivadoAbort) vivadoAbort.abort();
    });
    loadVivadoProjects();
  }

  // ------------------------------------------------------------------
  // History
  // ------------------------------------------------------------------
  function renderHistory(items) {
    if (!items.length) {
      return `
        <div class="empty-state compact">
          <div class="empty-orb"><svg class="icon"><use href="#i-history"></use></svg></div>
          <h3>暂无记录</h3>
          <p>完成一次生成、审查或诊断后，这里会出现一条记录。只保存元数据，不保存代码正文。</p>
        </div>
      `;
    }
    return items
      .map((item) => {
        const action = item.action || "generate";
        const icon = ACTION_ICON[action] || "i-history";
        const provider = item.provider === "llm" ? "llm" : "offline";
        return `
          <div class="history-item">
            <div class="history-icon"><svg class="icon"><use href="#${icon}"></use></svg></div>
            <div>
              <div class="history-title">${escapeHtml(item.title || ACTION_LABEL[action] || "操作记录")}</div>
              <div class="history-meta">
                <span>${escapeHtml(ACTION_LABEL[action] || action)}</span>
                <span>${escapeHtml(LANG_LABEL[item.language] || item.language || "—")}</span>
                <span class="history-provider ${provider}">${provider === "llm" ? "LLM" : "离线"}</span>
                <span>${formatMs(item.elapsed_ms)}</span>
              </div>
            </div>
            <div class="history-time">${escapeHtml(formatDate(item.created_at))}</div>
          </div>
        `;
      })
      .join("");
  }

  async function loadHistory() {
    const container = $("#history-list");
    if (!container) return;
    container.innerHTML = skeleton("正在读取本地历史记录……", false);
    try {
      const payload = await api("/api/history?limit=50");
      container.innerHTML = renderHistory(payload.data.items || []);
    } catch (error) {
      showError(container, error);
    }
  }

  async function clearHistory() {
    if (!window.confirm("清空本机历史记录？此操作不可恢复。")) {
      return;
    }
    try {
      await api("/api/history", { method: "DELETE" });
      toast("历史记录已清空。");
      await loadHistory();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  // ------------------------------------------------------------------
  // Demo presets
  // ------------------------------------------------------------------
  function initDemos() {
    $$("#generate-presets [data-preset]").forEach((button) => {
      button.addEventListener("click", () => {
        if (fillGenerate(button.dataset.preset)) toast("已填入示例需求。");
      });
    });

    $$("[data-complete-preset]").forEach((button) => {
      button.addEventListener("click", () => {
        const demo = DEMOS.complete[button.dataset.completePreset];
        if (!demo) return;
        $("#complete-code").value = demo.code;
        $("#complete-language").value = demo.language;
        toast("已填入代码前缀。");
      });
    });

    $$("[data-review-preset]").forEach((button) => {
      button.addEventListener("click", () => {
        const demo = DEMOS.review[button.dataset.reviewPreset];
        if (!demo) return;
        $("#review-code").value = demo.code;
        $("#review-language").value = demo.language;
        toast("已填入示例代码。");
      });
    });

    $$("[data-explain-preset]").forEach((button) => {
      button.addEventListener("click", () => {
        const demo = DEMOS.explain[button.dataset.explainPreset];
        if (!demo) return;
        $("#explain-code").value = demo.code;
        $("#explain-language").value = demo.language;
        toast("已填入示例代码。");
      });
    });

    $$("[data-tests-preset]").forEach((button) => {
      button.addEventListener("click", () => {
        const demo = DEMOS.tests[button.dataset.testsPreset];
        if (!demo) return;
        $("#tests-code").value = demo.code;
        $("#tests-requirement").value = demo.requirement || "";
        $("#tests-language").value = demo.language;
        toast("已填入待测代码与需求。");
      });
    });

    $$("[data-docs-preset]").forEach((button) => {
      button.addEventListener("click", () => {
        const demo = DEMOS.docs[button.dataset.docsPreset];
        if (!demo) return;
        $("#docs-code").value = demo.code;
        $("#docs-language").value = demo.language;
        toast("已填入源代码。");
      });
    });

    $$("[data-diagnose-preset]").forEach((button) => {
      button.addEventListener("click", () => {
        const demo = DEMOS.diagnose[button.dataset.diagnosePreset];
        if (!demo) return;
        $("#diagnose-error").value = demo.error;
        $("#diagnose-code").value = demo.code || "";
        $("#diagnose-language").value = demo.language;
        toast("已填入错误示例。");
      });
    });
  }

  function applyWebLanguage() {
    const i18n = window.KeryxWebI18n;
    if (!i18n) return;
    state.uiLanguage = i18n.language;
    i18n.translateDom(document.body);
  }

  function toggleWebLanguage() {
    const i18n = window.KeryxWebI18n;
    if (!i18n) return;
    i18n.setLanguage(i18n.language === "en" ? "zh" : "en");
    applyWebLanguage();
  }

  function initForms() {
    $("#generate-form")?.addEventListener("submit", submitGenerate);
    $("#complete-form")?.addEventListener("submit", submitComplete);
    $("#review-form")?.addEventListener("submit", submitReview);
    $("#explain-form")?.addEventListener("submit", submitExplain);
    $("#tests-form")?.addEventListener("submit", submitTests);
    $("#docs-form")?.addEventListener("submit", submitDocs);
    $("#diagnose-form")?.addEventListener("submit", submitDiagnose);
    $("#language-toggle")?.addEventListener("click", toggleWebLanguage);
    $("#diagnose-locate")?.addEventListener("click", () => {
      void locateDiagnoseError({ fill: true });
    });

    const prompt = $("#generate-prompt");
    prompt?.addEventListener("input", updatePromptCount);

    $("#generate-clear")?.addEventListener("click", () => {
      $("#generate-prompt").value = "";
      $("#generate-context").value = "";
      updatePromptCount();
      $("#generate-prompt").focus();
    });
    $("#complete-clear")?.addEventListener("click", () => {
      $("#complete-code").value = "";
      $("#complete-code").focus();
    });
    $("#review-clear")?.addEventListener("click", () => {
      $("#review-code").value = "";
      $("#review-code").focus();
    });
    $("#explain-clear")?.addEventListener("click", () => {
      $("#explain-code").value = "";
      $("#explain-code").focus();
    });
    $("#tests-clear")?.addEventListener("click", () => {
      $("#tests-code").value = "";
      $("#tests-requirement").value = "";
      $("#tests-code").focus();
    });
    $("#docs-clear")?.addEventListener("click", () => {
      $("#docs-code").value = "";
      $("#docs-code").focus();
    });
    $("#diagnose-clear")?.addEventListener("click", () => {
      $("#diagnose-error").value = "";
      $("#diagnose-code").value = "";
      const locations = $("#diagnose-locations");
      if (locations) {
        locations.hidden = true;
        locations.innerHTML = "";
      }
      $("#diagnose-error").focus();
    });
  }

  function initGlobalClicks() {
    document.addEventListener("click", async (event) => {
      const nav = event.target.closest("[data-nav]");
      if (nav) {
        event.preventDefault();
        setView(nav.dataset.nav);
        return;
      }

      const runButton = event.target.closest("#toolbar-run");
      if (runButton) {
        const form = document.querySelector(".view.active form");
        if (form) form.requestSubmit();
        else toast("当前工具没有表单。", "error");
        return;
      }

      const clearButton = event.target.closest("#toolbar-clear");
      if (clearButton) {
        const activeView = document.querySelector(".view.active");
        const clear = activeView?.querySelector('button[id$="-clear"]');
        if (clear) clear.click();
        else toast("当前工具没有可清空的表单。", "error");
        return;
      }

      const healthCheck = event.target.closest("[data-health-check]");
      if (healthCheck) {
        if (await loadHealth()) {
          toast("已重新检测连接。");
        }
        return;
      }

      const providerPill = event.target.closest("#provider-pill");
      if (providerPill) {
        if (await loadHealth()) {
          toast("连接正常。");
        }
        return;
      }

      const copyKey = event.target.closest("[data-copy-key]");
      if (copyKey) {
        const item = state.copyStore.get(copyKey.dataset.copyKey);
        if (item) {
          await copyText(item.code);
          toast("代码已复制。");
        }
        return;
      }

      const downloadKey = event.target.closest("[data-download-key]");
      if (downloadKey) {
        const item = state.copyStore.get(downloadKey.dataset.downloadKey);
        if (item) {
          const extension = EXT[item.language] || "txt";
          downloadText(`${item.name}.${extension}`, item.code);
          toast("已开始下载。");
        }
        return;
      }

      const copyTarget = event.target.closest("[data-copy-target]");
      if (copyTarget) {
        const target = document.getElementById(copyTarget.dataset.copyTarget);
        if (target) {
          await copyText(target.textContent || "");
          toast("已复制。");
        }
        return;
      }

      const transfer = event.target.closest("[data-transfer]");
      if (transfer) {
        transferFromGeneration(transfer.dataset.transfer);
        return;
      }

      const followUp = event.target.closest("[data-follow-up]");
      if (followUp) {
        const prompt = $("#generate-prompt");
        if (prompt) {
          prompt.value = followUp.dataset.followUp;
          updatePromptCount();
        }
        setView("generate");
        $("#generate-prompt")?.focus();
        return;
      }

      const applySuggestionButton = event.target.closest("[data-apply-suggestion]");
      if (applySuggestionButton) {
        applySuggestion(Number(applySuggestionButton.dataset.applySuggestion));
        return;
      }

      if (event.target.closest("[data-docs-copy]")) {
        if (state.lastDocs) {
          await copyText(state.lastDocs.markdown);
          toast("Markdown 已复制。");
        }
        return;
      }

      if (event.target.closest("[data-docs-download]")) {
        if (state.lastDocs) {
          downloadText("keryx-api-docs.md", state.lastDocs.markdown, "text/markdown;charset=utf-8");
          toast("文档已开始下载。");
        }
      }
    });

    document.addEventListener("keydown", (event) => {
      if (!(event.ctrlKey || event.metaKey) || event.key !== "Enter") return;
      const activeView = $(".view.active");
      const form = activeView?.querySelector("form");
      if (!form) return;
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      if (button && !button.disabled) {
        form.requestSubmit(button);
      }
    });

    $("#history-refresh")?.addEventListener("click", loadHistory);
    $("#history-clear")?.addEventListener("click", clearHistory);

    window.addEventListener("hashchange", () => {
      const name = window.location.hash.replace("#", "");
      if (VIEW_META[name] && name !== state.view) {
        setView(name, { silent: true });
      }
    });
  }

  function initSidebarResize() {
    const shell = $(".app-shell");
    const resizer = $("#sidebar-resizer");
    const toggle = $("#sidebar-toggle");
    const arrow = $("#sidebar-collapse-arrow");
    if (!shell || !resizer || !toggle) return;
    const STORAGE_KEY = "keryx-sidebar-width";
    const DEFAULT_WIDTH = 208;
    const MIN_WIDTH = 160;
    const MAX_WIDTH = 380;
    const COLLAPSE_BELOW = 72;
    let lastExpanded = DEFAULT_WIDTH;
    let currentWidth = DEFAULT_WIDTH;
    let dragging = false;
    const rawStored = localStorage.getItem(STORAGE_KEY);
    const stored = rawStored === null ? Number.NaN : Number(rawStored);
    if (Number.isFinite(stored) && stored >= 0) {
      if (stored === 0) currentWidth = 0;
      else currentWidth = Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, stored));
    }
    // Assistant entry points pass ?sidebar=open so an old collapsed preference
    // does not hide the tool navigation when the workspace is opened in the editor.
    const forceSidebarOpen =
      new URLSearchParams(window.location.search).get("sidebar") === "open";
    if (forceSidebarOpen && currentWidth === 0) {
      currentWidth = DEFAULT_WIDTH;
    }
    if (currentWidth > 0) lastExpanded = currentWidth;

    const applyWidth = (width, persist = true) => {
      const next =
        width <= COLLAPSE_BELOW ? 0 : Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, Math.round(width)));
      shell.style.setProperty("--sidebar-width", `${next}px`);
      shell.classList.toggle("sidebar-collapsed", next === 0);
      resizer.setAttribute("aria-valuenow", String(next));
      const expanded = next > 0;
      toggle.setAttribute("aria-expanded", String(expanded));
      toggle.title = expanded ? "折叠工具导航" : "展开工具导航";
      toggle.setAttribute("aria-label", expanded ? "折叠工具导航" : "展开工具导航");
      if (arrow) {
        arrow.setAttribute("aria-expanded", String(expanded));
        arrow.title = expanded ? "折叠工具目录" : "展开工具目录";
        arrow.setAttribute("aria-label", expanded ? "折叠工具目录" : "展开工具目录");
      }
      if (expanded && !dragging) lastExpanded = next;
      currentWidth = next;
      if (persist) localStorage.setItem(STORAGE_KEY, String(next));
    };

    applyWidth(currentWidth, false);

    let pointerId = null;
    const stopDrag = (event) => {
      if (!dragging) return;
      dragging = false;
      document.body.classList.remove("sidebar-resizing");
      if (pointerId !== null && resizer.hasPointerCapture?.(pointerId)) {
        resizer.releasePointerCapture(pointerId);
      }
      pointerId = null;
      applyWidth(currentWidth, true);
      event?.preventDefault?.();
    };

    resizer.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 && event.pointerType !== "touch") return;
      if (currentWidth > 0) lastExpanded = currentWidth;
      dragging = true;
      pointerId = event.pointerId;
      resizer.setPointerCapture?.(event.pointerId);
      document.body.classList.add("sidebar-resizing");
      event.preventDefault();
    });
    resizer.addEventListener("pointermove", (event) => {
      if (!dragging) return;
      const left = shell.getBoundingClientRect().left;
      applyWidth(event.clientX - left, false);
    });
    resizer.addEventListener("pointerup", stopDrag);
    resizer.addEventListener("pointercancel", stopDrag);
    resizer.addEventListener("dblclick", () => applyWidth(DEFAULT_WIDTH));
    resizer.addEventListener("keydown", (event) => {
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        applyWidth(currentWidth - 16);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        applyWidth(currentWidth === 0 ? MIN_WIDTH : currentWidth + 16);
      } else if (event.key === "Home") {
        event.preventDefault();
        applyWidth(0);
      } else if (event.key === "End") {
        event.preventDefault();
        applyWidth(MAX_WIDTH);
      }
    });
    const toggleSidebar = () => {
      applyWidth(currentWidth > 0 ? 0 : Math.max(lastExpanded, MIN_WIDTH));
    };
    toggle.addEventListener("click", toggleSidebar);
    if (arrow) {
      arrow.addEventListener("pointerdown", (event) => event.stopPropagation());
      arrow.addEventListener("click", toggleSidebar);
    }
  }

  function initNavSearch() {
    const input = $("#nav-search");
    if (!input) return;
    input.addEventListener("input", () => {
      const query = input.value.trim().toLowerCase();
      const sidebar = $(".sidebar");
      sidebar?.classList.toggle("is-searching", Boolean(query));
      $$(".nav").forEach((nav) => {
        let visible = false;
        $$(".nav-item", nav).forEach((item) => {
          const label = (item.querySelector(".nav-text")?.textContent || "").toLowerCase();
          const match = !query || label.includes(query);
          item.classList.toggle("is-filtered", !match);
          visible = visible || match;
        });
        nav.classList.toggle("is-filtered", !visible);
      });
    });
  }

  function init() {
    window.KeryxWebI18n?.install();
    applyWebLanguage();
    initTheme();
    initForms();
    initDemos();
    initNavSearch();
    initSidebarResize();
    initGlobalClicks();
    initWorkspace();
    initVivado();
    updatePromptCount();

    const params = new URLSearchParams(window.location.search);
    const workspaceParam = params.get("workspace");
    const vivadoParam = params.get("vivado");
    const vivadoRunParam = params.get("vivado_run") === "1";
    const vivadoReportsParam = params.get("vivado_reports") === "1";
    const initialView = workspaceParam
      ? "workspace"
      : vivadoParam
        ? "vivado"
        : window.location.hash.replace("#", "");
    setView(VIEW_META[initialView] ? initialView : "diagnose", { silent: true, noScroll: true });
    loadHealth();
    loadHistory();
    if (workspaceParam) loadWorkspaceSession(workspaceParam);
    if (vivadoParam) {
      const input = $("#vivado-xpr-path");
      if (input) input.value = vivadoParam;
      const runTool = $("#vivado-run-tool");
      const runReports = $("#vivado-run-reports");
      if (runTool && vivadoRunParam) runTool.checked = true;
      if (runReports && vivadoReportsParam) runReports.checked = true;
      window.setTimeout(() => {
        if (input?.value.trim()) $("#vivado-form")?.requestSubmit();
      }, 350);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
