/*
 * Real-browser check for the Web workbench Markdown output path.
 *
 * Start an offline test backend first:
 *   KERYX_PROVIDER=offline KERYX_FIM_ENABLED=false \
 *     KERYX_DB_PATH=/tmp/keryx-web-markdown.db .venv/bin/keryx serve --port 8100
 * then:
 *   KERYX_WEB_URL=http://127.0.0.1:8100/workspace node test/web-markdown.smoke.js
 *
 * The /api/docs response is intercepted with hostile model output.  The preview
 * must keep Markdown content but create no img/iframe/script/form/svg/style
 * elements, no javascript: links, no inline handlers, and no remote fetch.
 */
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { chromium } = require("playwright-core");

function findChromium() {
  const candidates = [];
  if (process.env.KERYX_CHROMIUM) candidates.push(process.env.KERYX_CHROMIUM);
  const home = os.homedir();
  const roots = [
    process.env.PLAYWRIGHT_BROWSERS_PATH,
    path.join(home, ".cache", "ms-playwright"),
    process.env.LOCALAPPDATA ? path.join(process.env.LOCALAPPDATA, "ms-playwright") : "",
  ].filter(Boolean);
  for (const cacheRoot of roots) {
    if (!fs.existsSync(cacheRoot)) continue;
    for (const entry of fs.readdirSync(cacheRoot)) {
      if (entry.startsWith("chromium-")) {
        candidates.push(path.join(cacheRoot, entry, "chrome-linux", "chrome"));
        candidates.push(path.join(cacheRoot, entry, "chrome-linux", "headless_shell"));
        candidates.push(path.join(cacheRoot, entry, "chrome-win", "chrome.exe"));
      }
      if (entry.startsWith("chromium_headless_shell-")) {
        candidates.push(path.join(cacheRoot, entry, "chrome-linux", "headless_shell"));
      }
    }
  }
  candidates.push(
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome",
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe"
  );
  return candidates.find((candidate) => candidate && fs.existsSync(candidate));
}

const malicious = [
  "# 安全测试",
  "",
  '<img src="https://example.invalid/track.png" onerror="window.__xss=1">',
  "",
  '<iframe src="https://example.invalid/frame"></iframe>',
  "",
  "<script>window.__xss=2</script>",
  "",
  '<form><input name="x"><button>go</button></form>',
  "",
  '<svg><image href="https://example.invalid/x.png"/></svg>',
  "",
  '<style>@import url("https://example.invalid/x.css");</style>',
  "",
  '<base href="https://example.invalid/">',
  "",
  "[javascript link](javascript:window.__xss=3)",
  "",
  "正常段落。",
  "",
  "```python",
  "print('normal')",
  "```",
].join("\n");

