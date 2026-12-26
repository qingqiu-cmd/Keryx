# Keryx Hero — Scene-only 最终版

当前生产封面：`app/static/cover.html`（由 `node tools/build.mjs` 生成，部署后占据 `/`）。
完整单文件 demo：`keryx-hero-demo.html`。拆分版：`index.html`。

当前范围（按用户确认）：

- 保持纯夜景动态场景；**不恢复 Kerk、代码鱼、待机音符画面或捕鱼交互**。
- 不做 Kerk 待机/捕鱼事件音频（IDLE_SING、俯冲、捕鱼收尾音等均未启用）。
- 保留低音量潺潺流水背景；不再播放连续环境鸟鸣。
- 声音按钮、默认静音、localStorage 状态、解锁后才可播放、失焦/不可见暂停、一键静音均为通用能力。

![Desktop](preview-desktop.jpg)

![Storyboard](preview-storyboard.jpg)

## 画面

- 背景图、花瓣、水面微光、鼠标花瓣视差保留；无右侧 Kerk、无代码鱼、无音符。
- 标题、CTA、顶部 K 印章、顶部静态像素 Kerk → GitHub 链接、SEO 均保留。
- 生产构建只加载：`keryx-night-pond.webp`、`keryx-night-pond-mask.webp`、`petal-sheet.webp`、`kerk-icon.webp`。
- `kerkHead`、`notesSheet` 明确为空；旧的 Kerk/代码鱼/音符素材保留为历史档案，不进入构建。

## 声音

- **默认静音**：首次进入页面不会自动出声，遵守浏览器 autoplay。
- 右上角 Sound 按钮是轻量、可访问的开关；`aria-label` 为“开启/关闭 Keryx 声音”，键盘可操作。
- 状态存入 `localStorage`（key: `keryx.hero.sound`，值为 `on`/`off`）。有存储值时按存储值；首次无存储值时为静音。
- 点击/按键/触摸首次解锁音频；若存储为 `on`，解锁后启动低音量潺潺流水；默认静音时即使解锁也不播放。
- 若页面加载时 localStorage 已是 `on` 但音频尚未解锁：第一次点 Sound 只解锁并保持开启（不会误关），之后点击才静音。任何 pointerdown/keydown/touchstart 都会把页面视为已聚焦并解除失焦 gate。
- 开启后仅播放低音量潺潺流水（WebAudio 合成；不是长段环境鸟鸣）。
- 静音、Pause、页面不可见、窗口失焦时通过主音频 gate 立即静音并停止流水；恢复时按状态接续。
- `prefers-reduced-motion`：默认仍静音，且不启动流水；控制器隐藏。
- 不加载外部音频；没有 Kerk 事件音。所有 Kerk 音频映射在当前范围被明确关闭。

### 音频参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `mutedDefault` | `true` | 首次无 localStorage 时静音 |
| `audioStorageKey` | `keryx.hero.sound` | 声音状态存储 key |
| `masterVolume` | .34 | 总音量 |
| `waterVolume` | .12 | 潺潺流水相对音量 |
| `chirpVolume` / `dingVolume` | .70 / .60 | 为将来 Kerk 事件音频预留；当前不触发 |
| `useSynthFallback` | `true` | 当前音频全部 WebAudio 合成 |
| `audioAssets` | 空路径 | 未来可放短鸟鸣/水滴/叮等文件；当前未加载 |
| `synthesized stream` | 高通 480Hz + 中/高频带通层 + 随机小气泡 | 低音量，无低频河流轰鸣 |

### 未接入的 Kerk 事件音

当前封面无 Kerk/代码鱼，因此以下映射按确认结果不启用：`IDLE_SING` 短鸟鸣、`IDLE_WING` 拍翅、单击出水滴、双击俯冲风声/点水叮/收尾鸟鸣。若以后恢复动态 Kerk，可接 `assets/audio/` 下的短文件（见 `assets/audio/SOURCES.md`），当前代码已保留 `chirpVolume`、`dingVolume`、`audioAssets`、`useSynthFallback` 参数位。

## 验收

- [x] 默认静音；按钮默认 `aria-pressed=false`，aria-label“开启 Keryx 声音”。
- [x] 首次交互解锁音频；存储为 on 时可播放低音量流水；存储为 off/无存储时保持静音。
- [x] localStorage `on/off` 持久化；不写入真实用户之外的第三方。
- [x] 静音/失焦/不可见立即 gate 到 0；恢复后按状态接续。
- [x] 无 Kerk 音频、无代码鱼、无视觉音符；无连续环境鸟鸣。
- [x] 移动端 tap 可解锁/切换；Pause/Replay/Sound 保留。
- [x] 背景动态与 1920/1280/760/390 布局不回归。

## 构建

```bash
cd keryx-hero
node tools/build.mjs
```

输出：

- `keryx-hero-demo.html`：单文件 demo
- `index.html`：拆分版
- `../app/static/cover.html`：生产封面

音频来源与可替换文件见 `assets/audio/SOURCES.md`；当前无任何第三方音频文件。
