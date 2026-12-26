# Keryx Hero

> **当前生产封面是 Scene-only 动态夜景版**：右侧 Kerk 大头照、动态翠鸟和代码鱼已移除；保留夜景背景、花瓣、水光与低音量潺潺流水；声音默认静音、状态存 localStorage、可在首次交互后由 Sound 开启。详见 [README-ROUTE-A.md](README-ROUTE-A.md)。下面的 3D 说明与 `keryx-hero-3d.js` 仅历史参考。

暗夜新中式像素国风 + 代码信使的 Hero 开场。标题、CTA、印章在真实 DOM 中；水面、特效和回退翠鸟用 Canvas 2D；主翠鸟是一套可选的 Three.js 程序化折纸低模。无外部模型文件、无外部贴图链接。

![Desktop preview](preview-desktop.jpg)

> 画面与控件里没有汉字；潺潺流水环境声默认静音，可在解锁后由右上角 Sound 开启，状态保存在本地。

![Opening sequence storyboard](preview-storyboard.jpg)

## 本版更新

- **鼠标阻尼 + 双击捕鱼**：移动鼠标时，代码鱼在水面跟随，同时翠鸟头部先转向指针、身体随后跟随、翼尾延迟；鼠标仍不触发预俯冲、单击或自动俯冲。只有双击水面（触屏双击）才启动 `PRE_DIVE → DIVE_TAP → CATCH_RISE`。单击、CTA 和自动循环都不触发鸟。30 秒内没有双击行为时，鱼旁会出现金色 `double-click` 小提示。
- **整幅夜景石潭背景**：默认使用 `assets/keryx-night-pond.webp`（1920×1080，无角标），替换原来的竹林/石潭/桃花分层叠图。原来三张图与分层代码仍保留，仅在 `sceneBackdrop` 缺失或置空时作为兼容回退。
- **玉质全息青鸟（jade-holo Kerk）**：比例仍为小巧纤细的翠鸟/蜂鸟体态（收小而不呆板的青头、长细直匕首喙、更收窄的胸腹、短尖尾、无脚爪、小亮眼与白点高光、浅冰青颈斑与少量明黄耳斑）。默认朝右、**悬停微仰约 20°**（`K_HOVER.pitch=-0.35`），停在更靠右上的 `(0.70W, 0.27H)` 与标题拉开距离；不再水平直指标题。悬停展开分层后掠弧翼（`wingOpen=0.68`），俯冲收拢为刀羽（`0.06/0.02`）；两片主飞羽展开时分层扇开、收拢时缩到主翼后。配色对齐像素小像：亮青/青/深青为头背与双翼，明黄为胸腹、尾根、长喙与能量芯，浅冰青为颈/喉高光，黑色为眼与暗部，另保留少量金色节点；脚隐藏，不用彩虹/紫粉/霓虹绿/黏土鳞片/树枝底座/水印。不再有身体/翼缘/喙脊的装饰虚线，也没有轨道虚线。
- **玉质全息材质与光效**：外壳改为半透明玉质 `MeshPhysicalMaterial`（青瓷清漆 + 顶点色），胸口/体腔内有暖黄多面能量芯与暖色点光；Fresnel 边缘壳、明黄长喙、浅冰青喉环和少量金色节点；不再有身体/翼缘/喙脊虚线与轨道虚线，只保留少量金青代码光点。桌面端加一层克制的 2D additive Bloom（只读 3D 鸟画布），低端/窄屏自动关闭。背景、标题、CTA、印章、代码鱼和水面逻辑均保持不变。
- **捕鱼喙动作**：双击鱼后，PRE_DIVE 的喙相对头部向下 0.22 rad、DIVE 时下压到 0.40 rad，CATCH_RISE 仍保持约 0.18 rad 的叼鱼角度；只改喙的朝向，保持细长嘴形。2.5D 回退的 4 帧与回退喙锚点同步使用这组角度。
- **待机唱歌**：页面无指针移动、无双击且处于 `IDLE_HOVER` 超过 2.6s 后，从喙尖飘出金色/青色像素音符（单八分、连梁双音、四分音符）；每 5.6s 一组约 4 个，缓慢上升、摇摆、淡出。移动指针、双击、离开待机或切换状态时立即停止；`song:false` 可关闭，无音频。
- **环境粒子**：已移除会洒落的金色铜钱/代码 token（包括环境下落与汇聚 token），只保留花瓣；水面/鸟身的小粒子和 Kerk 的代码光点仍保留。
- **低端降级**：`lowPower:'auto'` 按窄屏/低核心数/低内存自动关闭 Bloom，并把 3D 代码光点从 20 个降到 8 个；无 WebGL/减弱动态走新的 4 帧玉质回退。
- **周期性观察动作**：`idleLook` 每约 `7.2s` 让身体左右转看、头部进一步左右扫视并轻微扭动，尾羽/翼尖延迟跟随；可用配置关闭或调周期/角度。
- **整片石潭水面可交互**：新增 `sceneWaterMask` 水形遮罩，并扩大 `sceneWater`；鱼、涟漪、水光、代码鱼和倒影都只在这片实际水面内活动，不进入石岸、石缝和空中。旧 `water` 参数继续用于旧分层背景。
- **鱼的物理/光影**：鱼在水下跟随指针时有弹簧游动、朝向、尾迹、柔和投影与金色水光；鱼/涟漪/倒影都在水面遮罩内。
- **第二形态回退**：`assets/kerk-fallback.webp` 为同模型的玉质/能量芯/代码光点 4 帧右向预渲染（hover / pre-dive / dive / catch），无 WebGL、Three.js CDN 不可用或减弱动态时使用；旧的 5 帧 `kingfisher-sheet.webp` 保留兼容。
- **标题眉标**：在标题上方把新提供的像素 Kerk 小像与金色 K 印章并列；小像已去除深蓝底、裁成透明 WebP，保留原像素造型，并加一层极克制的青/金辉光；桌面/移动/横屏按比例缩小。
- **字体/画风不变**：保留 Cormorant Garamond、深墨/孔雀青/传令金/桃色与原有 DOM 控件；没有改动 `keryx-hero/` 以外的 Keryx 站点文件。

