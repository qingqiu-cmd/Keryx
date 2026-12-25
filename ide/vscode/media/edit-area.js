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
  const state = { files: [], busy: false, canApply: false };

  function statusText() {
    if (state.busy) return "正在写回…";
    if (!state.files.length) return "无修改稿";
    const dirty = state.files.filter((file) => file.dirty && !file.applied).length;
    return dirty ? `${state.files.length} 个修改稿 · ${dirty} 个已修改` : `${state.files.length} 个修改稿`;
  }

  function render() {
    const status = $("status");
    if (status) status.textContent = statusText();
    const apply = $("apply");
    if (apply) {
      apply.disabled = !state.canApply || state.busy;
      apply.title = state.canApply
        ? "把修改稿写回原文件（会覆盖原文件）"
        : "修改稿没有变化，或标签已关闭";
    }
    const load = $("load");
    if (load) load.disabled = state.busy;
    const list = $("files");
    const empty = $("empty");
    if (!list) return;
    if (empty) empty.hidden = state.files.length > 0;
    list.innerHTML = state.files
      .map((file) => {
        const classes = ["edit-file"];
        if (file.dirty && !file.applied) classes.push("dirty");
        if (file.applied) classes.push("applied");
        if (!file.stagingOpen) classes.push("closed");
        const status = file.applied ? "已写回" : file.dirty ? "已修改" : file.stagingOpen ? "未修改" : "标签已关闭";
        return `<div class="${classes.join(" ")}">
          <div class="edit-file-head">
            <span class="edit-file-name">${esc(file.relativePath || "文件")}</span>
            <span class="edit-file-status">${esc(status)}</span>
          </div>
          <div class="edit-file-path">${esc(file.sourcePath || "")}</div>
          <div class="edit-file-actions">
            <button class="btn" type="button" data-action="open" data-id="${esc(file.id)}">打开修改稿</button>
            <button class="btn" type="button" data-action="diff" data-id="${esc(file.id)}">查看差异</button>
            <button class="btn" type="button" data-action="remove" data-id="${esc(file.id)}">移除</button>
          </div>
        </div>`;
      })
      .join("");
  }

  $("load")?.addEventListener("click", () => vscode.postMessage({ type: "load" }));
  $("apply")?.addEventListener("click", () => vscode.postMessage({ type: "apply" }));
  $("files")?.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    vscode.postMessage({
      type: button.dataset.action,
      id: button.dataset.id || "",
    });
  });

  window.addEventListener("message", (event) => {
    const message = event.data || {};
    if (message.type !== "state") return;
    state.files = Array.isArray(message.files) ? message.files : [];
    state.busy = Boolean(message.busy);
    state.canApply = Boolean(message.canApply);
    render();
  });
  vscode.postMessage({ type: "ready" });
  render();
})();
