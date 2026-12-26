# Keryx Hero — Scene-only 最终版

当前生产封面：`app/static/cover.html`（由 `node tools/build.mjs` 生成，部署后占据 `/`）。
完整单文件 demo：`keryx-hero-demo.html`。拆分版：`index.html`。

按最新方向收敛为 **右侧不再放翠鸟**：

- 移除右侧 Kerk 大头照。
- 不再加载动态 Kerk、代码鱼及其切图；不再有捕鱼/俯冲/水面交互。
- 保留当前夜景动态场景：背景图、花瓣、水面微光、鼠标花瓣视差、Pause/Replay、Sound（默认开启，自然鸟鸣）。
- 保留右侧循环音符（原喙位锚点，每 4.6s 一组两枚，第一组 2.2s），以及 Pause/Replay/Sound 控制。
- 标题、CTA、顶部 K 印章、顶部静态像素 Kerk → GitHub 链接、SEO 均保留。

![Desktop](preview-desktop.jpg)

![Storyboard](preview-storyboard.jpg)

## 生产构建实际加载

`assets` 只包含：

- `keryx-night-pond.webp` 夜景背景
- `keryx-night-pond-mask.webp` 水形遮罩
- `petal-sheet.webp` 花瓣
- `kerk-icon.webp` 顶部静态像素图标
- `kerk-route-a/notes.jpg` 右侧音符

`assetFiles.kerkHead` 明确为 `''`；`assets/kerk-head*` 保留为历史档案，不进入构建。旧的动态 Kerk/代码鱼切图也不进入构建。顶部小像素 Kerk 是原有静态 GitHub 入口，位于左上角，不属于右侧动态元素。

## 当前动态

- 背景、花瓣、水面微光原样保留；鼠标移动仅让花瓣产生轻微视差。
- 音符从右侧原喙位锚点（`head.beak = {x:.63,y:.31}`）出现；右侧没有 bird/head 图形。
- `head.noteInterval=4600ms`，`head.noteBurst=2`，首组 2.2s；桌面 58px，窄屏 38px。
- `Sound` 默认开启；每组音符触发一段多音节鸟鸣（2–4 个音节，偶尔双鸟回应，轻微随机声像/颤音），音量设为 `0.34`，刻意不轰头。
- 浏览器自动播放策略下，首次点击/按键/触摸后才会真正出声；之后正常。`?sound=0` 可静音。
- `Pause` 暂停背景/音符；`Replay` 清零并重新排程。
- `prefers-reduced-motion` / `?motion=static`：动态停止，保留静态音符与静态水光。

## 参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `headOnly` | `true` | 生产走 scene/notes 容器模式（无 Kerk head、无鱼） |
| `assets.kerkHead` | `''` | 明确关闭大头照 |
| `head.beak` | `{x:.63,y:.31}` | 音符锚点（原喙位） |
| `head.noteInterval` | 4600ms | 音符组间隔 |
| `head.noteBurst` | 2 | 每组音符数 |
| `noteHeight` | 桌面 58 / 窄屏 38 | 音符高度 |
| `sound` / `volume` | true / .34 | 默认开启；鸟鸣音量克制 |
| `water` / `petalSprite` | 沿用 | 背景动态未改 |

要关闭音符可把 `assets.notesSheet` 置空；当前默认保留。关闭声音可用 Sound 或 `?sound=0`。

## 验收

- [x] 右侧无 Kerk 大头照；全场景无动态 Kerk、无代码鱼。
- [x] 背景、花瓣、水面微光保持；鼠标花瓣视差保留。
- [x] 右侧仅保留环境音符（每 4.6s，首组 2.2s）；无鸟嘴。
- [x] 标题、副标题、标语、CTA、顶部 K 印章和 GitHub 图标不被遮挡。
- [x] `headOnly` 生产配置不加载动态 Kerk/代码鱼 cutout；旧 `keryx-head*` 不在构建内。
- [x] Pause/Replay/Sound 正常；Sound 默认开启、音量为 .34；每组音符触发自然鸟鸣；减弱动态为静态。
- [x] 1920/1280/760/390 均无布局重叠；移动端保持底部文案布局。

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
