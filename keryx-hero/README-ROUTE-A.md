# Keryx Hero — Scene-only 最终版

当前生产封面：`app/static/cover.html`（由 `node tools/build.mjs` 生成，部署后占据 `/`）。
完整单文件 demo：`keryx-hero-demo.html`。拆分版：`index.html`。

按最新方向收敛为：

- 右侧无 Kerk 大头照；无动态翠鸟、无代码鱼、无捕鱼/俯冲/水面交互。
- **动态音符画面已移除**（不再加载音符图，不绘制/排程任何音符）。
- 保留当前夜景动态场景：背景图、花瓣、水面微光、鼠标花瓣视差。
- 保留自然鸟鸣音效：默认开启，基准间隔 4.6s（约 3–6s 随机浮动），首声 2.2s；音量 `0.34`，克制不吵。
- 新增持续流水环境声：默认开启，与鸟鸣叠加模拟自然环境；`waterVolume=0.12`，音量克制。
- 保留 Pause/Replay/Sound；Sound 默认开启。
- 标题、CTA、顶部 K 印章、顶部静态像素 Kerk → GitHub 链接、SEO 均保留。

![Desktop](preview-desktop.jpg)

## 生产构建实际加载

`assets` 只包含：

- `keryx-night-pond.webp` 夜景背景
- `keryx-night-pond-mask.webp` 水形遮罩
- `petal-sheet.webp` 花瓣
- `kerk-icon.webp` 顶部静态像素图标

`kerkHead`、`notesSheet` 均明确为空；`assets/kerk-head*`、`assets/kerk-route-a/notes.jpg` 及旧动态 Kerk/代码鱼切图均保留为历史档案，不进入构建。顶部小像素 Kerk 是原有静态 GitHub 入口，位于左上角，不属于右侧动态元素。

## 声音

- `sound: true`，`volume: 0.34`。
- 自然鸟鸣用 WebAudio 生成：2–4 音节、随机音高/声像/颤音，偶尔双鸟回应；不是外部音频文件。
- 每 4.6s 触发一次，首声 2.2s；Pause 会暂停排程，Replay 会重排。
- 浏览器自动播放策略下，首次点击/按键/触摸后真正出声；之后正常。Sound 默认开启，可静音；`?sound=0` 可强制关闭。
- 视觉音符已完全移除；不再需要音符 sheet。

## 其它参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `headOnly` | `true` | 生产 scene/audio 容器模式（无 Kerk head、无鱼） |
| `assets.kerkHead` | `''` | 明确关闭大头照 |
| `assets.notesSheet` | `''` | 明确关闭视觉音符 |
| `head.birdInterval` | 4600ms | 鸟鸣间隔 |
| `sound` / `volume` | true / .34 | 默认开启；可静音 |
| `waterVolume` | .12 | 流水相对音量；最终约等于 `volume × waterVolume` |
| `water` / `petalSprite` | 沿用 | 背景动态未改 |

## 验收

- [x] 无右侧 Kerk 大头照；无动态翠鸟、无代码鱼。
- [x] 无任何动态音符画面；音符图不加载。
- [x] 背景、花瓣、水面微光保持；鼠标花瓣视差保留。
- [x] 鸟鸣约每 3–6s 触发（基准 4.6s），首声 2.2s；Sound 默认开启、音量 .34；可静音。
- [x] 持续流水默认开启；Pause、Sound 静音、页面不可见时停止，恢复后接续。
- [x] Pause/Replay/Sound 正常；减弱动态为静态（无鸟鸣排程）。
- [x] 标题、CTA、顶部 K 印章和 GitHub 图标不被遮挡。
- [x] 1920/1280/760/390 均无布局重叠。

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
