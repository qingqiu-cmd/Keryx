/*
 * Focused extension-host regression test for the quick CodeLens actions.
 * Run with:
 *   code --extensionDevelopmentPath=<repo>/ide/vscode \
 *        --extensionTestsPath=<repo>/ide/vscode/test/codelens-click.test.js \
 *        --user-data-dir=<temp> --extensions-dir=<temp> \
 *        <repo>/ide/vscode/test/fixtures/codelens
 * The Keryx backend must already be running on 127.0.0.1:8000.
 */
const fs = require("node:fs");
const path = require("node:path");
const vscode = require("vscode");

const endpoint = process.env.KERYX_CODELENS_ENDPOINT || "http://127.0.0.1:8000";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function latestExplain() {
  const response = await fetch(`${endpoint}/api/history?limit=10`);
  if (!response.ok) throw new Error(`history HTTP ${response.status}`);
  const payload = await response.json();
  const items = (payload.data && payload.data.items) || [];
  return items.find((item) => item.action === "explain") || null;
}

exports.run = async function run() {
  const result = { checks: {}, errors: [], lenses: [] };
  let config;
  let previousEndpoint;
  try {
    const extension = vscode.extensions.getExtension("keryx.keryx");
    if (!extension) throw new Error("Keryx extension is not loaded.");
    await extension.activate();
    config = vscode.workspace.getConfiguration("keryx");
    previousEndpoint = config.get("endpoint");
    await config.update("endpoint", endpoint, vscode.ConfigurationTarget.Global);
    const workspace = (vscode.workspace.workspaceFolders || [])[0];
    if (!workspace) throw new Error("No workspace folder was opened for the probe.");
    const file = path.join(workspace.uri.fsPath, "todos.py");
    if (!fs.existsSync(file)) throw new Error(`Probe file missing: ${file}`);
    const document = await vscode.workspace.openTextDocument(file);
    await vscode.window.showTextDocument(document, { preview: true });

    let lenses = [];
    for (let attempt = 0; attempt < 8; attempt += 1) {
      await sleep(900);
      lenses = await vscode.commands.executeCommand(
        "vscode.executeCodeLensProvider",
        document.uri
      );
      if ((lenses || []).some((lens) => lens.command?.command === "keryx.quickExplain")) {
        break;
      }
    }
    result.lenses = (lenses || [])
      .map((lens) => ({
        title: lens.command?.title,
        command: lens.command?.command,
        arguments: lens.command?.arguments,
      }))
      .filter((lens) => lens.command && String(lens.command).startsWith("keryx."));
    result.checks.codeLensPresent = result.lenses.some(
      (lens) => lens.command === "keryx.quickExplain"
    );
    if (!result.checks.codeLensPresent) {
      throw new Error(`Quick CodeLens not found: ${JSON.stringify(result.lenses)}`);
    }

    const before = await latestExplain();
    const explainLens = lenses.find((lens) => lens.command?.command === "keryx.quickExplain");
    await vscode.commands.executeCommand(
      explainLens.command.command,
      ...(explainLens.command.arguments || [])
    );

    let after = null;
    for (let attempt = 0; attempt < 25; attempt += 1) {
      await sleep(1000);
      after = await latestExplain();
      if (after && (!before || after.id > before.id)) break;
    }
    result.checks.clickReachedBackend = Boolean(
      after && (!before || after.id > before.id)
    );
    result.before = before && { id: before.id, action: before.action };
    result.after = after && { id: after.id, action: after.action, title: after.title };
    if (!result.checks.clickReachedBackend) {
      throw new Error("CodeLens click did not produce an explain history entry.");
    }
  } catch (error) {
    result.errors.push(error instanceof Error ? error.stack || error.message : String(error));
  } finally {
    if (config) {
      await config.update("endpoint", previousEndpoint, vscode.ConfigurationTarget.Global);
    }
  }
  const resultPath = process.env.KERYX_CODELENS_RESULT_PATH;
  if (resultPath) {
    fs.writeFileSync(resultPath, JSON.stringify(result, null, 2));
  }
  const failed = Object.entries(result.checks).filter(([, value]) => !value);
  if (result.errors.length || failed.length) {
    throw new Error(`CodeLens click test failed: ${JSON.stringify({ failed, errors: result.errors, result })}`);
  }
};
