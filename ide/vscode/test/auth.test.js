/*
 * Extension-host authentication test.
 * Start an isolated backend with KERYX_API_TOKEN=test-token on port 8100:
 *   KERYX_API_TOKEN=test-token KERYX_PROVIDER=offline KERYX_FIM_ENABLED=false \
 *     KERYX_DB_PATH=/tmp/keryx-auth-test.db .venv/bin/keryx serve --port 8100
 * then run this file with --extensionDevelopmentPath/--extensionTestsPath.
 */
const fs = require("node:fs");
const vscode = require("vscode");

exports.run = async function run() {
  const result = { checks: {}, errors: [] };
  let config;
  let previousEndpoint;
  try {
    const extension = vscode.extensions.getExtension("keryx.keryx");
    if (!extension) throw new Error("Keryx extension is not loaded.");
    await extension.activate();
    const health = await fetch("http://127.0.0.1:8100/api/health");
    result.checks.healthWithoutToken = health.status === 200;

    config = vscode.workspace.getConfiguration("keryx");
    previousEndpoint = config.get("endpoint");
    await config.update(
      "endpoint",
      "http://127.0.0.1:8100",
      vscode.ConfigurationTarget.Global
    );
    await vscode.commands.executeCommand("keryx.selfTestSetApiToken", "test-token");
    const raw = await vscode.commands.executeCommand(
      "keryx.selfTestAskStream",
      "用一个词回答：ok"
    );
    const data = JSON.parse(String(raw || "{}"));
    result.data = data;
    result.checks.authenticatedRequest = data.provider === "offline" && data.deltas >= 1;
    result.checks.answer = typeof data.answer === "string" && data.answer.length > 0;

    await vscode.commands.executeCommand("keryx.selfTestSetApiToken", "");
    let rejected = false;
    try {
      await vscode.commands.executeCommand(
        "keryx.selfTestAskStream",
        "用一个词回答：ok"
      );
    } catch (error) {
      rejected = true;
      result.rejection = String(error instanceof Error ? error.message : error).slice(0, 300);
    }
    result.checks.unauthenticatedRequestRejected = rejected;
  } catch (error) {
    result.errors.push(error instanceof Error ? error.stack || error.message : String(error));
  } finally {
    if (config) {
      await vscode.commands.executeCommand("keryx.selfTestSetApiToken", "");
      if (previousEndpoint !== undefined) {
        await config.update("endpoint", previousEndpoint, vscode.ConfigurationTarget.Global);
      }
    }
  }
  const resultPath = process.env.KERYX_AUTH_RESULT_PATH;
  if (resultPath) fs.writeFileSync(resultPath, JSON.stringify(result, null, 2));
  const failed = Object.entries(result.checks).filter(([, value]) => !value);
  if (result.errors.length || failed.length) {
    throw new Error(
      `Auth host test failed: ${JSON.stringify({ failed, errors: result.errors, result })}`
    );
  }
};
