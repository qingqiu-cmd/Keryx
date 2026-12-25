# littlecat 渲染说明

- `littlecat.html`：**直接双击或在浏览器打开这个文件**。
- `littlecat.bundle.js`：Three.js + OrbitControls + 小猫代码的离线打包文件。
- `littlecat.js`：最初生成的文件。它的内容其实是 HTML，只是文件名后缀是 `.js`，所以浏览器会把它当 JavaScript 源码显示，而不是页面。

原生成文件的问题：

1. 文件后缀是 `.js`，内容却是完整的 `<!DOCTYPE html>`，浏览器按 JavaScript MIME 展示，所以只看到代码；
2. 原 HTML 使用 `type="module"` 从 unpkg 加载 Three.js，`OrbitControls.js` 内部还会 `import 'three'`，缺少 import map；即使改成 `.html`，联网时也可能因为裸模块名而失败；
3. 直接 `file://` 打开 ES module 页面还会受到浏览器 CORS 限制。

现在 `littlecat.html` 使用普通 `<script>` 加载本地 bundle，不需要联网，也不需要起 HTTP 服务。