(async () => {
  const executablePath = findChromium();
  if (!executablePath) {
    console.log("SKIP web markdown smoke: no Chromium found (set KERYX_CHROMIUM).");
    process.exit(0);
  }
  const baseUrl = process.env.KERYX_WEB_URL || "http://127.0.0.1:8100/workspace";
  const browser = await chromium.launch({ executablePath, headless: true, args: ["--no-sandbox"] });
  try {
    const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
    const remote = [];
    const errors = [];
    page.on("request", (request) => {
      if (request.url().includes("example.invalid")) remote.push(request.url());
    });
    page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
    await page.route("**/api/docs", async (route) => {
      const request = route.request();
      if (request.method() !== "POST") {
        await route.continue();
        return;
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          data: {
            title: "安全测试",
            doc_markdown: malicious,
            language: "python",
            language_label: "Python",
            notes: "",
          },
          meta: {
            provider: "test",
            model: "security-fixture",
            warnings: [],
            fallback: false,
            attempts: [],
            elapsed_ms: 1,
            prompt_tokens: 0,
            completion_tokens: 0,
            cost_usd: 0,
          },
        }),
      });
    });
    await page.goto(baseUrl, { waitUntil: "domcontentloaded" });
    const removedCopy = await page.evaluate(() => ({
      projectHint: Boolean(document.querySelector(".workspace-loader .hint")),
      vivadoCopy: document.querySelector("#view-vivado .pane-head p")?.textContent || "",
    }));
    if (
      removedCopy.projectHint ||
      removedCopy.vivadoCopy.includes("结构识别与") ||
      removedCopy.vivadoCopy.includes("xvlog/xelab")
    ) {
      throw new Error(`removed workspace/Vivado copy returned: ${JSON.stringify(removedCopy)}`);
    }
    await page.locator('button[data-nav="docs"]').click();
    await page.fill("#docs-code", "def add(a, b):\n    return a + b\n");
    await page.locator("#docs-submit").click();
    await page.waitForSelector("#docs-preview");
    await page.waitForTimeout(300);
    const result = await page.evaluate(() => {
      const preview = document.querySelector("#docs-preview");
      const hrefs = [...preview.querySelectorAll("a")]
        .map((anchor) => (anchor.getAttribute("href") || "").toLowerCase())
        .filter((href) => href.startsWith("javascript:"));
      return {
        tags: {
          img: preview.querySelectorAll("img").length,
          iframe: preview.querySelectorAll("iframe").length,
          script: preview.querySelectorAll("script").length,
          form: preview.querySelectorAll("form").length,
          svg: preview.querySelectorAll("svg").length,
          style: preview.querySelectorAll("style").length,
          base: preview.querySelectorAll("base").length,
        },
        handlers: preview.querySelectorAll("[onerror],[onload],[onclick]").length,
        javascriptLinks: hrefs.length,
        xss: typeof window.__xss,
        heading: preview.textContent.includes("安全测试"),
        code: preview.textContent.includes("print('normal')"),
      };
    });
    const dangerous = Object.entries(result.tags).filter(([, count]) => count > 0);
    if (dangerous.length) throw new Error(`markdown created dangerous tags: ${JSON.stringify(dangerous)}`);
    if (result.handlers) throw new Error(`markdown created event handlers: ${result.handlers}`);
    if (result.javascriptLinks) throw new Error("markdown kept a javascript: link");
    if (result.xss !== "undefined") throw new Error(`markdown executed script: ${result.xss}`);
    if (!result.heading || !result.code) throw new Error("safe Markdown content was lost");
    if (remote.length) throw new Error(`markdown fetched remote content: ${remote.join(", ")}`);
    if (errors.length) throw new Error(`web markdown console errors: ${errors.join(" | ")}`);
    console.log(
      "PASS web markdown security: hostile tags removed, safe heading/code kept, no remote fetch"
    );

    await page.route("**/api/diagnose**", async (route) => {
      const request = route.request();
      const pathname = new URL(request.url()).pathname;
      if (pathname.endsWith("/api/diagnose/locate")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            ok: true,
            data: { files: [], combined_code: "", message: "测试用定位" },
            meta: { provider: "test", model: "fixture", warnings: [], fallback: false },
          }),
        });
        return;
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          ok: true,
          data: {
            summary: "测试失败来自边界判断。",
            file_path: "study_planner/models.py",
            locations: [
              { name: "weekly_minutes", file: "study_planner/reporting.py", line: 17, kind: "function" },
            ],
            likely_causes: [
              {
                cause: "weekly_minutes 的窗口计算错误",
                confidence: 0.99,
                explanation: "第七天没有计入。",
                locations: [
                  { name: "weekly_minutes", file: "study_planner/reporting.py", line: 17, kind: "function" },
                ],
              },
            ],
            error_path: [
              {
                title: "测试调用 validate_minutes",
                detail: "测试期望 0 分钟抛出 ValueError。",
                evidence: "tests/test_planner.py:24",
                locations: [
                  { name: "validate_minutes", file: "study_planner/validation.py", line: 17, kind: "function" },
                ],
              },
            ],
            fixes: ["把 weekly_minutes 中的结束日期改为 start + timedelta(days=6)。"],
            fix_locations: [
              [{ name: "weekly_minutes", file: "study_planner/reporting.py", line: 17, kind: "function" }],
            ],
            example: null,
            example_files: [
              {
                file: "study_planner/reporting.py",
                function: "weekly_minutes",
                line: 17,
                before: "end = start + timedelta(days=5)",
                after: "end = start + timedelta(days=6)",
              },
              {
                file: "study_planner/validation.py",
                function: "normalize_priority",
                line: 16,
                before: "return clean",
                after: "if clean not in VALID_PRIORITIES: raise ValueError(\"bad\")",
              },
            ],
            beginner_tip: "边界值要单独测试。",
            verification: [],
            checklist: [],
            focus_line: 21,
            focus_file: "study_planner/models.py",
            focus_function: "to_dict",
            focus_code: "return {",
            language: "python",
            language_label: "Python",
          },
          meta: { provider: "test", model: "fixture", warnings: [], fallback: false },
        }),
      });
    });
    await page.locator('button[data-nav="diagnose"]').click();
    await page.fill("#diagnose-error", "FAIL: test_invalid_priority\nValueError not raised");
    await page.fill("#diagnose-file", "study_planner/models.py");
    await page.locator("#diagnose-submit").click();
    await page.waitForSelector("#diagnose-output .diagnose-location");
    const diagnoseResult = await page.evaluate(() => {
      const output = document.querySelector("#diagnose-output");
      return {
        chips: [...output.querySelectorAll(".diagnose-location")].map((node) => node.textContent || ""),
        text: output.textContent || "",
      };
    });
    if (diagnoseResult.chips.length < 4) {
      throw new Error(`diagnose location chips missing: ${JSON.stringify(diagnoseResult.chips)}`);
    }
    if (!diagnoseResult.chips.some((chip) => chip.includes("study_planner/reporting.py:17"))) {
      throw new Error("web diagnosis did not show reporting.py:17");
    }
    if (!diagnoseResult.text.includes("study_planner/models.py") || !diagnoseResult.text.includes("to_dict")) {
      throw new Error("web diagnosis source file/focus missing");
    }
    const exampleFiles = await page.evaluate(() => ({
      count: document.querySelectorAll("#diagnose-output .example-file").length,
      heads: [...document.querySelectorAll("#diagnose-output .example-file-head")].map((node) => node.textContent || ""),
    }));
    if (exampleFiles.count !== 2) {
      throw new Error(`web expected two example files, got ${exampleFiles.count}`);
    }
    if (!exampleFiles.heads.some((head) => head.includes("study_planner/reporting.py:17"))) {
      throw new Error(`web example file header missing: ${JSON.stringify(exampleFiles.heads)}`);
    }
    console.log(
      "PASS web diagnose locations: file, line, function chips and focus rendered"
    );
    await page.locator("#language-toggle").click();
    await page.waitForTimeout(120);
    const englishLabel = await page
      .locator('label.field:has(#diagnose-file) .field-label')
      .textContent();
    if (!String(englishLabel || "").includes("Current file path")) {
      throw new Error(`web location form label was not translated: ${englishLabel}`);
    }
    const englishOutput = await page.evaluate(
      () => document.querySelector("#diagnose-output").textContent || ""
    );
    if (!englishOutput.includes("Locations") || !englishOutput.includes("Check first:")) {
      throw new Error("web diagnosis location labels were not translated");
    }
    console.log("PASS web English labels: diagnosis locations and form fields translated");

    const origin = new URL(baseUrl).origin;
    const loadedPage = await browser.newPage({ viewport: { width: 1200, height: 900 } });
    await loadedPage.goto(`${origin}/workspace`, { waitUntil: "domcontentloaded" });
    const loadResponse = await loadedPage.request.post(`${origin}/api/workspace/load`, {
      data: {
        files: [
          { path: "pkg/main.py", content: "from .utils import real_name\n", language: "auto" },
          { path: "pkg/utils.py", content: "def real_name():\n    return 1\n", language: "auto" },
          { path: "pkg/extra.py", content: "from dataclasses import field\n", language: "auto" },
        ],
        workspace_name: "study_planner_first_use",
        workspace_path: "/tmp/study_planner_first_use",
      },
    });
    if (!loadResponse.ok()) {
      throw new Error(`workspace load endpoint failed: ${loadResponse.status()}`);
    }
    const loadPayload = await loadResponse.json();
    const sessionId = loadPayload?.data?.session_id;
    if (!sessionId) throw new Error("workspace load did not return a session_id");
    await loadedPage.goto(
      `${origin}/workspace?workspace=${encodeURIComponent(sessionId)}&view=review#review`,
      { waitUntil: "domcontentloaded" }
    );
    await loadedPage.waitForSelector("#view-review.active");
    await loadedPage.waitForFunction(
      () => document.querySelectorAll("#workspace-file-list .workspace-file-row").length === 3
    );
    const removedWorkspaceNotes = await loadedPage.evaluate(() => ({
      sessionNote: Boolean(document.querySelector("#workspace-session-note")),
      text: document.querySelector("#workspace-output")?.textContent || "",
    }));
    if (
      removedWorkspaceNotes.sessionNote ||
      removedWorkspaceNotes.text.includes("项目检查只分析本次载入") ||
      removedWorkspaceNotes.text.includes("只分析已载入文件")
    ) {
      throw new Error("workspace note display should be removed");
    }
    const loadedBadge = await loadedPage.locator("#workspace-output .badge").first().textContent();
    if (!String(loadedBadge || "").includes("本地静态")) {
      throw new Error(`workspace load badge missing: ${loadedBadge}`);
    }
    await loadedPage.waitForFunction(() => {
      const button = document.querySelector("#workspace-submit");
      const hint = document.querySelector("#workspace-model-offline-hint");
      return Boolean(button && hint && (!button.disabled || !hint.hidden));
    });
    const modelMode = await loadedPage.evaluate(() => {
      const button = document.querySelector("#workspace-submit");
      const hint = document.querySelector("#workspace-model-offline-hint");
      return {
        disabled: Boolean(button?.disabled),
        label: button?.textContent || "",
        hintHidden: Boolean(hint?.hidden),
        provider: document.querySelector("#statusbar-mode")?.textContent || "",
      };
    });
    const modelOffline = modelMode.provider.includes("离线");
    if (
      !modelMode.label.includes("模型深度检查") ||
      (modelOffline && (!modelMode.disabled || modelMode.hintHidden)) ||
      (!modelOffline && (modelMode.disabled || !modelMode.hintHidden))
    ) {
      throw new Error(`static/model distinction missing: ${JSON.stringify(modelMode)}`);
    }
    const identity = await loadedPage.evaluate(() => ({
      header: document.querySelector("#current-workspace-name")?.textContent || "",
      banner: document.querySelector("#workspace-identity-name")?.textContent || "",
      count: document.querySelector("#current-workspace-count")?.textContent || "",
    }));
    if (identity.header !== "study_planner_first_use" || identity.banner !== "study_planner_first_use") {
      throw new Error(`workspace identity missing: ${JSON.stringify(identity)}`);
    }
    if (!identity.count.includes("3")) throw new Error(`workspace identity count missing: ${identity.count}`);
    await loadedPage.locator('.nav-item[data-nav="workspace"]').click();
    const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "keryx-ws-"));
    const sameFile = path.join(tempDir, "utils.py");
    fs.writeFileSync(sameFile, "def real_name():\n    return 1\n", "utf8");
    await loadedPage.locator("#workspace-files").setInputFiles(sameFile);
    await loadedPage.waitForFunction(
      () => (document.querySelector("#toast")?.textContent || "").includes("当前文件夹、文件已载入")
    );
    const afterSame = await loadedPage.evaluate(
      () => document.querySelectorAll("#workspace-file-list .workspace-file-row").length
    );
    if (afterSame !== 3) {
      throw new Error(`repeated file selection reloaded workspace: ${afterSame} files`);
    }
    fs.rmSync(tempDir, { recursive: true, force: true });
    const reportZh = await loadedPage.locator("#workspace-output").textContent();
    if (!String(reportZh || "").includes("已导入但未使用")) {
      throw new Error("Chinese workspace issue text missing");
    }
    await loadedPage.locator("#language-toggle").click();
    await loadedPage.waitForFunction(() =>
      (document.querySelector("#workspace-output")?.textContent || "").includes("imported but unused")
    );
    const englishWorkspaceLabels = await loadedPage.evaluate(() => ({
      sections: [...document.querySelectorAll("#workspace-output .section-label")].map((node) => node.textContent),
      badges: [...document.querySelectorAll("#workspace-output .badge")].map((node) => node.textContent),
      modelButton: document.querySelector("#workspace-submit")?.textContent || "",
    }));
    if (
      !englishWorkspaceLabels.sections.some((text) => /Single-file issues/.test(text)) ||
      englishWorkspaceLabels.badges.some((text) => text.includes("个单文件问题")) ||
      !englishWorkspaceLabels.modelButton.includes("Model deep check")
    ) {
      throw new Error(`workspace labels were not translated: ${JSON.stringify(englishWorkspaceLabels)}`);
    }
    await loadedPage.locator("#language-toggle").click();
    await loadedPage.waitForFunction(() =>
      (document.querySelector("#workspace-output")?.textContent || "").includes("已导入但未使用")
    );
    console.log("PASS web workspace load: local load, view handoff, files loaded and duplicate file guarded");

    const embeddedPage = await browser.newPage({ viewport: { width: 1200, height: 900 } });
    await embeddedPage.setContent(
      `<iframe id="keryx-embedded" src="${origin}/workspace" style="width:1180px;height:880px;border:0"></iframe>`,
      { waitUntil: "domcontentloaded" }
    );
    await embeddedPage.waitForTimeout(500);
    const frame = embeddedPage.frames().find((item) => item.url().startsWith(origin));
    if (!frame) throw new Error("embedded workbench frame not found");
    await frame.waitForSelector("#workspace-top-select:not([hidden])");
    await frame.locator('.nav-item[data-nav="workspace"]').click();
    await frame.waitForSelector("#workspace-select-vscode:not([hidden])");
    await frame.waitForSelector("#workspace-load-current:not([hidden])");
    await embeddedPage.evaluate(() => {
      const iframe = document.querySelector("iframe");
      iframe?.contentWindow?.postMessage(
        { source: "keryx-host", type: "theme", value: "light" },
        "*"
      );
      window.__themeMessages = [];
      window.__languageMessages = [];
      window.addEventListener("message", (event) => {
        const message = event.data || {};
        if (message.source !== "keryx-web") return;
        if (message.type === "theme") window.__themeMessages.push(message);
        if (message.type === "language") window.__languageMessages.push(message);
      });
    });
    await frame.waitForFunction(() => document.documentElement.dataset.theme === "light");
    await frame.locator("#theme-toggle").click();
    await embeddedPage.waitForFunction(
      () => (window.__themeMessages || []).some((message) => message.value === "dark")
    );
    await embeddedPage.evaluate(() => {
      const iframe = document.querySelector("iframe");
      iframe?.contentWindow?.postMessage(
        { source: "keryx-host", type: "language", value: "en" },
        "*"
      );
    });
    await frame.waitForFunction(() => document.documentElement.lang === "en");
    await frame.locator("#language-toggle").click();
    await embeddedPage.waitForFunction(
      () => (window.__languageMessages || []).some((message) => message.value === "zh")
    );
    console.log("PASS web embedded workspace controls: select/load buttons visible");
    const themePage = await browser.newPage({ viewport: { width: 1000, height: 800 } });
    await themePage.goto(`${origin}/workspace?keryx_theme=light&keryx_language=en`, {
      waitUntil: "domcontentloaded",
    });
    await themePage.waitForFunction(
      () =>
        document.documentElement.dataset.theme === "light" &&
        document.documentElement.lang === "en"
    );
    await themePage.close();
    console.log("PASS web theme: initial query, host theme message and toggle notification");

    const localPage = await browser.newPage({ viewport: { width: 1200, height: 900 } });
    const localRequests = [];
    localPage.on("request", (request) => {
      if (request.url().includes("/api/workspace/")) localRequests.push(request.url());
    });
    await localPage.goto(`${origin}/workspace?view=workspace`, { waitUntil: "domcontentloaded" });
    const localTemp = fs.mkdtempSync(path.join(os.tmpdir(), "keryx-local-first-"));
    const localFile = path.join(localTemp, "sample.py");
    fs.writeFileSync(localFile, "import os\n\ndef greet(name):\n    return name\n", "utf8");
    await localPage.locator("#workspace-files").setInputFiles(localFile);
    await localPage.waitForSelector("#workspace-output:not([hidden]) .result-head", {
      timeout: 60000,
    });
    const localState = await localPage.evaluate(() => ({
      modelDisabled: Boolean(document.querySelector("#workspace-submit")?.disabled),
      modelType: document.querySelector("#workspace-submit")?.getAttribute("type"),
      localDisabled: Boolean(document.querySelector("#workspace-local-refresh")?.disabled),
      hintVisible: !document.querySelector("#workspace-model-offline-hint")?.hidden,
      filter: Boolean(document.querySelector("#workspace-issue-search")),
    }));
    if (
      !localState.modelDisabled ||
      localState.modelType !== "button" ||
      localState.localDisabled ||
      !localState.hintVisible ||
      !localState.filter
    ) {
      throw new Error(`local-first workspace state incorrect: ${JSON.stringify(localState)}`);
    }
    const firstLoads = localRequests.filter((url) => url.endsWith("/api/workspace/load")).length;
    const firstReviews = localRequests.filter((url) => url.endsWith("/api/workspace/review")).length;
    if (firstLoads !== 1 || firstReviews !== 0) {
      throw new Error(`workspace should auto-load locally: ${JSON.stringify(localRequests)}`);
    }
    await localPage.locator("#toolbar-run").click();
    await localPage.waitForSelector("#workspace-output:not([hidden]) .result-head", {
      timeout: 60000,
    });
    const afterRunLoads = localRequests.filter((url) => url.endsWith("/api/workspace/load")).length;
    const afterRunReviews = localRequests.filter((url) => url.endsWith("/api/workspace/review")).length;
    if (afterRunLoads !== 2 || afterRunReviews !== 0) {
      throw new Error(`workspace run should stay local: ${JSON.stringify(localRequests)}`);
    }
    await localPage.locator("#workspace-issue-search").fill("no-such-issue");
    if (!(await localPage.locator("#workspace-filter-empty").isVisible())) {
      throw new Error("workspace filter empty state missing");
    }
    await localPage.locator("#workspace-issue-search").fill("");
    await localPage.locator("button.workspace-file-badge").first().click();
    const previewPath = await localPage.locator("#workspace-preview-path").textContent();
    if (!String(previewPath || "").includes("sample.py")) {
      throw new Error(`workspace issue file badge did not preview: ${previewPath}`);
    }
    await localPage.locator("#language-toggle").click();
    await localPage.waitForFunction(
      () => document.querySelector("#workspace-issue-search")?.placeholder === "Search files, rules, or issues"
    );
    await localPage.close();
    fs.rmSync(localTemp, { recursive: true, force: true });
    console.log("PASS web workspace local-first: auto check, explicit model separation, filters, and file jump");
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
