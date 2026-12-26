# Keryx Hero — Route A 2.5D 最终版

当前生产封面：`app/static/cover.html`（由 `node tools/build.mjs` 生成，部署后占据 `/`）。
完整单文件 demo：`keryx-hero-demo.html`。拆分版：`index.html`。
本版**不使用 Three.js / 3D / 积木鸟**；Kerk 和代码鱼全部来自上传素材的运行时切图。旧的 3D 说明和 `keryx-hero-3d.js` 只作为历史参考保留。

## 素材与抠底

素材目录：`assets/kerk-route-a/`（保留上传原图；页面运行时裁切和抠底）。

| 文件 | 帧数 | 用途 |
| --- | --- | --- |
| `hero.jpg` | 1 | 默认悬停的高清右向 3/4 帧 |
| `turn-sheet.jpg` | 4 | 右前 3/4 → 正面 → 左前 3/4 → 左侧面 |
| `dive-sheet.jpg` | 4 | 俯冲预备 → 收翅俯冲 → 喙尖点水/水花 → 掠起叼鱼 |
| `idle-sheet.jpg` | 4 | 唱歌、扇翅、歪头、理羽（源图朝左，绘制时镜像朝右） |
| `notes.jpg` | 4 | 低多边形金/青音符 |
| `ripple-ding.jpg` | 1 | 扁椭圆青色涟漪 + `{ } < >` 符号 |
| `code-fish.jpg` | 3 | 金色/青色/浅青色独立代码鱼 |
| `water-ripples.jpg` | 2 | 小/大水平扁椭圆 |

运行时处理（`keryx-hero-25d.js`）：

1. 每张多联图按列等分；裁掉底部 `cropBottom` 像素水印带。
2. `flood` 模式从格子边缘对深蓝黑背景做亮度阈值泛洪，保留暗色羽毛内部；再做连通域筛选：鸟只保留主连通域，相邻格碎片、烘焙音符和小碎点被去掉；俯冲点水帧额外保留下方水花。
3. 水/音符/涟漪使用亮度+色度透明遮罩；背景不留下矩形底块。
4. 各状态按 sheet 级统一比例缩放，避免逐帧大小不一致；缺帧时用同组可用帧、hero 帧或镜像降级；全部 Kerk sheet 缺失时退回像素 Kerk 图标，**不会退回方块体素或粗黄鸭嘴**。
5. 喙：运行时识别朝向侧的金色高光，删除原金色光晕和发光水花，只保留深色正常形状的喙并统一涂成哑光黑。`beakColor:'yellow'` 可切成同形状哑光黄；默认是黑色。见 `preview-beak.jpg`。

## 交互（严格按需求）

- 默认 `IDLE` 悬停，**不自动俯冲捕鱼**。
- 鼠标移动只做轻微视差/头部跟随（身体 yaw ±8°、pitch ±5° 弹簧），不触发转向捕鱼；鱼会跟随指针。
- 单击水面：延迟 250ms 的单/双击判定后生成一条发光代码鱼，跟随鼠标；最多 4 条，超出删除最旧。单击本身不俯冲。
- 双击水面/鱼：进入 `TURN_TO_TARGET → DIVE_PREP → DIVE_TAP → CATCH_FISH → RISE_BACK → IDLE_RETURN`。目标左侧用 turn 0→3；右侧用右前 3/4 并镜像俯冲；俯冲/掠起沿弧线回位。
- 双击水面若目标处没有鱼，会生成一条金色目标鱼；双击已有鱼则优先叼走它。
- 捕鱼/掠起时使用**独立代码鱼 sprite**；dive sheet 里烘焙的写实鱼和底部水面条已擦除，不在喙上或潜水中露出。
- 泡点、水花、涟漪、倒影、鱼全部经 `sceneWaterMask`（并受 WATER 椭圆约束）裁切，不能飘到石岸/空中。
- 6.5s 无交互后开始随机待机动作：`IDLE_SING / IDLE_WING / IDLE_TILT / IDLE_GROOM`；动作间隔 3.2–5.2s；鼠标/单击/双击可平滑打断。
- 唱歌 2.2s，沿喙尖飘 2–3 个 `notes`；扇翅/歪头/理羽 1.8–2.1s。
- `prefers-reduced-motion` / `?motion=static`：静态 Kerk + 水面微光 + 单击生成鱼/轻微涟漪 + 双击静态叮/勾反馈，不跑俯冲。
- 移动端单击/双击映射一致；降低 Kerk/鱼/音符尺寸和粒子数；DPR 上限 1.5。
- `sound:false`（默认）静音；右上 Sound 按钮可开启，WebAudio 生成极轻的啾/叮，不依赖音频文件。
- 右上 Pause/Replay 保留；页面不可见/离开视口暂停 rAF。