## 交付文件

| 文件 | 用途 |
| --- | --- |
| `keryx-hero-demo.html` | **单文件 demo**，内联全部 CSS/JS/字体/图片；约 2.3 MB。Three.js 仍从 CDN 动态加载，离线时自动走 2.5D。 |
| `index.html` | 拆分版演示，加载 `keryx-hero.css` / `keryx-hero.js` / `keryx-hero-3d.js` / `assets/`。 |
| `embed-example.html` | 可直接运行的嵌入示例：完整页面 + 一个 `<section class="keryx-hero">`，并在主脚本前加载 `keryx-hero-3d.js`。 |
| `hero-markup.html` | 规范的 section 标记。嵌入时从它复制 `<section>`。 |
| `keryx-hero.css` | 作用域样式；规则均以 `.keryx-hero` 开头。 |
| `keryx-hero.js` | 2D 主场景、交互状态机、水面/涟漪/代码鱼、布局、2.5D 回退、无障碍与降级逻辑。 |
| `keryx-hero-3d.js` | 独立 class 运行时的程序化折纸翠鸟；需要宿主先加载 Three.js r160。 |
| `assets/kerk-fallback.webp` | 同模型 4 帧 2.5D 预渲染，无 WebGL 时使用。 |
| `assets/kerk-icon.webp` | 标题眉标旁的透明像素 Kerk 小像（去底、裁切）。 |
| `assets/keryx-night-pond-mask.webp` | 新石潭水形遮罩（alpha），决定鱼/涟漪/倒影/落点的真实水面范围。 |
| `assets/` | 背景、旧兼容分层素材、涟漪/花瓣/代码鱼/印章/字体。 |
| `demo.template.html` / `tools/build.mjs` | 单文件 demo 模板和构建脚本。 |
| `tools/kerk-fallback-generator.html` | 3D 运行时生成 4 帧 2.5D 回退 sheet 的工具。 |
| `preview-desktop.jpg` / `preview-mobile.jpg` / `preview-storyboard.jpg` | 新夜景石潭版预览。 |
| `README.md` | 本说明。 |

## 直接预览

- 单文件：双击 `keryx-hero-demo.html`。WebGL 翠鸟会尝试加载 CDN 上的 Three.js；断网时自动使用同包内的 2.5D 预渲染，页面仍完整。
- 拆分版：在目录内起一个静态服务器：

  ```bash
  cd keryx-hero
  python3 -m http.server 8080
  # http://127.0.0.1:8080/index.html
  ```

单文件使用 `data:` 资源，严格 CSP 下可能被拦截；生产环境优先用拆分版。

## 嵌入现有页面

从 `hero-markup.html` 复制完整 `<section>`，并按下面顺序引入：

```html
<link rel="stylesheet" href="/static/keryx-hero/keryx-hero.css">

<!-- 可选：加载后主翠鸟才会使用 WebGL；缺省时自动走 2.5D -->
<script src="/static/keryx-hero/keryx-hero-3d.js"></script>

<script>
  window.KERYX_HERO_CONFIG = {
    assetBase: '/static/keryx-hero/'
  };
</script>
<script src="/static/keryx-hero/keryx-hero.js"></script>
```

- 配置必须在 `keryx-hero.js` 之前。组件会自动挂载所有 `[data-keryx-hero]`。
- `keryx-hero-3d.js` 必须在主脚本之前；如不需要 WebGL，可不加载它，主脚本会直接使用 `kerk-fallback.webp`。
- 主脚本默认按 `document.currentScript.src` 推断 `assets/`，打包器/内联脚本场景请显式设置 `assetBase`。
- CSS 的 `@font-face` 相对路径依赖 `assets/fonts/`，需一并部署。
- 新背景在默认资产中；旧的 `bamboo-night.jpg`、`pond-base.webp`、`peach-branch.webp` 仍保留，可自定义 `assets.bambooBg` 等切回旧照片式分层。
- 多实例：不要重复 ID；用
  `const hero = KeryxHero.mount(el, { duration: 10000 })`。
