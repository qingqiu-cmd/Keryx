/*
 * Extension-host integration test, run with:
 *   code --extensionDevelopmentPath=<repo>/ide/vscode \
 *        --extensionTestsPath=<repo>/ide/vscode/test/extension-host.test.js \
 *        --user-data-dir=<temp> --extensions-dir=<temp> <workspace>
 *
 * It verifies real VS Code APIs that cannot be tested in Chromium: HoverProvider
 * output, CodeLensProvider output, command registration and the side panel.
 * The Keryx backend must already be running on 127.0.0.1:8000.
 */
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const vscode = require("vscode");

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function hoverText(hovers) {
  const contents = [];
  for (const hover of hovers || []) {
    for (const item of hover.contents || []) {
      if (typeof item === "string") contents.push(item);
      else if (item && typeof item.value === "string") contents.push(item.value);
    }
  }
  return contents.join("\n");
}

exports.run = async function run() {
  const result = { vscodeVersion: vscode.version, checks: {}, errors: [] };
  const resultPath = path.join(__dirname, "extension-host-result.json");
  try {
    const extension = vscode.extensions.getExtension("keryx.keryx");
    if (!extension) throw new Error("Keryx extension is not loaded in the development host.");
    await extension.activate();
    result.extensionVersion = extension.packageJSON.version;

    const commands = await vscode.commands.getCommands(true);
    result.checks.commandRegistered = commands.includes("keryx.openSymbolInsight");
    result.checks.diagnosisCommandRegistered = commands.includes("keryx.diagnoseFromDiagnostics");
    const config = vscode.workspace.getConfiguration("keryx");
    result.inlineCompletionTimeout = config.get("inlineCompletionTimeout");
    result.checks.inlineCompletionTimeout = (result.inlineCompletionTimeout || 0) >= 15000;
    result.codeLensDefault = config.get("symbolCodeLens");
    result.checks.codeLensDefaultOff = result.codeLensDefault === false;
    const health = await fetch("http://127.0.0.1:8000/api/health").then((response) =>
      response.json()
    );
    result.fimTimeout = health?.data?.fim?.timeout;
    result.checks.fimTimeout = (result.fimTimeout || 0) >= 12;

    const samplePath = path.resolve(__dirname, "..", "..", "..", "app", "symbol_insight.py");
    const document = await vscode.workspace.openTextDocument(vscode.Uri.file(samplePath));
    await vscode.window.showTextDocument(document, { preview: true });
    const lines = document.getText().split(/\r?\n/);
    const lineIndex = lines.findIndex((line) => /def\s+build_symbol_insight\s*\(/.test(line));
    if (lineIndex < 0) throw new Error("Sample symbol was not found in app/symbol_insight.py.");
    const nameColumn = lines[lineIndex].indexOf("build_symbol_insight");

    let hover = "";
    for (let attempt = 0; attempt < 5; attempt += 1) {
      const hovers = await vscode.commands.executeCommand(
        "vscode.executeHoverProvider",
        document.uri,
        new vscode.Position(lineIndex, nameColumn)
      );
      hover = hoverText(hovers);
      if (
        hover.includes("Keryx") &&
        hover.includes("build_symbol_insight") &&
        hover.includes("打开完整上下文")
      ) {
        break;
      }
      await sleep(400);
    }
    result.hover = hover.slice(0, 600);
    result.checks.hover = Boolean(
      hover.includes("Keryx") &&
        hover.includes("build_symbol_insight") &&
        hover.includes("打开完整上下文")
    );

    const defaultLenses = await vscode.commands.executeCommand(
      "vscode.executeCodeLensProvider",
      document.uri
    );
    result.defaultKeryxCodeLens = (defaultLenses || []).filter((lens) =>
      lens.command?.title?.includes("Keryx")
    ).length;
    result.checks.codeLensDefaultNoInjectedLines = result.defaultKeryxCodeLens === 0;

    // CodeLens is opt-in now. Enable it explicitly to verify the provider still
    // works, then remove the override so the package default stays testable.
    await config.update("symbolCodeLens", true, vscode.ConfigurationTarget.Global);
    await sleep(150);
    let lenses = [];
    for (let attempt = 0; attempt < 6; attempt += 1) {
      // The outline fetch is debounced for 600ms; querying faster would reset
      // that debounce and starve the request.
      await sleep(900);
      lenses = await vscode.commands.executeCommand(
        "vscode.executeCodeLensProvider",
        document.uri
      );
      if (Array.isArray(lenses) && lenses.some((lens) => lens.command?.title?.includes("Keryx"))) {
        break;
      }
    }
    const lensTitles = (lenses || []).map((lens) => lens.command?.title).filter(Boolean);
    result.codeLens = lensTitles.slice(0, 10);
    result.checks.codeLens = lensTitles.some((title) => title.includes("Keryx"));
    await config.update("symbolCodeLens", undefined, vscode.ConfigurationTarget.Global);
    await sleep(150);

    const fakeCollection = vscode.languages.createDiagnosticCollection("keryx-host-test");
    const fakeDiagnostic = new vscode.Diagnostic(
      new vscode.Range(0, 0, 0, 1),
      "存在正文时不允许未命名的原型参数",
      vscode.DiagnosticSeverity.Error
    );
    fakeDiagnostic.source = "C/C++";
    fakeDiagnostic.code = "C/C++(141)";
    fakeCollection.set(document.uri, [fakeDiagnostic]);
    await sleep(250);
    const actions = await vscode.commands.executeCommand(
      "vscode.executeCodeActionProvider",
      document.uri,
      fakeDiagnostic.range
    );
    result.diagnosisActions = (actions || [])
      .map((action) => action.title || action.command?.title || "")
      .filter(Boolean);
    result.checks.diagnosisCodeAction = result.diagnosisActions.some((title) =>
      title.includes("Keryx")
    );
    fakeCollection.dispose();

    await vscode.commands.executeCommand("keryx.openSymbolInsight", {
      path: samplePath,
      line: lineIndex + 1,
      column: nameColumn + 1,
      symbol: "build_symbol_insight",
    });
    let panelTitles = [];
    for (let attempt = 0; attempt < 12; attempt += 1) {
      panelTitles = vscode.window.tabGroups.all.flatMap((group) =>
        group.tabs.map((tab) => tab.label)
      );
      if (panelTitles.some((title) => title.includes("Keryx 光标上下文"))) break;
      await sleep(400);
    }
    result.panelTabs = panelTitles;
    result.checks.panel = panelTitles.some((title) => title.includes("Keryx 光标上下文"));

    const editRoot = fs.mkdtempSync(path.join(os.tmpdir(), "keryx-edit-host-"));
    const sourcePath = path.join(editRoot, "sample_edit.py");
    fs.writeFileSync(sourcePath, "value = 1\n", "utf8");
    await vscode.commands.executeCommand("keryx.editFiles", [{ path: sourcePath }]);
    await sleep(900);
    const staging = vscode.workspace.textDocuments.find(
      (document) =>
        document.uri.scheme === "untitled" && document.getText() === "value = 1\n"
    );
    result.checks.editAreaStaged = Boolean(staging);
    if (staging) {
      await vscode.window.showTextDocument(staging);
      const editor = vscode.window.activeTextEditor;
      if (editor) {
        await editor.edit((edit) =>
          edit.replace(
            new vscode.Range(
              staging.positionAt(0),
              staging.positionAt(staging.getText().length)
            ),
            "value = 2\n"
          )
        );
      }
      await sleep(300);
      await vscode.commands.executeCommand("keryx.applyEditArea");
      await sleep(900);
      result.editAreaApplied = fs.readFileSync(sourcePath, "utf8").trim() === "value = 2";
      result.checks.editAreaApplied = result.editAreaApplied;
    } else {
      result.checks.editAreaApplied = false;
    }

    const workspaceRoot = fs.mkdtempSync(path.join(os.tmpdir(), "keryx-workspace-edit-"));
    const workspaceSource = path.join(workspaceRoot, "workspace_sample.py");
    fs.writeFileSync(workspaceSource, "value = 3\n", "utf8");
    const untitledBefore = vscode.window.tabGroups.all
      .flatMap((group) => group.tabs)
      .filter((tab) => String(tab.label).startsWith("Untitled")).length;
    await vscode.commands.executeCommand("keryx.editWorkspace", {
      files: [workspaceSource],
    });
    await sleep(900);
    const workspaceStaging = vscode.workspace.textDocuments.find(
      (document) =>
        document.uri.scheme === "untitled" && document.getText() === "value = 3\n"
    );
    result.checks.editWorkspaceCommand = Boolean(workspaceStaging);
    const workspaceTabs = vscode.window.tabGroups.all
      .flatMap((group) => group.tabs)
      .map((tab) => String(tab.label));
    result.editWorkspaceTabs = workspaceTabs.filter((label) =>
      label.includes("Keryx 编辑区") || label.startsWith("Untitled")
    );
    result.checks.editWorkspacePanel = workspaceTabs.some((label) =>
      label.includes("Keryx 编辑区")
    );
    result.checks.editWorkspaceNoBatchTabs =
      workspaceTabs.filter((label) => label.startsWith("Untitled")).length <= untitledBefore;
    fs.rmSync(workspaceRoot, { recursive: true, force: true });
    fs.rmSync(editRoot, { recursive: true, force: true });
  } catch (error) {
    result.errors.push(error instanceof Error ? error.stack || error.message : String(error));
  }
  fs.writeFileSync(resultPath, JSON.stringify(result, null, 2));
  const failed = Object.entries(result.checks).filter(([, value]) => !value);
  if (result.errors.length || failed.length) {
    throw new Error(
      `Extension-host test failed: ${JSON.stringify({ failed, errors: result.errors })}`
    );
  }
};
