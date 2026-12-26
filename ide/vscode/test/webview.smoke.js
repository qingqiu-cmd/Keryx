/*
 * Real Chromium smoke test for the Keryx webviews.
 *
 * It loads the same HTML/CSS/JS that the extension ships, serves it with the
 * production CSP, stubs acquireVsCodeApi, and exercises layout/interaction.
 * No backend or VS Code host is required; the symbol insight fixture is a
 * captured /api/symbol/insight response (fixtures/symbol-insight.json).
 *
 * Run: npm run test:webview
 * A Chromium executable is required. Set KERYX_CHROMIUM to override discovery.
 */
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");
const { chromium } = require("playwright-core");

const root = path.resolve(__dirname, "..");
const mediaDir = path.join(root, "media");
const fixture = JSON.parse(
  fs.readFileSync(path.join(__dirname, "fixtures", "symbol-insight.json"), "utf8")
);
const agentTemplate = fs.readFileSync(path.join(mediaDir, "agent.html"), "utf8");
const symbolTemplate = fs.readFileSync(path.join(mediaDir, "symbol.html"), "utf8");
const editTemplate = fs.readFileSync(path.join(mediaDir, "edit-area.html"), "utf8");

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

function agentHtml(origin) {
  return agentTemplate
    .replace(/\{\{csp\}\}/g, origin)
    .replace(/\{\{nonce\}\}/g, "testnonce")
    .replace(/\{\{css\}\}/g, "/media/agent.css")
    .replace(/\{\{js\}\}/g, "/media/agent.js")
    .replace(/\{\{assistantIcon\}\}/g, "/media/keryx-assistant.png")
    .replace(/\{\{frameSource\}\}/g, origin)
    .replace(/\{\{largeClass\}\}/g, "");
}

function symbolHtml(origin) {
  return symbolTemplate
    .replace(/\{\{csp\}\}/g, origin)
    .replace(/\{\{nonce\}\}/g, "testnonce")
    .replace(/\{\{agentCss\}\}/g, "/media/agent.css")
    .replace(/\{\{symbolCss\}\}/g, "/media/symbol.css")
    .replace(/\{\{assistantIcon\}\}/g, "/media/keryx-assistant.png")
    .replace(/\{\{js\}\}/g, "/media/symbol.js");
}

function editAreaHtml(origin) {
  return editTemplate
    .replace(/\{\{csp\}\}/g, origin)
    .replace(/\{\{nonce\}\}/g, "testnonce")
    .replace(/\{\{css\}\}/g, "/media/agent.css")
    .replace(/\{\{editCss\}\}/g, "/media/edit-area.css")
    .replace(/\{\{assistantIcon\}\}/g, "/media/keryx-assistant.png")
    .replace(/\{\{js\}\}/g, "/media/edit-area.js");
}

function startServer() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const url = new URL(req.url, "http://127.0.0.1");
      const origin = `http://127.0.0.1:${server.address().port}`;
      if (url.pathname === "/agent") {
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
        res.end(agentHtml(origin));
        return;
      }
      if (url.pathname === "/symbol") {
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
        res.end(symbolHtml(origin));
        return;
      }
      if (url.pathname === "/edit-area") {
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
        res.end(editAreaHtml(origin));
        return;
      }
      if (url.pathname === "/bridge") {
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
        res.end(
          '<!doctype html><script>parent.postMessage({source:"keryx-web",type:"editWorkspace",sessionId:"bridge-session",files:["a.py","b.py"]},"*");</script>'
        );
        return;
      }
      if (url.pathname.startsWith("/media/")) {
        const file = path.join(mediaDir, path.basename(url.pathname));
        if (!fs.existsSync(file)) {
          res.statusCode = 404;
          res.end("not found");
          return;
        }
        const type =
          {
            ".css": "text/css",
            ".js": "text/javascript",
            ".png": "image/png",
            ".svg": "image/svg+xml",
          }[path.extname(file)] || "application/octet-stream";
        res.writeHead(200, { "Content-Type": type });
        fs.createReadStream(file).pipe(res);
        return;
      }
      if (url.pathname === "/favicon.ico") {
        res.statusCode = 204;
        res.end();
        return;
      }
      res.statusCode = 404;
      res.end("not found");
    });
    server.listen(0, "127.0.0.1", () => resolve(server));
  });
}