- 组件只读自己的 `.keryx-hero` 作用域；全局只注册字体族 `Keryx Hero Serif`。

### 运行时 API

```js
const el = document.querySelector('[data-keryx-hero]');
const hero = KeryxHero.getInstance(el);
hero.pause();
hero.play();
hero.replay();
hero.seek(5000);          // 毫秒；开发/截图用
hero.getTime();
hero.triggerWaterTap();   // 默认落点触发一次水面交互
hero.triggerWaterTap(x, y); // 指定绝对像素坐标，会被夹到水面椭圆内
```

## 配置

```js
window.KERYX_HERO_CONFIG = {
  autoplay: true,
  loop: true,
  reducedMotion: 'auto',      // 'auto' | 'static'
  duration: 10800,            // 兼容的循环时长
  assetBase: '/static/keryx-hero/',
  assets: { /* 见“素材接口” */ },
  links: null,               // { enter:'...', docs:'...' }；null 时使用 markup 中的 href
  palette: null,
  maxDpr: 2,
  mobileMaxDpr: 1.6,
  max3DDpr: 1.5,
  mobileMax3DDpr: 1.35,
  mobileFps: 30,
  mobileParticleFactor: 0.58,
  seed: 0x4B455258,
  use3D: true,
  threeUrls: [
    'https://unpkg.com/three@0.160.0/build/three.module.min.js',
    'https://cdnjs.cloudflare.com/ajax/libs/three.js/0.160.0/three.module.min.js'
  ],
  autoDive: false,           // 只有双击水面才能让鸟起飞
  bloom: true,               // 桌面 2D additive Bloom；低端自动关闭
  lowPower: 'auto',          // 'auto' | true | false；true 时关 Bloom、减少代码光点
  pointerLook: true,         // 指针阻尼：头先转、身随、翼尾延迟（不触发预俯冲）
  drag: false,               // 默认不启用拖拽旋转鸟
  hintDelay: 30000,          // 无双击多久后鱼旁出现 double-click
  idleLook: true,            // 悬停时周期性左右查看/扭动
  lookPeriod: 7.2,           // 观察周期（秒）
  lookBodyYaw: 8,            // 身体左右观察角度（度）
  lookHeadYaw: 20,           // 头部左右观察角度（度）
  lookHeadPitch: 5,          // 观察时头部小幅俯仰（度）
  lookRoll: 2,               // 观察时身体/翼的小幅扭动（度）
  lookWing: 0.045,           // 观察时翼打开幅度微调
  song: true,                // 待机超过 songDelay 后出现像素音符
  songDelay: 2600,           // 首次唱歌前无操作的毫秒数
  songPeriod: 5600,          // 两组音符间隔（毫秒）
  songCount: 4,              // 每组音符数
  songLife: 2100,            // 单个音符寿命（毫秒）
  sceneWater: {
    desktop: { cx: 0.545, cy: 0.675, rx: 0.33, ry: 0.27, tapX: 0.55, tapY: 0.68 },
    narrow:  { cx: 0.545, cy: 0.675, rx: 0.33, ry: 0.27, tapX: 0.55, tapY: 0.55 }
  }
};
```

