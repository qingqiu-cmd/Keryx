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
  if (String(await page.locator("#empty").textContent() || "").includes("选择工作区，审查当前代码")) {
    throw new Error("assistant empty-state helper copy should be removed");
  }
  if (await page.locator("#empty .empty-hero, #empty .empty-eyebrow").count()) {
    throw new Error("assistant welcome should not show the large hero or KERYX pill");
  }
  const emptyActions = await page.evaluate(() =>
    [...document.querySelectorAll("#empty .quick-action")].map((node) => node.textContent || "")
  );
  const allQuickActionsVisible = await page.evaluate(() =>
    [...document.querySelectorAll("#empty .quick-action")].every((node) => {
      const rect = node.getBoundingClientRect();
      return rect.top >= 0 && rect.bottom <= window.innerHeight;
    })
  );
  if (!allQuickActionsVisible) throw new Error("all assistant quick actions must be visible in the sidebar");
  await page.setViewportSize({ width: 320, height: 595 });
  await page.waitForTimeout(120);
  const compactVisible = await page.evaluate(() =>
    [...document.querySelectorAll("#empty .quick-action")].every((node) => {
      const rect = node.getBoundingClientRect();
      return rect.top >= 0 && rect.bottom <= window.innerHeight;
    })
  );
  if (!compactVisible) throw new Error("all assistant quick actions must remain visible in a compact/zoomed sidebar");
  await page.setViewportSize({ width: 480, height: 895 });
  await page.waitForTimeout(80);
  if (
    emptyActions.length !== 4 ||
    !emptyActions.some((text) => text.includes("审查当前代码")) ||
    !emptyActions.some((text) => text.includes("解释当前代码")) ||
    !emptyActions.some((text) => text.includes("生成代码")) ||
    !emptyActions.some((text) => text.includes("Vivado 工程"))
  ) {
    throw new Error("assistant quick actions must keep all original functions");
  }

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

  if ((await page.locator("#send svg.send-icon").count()) !== 1) {
    throw new Error("send button should use a paper-plane icon");
  }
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
  await page.locator(".quick-explain").click();
  await page.waitForSelector(".msg.user .bubble");
  const quickMessage = String(await page.locator(".msg.user .bubble").textContent() || "");
  if (quickMessage !== "（解释当前编辑器代码）") {
    throw new Error(`quick explain message is wrong: ${quickMessage}`);
  }
  await page.locator("#language-toggle").click();
  await page.waitForTimeout(120);
  const translatedQuickMessage = String(await page.locator(".msg.user .bubble").textContent() || "");
  if (translatedQuickMessage !== "(Explain the current editor code)") {
    throw new Error(`quick explain message did not follow language: ${translatedQuickMessage}`);
  }
  await page.reload();
  await waitReady(page);
  await page.waitForTimeout(100);
  await page.locator(".quick-explain").click();
  await page.waitForSelector(".msg.user .bubble");
  const englishQuickMessage = String(await page.locator(".msg.user .bubble").textContent() || "");
  if (englishQuickMessage !== "(Explain the current editor code)") {
    throw new Error(`English quick explain message is wrong: ${englishQuickMessage}`);
  }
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
        mode: "rewrite",
        data: { code: source, explanation: "复制测试" },
        meta: { provider: "test", model: "fixture" },
        sourceFiles: [],
        contextScope: "file",
        selectionLabel: "app.py:1-3",
        requestPrompt: "只拆分 main 函数",
      },
      "*"
    );
  }, code);
  const scopeState = await page.evaluate(() => ({
    warning: document.querySelector(".rewrite-scope-warning")?.textContent || "",
    scope: document.querySelector(".rewrite-scope")?.textContent || "",
    request: document.querySelector(".rewrite-request")?.textContent || "",
  }));
  if (
    !scopeState.warning.includes("整份文件") ||
    !scopeState.scope.includes("app.py:1-3") ||
    !scopeState.request.includes("只拆分 main 函数")
  ) {
    throw new Error(`rewrite scope UI missing: ${JSON.stringify(scopeState)}`);
  }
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