## 参数区（`DEFAULTS`，可被 `window.KERYX_HERO_CONFIG` 覆盖）

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `assets.kerkHero` / `turnSheet` / `diveSheet` / `idleSheet` | `assets/kerk-route-a/...` | 上传原图；运行时切图 |
| `assets.notesSheet` / `rippleDing` / `codeFishSheet` / `waterRipplesSheet` | `assets/kerk-route-a/...` | 音符/涟漪/独立鱼/水波 |
| `assets.sceneBackdrop` / `sceneWaterMask` / `petalSprite` / `kerkIcon` | 原有夜景/水形遮罩/花瓣/像素图标 | 场景与降级 |
| `turnSheet` 映射 | `[右 3/4, 正面, 左 3/4, 左侧]` | 目标左 0→3；目标右用 0 |
| `diveSheet` 映射 | `[prep, tap, catch+water, rise]` | 目标左用原帧；目标右镜像全部四帧（含掠起） |
| `idleSheet` 映射 | `[sing, wing, tilt, groom]` | 源图朝左，绘制镜像朝右 |
| `water` | `cx .545, cy .675, rx .33, ry .27`（场景比例） | 实际仍受水形遮罩裁切 |
| `kerkHeight` | 桌面 200 / 窄屏 108 | 迷你 Kerk 显示高度 |
| `fishHeight` | 桌面 58 / 窄屏 36 | 独立代码鱼高度 |
| `noteHeight` | 桌面 36 / 窄屏 26 | 音符高度 |
| `beakColor` | `'black'`（支持 `'yellow'`/十六进制） | 默认哑光黑，同形状 |
| `doubleClickMs` / `doubleClickDistance` | 360 / 38 | 双击时间/距离阈值 |
| `singleClickDelay` | 250 | 单击延迟，避免双击前抢先放鱼 |
| `maxFish` / `initialFish` | 4 / 1 | 初始 1 条，单击可加；上限 4 |
| `fishFollow` | `stiffness 55, damping 10, spacing 20/7` | 鱼跟随/编队 |
| `pointer` | `yaw 8, pitch 5, stiffness 55, damping 12` | Kerk 轻微跟随 |
| `idleDelay` | 6500ms | 首次待机动作前无交互时间 |
| `idleIntervalMin` / `Max` | 3200 / 5200ms | 动作之间间隔 |
| `turnDuration / prep / tap / catch / rise / return` | .68 / .28 / .20 / .30 / .78 / .34s | 捕鱼状态时长 |
| `frameFade` | .17 | 状态/帧交叉淡化 |
| `sound` / `volume` | false / .12 | 默认静音，可开 |
| `maxDpr` / `mobileMaxDpr` | 2 / 1.5 | DPR 上限 |

## 验收

- 默认：无自动俯冲；Kerk 静止待机、轻微跟随鼠标。
- 单击水面：约 250ms 后生成独立代码鱼并跟随鼠标；最多 4 条；不触发俯冲。
- 双击水面/鱼：目标左/右均按状态机执行；点水帧落点、涟漪、水花都在水形遮罩内；捕获阶段只显示独立代码鱼。
- 6.5s 无交互：随机出现唱歌/扇翅/歪头/理羽；音符从喙尖飘出；交互打断。
- 水中无石头碰撞：所有鱼目标经 `_clampWater`；落点在石岸会被拒绝/回拉到水面。
- 减弱动态：静态 Kerk + 静态反馈，不进入俯冲；移动端 touch 单/双击正常。
- 视觉：Kerk 迷你（200px）、喙为正常形状哑光黑、金色光晕已去除；花瓣保留；标题/CTA/印章/图标不变。

## 构建

```bash
cd keryx-hero
node tools/build.mjs
```

输出：

- `keryx-hero-demo.html`：单文件 demo（内联所有素材/运行时切图）
- `index.html`：拆分版（引用 `keryx-hero-25d.js` 与原素材）
- `../app/static/cover.html`：应用根路径生产封面（相对链接）

`tools/build-legacy-3d.mjs` 保留旧 3D 构建脚本，不参与生产封面。旧 3D 说明见 `README.md`，本页为当前生产版本的最终说明。