| 配置 | 默认 | 说明 |
| --- | --- | --- |
| `autoplay` | `true` | 为 `false` 时停在与 Replay 相同的定格，只保留 Play / Replay。 |
| `loop` | `true` | 自动循环；交互点击后的状态机不受影响。 |
| `reducedMotion` | `'auto'` | 遵循 `prefers-reduced-motion`；`'static'` 强制静态水面，不自动俯冲。 |
| `duration` | `10800` | 旧自动时间线的兼容时长，毫秒。 |
| `autoDive` | `false` | 为 `true` 时保留旧的空闲自动俯冲；默认只允许双击水面。 |
| `pointerLook` | `true` | 为 `false` 时关闭指针阻尼；默认开启（头先/身随/翼尾延迟，不恢复预俯冲）。 |
| `bloom` | `true` | 桌面 2D additive Bloom 开关；低端/窄屏和 `lowPower:true` 时自动关闭。 |
| `lowPower` | `'auto'` | `'auto'` 按窄屏/核心数/内存判断；`true` 关闭 Bloom、减少 3D 代码光点；`false` 强制全量。 |
| `drag` | `false` | 为 `true` 时恢复拖拽旋转视角；默认关闭。 |
| `hintDelay` | `30000` | 无可双击行为多少毫秒后在鱼旁显示金色 `double-click`。 |
| `idleLook` | `true` | 为 `false` 时关闭悬停时的左右查看/扭动。 |
| `lookPeriod` | `7.2` | 左右观察周期（秒）。 |
| `lookBodyYaw` / `lookHeadYaw` | `8` / `20` | 观察时身体/头部左右角度（度）。 |
| `lookHeadPitch` / `lookRoll` | `5` / `2` | 观察时头部俯仰与身体扭动（度）。 |
| `lookWing` | `0.045` | 观察时翼展开幅度微调。 |
| `song` | `true` | 待机时是否显示像素音符；`false` 关闭。 |
| `songDelay` | `2600` | 首次出现音符前需要无操作的时间（毫秒）。 |
| `songPeriod` | `5600` | 两组音符之间的间隔（毫秒）。 |
| `songCount` | `4` | 每组音符数量。 |
| `songLife` | `2100` | 单个音符的寿命（毫秒）。 |
| `palette` | `null` | 覆盖 CSS 变量：`bg` `bg2` `cyan` `gold` `bamboo` `bambooLight` `peach` `peach2` `text` `ivory` `ink`。位图素材自身颜色不会被替换。 |
| `assets` | 见下 | 素材路径或带切帧元数据的对象；空字符串/404 走回退。 |
| `links` | `null` | CTA 目标 `{ enter, docs }`；为 `null` 时使用 HTML 里的 `href`。 |
| `assetBase` | 脚本目录 URL | 相对素材路径的基址。 |
| `maxDpr` / `mobileMaxDpr` | `2` / `1.6` | 2D 主 Canvas 的 DPR 上限。 |
| `max3DDpr` / `mobileMax3DDpr` | `1.5` / `1.35` | WebGL 鸟 Canvas 的 DPR 上限；避免重绘开销。 |
| `mobileFps` | `30` | 窄屏渲染上限，桌面跟随 `requestAnimationFrame`。 |
| `seed` | `0x4B455258` | 确定性粒子的种子。 |
| `use3D` | `true` | 关闭后直接用 2.5D，不请求 Three.js。 |
| `threeUrls` | 两个 r160 CDN | 按顺序动态 import；都失败自动走 2.5D。 |
| `water` | 旧桌/窄参数 | 仅当 `sceneBackdrop` 不可用时给旧分层背景使用。 |
| `sceneWater` | 新背景图上的归一化范围 | 新背景坐标：桌面默认鱼点 `(0.55, 0.68)`；窄屏 `(0.55, 0.55)`。经 cover 变换映射到屏幕。 |

`sceneWater` 的坐标是**整幅新背景图**上的 0–1 比例，不是屏幕比例；因此 16:9 以外的窗口会随背景裁切一起移动水面和落点。新背景用 `sceneWaterMask` 精确限制鱼/涟漪/倒影的真实水面；`sceneWater` 给出整片水面的缩放/落点范围。涟漪本身仍按约 0.35 的纵向/横向比例绘制为扁椭圆，再被水面遮罩裁切。

默认行为：移动鼠标让代码鱼跟随，同时以阻尼方式驱动鸟头/身体/翼尾看向指针；**只有双击水面**（触屏双击）才会启动 `PRE_DIVE → DIVE_TAP → CATCH_RISE`；单击、CTA、自动循环都不启动翠鸟。30 秒没有双击，鱼旁金色 `double-click` 提示。

## 素材接口

```js
assets: {
  sceneBackdrop: 'assets/keryx-night-pond.webp',
  sceneWaterMask: 'assets/keryx-night-pond-mask.webp',
  kerkFallback: {
    src: 'assets/kerk-fallback.webp',
    frameWidth: 1024, frameHeight: 1024,
    frames: 4, rows: 1, cols: 4
  },
  rippleSprite: 'assets/ripple-flat.webp',
  waterRipples: { /* 旧版兼容水纹 */ },
  petalSprite: { /* 8 帧 */ },
  codeFish: 'assets/code-fish.webp',
  kMark: 'assets/k-mark.svg',

  // 旧分层场景兼容，不影响新背景：
  bambooBg: 'assets/bamboo-night.jpg',
  pondBase: 'assets/pond-base.webp',
  peachForeground: 'assets/peach-branch.webp',
  kingfisherSpriteSheet: { /* 旧 5 帧 */ },
  waterMask: ''
}
```

- **`sceneWaterMask`**：新整幅场景图的 Alpha 水面遮罩；判定鱼/鸟落点以及截断水面效果都用它。
- **`sceneBackdrop`**：新整幅场景图，1920×1080，覆盖旧竹林/石潭/桃花分层。只要该资源存在，就跳过旧 `bambooBg`、`pondBase`、`peachForeground` 和它们的过程化竹影。
- **`kerkFallback`**：同模型的玉质/能量芯/代码光点 4 帧右向 sheet，顺序固定为 `0 hover（展开翼）/ 1 pre-dive（收翼）/ 2 dive（刀羽）/ 3 catch（展开）`；帧尺寸 1024×1024，1 行 4 列。无 Three.js 或 WebGL 时使用。可由 `tools/kerk-fallback-generator.html` 重新生成。
- **`kingfisherSpriteSheet`**：旧版 5 帧（停枝 / 俯冲 / 触水 / 叼鱼 / 悬停展翅），保留兼容；当旧的 3D/回退都存在时优先用新 origami 回退。
- **`rippleSprite`**：新的扁平涟漪 4 帧 600×520。`waterRipples` 与 `waterMask` 仍按旧规则作为兼容增强。
- **`codeFish`**：代码鱼；`kMark` 为大印章，标题上方的小印章是 `hero-markup.html` 的内联 SVG。
- 所有随包图片的右下角标识已裁掉或抠除；新背景来自本次提供的素材，发布前请确认授权和适用的 AI 内容标识要求。
- 替换模型/背景时如果宽高比或水面位置改变，请同步调整 `sceneWater`；如果替换 4 帧回退，请保持姿态顺序与 `kerk-fallback` 的帧尺寸。