async function addStub(context) {
  await context.addInitScript(() => {
    window.__messages = [];
    window.acquireVsCodeApi = () => ({
      postMessage: (message) => {
        window.__messages.push(message);
      },
    });
  });
}

async function waitReady(page) {
  await page.waitForFunction(() => window.__messages?.some((message) => message.type === "ready"));
}

async function checkAgentComposer(browser, baseUrl) {
  const context = await browser.newContext({ viewport: { width: 480, height: 895 } });
  await addStub(context);
  const page = await context.newPage();
  const errors = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  await page.goto(`${baseUrl}/agent`);
  await waitReady(page);
  await page.waitForTimeout(120);

  const measure = () =>
    page.evaluate(() => {
      const prompt = document.querySelector("#prompt");
      const wrap = document.querySelector(".composer-wrap");
      const panel = document.querySelector("#assistant-panel");
      const resizer = document.querySelector("#composer-resizer");
      return {
        promptHeight: prompt.getBoundingClientRect().height,
        wrapHeight: wrap.getBoundingClientRect().height,
        panelHeight: panel.getBoundingClientRect().height,
        share: +(
          (wrap.getBoundingClientRect().height + resizer.getBoundingClientRect().height) /
          panel.getBoundingClientRect().height
        ).toFixed(3),
        ariaNow: resizer.getAttribute("aria-valuenow"),
        ariaMax: Number(resizer.getAttribute("aria-valuemax")),
        overlap: wrap.getBoundingClientRect().bottom > panel.getBoundingClientRect().bottom + 1,
        stored: localStorage.getItem("keryx-agent-prompt-height-compact"),
      };
    });

  const languageSelects = await page.locator("#language").count();
  if (languageSelects !== 0) throw new Error("assistant language selector should be removed");
  const initial = await measure();
  if (initial.promptHeight > 31) throw new Error(`default composer is too tall: ${initial.promptHeight}`);
  if (initial.share > 0.2) throw new Error(`default composer share is too high: ${initial.share}`);
  const box = await page.locator("#composer-resizer").boundingBox();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2, box.y - 90, { steps: 6 });
  await page.mouse.up();
  await page.waitForTimeout(80);
  const dragged = await measure();
  if (dragged.promptHeight < initial.promptHeight + 50) throw new Error("composer drag did not resize");
  if (dragged.overlap) throw new Error("composer overlaps the panel");
  if (!dragged.stored) throw new Error("composer height was not persisted");

  await page.reload();
  await waitReady(page);
  await page.waitForTimeout(80);
  const restored = await measure();
  if (Math.abs(restored.promptHeight - dragged.promptHeight) > 1) throw new Error("composer height not restored");
  await page.locator("#composer-resizer").focus();
  await page.keyboard.press("ArrowUp");
  await page.waitForTimeout(40);
  const keyed = await measure();
  if (keyed.promptHeight < restored.promptHeight + 10) throw new Error("keyboard resize failed");
  await page.locator("#composer-resizer").dblclick();
  await page.waitForTimeout(60);
  const reset = await measure();
  if (Math.abs(reset.promptHeight - 30) > 1) throw new Error("double-click reset failed");
  const box2 = await page.locator("#composer-resizer").boundingBox();
  await page.mouse.move(box2.x + box2.width / 2, box2.y + box2.height / 2);
  await page.mouse.down();
  await page.mouse.move(box2.x + box2.width / 2, box2.y - 1000, { steps: 3 });
  await page.mouse.up();
  await page.waitForTimeout(60);
  const maxed = await measure();
  if (maxed.promptHeight > maxed.ariaMax + 1) throw new Error("composer max clamp failed");
  if (errors.length) throw new Error(`composer console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log(`PASS assistant composer: default ${initial.promptHeight}px, ${initial.share} of panel`);
}

async function checkAssistantDiagnosis(browser, baseUrl) {
  const context = await browser.newContext({ viewport: { width: 620, height: 1600 } });
  await addStub(context);
  const page = await context.newPage();
  const errors = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  await page.goto(`${baseUrl}/agent`);
  await waitReady(page);
  await page.evaluate(() => {
    window.postMessage({
      type: "init",
      theme: "dark",
      workspaces: [{ name: "software_design", path: "D:\\TheSubmission\\software_design" }],
      workspace: "D:\\TheSubmission\\software_design",
      workbenchUrl: "",
      editor: {
        file: "int x = 10;.c",
        path: "D:\\TheSubmission\\software_design\\codetest\\int x = 10;.c",
        language: "cpp",
        supported: true,
        hasSelection: false,
      },
      status: { version: "test", provider: "llm" },
    }, "*");
  });
  const editCurrent = page.locator("#edit-current");
  if (!(await editCurrent.isVisible())) throw new Error("edit current file action missing");
  if (await editCurrent.isDisabled()) throw new Error("edit current file action disabled");
  await editCurrent.click();
  await page.waitForTimeout(40);
  const editCurrentMessages = await page.evaluate(() => window.__messages.slice());
  if (!editCurrentMessages.some((message) => message.type === "editFiles")) {
    throw new Error("edit current file message missing");
  }
  const data = {
    summary: "第 10 行的 printf(add(x,y)); 位于函数外，编译器把它当成了函数原型。",
    likely_causes: [
      {
        cause: "在文件顶层直接写函数调用语句",
        confidence: 0.95,
        explanation: "C 语言中可执行语句必须位于函数体内。",
      },
    ],
    error_path: [
      {
        title: "编译器在文件顶层看到函数调用",
        detail: "文件作用域只能放声明和定义。",
        evidence: "C/C++(141)",
      },
      {
        title: "于是它把代码当成函数原型",
        detail: "参数列表里的 add(x,y) 没有类型。",
        evidence: "报错聚焦在 printf(add(x,y));",
      },
    ],
    fixes: [
      "把 printf(...) 移进 int main(void)。",
      "在文件顶部加入 #include <stdio.h>。",
    ],
    example: {
      before: "printf(add(1, 2));",
      after: "#include <stdio.h>\n\nint main(void) {\n    printf(\"%d\\n\", add(1, 2));\n    return 0;\n}",
    },
    beginner_tip: "C 语言不是脚本语言：文件顶层不能直接写执行语句。",
    verification: ["重新编译，确认 C/C++(141) 消失。", "运行程序，确认输出 3。"],
    checklist: ["检查是否还有别的顶层语句。"],
    focus_line: 10,
    focus_code: "printf(add(x,y));",
  };
  await page.evaluate((diagnosis) => {
    window.postMessage({
      type: "result",
      mode: "diagnose",
      data: diagnosis,
      meta: { provider: "llm", model: "test-model", warnings: [], fallback: false },
      sourceFiles: [
        {
          path: "D:\\TheSubmission\\software_design\\codetest\\int x = 10;.c",
          root: "D:\\TheSubmission\\software_design",
          relative_path: "codetest/int x = 10;.c",
          language: "cpp",
        },
      ],
    }, "*");
  }, data);
  await page.waitForTimeout(120);
  const view = await page.evaluate(() => ({
    text: document.querySelector("#messages")?.innerText || "",
    steps: document.querySelectorAll(".diag-step").length,
    beforeLines: document.querySelectorAll(".diff-line.before").length,
    afterLines: document.querySelectorAll(".diff-line.after").length,
    tip: document.querySelector(".diag-tip")?.textContent || "",
    fixes: document.querySelectorAll(".diag-fixes li").length,
    verify: document.querySelectorAll(".diag-verify li").length,
  }));
  if (!view.text.includes("错误路径")) throw new Error("diagnosis error_path missing");
  if (view.steps < 2) throw new Error("diagnosis path steps missing");
  if (!view.text.includes("修改方法")) throw new Error("diagnosis fixes heading missing");
  if (view.beforeLines < 1 || view.afterLines < 1) throw new Error("diagnosis diff missing");
  if (!view.tip.includes("C 语言不是脚本语言")) throw new Error("beginner tip missing");
  if (view.fixes < 2) throw new Error("diagnosis fixes missing");
  if (view.verify < 3) throw new Error("diagnosis verification/checklist missing");
  if (!view.text.includes("编辑错误文件")) throw new Error("edit error file action missing");
  await page.locator('button[data-action="edit-files"]').first().click();
  await page.waitForTimeout(40);
  const editMessages = await page.evaluate(() => window.__messages.slice());
  if (!editMessages.some((message) => message.type === "editFiles" && Array.isArray(message.files))) {
    throw new Error("editFiles message missing");
  }
  if (errors.length) throw new Error(`diagnosis console errors: ${errors.join(" | ")}`);
  if (process.env.KERYX_UI_SCREENSHOT) {
    await page
      .screenshot({
        path: path.join(__dirname, "..", "..", "..", "docs", "screenshots", "diagnosis.png"),
        clip: { x: 0, y: 0, width: 620, height: 1120 },
      })
      .catch(() => {});
  }
  await context.close();
  console.log("PASS assistant diagnosis: error path, beginner tip, GitHub-style diff and verification");
}

async function checkAssistantCodeCopy(browser, baseUrl) {
  const context = await browser.newContext({ viewport: { width: 620, height: 1200 } });
  await addStub(context);
  const page = await context.newPage();
  const errors = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  await page.goto(`${baseUrl}/agent`);
  await waitReady(page);
  const code = 'def add(a, b):\n    return a + b\n\nprint("ok")\n';
  await page.evaluate((source) => {
    window.postMessage(
      {
        type: "result",
        mode: "generate",
        data: { code: source, explanation: "复制测试" },
        meta: { provider: "test", model: "fixture" },
        sourceFiles: [],
      },
      "*"
    );
  }, code);
  const button = page.locator('button[data-action="copy-code"]').first();
  await button.waitFor();
  const block = await page.locator(".code-block").first().boundingBox();
  const box = await button.boundingBox();
  if (!block || !box) throw new Error("copy code button is not laid out");
  if (box.x + box.width < block.x + block.width - 80) {
    throw new Error("copy code button is not at the top-right");
  }
  if (box.y > block.y + 40) throw new Error("copy code button is not at the top");
  await button.click();
  await page.waitForTimeout(60);
  const messages = await page.evaluate(() => window.__messages.slice());
  const copied = messages.find((message) => message.type === "copyCode");
  if (!copied) throw new Error("copyCode message missing");
  if (copied.code !== code) throw new Error(`copyCode content mismatch: ${JSON.stringify(copied.code)}`);
  const label = await button.textContent();
  if (!label || !label.includes("已复制")) throw new Error("copy feedback missing");
  if (errors.length) throw new Error(`copy code console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant code copy: top-right button sends the full code to the extension");
}