async function checkAssistantOutputEscaping(browser, baseUrl) {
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
  await page.evaluate(() => {
    window.postMessage(
      {
        type: "result",
        mode: "generate",
        data: {
          title: '<img src=x onerror="window.__xss=1">',
          code: '</pre><script>window.__xss=2</script>\n<img src=x onerror="window.__xss=3">',
          explanation: '<script>window.__xss=4</script>',
          follow_ups: ['<img src=x onerror="window.__xss=5">'],
        },
        meta: {
          provider: '<img src=x onerror="window.__xss=6">',
          model: "fixture",
          warnings: ['<img src=x onerror="window.__xss=7">'],
        },
        sourceFiles: [
          { path: "a.py", relative_path: '<img src=x onerror="window.__xss=8">' },
        ],
      },
      "*"
    );
  });
  await page.waitForFunction(() => document.querySelector("#messages .msg.assistant .card"));
  const result = await page.evaluate(() => {
    const root = document.querySelector("#messages");
    return {
      dangerous: root.querySelectorAll("img,script,iframe,object,embed,form").length,
      handlers: root.querySelectorAll("[onerror],[onload],[onclick]").length,
      text: root.textContent || "",
      xss: typeof window.__xss,
    };
  });
  if (result.dangerous) {
    throw new Error(`model output created dangerous elements: ${result.dangerous}`);
  }
  if (result.handlers) {
    throw new Error(`model output created event handlers: ${result.handlers}`);
  }
  if (result.xss !== "undefined") {
    throw new Error(`model output executed script: ${result.xss}`);
  }
  if (!result.text.includes('<img src=x onerror="window.__xss=1">')) {
    throw new Error("escaped title text is missing");
  }
  if (!result.text.includes("<script>window.__xss=4</script>")) {
    throw new Error("escaped explanation text is missing");
  }
  if (errors.length) throw new Error(`output escaping console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant output escaping: HTML/script/handlers stay literal text");
}

async function checkAssistantResultScroll(browser, baseUrl) {
  const context = await browser.newContext({ viewport: { width: 620, height: 560 } });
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
    for (let index = 0; index < 4; index += 1) {
      window.postMessage(
        {
          type: "result",
          mode: "generate",
          data: {
            title: `历史结果 ${index}`,
            explanation: "历史说明 ".repeat(300),
            code: "print('history')\n".repeat(80),
            follow_ups: [],
          },
          meta: { provider: "test", model: "fixture" },
          sourceFiles: [],
        },
        "*"
      );
    }
  });
  await page.waitForFunction(
    () => document.querySelectorAll("#messages .msg.assistant").length === 4
  );
  await page.evaluate(() => {
    window.postMessage(
      {
        type: "result",
        mode: "generate",
        data: {
          title: "最新结果定位测试",
          explanation: "最新说明 ".repeat(300),
          code: "print('latest')\n".repeat(80),
          follow_ups: [],
        },
        meta: { provider: "test", model: "fixture" },
        sourceFiles: [],
      },
      "*"
    );
  });
  await page.waitForFunction(
    () =>
      document.querySelectorAll("#messages .msg.assistant").length === 5 &&
      document.querySelector("#messages").textContent.includes("最新结果定位测试")
  );
  const result = await page.evaluate(() => {
    const container = document.querySelector("#messages");
    const messages = [...container.querySelectorAll(".msg")];
    const latest = messages[messages.length - 1];
    const offset =
      latest.getBoundingClientRect().top - container.getBoundingClientRect().top;
    return {
      count: messages.length,
      scrollTop: container.scrollTop,
      scrollable: container.scrollHeight > container.clientHeight,
      offset,
      hasLatestTitle: latest.textContent.includes("最新结果定位测试"),
    };
  });
  if (!result.scrollable) throw new Error("result list did not overflow the panel");
  if (result.count !== 5) throw new Error(`unexpected message count: ${result.count}`);
  if (!result.hasLatestTitle) throw new Error("latest result is not the newest message");
  if (result.scrollTop <= 0) throw new Error("panel did not scroll to the latest result");
  if (result.offset < 0 || result.offset > 16) {
    throw new Error(`latest result starts off-screen: offset ${result.offset}`);
  }
  if (errors.length) throw new Error(`result scroll console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant result scroll: latest result starts at viewport top");
}

async function checkAssistantExplainSound(browser, baseUrl) {
  const context = await browser.newContext({ viewport: { width: 620, height: 760 } });
  await addStub(context);
  await context.addInitScript(() => {
    window.__soundNotes = [];
    class FakeAudioContext {
      constructor() {
        this.state = "running";
        this.currentTime = 0;
        this.destination = {};
      }
      resume() {
        return Promise.resolve();
      }
      createGain() {
        return {
          gain: {
            setValueAtTime() {},
            exponentialRampToValueAtTime() {},
          },
          connect() {},
        };
      }
      createOscillator() {
        return {
          type: "",
          frequency: {
            setValueAtTime: (frequency) => window.__soundNotes.push(frequency),
          },
          connect() {},
          start() {},
          stop() {},
        };
      }
    }
    window.AudioContext = FakeAudioContext;
    window.webkitAudioContext = FakeAudioContext;
  });
  const page = await context.newPage();
  const errors = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(`pageerror: ${error.message}`));
  await page.goto(`${baseUrl}/agent`);
  await waitReady(page);
  await page.evaluate(() => {
    window.postMessage(
      {
        type: "result",
        mode: "explain",
        data: { summary: "解释测试", points: [], complexity: "main 每轮循环只做常数次操作，时间复杂度为 O(n)。" },
        meta: { provider: "test", model: "fixture" },
        sourceFiles: [],
      },
      "*"
    );
  });
  await page.waitForFunction(
    () =>
      document.querySelectorAll("#messages .msg.assistant").length === 1 &&
      document.querySelector("#messages").textContent.includes("解释测试")
  );
  const complexityBlock = await page.evaluate(() => {
    const block = document.querySelector(".explain-complexity");
    const text = block?.querySelector(".explain-complexity-text");
    return {
      present: Boolean(block),
      title: block?.querySelector(".explain-complexity-title")?.textContent || "",
      fontSize: text ? Number.parseFloat(getComputedStyle(text).fontSize) : 0,
    };
  });
  if (!complexityBlock.present || complexityBlock.title !== "复杂度分析" || complexityBlock.fontSize < 13) {
    throw new Error(`complexity block missing/too small: ${JSON.stringify(complexityBlock)}`);
  }
  await page.evaluate(() => {
    window.postMessage(
      {
        type: "result",
        mode: "tests",
        data: { title: "测试结果", test_code: "def test_x():\n    assert True\n", cases: [], how_to_run: "" },
        meta: { provider: "test", model: "fixture" },
        sourceFiles: [],
      },
      "*"
    );
  });
  await page.waitForFunction(
    () => document.querySelectorAll("#messages .msg.assistant").length === 2
  );
  const notes = await page.evaluate(() => window.__soundNotes.slice());
  if (notes.length !== 2) throw new Error(`expected two explain notes, got ${JSON.stringify(notes)}`);
  if (notes[0] !== 783.99 || notes[1] !== 1046.5) {
    throw new Error(`unexpected explain notes: ${JSON.stringify(notes)}`);
  }
  if (errors.length) throw new Error(`explain sound console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant explain sound: two-note chime, tests mode stays silent");
}

async function checkAssistantDiagnoseLocations(browser, baseUrl) {
  const context = await browser.newContext({ viewport: { width: 720, height: 1100 } });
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
    window.postMessage(
      {
        type: "result",
        mode: "diagnose",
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
          focus_line: 21,
          focus_file: "study_planner/models.py",
          focus_function: "to_dict",
          focus_code: "return {",
          meta: { provider: "test", model: "fixture" },
          warnings: [],
        },
        meta: { provider: "test", model: "fixture" },
        sourceFiles: [],
      },
      "*"
    );
  });
  await page.waitForFunction(
    () => document.querySelector("#messages .msg.assistant .card") && document.querySelectorAll("#messages .diag-location").length > 0
  );
  const result = await page.evaluate(() => {
    const root = document.querySelector("#messages");
    const text = root.textContent || "";
    return {
      chips: [...root.querySelectorAll(".diag-location")].map((node) => node.textContent || ""),
      text,
    };
  });
  if (result.chips.length < 4) throw new Error(`diagnose location chips missing: ${JSON.stringify(result.chips)}`);
  if (!result.chips.some((chip) => chip.includes("study_planner/reporting.py:17"))) {
    throw new Error(`reporting.py location missing: ${JSON.stringify(result.chips)}`);
  }
  if (!result.chips.some((chip) => chip.includes("weekly_minutes"))) {
    throw new Error("function name missing from location chip");
  }
  if (!result.text.includes("study_planner/models.py") || !result.text.includes("to_dict")) {
    throw new Error("source file/focus function missing");
  }
  const exampleFiles = await page.evaluate(() => ({
    count: document.querySelectorAll("#messages .example-file").length,
    heads: [...document.querySelectorAll("#messages .example-file-head")].map((node) => node.textContent || ""),
  }));
  if (exampleFiles.count !== 2) throw new Error(`expected two example files, got ${exampleFiles.count}`);
  if (!exampleFiles.heads.some((head) => head.includes("study_planner/reporting.py:17"))) {
    throw new Error(`example file header missing: ${JSON.stringify(exampleFiles.heads)}`);
  }
  if (errors.length) throw new Error(`diagnose location console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant diagnose locations: file, line and function chips rendered");
}

async function checkAssistantLightCodeTheme(browser, baseUrl) {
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
  await page.evaluate(() => {
    document.documentElement.dataset.theme = "light";
    window.postMessage(
      {
        type: "result",
        mode: "diagnose",
        data: {
          summary: "Light theme check.",
          file_path: "study_planner/models.py",
          locations: [
            { name: "weekly_minutes", file: "study_planner/reporting.py", line: 26, kind: "function" },
          ],
          likely_causes: [],
          error_path: [
            {
              title: "Evidence",
              detail: "The evidence box must be light in light mode.",
              evidence: "tests/test_planner.py:50",
              locations: [],
            },
          ],
          fixes: [],
          fix_locations: [],
          example: null,
          example_files: [
            {
              file: "study_planner/reporting.py",
              function: "weekly_minutes",
              line: 26,
              before: "end = start + timedelta(days=5)",
              after: "end = start + timedelta(days=6)",
            },
          ],
          beginner_tip: "",
          verification: [],
          checklist: [],
          focus_line: 28,
          focus_file: "study_planner/models.py",
          focus_function: "Task",
          focus_code: "class Task:",
          language: "python",
          language_label: "Python",
        },
        meta: { provider: "test", model: "fixture" },
        sourceFiles: [],
      },
      "*"
    );
  });
  await page.waitForSelector(".diag-evidence");
  const colors = await page.evaluate(() => {
    const sample = (selector) => {
      const node = document.querySelector(selector);
      return node ? getComputedStyle(node).backgroundColor : null;
    };
    return {
      evidence: sample(".diag-evidence"),
      diff: sample(".example-file .diff"),
      inlineDiffCode: sample(".example-file .diff-line code"),
      location: sample(".diag-location"),
      locationCode: sample(".diag-location code"),
      focusCode: sample(".diag-focus code"),
      sourceCode: sample(".source-file code"),
    };
  });
  const values = Object.entries(colors)
    .filter(([, value]) => value)
    .map(([name, value]) => {
      const match = value.match(/rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?/);
      if (!match) return [name, 0];
      const alpha = match[4] === undefined ? 1 : Number(match[4]);
      const luminance = (Number(match[1]) + Number(match[2]) + Number(match[3])) / 3;
      return [name, alpha === 0 ? 255 : luminance];
    });
  const dark = values.filter(([, value]) => value < 200);
  if (dark.length) {
    throw new Error(`light theme embedded code is not light: ${JSON.stringify({ dark, colors })}`);
  }
  if (errors.length) throw new Error(`light theme console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant light theme: embedded evidence/code backgrounds are light");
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
  await page.evaluate(() => {
    window.postMessage(
      {
        type: "result",
        mode: "diagnose",
        data: {
          summary: "Three tests fail.",
          file_path: "study_planner/models.py",
          locations: [
            { name: "weekly_minutes", file: "study_planner/reporting.py", line: 26, kind: "function" },
          ],
          likely_causes: [
            {
              cause: "weekly_minutes is wrong",
              confidence: 0.99,
              explanation: "The seventh day is missing.",
              locations: [
                { name: "weekly_minutes", file: "study_planner/reporting.py", line: 26, kind: "function" },
              ],
            },
          ],
          error_path: [
            {
              title: "Test calls weekly_minutes",
              detail: "The window is too short.",
              evidence: "L24",
              locations: [
                { name: "weekly_minutes", file: "study_planner/reporting.py", line: 26, kind: "function" },
              ],
            },
          ],
          fixes: ["Change the end date."],
          fix_locations: [
            [{ name: "weekly_minutes", file: "study_planner/reporting.py", line: 26, kind: "function" }],
          ],
          example: null,
          beginner_tip: "A week has seven days.",
          verification: [],
          checklist: [],
          focus_line: 28,
          focus_file: "study_planner/models.py",
          focus_function: "Task",
          focus_code: "class Task:",
          language: "python",
          language_label: "Python",
        },
        meta: { provider: "test", model: "fixture" },
        sourceFiles: [],
      },
      "*"
    );
  });
  await page.waitForFunction(() => document.querySelector("#messages .diag-location"));
  const english = await page.evaluate(() => {
    const text = document.querySelector("#messages").textContent || "";
    return {
      text,
      hasLocations: text.includes("Locations"),
      hasCheckFirst: text.includes("Check first:"),
      hasFile: text.includes("File:"),
      chinese: ["涉及位置", "优先检查", "文件："].filter((value) => text.includes(value)),
    };
  });
  if (!english.hasLocations || !english.hasCheckFirst || !english.hasFile || english.chinese.length) {
    throw new Error(`location labels were not translated: ${JSON.stringify(english)}`);
  }
  await toggle.click();
  await page.waitForTimeout(80);
  const zh = await page.evaluate(() => document.documentElement.lang);
  if (zh !== "zh-CN") throw new Error(`assistant language did not switch back: ${zh}`);
  const chineseAgain = await page.evaluate(() => document.querySelector("#messages").textContent || "");
  if (!chineseAgain.includes("涉及位置") || !chineseAgain.includes("优先检查")) {
    throw new Error("location labels did not switch back to Chinese");
  }
  await page.evaluate(() => window.postMessage({ type: "language", value: "en" }, "*"));
  await page.waitForFunction(() => document.documentElement.lang === "en");
  if (errors.length) throw new Error(`assistant language console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant language: zh/en toggle, translated status and extension message");
}

async function checkAssistantThemeSync(browser, baseUrl) {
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
  await page.waitForTimeout(80);
  await page.evaluate(() => window.postMessage({ type: "theme", value: "light" }, "*"));
  await page.waitForFunction(() => document.documentElement.dataset.theme === "light");
  await page.locator("#theme-toggle").click();
  await page.waitForFunction(() => document.documentElement.dataset.theme === "dark");
  const setTheme = await page.evaluate(() =>
    window.__messages.some(
      (message) => message.type === "setTheme" && message.theme === "dark"
    )
  );
  if (!setTheme) throw new Error("assistant did not send setTheme after toggling");
  if (errors.length) throw new Error(`assistant theme console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant theme: host theme message and toggle-to-extension sync");
}

async function checkAssistantStreaming(browser, baseUrl) {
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

  await page.evaluate(() => window.postMessage({ type: "busy", busy: true }, "*"));
  await page.waitForTimeout(60);
  if (!(await page.locator("#cancel").isVisible())) throw new Error("cancel button should be visible while busy");
  if (!(await page.locator("#send").isDisabled())) throw new Error("send button should be disabled while busy");
  if ((await page.locator("#send svg.send-icon").count()) !== 1) throw new Error("send icon disappeared while busy");
  if ((await page.locator("#send").textContent() || "").trim()) throw new Error("send button should keep an icon, not a dot/arrow glyph");

  await page.evaluate(() => {
    window.postMessage({ type: "stream", mode: "ask", text: "第一段" }, "*");
    window.postMessage({ type: "stream", mode: "ask", text: "，第二段" }, "*");
  });
  await page.waitForTimeout(120);
  if ((await page.locator(".stream-text").textContent()) !== "第一段，第二段") {
    throw new Error("streaming text was not accumulated");
  }
  if (!(await page.locator(".msg.assistant").last().textContent()).includes("正在生成")) {
    throw new Error("streaming indicator missing");
  }

  await page.evaluate(() => {
    window.postMessage(
      {
        type: "result",
        mode: "ask",
        data: { answer: "完整回答", points: [] },
        meta: { provider: "offline", model: "fixture" },
        sourceFiles: [],
      },
      "*"
    );
  });
  await page.waitForTimeout(120);
  if ((await page.locator(".stream-text").count()) !== 0) throw new Error("stream placeholder was not replaced");
  if (!(await page.locator(".msg.assistant").last().textContent()).includes("完整回答")) {
    throw new Error("final ask result missing");
  }
  if (await page.locator("#send").isDisabled()) throw new Error("send button stayed disabled after result");

  await page.evaluate(() => window.postMessage({ type: "busy", busy: true }, "*"));
  await page.evaluate(() => window.postMessage({ type: "stream", mode: "ask", text: "被取消的部分" }, "*"));
  await page.waitForTimeout(80);
  await page.locator("#cancel").click();
  await page.waitForTimeout(80);
  const messages = await page.evaluate(() => window.__messages.slice());
  if (!messages.some((message) => message.type === "cancel")) throw new Error("cancel message missing");
  await page.evaluate(() => window.postMessage({ type: "cancelled", mode: "ask" }, "*"));
  await page.waitForTimeout(80);
  const cancelledText = await page.locator(".msg.assistant").last().textContent();
  if (!cancelledText.includes("被取消的部分") || !cancelledText.includes("已取消")) {
    throw new Error("cancelled streaming message was not preserved");
  }
  if (await page.locator("#send").isDisabled()) throw new Error("send button stayed disabled after cancel");
  if (await page.locator("#cancel").isVisible()) throw new Error("cancel button stayed visible after cancel");
  if (errors.length) throw new Error(`assistant streaming console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant streaming: delta rendering, result replacement, cancel button and cancelled state");
}

async function checkAssistantCompletionStreaming(browser, baseUrl) {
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
  if ((await page.locator('#mode option[value="complete"]').count()) !== 1) {
    throw new Error("streaming completion mode is missing");
  }
  await page.selectOption("#mode", "complete");
  await page.waitForTimeout(50);
  const scopeHint = page.locator("#completion-scope-hint");
  if (!(await scopeHint.isVisible())) throw new Error("completion scope hint missing");
  const scopeText = String((await scopeHint.textContent()) || "");
  if (!scopeText.includes("补写范围") || /token|128/i.test(scopeText)) {
    throw new Error(`completion scope hint is not user-friendly: ${scopeText}`);
  }
  await page.evaluate(() => {
    window.postMessage({ type: "busy", busy: true }, "*");
    window.postMessage({ type: "stream", mode: "complete", text: "return " }, "*");
  });
  await page.waitForTimeout(100);
  if ((await page.locator(".stream-text").textContent()) !== "return ") {
    throw new Error("completion delta was not rendered");
  }
  if (!(await page.locator("#assistant-pending").isVisible())) {
    throw new Error("assistant pending animation missing while busy");
  }
  if (!String(await page.locator("#assistant-pending-mode").textContent() || "").includes("流式补全")) {
    throw new Error("assistant pending mode missing");
  }
  await page.evaluate(() => {
    window.postMessage(
      { type: "stream", mode: "complete", text: "return a + b", replace: true },
      "*"
    );
  });
  await page.waitForTimeout(100);
  if ((await page.locator(".stream-text").textContent()) !== "return a + b") {
    throw new Error("completion replace event did not replace the preview");
  }
  await page.evaluate(() => {
    window.postMessage(
      {
        type: "result",
        mode: "complete",
        data: { completion: "return a + b", mode: "fim", model: "fake-fim" },
        meta: { provider: "llm", model: "fake-fim" },
        sourceFiles: [],
      },
      "*"
    );
  });
  await page.waitForTimeout(120);
  if ((await page.locator(".stream-text").count()) !== 0) throw new Error("completion placeholder was not replaced");
  if (!(await page.locator(".code-block").last().textContent()).includes("return a + b")) {
    throw new Error("completion code block missing");
  }
  const completionCopy = await page.locator('button[data-action="copy-code"]').last().textContent();
  if (!String(completionCopy || "").includes("复制补全代码")) {
    throw new Error(`completion copy label incorrect: ${completionCopy}`);
  }
  const completionNote = String((await page.locator(".completion-note").textContent()) || "");
  if (!completionNote.includes("补写范围") || /token|128/i.test(completionNote)) {
    throw new Error(`completion scope note missing: ${completionNote}`);
  }
  if ((await page.locator('button[data-action="open-code"]').count()) !== 1) {
    throw new Error("completion open-in-editor action missing");
  }
  if (await page.locator("#assistant-pending").isVisible()) {
    throw new Error("assistant pending animation did not clear");
  }
  if (errors.length) throw new Error(`completion streaming console errors: ${errors.join(" | ")}`);
  await context.close();
  console.log("PASS assistant completion streaming: mode, delta/replace preview and final code block");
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
    await checkAssistantOutputEscaping(browser, baseUrl);
    await checkAssistantResultScroll(browser, baseUrl);
    await checkAssistantExplainSound(browser, baseUrl);
    await checkAssistantDiagnoseLocations(browser, baseUrl);
    await checkAssistantLightCodeTheme(browser, baseUrl);
    await checkAssistantLanguage(browser, baseUrl);
    await checkAssistantThemeSync(browser, baseUrl);
    await checkAssistantStreaming(browser, baseUrl);
    await checkAssistantCompletionStreaming(browser, baseUrl);
    await checkSymbolPanel(browser, baseUrl);
  } finally {
    await browser.close();
    server.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