## Kerk 模型与材质（替换指南）

Kerk 的完整可运行代码就是 `keryx-hero-3d.js`（IIFE，暴露 `window.KeryxKerk3D`）。模型完全程序化，不依赖 glTF/FBX/贴图；低模折纸的几何、调色与翼型都在这一个文件里。

### 现有模型结构

- `buildKerk(THREE, options)` 内分块：`body`（8 站 6 边、比旧版收窄约 16% 的纺锤体）、`head`（低模二十面体 detail 0 + 前脸/后颈收窄 + 小喉/颈/耳斑；比旧版收小约 20%，不再是圆球）、`beak`（4 边细长匕首喙）、`wings`（分层翼：arm + primary-a + primary-b）、`tail`（两片短尖尾）；新增 `energy`（暖黄多面能量芯、头芯、金环节点、浅冰青喉环、喙尖/尾尖；已删除身体/翼缘/喙脊虚线与轨道弧）和每个网格的 `-rim` Fresnel 子网格。`createKerk3D(THREE, canvas, options)` 负责正交相机、统一冷青/暖桃光照、世界根节点、姿态、喙尖锚点与代码微光粒子（不再绘制轨道弧）。
- `KERK_PALETTE` / `kerkPalette()` 是模型调色板；当前对齐像素小像：亮青 `#1CF9FD`、青 `#0195BB`、深青 `#003F50`、明黄 `#FFD525`、深金 `#D89A00`、浅冰青 `#E8FEFF`、黑眼 `#020609`、代码/节点金 `#FFD525`。主体/头部/翼使用带顶点色的半透明玉质 `MeshPhysicalMaterial`（`opacity` 约 `0.68/0.71`，`clearcoat` 清漆，`flatShading`，`depthWrite:false`）；喙用独立的明黄/金色 `beakMat`，眼睛/高光为独立材质。没有黏土/3D 打印纹理。
- 玉质与全息层：`jadeBodyMat/jadeWingMat` 是半透明青瓷外壳；`rimBodyMat/rimWingMat/rimBeakMat` 是加法 Fresnel 边缘壳（含极细扫描线）；胸口 `warmCore` + `warmCoreLight` 透出暖黄能量芯；`headCore`、`throatRing`、`billTipGlow`、`tailTipGlow` 与节点提供精细发光；`glowTex` 光晕贴图用于节点 Sprite 与 3D 光点。
- 场景灯光：冷青半球光 + 暖主光 + 青色轮廓光 + 冷竹影补光 + 桃粉/潭水暖反光；主体胸口有暖色内部点光；没有改变场景背景的 2D 光照。
- 2D Bloom：`keryx-hero.js` 的 `_drawFx()` 在桌面端把 3D 鸟画布以 `lighter` + `blur(5px)` 叠加（`bloom:true`、`preserveDrawingBuffer`），低端/窄屏自动关闭；它只读取鸟画布，不覆盖背景/UI。
- 代码光点：`createKerk3D()` 内只有 20 个金青代码光点（`lowPower` 时 8 个）；不再绘制任何轨道/虚线。光点跟随机位/鸟位，避免机器人卫星感。
- 姿态常数在 `keryx-hero.js`：`K_HOVER.wingOpen=0.68` 展开、`K_HOVER.pitch=-0.35`（约 20° 微仰）、默认 home `(0.70W,0.27H)`；`K_PRE_DIVE.wingOpen=0.06`、`K_DIVE.wingOpen=0.02` 收拢；`CATCH_RISE` 使用约 `0.60`。捕鱼时喙相对头部 `K_PRE_DIVE.beakPitch=0.22`、`K_DIVE.beakPitch=0.40`，回程叼鱼 `K_CATCH.beakPitch=0.18`。`SPRINGS.wing` 默认 `42/14`，`head` 120/22、`body` 65/16、`tail` 22/9，使指针阻尼满足头先/身随/翼尾延迟。
- 头部/喙部锚点在 `keryx-hero.js` 的 `KERK_LOCAL`：`head`、`beak`、`tip`；`width/height` 约 `46.5/30.4`。纯 JS 的 `kBeakOffset()`、`kSolveRootForBeak()` 与 2.5D 回退使用这套锚点。**换模型时如果头部/喙尖位置变化，必须同步这些值**，否则双击落点、喙尖对齐和 2.5D 鱼锚点会偏。
- 回退图是同一运行时预渲染的 4 帧：`0 hover（展开） / 1 pre-dive / 2 dive / 3 catch`；`assets/kerk-fallback.webp`，4096×1024，每帧 1024×1024；帧内保留玉质壳、暖黄芯、明黄长喙和代码光点。主代码 `K_HOVER.pitch` 为 -0.35，2.5D 回退在帧上再施加约 15° 微仰（回退倾斜上限 clamp 0.26）和细微偏航，使 2.5D 与 3D 保持同向；回退帧的 pre/dive/catch 喙角度分别为 0.22/0.40/0.18。
- 翼尖品牌位：两片主飞羽是镜像的独立几何，保留给 `< >` 品牌翼尖使用；主 Hero 默认 `wingOpen=0.68` 是自然悬停，需要更强的品牌符号时可在 `K_HOVER` 或生成器里提高 `wingOpen`，并把两片主飞羽的 `fan`/tips 再向内收一点。

