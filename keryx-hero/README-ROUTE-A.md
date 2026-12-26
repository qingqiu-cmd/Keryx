# Keryx Hero — Scene-only 最终版

当前生产封面：`app/static/cover.html`（由 `node tools/build.mjs` 生成，部署后占据 `/`）。
完整单文件 demo：`keryx-hero-demo.html`。拆分版：`index.html`。

当前范围：

- 保持纯夜景动态场景；**无 Kerk、无代码鱼、无待机音符画面、无捕鱼交互**。
- **所有音频/音乐相关功能已移除**：没有 Sound 按钮、没有鸟鸣/流水/事件音、没有 AudioContext、没有 localStorage 声音状态。
- 保留背景图、花瓣、水面微光、鼠标花瓣视差，以及右上角 Pause / Replay。
- 标题、CTA、顶部 K 印章、顶部静态像素 Kerk → GitHub 链接、SEO 均保留。

![Desktop](preview-desktop.jpg)

## 画面

- 生产构建只加载：`keryx-night-pond.webp`、`keryx-night-pond-mask.webp`、`petal-sheet.webp`、`kerk-icon.webp`。
- `kerkHead`、`notesSheet` 明确为空；旧的 Kerk/代码鱼/音符素材保留为历史档案，不进入构建。
- 右上角只剩 Pause / Replay 两个控制；Sound 按钮已删除。
- 无音频、无音乐、无环境音；`prefers-reduced-motion` 只停止动画，不再涉及声音。

## 验收

- [x] 无 Sound 按钮；无任何音频/音乐代码路径或 AudioContext。
- [x] 无 Kerk/代码鱼/待机音符；无捕鱼交互。
- [x] 背景、花瓣、水光、鼠标花瓣视差保留；Pause / Replay 正常。
- [x] 1920/1280/760/390 布局无回归；顶部图标/CTA/SEO 不变。
- [x] 生产单文件不再包含动态 Kerk/fish/notes 素材；`assets/audio/` 已移除。

## 构建

```bash
cd keryx-hero
node tools/build.mjs
```

输出：

- `keryx-hero-demo.html`：单文件 demo
- `index.html`：拆分版
- `../app/static/cover.html`：生产封面

旧的 3D/动态 Route A 说明见 `README.md`；生产不加载。