async function checkAssistantLanguage(browser, baseUrl) {
  const context = await browser.newContext({ viewport: { width: 620, height: 900 } });
  await addStub(context);
  const page = await context.newPage();
  const errors = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  await page.goto(`${baseUrl}/agent`);
  await waitReady(page);
  const toggle = page.locator("#language-toggle");
  await toggle.waitFor();
  await toggle.click();
  await page.waitForTimeout(80);
  const after = await page.evaluate(() => ({
    lang: document.documentElement.lang,
    bodyLang: document.body.dataset.uiLanguage,
    status: document.querySelector("#status")?.textContent || "",
    message: window.__messages.some((item) => item.type === "setUiLanguage" && item.language === "en"),
  }));
  if (after.lang !== "en" || after.bodyLang !== "en") throw new Error("assistant language did not switch to en");
  if (!after.message) throw new Error("setUiLanguage message missing");
  if (!/Connecting|connected|Offline/i.test(after.status)) {
    throw new Error(`assistant status was not translated: ${after.status}`);
  }
  await toggle.click();
  await page.waitForTimeout(80);
  const zh = await page.evaluate(() => document.documentElement.lang);
  if (zh !== "zh-CN") throw new Error(`assistant language did not switch back: ${zh}`);
  if (errors.length) throw new Error(`assistant language console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant language: zh/en toggle, translated status and extension message");
}

async function checkSymbolPanel(browser, baseUrl) {
  const context = await browser.newContext({ viewport: { width: 980, height: 760 } });
  await addStub(context);
  const page = await context.newPage();
  const errors = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  const send = (message) => page.evaluate((payload) => window.postMessage(payload, "*"), message);
  const state = () =>
    page.evaluate(() => ({
      theme: document.documentElement.dataset.theme,
      name: document.querySelector("#symbol-name")?.textContent,
      kind: document.querySelector("#kind-badge")?.textContent,
      status: document.querySelector("#status")?.textContent,
      sectionsHidden: document.querySelector("#sections")?.hidden,
      symbol: document.querySelector("#symbol-body")?.innerHTML || "",
      relations: document.querySelector("#relations-body")?.innerHTML || "",
      diagnostics: document.querySelector("#diagnostics-body")?.innerHTML || "",
      context: document.querySelector("#context-body")?.innerHTML || "",
      banner: document.querySelector("#file-error-banner")?.innerText || "",
      generateDisabled: document.querySelector("#generate-tests")?.disabled,
      aiDisabled: document.querySelector("#ai-run")?.disabled,
      follow: document.querySelector("#follow-toggle")?.getAttribute("aria-pressed"),
      openSections: Array.from(document.querySelectorAll("details.insight-section")).map((d) => [
        d.dataset.section,
        d.open,
      ]),
      messages: window.__messages,
    }));

  await page.goto(`${baseUrl}/symbol`);
  await waitReady(page);
  await send({ type: "init", theme: "dark", follow: true });
  await page.waitForTimeout(60);
  let value = await state();
  if (!value.sectionsHidden) throw new Error("symbol sections should start hidden");
  if (!value.aiDisabled) throw new Error("AI button should start disabled");
  await send({ type: "loading" });
  await send({ type: "insight", data: fixture.data, meta: fixture.meta });
  await page.waitForTimeout(100);
  value = await state();
  if (value.name !== "run" || value.kind !== "函数") throw new Error("symbol header did not render");
  if (value.sectionsHidden) throw new Error("symbol sections did not open");
  if (!value.symbol.includes("def run(user=[])")) throw new Error("signature missing");
  if (!value.relations.includes("main") || !value.relations.includes("helper")) throw new Error("relations missing");
  if (!value.diagnostics.includes("可变对象")) throw new Error("diagnostics missing");
  if (!value.context.includes("helper")) throw new Error("context blocks missing");
  if (value.aiDisabled) throw new Error("AI button should be enabled after insight");
  if (value.status !== "已就绪") throw new Error(`unexpected status: ${value.status}`);

  await send({ type: "language", value: "en" });
  await page.waitForTimeout(80);
  value = await state();
  if (value.kind !== "Function") throw new Error(`English kind label missing: ${value.kind}`);
  if (value.status !== "Ready") throw new Error(`English status missing: ${value.status}`);
  if ((await page.title()) !== "Keryx Symbol Context") throw new Error("English panel title missing");
  const englishSection = await page.locator('details[data-section="symbol"] summary span').first().innerText();
  if (englishSection !== "Current symbol") throw new Error(`English section label missing: ${englishSection}`);
  await send({ type: "language", value: "zh" });
  await page.waitForTimeout(80);
  value = await state();
  if (value.kind !== "函数" || value.status !== "已就绪") throw new Error("Chinese labels were not restored");

  const withErrors = {
    ...fixture.data,
    file_diagnostics: [
      {
        severity: "error",
        line: 35,
        column: 12,
        message: "未定义“evnet”",
        source: "Pylance",
        code: "reportUndefinedVariable",
      },
    ],
    relations_trusted: false,
  };
  await send({ type: "insight", data: withErrors, meta: fixture.meta });
  await page.waitForTimeout(80);
  value = await state();
  if (!value.banner.includes("诊断错误")) throw new Error("file diagnostics banner missing");
  if (!value.banner.includes("未定义")) throw new Error("file diagnostics detail missing");
  if (!value.status.includes("错误")) throw new Error("status should show file error count");
  if (
    !value.relations.includes("暂不可信") &&
    !value.relations.includes("未完整解析") &&
    !value.relations.includes("可能不完整")
  ) {
    throw new Error("relations should be marked incomplete");
  }
  if (!value.generateDisabled) throw new Error("generate tests should be disabled with file errors");
  await page.locator("[data-diagnose-file]").click();
  await page.waitForTimeout(40);
  const diagnoseMessages = await page.evaluate(() => window.__messages.slice());
  if (!diagnoseMessages.some((message) => message.type === "diagnoseFile")) {
    throw new Error("diagnoseFile message missing");
  }
  if (process.env.KERYX_UI_SCREENSHOT) {
    await page
      .screenshot({
        path: path.join(__dirname, "..", "..", "..", "docs", "screenshots", "symbol-errors.png"),
      })
      .catch(() => {});
  }
  await send({ type: "insight", data: fixture.data, meta: fixture.meta });
  await page.waitForTimeout(80);
  value = await state();
  if (value.banner) throw new Error("file diagnostics banner should hide after clean insight");
  if (value.generateDisabled) throw new Error("generate tests should re-enable");
  if (value.status !== "已就绪") throw new Error(`status did not reset: ${value.status}`);

  if (process.env.KERYX_UI_SCREENSHOT) {
    await page
      .screenshot({
        path: path.join(__dirname, "..", "..", "..", "docs", "screenshots", "cursor-context.png"),
      })
      .catch(() => {});
  }

  await page.locator("#follow-toggle").click();
  await page.locator("#collapse-all").click();
  await page.waitForTimeout(60);
  let messages = await page.evaluate(() => window.__messages.slice());
  if (!messages.some((message) => message.type === "follow" && message.value === false)) {
    throw new Error("follow toggle message missing");
  }
  let openSections = await page.evaluate(() =>
    Array.from(document.querySelectorAll("details.insight-section")).map((d) => d.open)
  );
  if (openSections.some(Boolean)) throw new Error("collapse-all did not close sections");
  const stored = await page.evaluate(() => localStorage.getItem("keryx-symbol-sections-v1"));
  if (!stored) throw new Error("section state not saved");

  await page.reload();
  await waitReady(page);
  await send({ type: "init", theme: "light", follow: true });
  await send({ type: "insight", data: fixture.data, meta: fixture.meta });
  await page.waitForTimeout(80);
  const light = await state();
  if (light.theme !== "light") throw new Error("theme message not applied");
  openSections = await page.evaluate(() =>
    Array.from(document.querySelectorAll("details.insight-section")).map((d) => d.open)
  );
  if (openSections.some(Boolean)) throw new Error("section state not restored after reload");
  await page.locator('details[data-section="relations"] > summary').click();
  await page.reload();
  await waitReady(page);
  await send({ type: "init", theme: "light", follow: false });
  await send({ type: "insight", data: fixture.data, meta: fixture.meta });
  await page.waitForTimeout(80);
  openSections = await page.evaluate(() =>
    Array.from(document.querySelectorAll("details.insight-section")).map((d) => [d.dataset.section, d.open])
  );
  if (!openSections.find(([name]) => name === "relations")[1]) {
    throw new Error("relations section state not restored");
  }

  await page.locator("#relations-body .sym-ref").first().click();
  await page.waitForTimeout(50);
  messages = await page.evaluate(() => window.__messages.slice());
  if (!messages.some((message) => message.type === "locate" && message.path === "pkg/main.py")) {
    throw new Error("locate message missing");
  }

  await page.locator('details[data-section="ai"] > summary').click();
  await page.locator("#ai-run").click();
  await page.waitForTimeout(40);
  await send({ type: "ai-loading" });
  await page.waitForTimeout(30);
  if (!(await page.evaluate(() => document.querySelector("#ai-run")?.disabled))) {
    throw new Error("AI button should be disabled while loading");
  }
  await send({
    type: "ai",
    ai: {
      summary: "模型摘要",
      risks: [{ severity: "medium", title: "边界", detail: "需确认空列表。" }],
      suggestions: ["补充空列表测试"],
      test_ideas: ["空列表"],
      model: "fake-model",
    },
    meta: { provider: "llm", model: "fake-model", warnings: [], fallback: false },
  });
  await page.waitForTimeout(60);
  const aiText = await page.evaluate(() => document.querySelector("#ai-content")?.innerText || "");
  if (!aiText.includes("模型摘要") || !aiText.includes("空列表")) throw new Error("AI result not rendered");
  await send({ type: "ai-loading" });
  await page.waitForTimeout(30);
  await page.locator("#ai-cancel").click();
  await page.waitForTimeout(30);
  messages = await page.evaluate(() => window.__messages.slice());
  if (!messages.some((message) => message.type === "cancel-ai")) throw new Error("AI cancel missing");
  await send({ type: "ai-cancelled" });
  await send({
    type: "ai",
    ai: null,
    meta: { provider: "offline", model: "rules", warnings: ["未配置模型"], fallback: true },
  });
  await page.waitForTimeout(60);
  const fallback = await page.evaluate(() => document.querySelector("#ai-content")?.innerText || "");
  if (fallback.includes("未配置模型")) throw new Error("AI fallback warning should not be displayed");

  await page.keyboard.press("Escape");
  await page.waitForTimeout(30);
  messages = await page.evaluate(() => window.__messages.slice());
  if (!messages.some((message) => message.type === "close")) throw new Error("Escape close missing");
  if (errors.length) throw new Error(`symbol panel console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS symbol context panel: hover-data render, sections, persistence, AI and locate");
}

async function checkEditArea(browser, baseUrl) {
  const context = await browser.newContext({ viewport: { width: 360, height: 620 } });
  await addStub(context);
  const page = await context.newPage();
  const errors = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  const send = (message) => page.evaluate((payload) => window.postMessage(payload, "*"), message);
  await page.goto(`${baseUrl}/edit-area`);
  await page.waitForFunction(() => window.__messages?.some((message) => message.type === "ready"));
  await send({
    type: "state",
    busy: false,
    canApply: false,
    files: [
      {
        id: "1",
        sourcePath: "D:\\project\\app.py",
        relativePath: "app.py",
        languageId: "python",
        dirty: false,
        applied: false,
        stagingOpen: true,
        lines: 49,
      },
    ],
  });
  await page.waitForTimeout(60);
  let view = await page.evaluate(() => ({
    text: document.querySelector("#files")?.innerText || "",
    applyDisabled: document.querySelector("#apply")?.disabled,
    status: document.querySelector("#status")?.textContent || "",
  }));
  if (!view.text.includes("app.py") || !view.text.includes("未修改")) {
    throw new Error("edit area file was not rendered");
  }
  if (!view.applyDisabled) throw new Error("apply should be disabled with no changes");
  await send({
    type: "state",
    busy: false,
    canApply: true,
    files: [
      {
        id: "1",
        sourcePath: "D:\\project\\app.py",
        relativePath: "app.py",
        languageId: "python",
        dirty: true,
        applied: false,
        stagingOpen: true,
        lines: 49,
      },
    ],
  });
  await page.waitForTimeout(60);
  view = await page.evaluate(() => ({
    text: document.querySelector("#files")?.innerText || "",
    applyDisabled: document.querySelector("#apply")?.disabled,
    status: document.querySelector("#status")?.textContent || "",
  }));
  if (view.applyDisabled) throw new Error("apply should be enabled after edits");
  if (!view.text.includes("已修改") || !view.status.includes("已修改")) {
    throw new Error("edit area dirty state missing");
  }
  if (process.env.KERYX_UI_SCREENSHOT) {
    await page
      .screenshot({
        path: path.join(__dirname, "..", "..", "..", "docs", "screenshots", "edit-area.png"),
      })
      .catch(() => {});
  }
  await page.locator("#apply").click();
  await page.locator("#load").click();
  await page.locator('button[data-action="open"]').click();
  await page.locator('button[data-action="diff"]').click();
  await page.locator('button[data-action="remove"]').click();
  await page.waitForTimeout(60);
  const messages = await page.evaluate(() => window.__messages.slice());
  for (const type of ["apply", "load", "open", "diff", "remove"]) {
    if (!messages.some((message) => message.type === type)) {
      throw new Error(`edit area message missing: ${type}`);
    }
  }
  if (errors.length) throw new Error(`edit area console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS edit area: staged files, dirty/apply state and explicit messages");
}

(async () => {
  const executablePath = findChromium();
  if (!executablePath) {
    console.log("SKIP webview smoke: no Chromium found (set KERYX_CHROMIUM).");
    process.exit(0);
  }
  const server = await startServer();
  const baseUrl = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({ executablePath, headless: true, args: ["--no-sandbox"] });
  try {
    await checkAgentComposer(browser, baseUrl);
    await checkAssistantDiagnosis(browser, baseUrl);
    await checkAssistantCodeCopy(browser, baseUrl);
    await checkAssistantLanguage(browser, baseUrl);
    await checkSymbolPanel(browser, baseUrl);
    await checkEditArea(browser, baseUrl);
  } finally {
    await browser.close();
    server.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