### 修改几何与颜色

1. 直接编辑 `keryx-hero-3d.js` 的 `buildKerk`：改 body stations、head patches、beak stations、`wingLayers`（spine/widths/颜色/fan/tuck）、tail。
2. 调色改 `KERK_PALETTE`（以及 `kerkPalette()` 对页面 CSS 变量的映射）；主体青/亮青、胸腹与喙明黄、浅冰青喉斑、黑眼；材质改 `jadeBodyMat`/`jadeWingMat` 的 `opacity`、`roughness`、`clearcoat`、`emissive`，喙改 `beakMat`；不要引入紫/粉/洋红/霓虹绿。
3. 翼折叠方式：`setWingOpen(v)` 同时旋转翼根、按 `fan` 扇开主飞羽、按 `tuck` 在收拢时把主飞羽缩到主翼后；新增翼层时在 `wingLayers` 加一项即可（会同时用于 3D 与回退）。
4. 光效层改 `rim*Mat`（Fresnel 强度/颜色）、`coreMat/coreHotMat`（暖黄芯）、`throatRing`（浅冰青喉环）、`billTipGlow/tailTipGlow` 与 `particleCount`（光点）；`lowPower` 只会减少光点。
5. 改完先重跑 `node tools/build.mjs`，再重新生成回退图并肉眼确认。

### 封面入口与图标导向

生产封面是 `app/static/cover.html`（由 `node tools/build.mjs` 生成，部署后占据 `/`）：

- 顶部 **K 印章** → `/workspace/#generate`（Keryx 工作台）
- 顶部 **像素 Kerk 鸟** → `<https://github.com/qingqiu-cmd/Keryx>`（GitHub 仓库，新标签）
- `Enter Keryx` → `/workspace/#generate`
- `View Docs` → `/api/docs`

同一份构建会生成：

- `../app/static/cover.html`：应用根路径交互封面（内联素材，相对链接）
- `keryx-hero-demo.html` / `index.html`：本地预览，`links` 配置覆盖为 `http://127.0.0.1:8000/workspace/#generate` 和 `/api/docs`

最终若域名/路径变化，两种改法：

1. 改 `hero-markup.html` 的 `href` 后运行 `node tools/build.mjs`；或
2. 在宿主页加载组件前设置：
   ```js
   window.KERYX_HERO_CONFIG = {
     links: { enter: 'https://keryx.internal/workspace/#generate', docs: 'https://keryx.internal/api/docs' }
   };
   ```
   `data-keryx-cta` 和 `data-keryx-link`（顶部 K 印章）会同时被覆盖；GitHub 鸟是独立外链，不跟随 `links`。

工作台内的代码级 hash 路由仍可写成 `#generate` / `#workspace`；封面入口统一使用 `/workspace/#generate`。右上角 Pause / Replay 是动画控制，不是导航按钮。

### 重新生成 2.5D 回退

打开 `tools/kerk-fallback-generator.html`（静态服务器，例如 `python3 -m http.server 8080` 后访问 `/keryx-hero/tools/kerk-fallback-generator.html`），点击 **Generate sheet**，下载并替换 `assets/kerk-fallback.webp`。页面使用相同的 `keryx-hero-3d.js` 和相同姿态（hover 0.68 / pre 0.06 / dive 0.02 / catch 0.60；喙 pre/dive/catch 0.22/0.40/0.18）；如果改了姿态常数，请同步页面顶部的 `poses`。

### 换成外部 glTF/自研 WebGL 模型

