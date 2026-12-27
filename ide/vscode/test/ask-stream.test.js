/*
 * Extension-host integration check for KeryxClient.stream and /api/ask/stream.
 * Run with an isolated offline backend on port 8100:
 *   KERYX_PROVIDER=offline KERYX_DB_PATH=/tmp/keryx-ask-stream-test.db \
 *     .venv/bin/keryx serve --port 8100
 * then:
 *   code --extensionDevelopmentPath=<repo>/ide/vscode \
 *        --extensionTestsPath=<repo>/ide/vscode/test/ask-stream.test.js \
 *        --user-data-dir=<temp> --extensions-dir=<temp> \
 *        <repo>/ide/vscode/test/fixtures/codelens
 */
const fs = require("node:fs");
const vscode = require("vscode");

exports.run = async function run() {
  const result = { checks: {}, errors: [] };
  try {
    const extension = vscode.extensions.getExtension("keryx.keryx");
    if (!extension) throw new Error("Keryx extension is not loaded.");
    await extension.activate();
    const config = vscode.workspace.getConfiguration("keryx");
    const previous = config.get("endpoint");
    await config.update(
      "endpoint",
      "http://127.0.0.1:8100",
      vscode.ConfigurationTarget.Global
    );
    try {
      const raw = await vscode.commands.executeCommand(
        "keryx.selfTestAskStream",
        "用一个词回答：ok"
      );
      const data = JSON.parse(String(raw || "{}"));
      result.data = data;
      result.checks.deltas = Number(data.deltas) >= 1;
      result.checks.answer = typeof data.answer === "string" && data.answer.length > 0;
      result.checks.provider = data.provider === "offline";
      result.checks.offlineFallback = String(data.answer || "").includes("当前离线模式");
    } finally {
      await config.update("endpoint", previous, vscode.ConfigurationTarget.Global);
    }
  } catch (error) {
    result.errors.push(error instanceof Error ? error.stack || error.message : String(error));
  }
  const resultPath = process.env.KERYX_ASK_STREAM_RESULT_PATH;
  if (resultPath) fs.writeFileSync(resultPath, JSON.stringify(result, null, 2));
  const failed = Object.entries(result.checks).filter(([, value]) => !value);
  if (result.errors.length || failed.length) {
    throw new Error(
      `Ask stream host test failed: ${JSON.stringify({ failed, errors: result.errors, result })}`
    );
  }
};