- 保留 `window.KeryxKerk3D.create(THREE, canvas, options)`：主 Hero 只依赖返回对象的 `resize(width,height,dpr)`、`setPose(pose)`、`render()`，并会传入 `palette`、`lowPower`、`preserveDrawingBuffer`（桌面 2D Bloom 需要后者）。现有实现还暴露 `solver/getBeakScreen` 等，但 `keryx-hero.js` 的落点计算走纯 JS 的 `KERK_LOCAL`。
- 把 GLTF 的鸟放到同一个正交相机下；`pose.x/y/scale/yaw/pitch/roll/headYaw/headPitch/headRoll/beakYaw/beakPitch/tail.../wingOpen/cameraYaw/cameraPitch` 需映射到对应骨骼/节点。`wingOpen` 必须保持 0 收拢 / 1 展开的语义，否则俯冲/悬停、回退和 `K_PRE_DIVE`/`K_DIVE` 会错。
- 用 Three 的 `GLTFLoader` 时可继续放在 `keryx-hero-3d.js` 里，但主脚本目前用同步 `script` 加载，建议把模型加载封装为 `create` 内部的异步 ready Promise，或在加载完成前用 2.5D；不要阻塞主 Hero。
- 重新测量喙尖/头部的本地坐标，更新 `KERK_LOCAL.head/beak/tip/width/height`；重新渲染 4 帧回退。
- 若只想换材质而不换几何：改 `KERK_PALETTE`，或 `jadeBodyMat/jadeWingMat` 的半透明玉质参数、`beakMat` 的黄色金属度、`rim*Mat` 的 Fresnel；如需复用主代码的 2D Bloom，渲染器需在 `preserveDrawingBuffer:true` 时保留透明鸟画布。不要加鳞片纹理/写实羽毛贴图。

## 构图与水面

- 画布基准 1920×1080；桌面翠鸟 home 约 `(0.70W, 0.27H)`，基础俯仰约 -20°（微仰），朝右；`KERK_LOCAL` 现在约 `46.5 × 30.4` 本地单位（含展开翼）。代码鱼默认在 `sceneWater.tap`（桌面 `(0.55, 0.68)`、窄屏 `(0.55, 0.55)`）入水；鼠标移动同时驱动鱼目标和指针阻尼（`pointerLook:true`）。
- 悬停默认展开双翼；主翼面与两片主飞羽分层，展开时翼尖/主飞羽构成后掠弧线，收拢时主飞羽缩到主翼后，留下干净刀羽。主翼使用青/深青，主飞羽用亮青高光；胸腹/尾根为明黄，尾尖为亮青。
- 窄屏 home 约 `(0.52W, 0.18H)`；鱼默认在标题上方，避免被 KERYX 标题遮住；窄屏标题和 CTA 放在水面下方；窄屏默认 `lowPower`，关闭 Bloom 并缩减代码光点。
- 鱼、涟漪、水光、代码鱼和倒影全部先经过 `sceneWaterMask` 裁剪；鱼的中心位置也会做水面碰撞，不会进入石岸/石缝。指针在水面内的位置会直接成为鱼的游动目标；离开水面时鱼停在最后的水面位置。
- 双击水面（触屏双击）才会进入 `PRE_DIVE → DIVE_TAP → CATCH_RISE`；鸟离开待机位俯冲到双击点，捕获代码鱼后回到右上角。单击、拖拽、悬停和 CTA 不触发鸟。
- 双击落点产生 1 次金色「叮」脉冲 + 2–3 圈扁青涟漪，最多 3 组；30 秒没有双击行为时，鱼上方出现小号金色 `double-click` 提示。

## 降级与性能

- **WebGL 主路径**：`keryx-hero-3d.js` + Three.js r160 动态 import；透明鸟 Canvas 叠在主 Canvas 上，2D 主 Canvas 负责水面/背景/特效，`fx-canvas` 负责前景及桌面 2D additive Bloom；DPR 上限见配置。
- **2.5D 回退**：`kerk-fallback.webp`（4 帧玉质/能量芯/光点预渲染）+ 2.5D 倾斜；无 WebGL、CDN 失败、`use3D:false` 或减弱动态时自动切换。若回退图也缺失，才退到旧的 5 帧 sprite/程序化鸟。
- **无素材**：旧背景/水波/花瓣/K 印章/代码鱼均有 Canvas 程序化回退；无 Canvas 时显示 CSS 渐隐与文案；无 JS 用 `<noscript>` 和 `@media (scripting: none)`。
- **性能**：主循环 rAF；`dt` 上限 0.25s 并子步进，慢帧不会跳过整段时序；移动端 30fps；WebGL DPR 上限；最多 3 组涟漪；页签隐藏/离开视口时停止；`prefers-reduced-motion` 走静态 2.5D 水面。`lowPower:'auto'` 检测窄屏/≤4 核心/≤4GB 内存，关闭 2D Bloom、3D 只保留 8 个代码光点；`bloom:false` 可手动关闭。
- **无障碍**：Canvas `aria-hidden`；标题/副标/CTA/控制在 DOM；前两个按钮是原生 `<button>`，CTA 是原生 `<a>`；`focus-visible` 青色焦点环；无音频。
- **分层**：背景图始终固定以锁住水面；花瓣/鸟有轻量视差；指针在池面移动驱动鱼，同时以阻尼方式驱动鸟头/身体/翼尾看向指针，不触发预俯冲或水面点击涟漪。
- **鼠标交互**：移动指针 → 代码鱼在 `sceneWaterMask` 真实水面内跟随（带弹簧、朝向、尾迹、投影、水光），鸟头/身/翼尾阻尼看向指针；单击无效；双击水面 → 翠鸟俯冲捕鱼；30 秒无双击 → 鱼旁 `double-click` 金色提示。
- **触屏**：双击触屏水面同样触发捕获；单点无效。

## demo 专用参数

| 参数 | 示例 | 作用 |
| --- | --- | --- |
| `fallback=1` | `index.html?fallback=1` | 清空全部素材路径，预览纯程序化回退（新背景也不加载）。 |
| `render=2d` | `index.html?render=2d` | 保留新背景与 4 帧预渲染，强制不用 WebGL。 |
| `tap=1` | `index.html?tap=1` | 页面 ready 后调用一次 `triggerWaterTap()`。 |
| `autoplay=0` | `index.html?autoplay=0` | 以定格开始，显示 Play / Replay。 |
| `loop=0` | `index.html?loop=0` | 只自动播放一次。 |
| `idle=1200` | `index.html?idle=1200` | 仅在 `autoDive: true` 时生效；默认可忽略。 |
| `motion=static` | `index.html?motion=static` | 强制静态模式（等价 `reducedMotion: 'static'`）。 |

## 构建

```bash
cd keryx-hero
node tools/build.mjs
```

重新生成 `keryx-hero-demo.html`（单文件）和 `index.html`（拆分演示）。会内联 CSS、JS、字体、图片；修改 CSS/JS/3D 模块/素材后请重跑。

## 已验证

Chromium headless / CDP 中验证过：

- 1920×1080、390×844 构图；新 16:9 背景、右向微仰 20° 翠鸟、标题与鸟的负空间（桌面 home 0.70W/0.27H）。
- 鼠标移动：代码鱼在整片石潭水面内跟随；指针通过弹簧驱动头（120/22）先转、身体（65/16）跟随、翼尾延迟，状态保持 `IDLE_HOVER`；单击无效；双击水面进入 DIVE_TAP / CATCH_RISE；落点/鱼/涟漪都在 `sceneWaterMask` 内；CTA/自动循环不再触发鸟。
- 30 秒无双击提示：调短 `hintDelay` 验证 `double-click` 金色小提示在鱼旁出现，双击后重置。
- 新翼型/尾型：悬停默认展开分层翼，俯冲主飞羽缩到主翼后形成干净刀羽；尾根/胸腹明黄、尾尖亮青、短尖尾、脚隐藏。
- 玉质/全息光效：半透明玉质外壳、暖黄多面能量芯、明黄长喙、浅冰青喉环、Fresnel 边缘与代码光点（无轨道虚线/翼缘虚线）；桌面 Bloom 克制裁切，`lowPower:true`/窄屏关闭 Bloom 并减粒子。
- `idleLook`：周期内身体与头部左右查看（约 8°/20° 级别）并带尾/翼延迟；关闭配置后回到静止悬停。
- 待机唱歌：空闲约 2.6s 后喙尖出现金色/青色像素音符，每约 5.6s 一组；移动指针或双击即清除。
- 捕鱼喙动作：双击后 pre/dive/catch 的喙角度依次为 0.22/0.40/0.18，3D 与 2.5D 回退锚点一致。
- 回退生成器：`tools/kerk-fallback-generator.html` 用同一 3D 运行时重新生成 4 帧；3D 与 2.5D 均为展开翼悬停/收翼俯冲。
- 2.5D 回退：`?render=2d` 保留新背景，俯冲/触水帧与代码鱼回退锚点正常。
- `prefers-reduced-motion` / `motion=static`：静态水面、静态 2.5D 鸟、无自动俯冲。
- 无素材 `?fallback=1`、无 Three.js 回退、`autoplay=0`、`loop=0`、`tap=1`。
- 可点击/键盘控件、Tab 聚焦、焦点可见；单文件在本地打开、无外部图片请求。

## 说明

- 生产封面占据 `/`，工作台在 `/workspace`；K 印章进入工作台，像素 Kerk 鸟进入 GitHub 仓库，`Enter Keryx` 也进入工作台，`View Docs` 进入 `/api/docs`。本地预览构建用 `links` 覆盖到 `http://127.0.0.1:8000/workspace/#generate`；按钮文案在 `hero-markup.html`。
- 中文没有进入视觉；英文 Slogan 为 `The herald of executable thought.`。
- K 印章是这份稿子的程序化品牌符号；有正式 Logo 后替换 `k-mark.svg`（大）和 `hero-markup.html`（小）。
- 字体 Cormorant Garamond，SIL OFL 1.1；许可见 `assets/fonts/OFL.txt`。
- 这份 Hero 是暗色主题，未适配浅色主题。
- 新背景 `keryx-night-pond.webp` 由本次需求提供，已转为 WebP 并去角标；请在发布前确认其授权与 AI 生成内容标识要求。
