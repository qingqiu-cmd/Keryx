# Keryx

![Keryx repository cover](docs/social-preview.png)

> **Keryx** · The herald of executable thought.
> 接入真实项目现场、调用真实工具链、给出可验证证据的项目级诊断与代码助手。

Keryx 现在的第一垂直领域是 **Vivado 工程诊断**：读取真实 `.xpr`、`vivado.log`、
Verilog/SystemVerilog 和 XDC，能调用的地方调用真实 Vivado XSim（`xvlog`/`xelab`），
把“根因、级联、噪声、源码位置、工具输出”放在同一份报告里。

它仍然保留完整的代码生成/审查/测试/文档/CLI/IDE 工作流，但项目定位已经从
“通用 AI 代码工具”转向“项目现场证据驱动的工程助手”。大模型是可选的解释层，
不是唯一能力来源。

界面采用 GitHub 风格：细边框卡片、绿色主按钮、issue 标签和问题式报告；保留左侧工具面板、中央工作区、右侧属性面板、底部状态栏；助手欢迎页提供 2×2 快捷操作卡片和胶囊输入区，默认深色，可切换浅色。

Keryx 是一个面向课程设计和作品展示的完整工程：它不只是调用一次模型 API，
而是把**需求解析、规范检索、代码生成、静态检查、自动修复、单文件审查、
多文件项目检查、测试生成、API 文档、错误诊断、CLI 和 IDE 集成**串成了一条
可执行的闭环。

**主入口是 VS Code 原生助手**：内联补全、Hover/CodeLens 光标上下文、可折叠的分栏上下文面板；网页工作台保留为辅助管理界面。

项目默认**不需要 API Key** 也能启动和演示；配置任意 OpenAI 兼容服务或 Anthropic Claude 后，
即可处理开放式的自然语言需求。

## 封面与入口

- 网上入口 / 交互式封面：`/`（`app/static/cover.html`，`Keryx` 项目落地页）
- 工作台：`/workspace`（保留 `#generate`、`#workspace` 等 hash 路由；VS Code 旧链接 `/?workspace=<session>#workspace` 继续可用）
- API 文档：`/api/docs`
- GitHub 仓库：<https://github.com/qingqiu-cmd/Keryx>

封面顶部两个图标已经可点击：**K 印章进入 Keryx 工作台**，**像素 Kerk 鸟进入 GitHub 仓库**。下方 `Enter Keryx` 同样进入工作台，`View Docs` 进入 API 文档。封面在根路径提供 `title`、`description`、Open Graph、Twitter Card 和 SoftwareApplication JSON-LD；工作台本身标记为 `noindex, follow`，避免抢封面搜索入口。

封面/预览素材约定：

| 用途 | 文件 |
| --- | --- |
| 交互封面整页截图（1920×1080，可用于 README/展示） | `docs/cover.png` |
| 网页 Open Graph / Twitter 1200×630 图 | `docs/cover-og.png`（封面 HTML 中引用 GitHub raw 地址） |
| GitHub 社交预览 1280×640 | `docs/social-preview.png`（GitHub 仓库 Settings → Social preview 手动上传） |
| 旧 Keryx 品牌横幅 | `docs/brand-banner.png` |

本地 `127.0.0.1` 不会被搜索引擎索引；发布到公开域名后，以上目录结构与 meta 才会发生搜索收录作用。封面根路径提供 `/robots.txt`（允许封面和 API 文档，禁止工作台/API）与动态 `/sitemap.xml`；发布后把 sitemap 提交到 Google/Bing Search Console，并确认公开域名可访问 `https://<domain>/static/cover-og.png` 与 `https://<domain>/`。GitHub 仓库的社交预览需在仓库 Settings → Social preview 手动上传 `docs/social-preview.png`（文件更新不会自动改 GitHub 设置）。

## 2.12.5 后端更新

- 任务级模型路由支持**显式失败回退链**：`fallback` / `fallbacks`，最多两层；主路由超时、网络错误、401/403、429、5xx、空响应、非 JSON、JSON 解析失败或结构校验失败时，按顺序回退；
- 取消请求与内容策略拒绝**不会**自动切换模型；本地模型路由在没有 `allow_remote_fallback: true` 时，不会把代码静默发给云端；
- 回退可见：`meta.attempts`、`meta.fallback_used`、`meta.provider_id` 记录实际 provider、model 与每次尝试，warnings 说明失败原因与回退目标；`/api/health` 的 `routes` 显示主路由和回退配置；
- 所有专业模型与回退模型继续使用同一个 `system_base()` 文风提示词；新增遍历全部 prompt builder 与“模型调用必须经过统一网关”的测试；
- 新增 review 10 个已知缺陷样例的 A/B 脚本 `scripts/review_ab.py`，指标包括缺陷命中、JSON 稳定性、延迟、token/费用与回退率；已用 `deepseek-v4-pro` 对比默认 `deepseek-chat` 实测：A 臂 9/10 命中、平均 40.0 s、估算 0.471 元，B 臂 10/10、3.46 s、0.037 元，因此本轮不扩展专业路由；
- 已拉取并核验本地 `qwen2.5-coder:7b`（Apache-2.0）：300 秒超时下 10 个样例全部命中 10/10、LLM 新增命中 9/10、JSON 10/10，但平均 123.9 秒、p95 184.1 秒；默认 60 秒时 2/2 超时回退，因此**保留 DeepSeek 默认**；纯本地模式需 300 秒以上超时；
- 新增 diagnose A/B 脚本 `scripts/diagnose_ab.py` 与 10 个真实错误样例（8 个 club_manager + 2 个 traceback 定位）；diagnose 已接入结构校验回退与 `meta.attempts`；真实 A/B 中 `deepseek-v4-pro` 因 2400 `max_tokens` 下空响应/非法 JSON 全部回退，默认 `deepseek-chat` 根因 10/10，保留默认；
- OpenRouter `qwen/qwen3-coder-next` 已完成 review A/B：与默认 DeepSeek 均 10/10 命中、JSON 10/10、无回退，但 Qwen 平均 13.0 秒 vs 4.7 秒、估算 0.0496 元 vs 0.0357 元；10 个样例饱和，没有质量优势，保留 DeepSeek 默认，不扩展到 tests；
- B6/B7：接入 `tsc`/`g++`/`javac`/`mypy` 可选类型与编译诊断（不执行用户代码）；调用图增加 `same_file`/`imported`/`same_language`/`name_only` 置信度与歧义标记；
- B8：`keryx run-tests` 可在本地临时目录、`unshare` 网络隔离和显式确认后运行生成的 Python/Java/JavaScript/C++ 测试；服务端不执行用户代码；
- B9 已完成：补丁缓存跨进程持久化、`/api/metrics/llm` 长期指标、预算/限流、FIM keep-alive/预热、`/api/ask/stream`、`/api/completion/stream`，以及 VS Code 侧栏 ask 与流式补全的渲染/取消；原生内联补全 API 不支持流式 ghost text，流式补全在侧栏提供；
- B10 已完成：索引总字符 4M 上限、LLM/FIM 流式响应上限、embedding 候选上限、SQLite 线程/进程并发压测、10 万条长期指标查询压测，以及 300 文件大工作区压测；结果在 `benchmarks/b10_stress/`；
- B11 已完成：可选 API Token（VS Code SecretStorage、Web sessionStorage）、HTTP 层限流、审计日志表/接口、CORS 收紧；默认认证关闭，LLM Key 可写入 Web 工作台的本机 DPAPI 凭据库，或继续放在后端 `.env`；
- B12 已完成：全部提示词数据标签转义、系统规则加固、环境密钥脱敏、模型输出不执行/不覆盖元信息、工作区路径约束，以及 Webview/Web 工作台输出 XSS 与远程 Markdown 内容防护；
- 结构化位置输出：诊断的错误路径、原因、修改方法，以及 Review/Explain/Tests/Docs 结果附带文件路径和函数起始行；助手与 Web 工作台都显示位置标签，中文/英文切换时标签同步翻译；助手浅色主题的代码/证据内嵌区改为浅底；
- 多文件修复示例：`example.files` 按文件拆分 before/after，助手和 Web 工作台按文件显示边界；
- 工作台入口：VS Code 的“在编辑器标签打开工作台”等入口打开 `/workspace`，根路径保留网页封面；IDE 旧深链（`workspace`/`sidebar`/`vivado`）由后端兼容到工作台；
- 工作区载入：打开完整工作台时自动载入当前 VS Code 工作区（`keryx.workspaceAutoLoad` 默认开启，最多 80 文件、只跑本地静态检查）；工作台顶部可“选择工作区”，项目检查页可“选择 VS Code 工作区”或“载入当前工作区”；浏览器独立页面仍用本地文件夹选择；
- 统一主题：助手侧栏/大助手、完整工作台、光标上下文共享 `keryx.uiTheme`（auto/dark/light）；任一处切换主题会同步到全部 Keryx 面板；
- 统一语言：`keryx.uiLanguage` 统一控制所有 Keryx 面板；任一处切换中英文会同步助手、完整工作台和光标上下文；项目检查会话缓存规范文本，切换语言后重新读取并本地化静态问题说明；
- 当前工作区标识：工作台顶部和项目检查页显示当前实际载入的工作区名/文件夹名/文件名和文件数，清空后回到“未载入工作区”；项目检查路径按所选工作区根计算，支持重叠 workspace folder；
- C 组 Vivado 基础功能：单文件真实 xvlog 诊断、工具错误到文件/行/列/错误码的可点击归因、严格结构门禁、模块层级与数据通路结构、离线 .drawio（两个视图）生成/下载；真实 CPU 工程通过 xvlog + xelab；详见 [更新说明-2.12.5](docs/更新说明-2.12.5.md)；
- 侧栏结果定位：CodeLens/生成结果到达后跳到最新结果开头，流式输出仍跟随底部；
- Explain 提示音：侧栏解释结果到达时播放本地合成的 G5→C6 双音，不使用外部音频资源；
- 修复 CodeLens 点击后助手侧栏未就绪的静默等待：3.5 秒回退编辑器助手、5 秒输出/警告提示；源码已编译，扩展已刷新安装；
- 详见 [更新说明-2.12.5](docs/更新说明-2.12.5.md)。

## 1.8.17 更新

- 助手正式切换为 **浅色 / 黑色极简 + 孔雀青蓝**：去掉光晕、玻璃、雨滴、渐变装饰和整物体图标；
- 保留 2×2 命令板、原四个功能标签、320px 紧凑可见性，以及主题/语言宿主同步；
- 签名页按钮文案修正为 **VIEW DOCS**，实际打开 `/api/docs` 的 Swagger UI；
- Swagger UI 改为本地资源，签名页与工作台启用跨标签页主题/语言同步；
- 详见 [更新说明-1.8.17](docs/更新说明-1.8.17.md)。

## 1.8.16 更新

- 助手欢迎页改为 Keryx Signal 视觉：2×2 快捷操作、整物体图标和更安静的表层；当前已移除细线网格，图一/图二最终风格待讨论；
- 窄窗口/缩放后的 320px 视口仍能一次看到四个快捷入口，保留原有四个功能标签；
- 助手输入框、消息卡片和深浅主题沿用统一 token；
- Hairline 签名页已替换正式 cover：左侧 slogan/三入口，右侧三组可交互图形；旧版保留 cover-legacy；
- 另提供助手 A 极简浅色、B 极简黑色两套青蓝预览：`/static/previews/assistant-styles.html`；
- 详见 [更新说明-1.8.16](docs/更新说明-1.8.16.md)。

## 1.8.15 更新

- Vivado 上下文只在 Verilog/SystemVerilog 或 prompt 提到工程/模块/端口/信号等硬件概念时注入，普通 Python 生成不再自动携带 `.xpr`；
- 工作区打开后后台预热 Vivado 上下文；新设置 `keryx.vivadoContextWarmOnStartup`；
- 后端按文件签名缓存工程分析/候选索引，每个 query 独立重排；生成上下文限制 2500 字符，审查 4000 字符；
- 生成/审查的 `meta.context` 单独给出工程上下文耗时、缓存命中、分析/重排耗时和字符数；Web 增加上下文徽章；
- 工作区索引进度通知，不随每次生成重新加载；
- 详见 [更新说明-1.8.15](docs/更新说明-1.8.15.md)。

## 1.8.14 更新

- 项目检查不内置运行测试按钮：Keryx 只做检查与诊断，项目测试请直接使用项目原有命令（`npm test` / `pytest` / Maven/Gradle 等）；
- 助手头部与网页侧栏新增 **文A** 语言切换，覆盖界面、助手、诊断和扩展；后端回答通过 `X-Keryx-UI-Language` 切换中英文；
- 错误诊断中的涉及文件、修复顺序、关键修改和修改后验证做了高亮/放大强化；
- 详见 [更新说明-1.8.14](docs/更新说明-1.8.14.md)。

## 光标上下文（VS Code 原生）

在 VS Code 里，把光标悬停到函数、方法、类、接口、变量或参数名上，Keryx 会用本地
tree-sitter 定位当前节点，返回函数签名、类型、文档、调用方/被调用方数量，并给出
“打开完整上下文”的命令链接。悬停只走确定性分析，不调用大模型。

![Keryx 光标上下文面板](docs/screenshots/cursor-context.png)

如果当前文件有 VS Code 诊断（Pylance/C/C++ 等），面板会先显示文件错误、标注调用关系“暂不可信”、禁用“生成测试”，并提供“分析当前文件错误”按钮，见 [symbol-errors.png](docs/screenshots/symbol-errors.png)。

完整的上下文面板打开在编辑器右侧（WebviewPanel），不覆盖源代码，内部滚动：

- **当前符号**：签名、类型、文档、代码片段、位置；
- **调用关系**：调用方、被调用方、相关 import 与相关文件；
- **诊断**：当前符号范围与当前行的静态规则、ruff/Node 结果；明确显示实际运行了哪些工具；
- **相关上下文**：来自工作区索引的相邻代码块；
- **AI 解读**：按需生成、异步、可取消，并明确标注为模型生成内容；
- 每个区块可折叠，折叠状态会记忆；“折叠全部”、跟随光标/固定当前符号、在侧边打开、关闭都可操作。

入口：

- Hover：光标停在符号上即可看到紧凑信息，点击链接展开；
- CodeLens（默认关闭）：顶层函数/类/接口/类型上方的 `Keryx 上下文`；可在设置中开启。
- 命令：`Keryx: 打开光标上下文`，默认快捷键 `Ctrl+Alt+K`（macOS `Cmd+Alt+K`）；
- 编辑器右键菜单中的 `Keryx: 打开光标上下文`。

后端接口：

- `POST /api/symbol/insight`：path/content/line/column 定位，返回符号、关系、诊断、上下文、可选 AI 解读；
- `POST /api/symbol/outline`：返回顶层声明，供 CodeLens 使用；
- `POST /api/index` 建立的索引用于调用关系与相关上下文；当前文件内容始终以请求中的未保存文本为准。

设置：`keryx.symbolHover`（默认开启）、`keryx.symbolCodeLens`（默认关闭，防止编辑器跳动）。
AI 解读必须由用户点击生成，避免悬停或光标移动时持续消耗模型调用。

**关于“编辑时页面上下跳动”**：`keryx.symbolCodeLens` 默认关闭。CodeLens 会在每个顶层声明上方插入额外行，且异步刷新时会先消失再出现，容易造成正在编辑的代码整体上下移动。Hover 和右侧上下文面板不占用编辑器布局，保留为默认入口；需要 CodeLens 时可在设置里显式开启。

API 边界（已核对本机 VS Code 1.151.1 / @types/vscode 1.150.0，并在真实扩展宿主中执行
`executeHoverProvider`、`executeCodeLensProvider` 与 `keryx.openSymbolInsight` 验证）：

- 原生 Hover 只能返回 Markdown/MarkdownString，不能承载任意 Webview；当前版本的 Markdown 安全白名单允许
  `<details>/<summary>`，但 `open` 属性会被剥离、不能带脚本、也没有可靠的悬停内折叠状态记忆；
- 当前的悬停补丁还没有包含 “details 展开后自动重新测量宽度/高度” 的改动，因此不把富交互折叠放在 Hover 里；
- 真正的折叠面板、按钮和本地持久化放在 WebviewPanel；Hover 只承担即时、低干扰的签名/文档/调用摘要；
- Peek 的公开 API 是定位/导航，不提供任意富文本预览，所以本版没有做伪造的 Peek 面板。

## 补全与测试生成可靠性（P0）

这一轮先修复的是**产品逻辑问题**，而不是把模型波动当成测试噪声：

- **保留原始文本**：`RequestBase` 曾对所有字符串做全局 `strip`，导致 FIM 的 `prefix` 尾随空格/缩进、`suffix` 换行被删掉，也会让符号上下文的行号偏移。现在 `code`、`content`、`prefix`、`suffix`、`error`、`context` 原样保留，只清洗路径/语言等元数据；新增 11 个 schema 回归。
- **FIM 输出清理**：先从 Markdown 代码围栏中提取代码，而不是返回围栏前的解释；检测到“Here is / 以下是 / This function ...”一类说明文字时，拒绝插入并回退到指令模型，补全返回带着明确原因。
- **冷启动与超时**：后端 FIM 默认超时 12 秒（可在 `.env` 调大），VS Code 内联补全默认从 5 秒提高到 15 秒、最大 30 秒；用真实 3B CPU 模型卸载后测得冷启动 **5.54 秒**。健康检查会刷新 FIM 可用性并在 `/api/health` 暴露 `fim.timeout`。
- **多语言 FIM 冒烟稳定化**：Java 样例提供明确的 `Helper.add` 上下文线索，三个语言都增加代码形态/长度校验；连续三轮 JS/Java/C++ `ALL PASS`。
- **测试生成**：prompt 明确要求“类型注解不等于运行时校验”，异常断言必须能指向实现中的 `raise/throw` 或必然触发的运行时操作；任何测试都不得声称已执行/通过，除非真的运行过。验收脚本新增带类型注解的 `multiply` 样例，多轮生成的 5–9 个 pytest 测试全部**实际运行通过**；原有的 `add` 样例 8 个测试也多次实际运行通过。
- **大索引内存**：排查到 embedding ranker 会把大工作区的所有候选一次性送入模型，而且候选/查询缓存没有上限；在 7.6GB 的 WSL 上出现过 6.18GB RSS 的 OOM。现在每批最多 16 个候选，缓存改为 4096 条 LRU；B10 又新增语义候选上限 128、索引总字符 4M、LLM 2M/FIM 200k 流式上限；1440-chunk embedding 压测 RSS 约 1.1GB、首轮检索从约 101 秒降到约 8 秒；详见 `benchmarks/b10_stress/`。
- 测试生成 API 仍只返回测试代码，**不在服务端执行用户代码**；执行证据来自 `scripts/acceptance_smoke.py` 和 pytest 本地运行，不把“生成”写成“通过”。

可复现命令：

```bash
.venv/bin/python scripts/acceptance_smoke.py     # 生成测试并实际运行
.venv/bin/python scripts/multilang_fim_smoke.py  # JS/Java/C++ FIM
.venv/bin/python scripts/fim_cold_start_smoke.py # 会卸载 Ollama 模型，慎用
```

## 错误路径分析（面向基础程序员）

先澄清一个容易混淆的地方：截图里带 `C/C++(141)` 的“存在正文时不允许未命名的原型参数”
来自 VS Code 的 **C/C++ 扩展（ms-vscode.cpptools）** 的编译器/IntelliSense 诊断，不是 Keryx 自己生成的；
Keryx 不替代编译器，也不会把编译错误伪装成自己的规则结果。现在 Keryx 可以直接读取这些 VS Code 诊断，
给出面向初学者的“错误路径 + 可照做的修改方法”：

- 在错误气泡或 Problems 的“快速修复 / 灯泡”中选择 **Keryx：分析错误路径并给出修改方法**；
- 或执行 `Keryx: 分析当前文件的错误`，Keryx 会列出当前文件的 Error/Warning 让你选；
- Keryx 通过 `vscode.languages.getDiagnostics` 收集诊断来源（C/C++、Keryx、其它扩展），把来源、错误码、消息、文件名、行列和代码送给 `POST /api/diagnose`；
- 大文件会只带报错附近的代码窗口，不会默认把几万行全部塞给模型；
- 诊断结果在 Keryx 助手侧边栏以 GitHub 风格显示：**给初学者的提示、错误路径（2–5 步）、最可能原因、编号修改方法、修改前后红绿 diff、修改后验证、接下来检查**。

`/api/diagnose` 的新增字段：

- `error_path`：`{title, detail, evidence}`，解释“编译器/运行时如何理解代码 → 哪一步违反规则 → 证据”；
- `beginner_tip`：一句话点出初学者常见误解；
- `verification`：修改后如何验证；
- 原有的 `likely_causes`、`fixes`、`example`、`checklist`、`focus_line` 保留。

本次还为这个具体错误加了离线规则（`cpp-file-scope-statement`）：即使没有 LLM，也能指出
“C 语言文件顶层不能直接写执行语句；把 `printf` 放进 `main`、补 `#include <stdio.h>`、用 `%d\n` 输出”。

![Keryx 错误路径分析](docs/screenshots/diagnosis.png)

Keryx 仍然**不会自动改用户源文件**；修改方法由用户确认后手动应用。截图中的
`int x = 10;.c` 是一个 C 语言测试文件，修复形态应类似：

```c
#include <stdio.h>

int add(int a, int b) {
    return a + b;
}

int main(void) {
    printf("%d\n", add(1, 2));
    return 0;
}
```

## Vivado 工程诊断（第一垂直领域）

这部分的输入不是“贴一段代码”，而是**真实工程现场**：

```text
.xpr                                → 工程/器件/顶层/文件集
vivado.log                          → ERROR / CRITICAL WARNING / WARNING
rtl/*.v, rtl/*.sv                   → 模块、端口、实例关系
board/*.xdc                         → 引脚、时钟、约束冲突
D:/CPU_Design/.../bitstreams/*.bit  → EGO1 虚拟板产物盘点
```

当前实现能做：

- **工程模型**：解析 `.xpr` 的 `$PPRDIR/$PSRCDIR`、DesignSrcs/Constrs/SimulationSrcs、TopModule、include 目录、define 和头文件；
- **单文件诊断**：只用一个 `.v/.sv` 跑真实 xvlog，工程坏了也能先定位语法、声明、用法和 include 错误；
- **可点击错误**：根因卡先于级联卡，卡片带“修改方法”（改前/改后、步骤、原因、完成后确认）；点击后在网页内打开源码，同时标出错误行、修改行和根因行；
- **日志分流**：把 `Spawn failed` 这类重复错误和上游的 `Vivado 12-13340`
  区分开，再把 `USF-XSim-62`、`Vivado 12-4473` 标成级联；
- **RTL 轻量跨文件检查**：重复模块、未知端口、重复端口连接、未连接输入、缺少顶层、未解析模块候选、缺少 include、端口/参数/位宽补充检查和多驱动；
- **严格结构门禁**：没有真实 xvlog/xelab 验证或存在阻塞错误时，不输出模块/数据通路结构；结构验证通过后显示模块层级、实例关系和数据通路；
- **离线 draw.io**：生成包含“项目模块结构”和“数据通路”两个视图的 `.drawio`，提供下载；不依赖 CDN，不声称本机客户端嵌入效果；
- **XDC 检查**：同一端口多个 PACKAGE_PIN、同一引脚多个端口、IOSTANDARD 冲突、
  未约束顶层端口、`create_clock` 目标不存在；
- **真实工具链证据**：调用 Windows Vivado 的 `xvlog` + `xelab`，在临时目录中编译
  设计源并 elaborate 顶层；结果带 exit code、耗时、原始终端输出和原文错误行；xelab 必须有实际执行证据，否则不会把结果当成通过；
- **方法学与时序**：只读打开工程、使用已有 `synth run`，真实运行
  `report_methodology` 与 `check_timing`，把规则/检查类型计数和 I/O 缺失原因展示出来；
- **EGO1 确认式打包**：用户明确选择 `.bit`、`.hex`，可选 `.hwh/.xsa`，勾选确认后生成带
  manifest 和 SHA256 的 ZIP；工具不替用户猜 bit/hex，也不自动烧录；
- **Vivado 内菜单**：通过 `Vivado_init.tcl` + `create_gui_custom_command` 注册
  `Tools > Custom Commands` 菜单，可在 Vivado 内直接打开当前工程报告或代码生成页；
- **API / CLI / Web / VS Code / Vivado 入口**：共享同一套后端证据模型。

本机实测（真实 CPU 工程 `FiveStagedPipilineCPU_20261217_seg`）：

```text
Vivado 2024.2
器件 xc7a35tcsg324-1
顶层 fpga_top
13 个设计源、24 个仿真、1 个 XDC
日志 21 个 ERROR：根因 [Vivado 12-13340] XSim 找不到 GCC ×13
级联：[Common 17-180] ×13、[USF-XSim-62] ×4、[Vivado 12-4473] ×4
噪声：filemgmt 56-199 ×228
真实 xvlog/xelab：passed（exit=0），xelab 实际执行
结构门禁：verified；17 个模块、16 条实例关系、25 个数据通路节点、74 条连接
.drawio：项目模块结构 + 数据通路；离线文件生成在 data/vivado_diagrams/
report_methodology：Checks found 0，违规规则 0 类
check_timing：no_input_delay=9，no_output_delay=38（共 47 项 MEDIUM，已由 false_path 标记）
RTL：17 个模块、16 条实例关系，未发现端口连接问题
XDC：50 条引脚约束、1 条时钟约束，未发现约束冲突
EGO1 标准模式：.bit + .hex 已齐备；确认式打包：standard，约 117 KB
```

这个例子体现了产品的价值：**日志里最后一条错误不是根因，模型是否聪明也不是关键；
关键是能把证据链串起来，并让真实工具输出可复现的结论。** 报告采用 GitHub issue 式卡片：摘要、检查结果、问题说明和证据；修复步骤按 Stripe Docs 的结构分成“开始之前 / 解决步骤 / 完成后”。原始日志和规则 ID 折叠在“高级”里。

### 使用

网页：打开 `Vivado 工程` 视图，选择扫描到的工程或填 `.xpr` 路径。勾选
“编译检查（xvlog / xelab）”可以得到真实编译/elaborate 证据，并解锁结构门禁。
结构通过后会出现“下载 .drawio”；阻断时会显示门禁原因和阻塞错误，点击错误卡片可查看源码。
左侧“单文件诊断”折叠区可以独立诊断一个 `.v/.sv` 文件，不要求整个工程先通过。

```bash
keryx vivado D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr --run-tool
keryx vivado ... --run-reports
keryx vivado ... --run-tool --run-reports --json
keryx vivado-file D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/rtl/alu.v \
  --xpr D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr

# 显式确认后才打包；bit/hex 不自动选择
keryx vivado-bundle D:/CPU_Design/.../pipeline_cpu.xpr \
  --bit D:/CPU_Design/.../bitstreams/fpga_top_main_seg.bit \
  --hex D:/CPU_Design/.../program/program.hex --confirm
```

VS Code：在资源管理器中右键 `.xpr` → `Keryx: 检查当前 Vivado 工程`，扩展会打开
网页并自动运行编译检查；`Keryx: 运行 Vivado 规则与时序检查` 会再加规则和时序检查。

Vivado 内：已通过 `Vivado_init.tcl` 注册 `Tools > Custom Commands` 菜单，
可以 `Check current project`、`Run methodology and timing checks`、`Generate code` 和 `Open Keryx`。
具体安装、卸载和路径见 [`ide/vivado/README.md`](ide/vivado/README.md)。

![Vivado 项目结构与 draw.io](docs/screenshots/vivado-structure.png)

真实 CPU 工程生成的两视图示例：[docs/examples/vivado/pipeline_cpu-structure.drawio](docs/examples/vivado/pipeline_cpu-structure.drawio)。真实工具版本、退出码和原始输出记录：[docs/examples/vivado/real-tool-evidence-2026-12-26.txt](docs/examples/vivado/real-tool-evidence-2026-12-26.txt)。

环境变量见 `.env.example` 的 `KERYX_VIVADO_*`。Vivado 安装路径、允许扫描的工程目录、
Windows 命令解释器和超时都可以配置。

## 30 秒启动

要求：Python 3.10+。离线演示不需要 Node、Java、C++ 工具链，也不需要联网。

**推荐直接启动**（会自动创建虚拟环境并安装依赖）：

```bash
# Linux / WSL / macOS
./start.sh

# Windows
start.bat
```

也可以手动启动：

```bash
# Linux / WSL 默认只有 python3，没有 python 命令
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -e .
python -m uvicorn app.main:app --reload --port 8000
```

> 如果 `python3 -m venv` 报缺少 `ensurepip`，说明 Ubuntu/WSL 没装
> `python3-venv`。可以 `sudo apt install python3-venv`，或使用已安装的 `uv`：
> `uv venv && source .venv/bin/activate && uv pip install -r requirements.txt -e .`。
> 项目启动脚本会优先使用 `uv`，没有 `uv` 才回退到 `python3 -m venv`。

打开 <http://127.0.0.1:8000> 进入封面；点击 **Enter Keryx** 或直接打开 <http://127.0.0.1:8000/workspace> 进入工作台。API 文档在 <http://127.0.0.1:8000/api/docs>。

工作台首次进入默认是 **Vivado 工程视图**；没有模型 Key 时会显示离线提示，但 Vivado 的
工程/日志/RTL/XDC 检查和真实 `xvlog/xelab` 不依赖大模型。代码生成侧仍是离线演示模式：
内置 6 个任务 × 4 种语言的可运行示例。开放需求请按下面的“接入模型”配置。

## 接入大模型

```bash
cp .env.example .env
```

编辑 `.env`：

```dotenv
KERYX_PROVIDER=auto
KERYX_LLM_BASE_URL=https://api.deepseek.com/v1
KERYX_LLM_MODEL=deepseek-chat
KERYX_LLM_API_KEY=sk-your-key-here
```

重启服务。Base URL 可以换成 OpenAI、DeepSeek、OpenRouter、通义、Anthropic、
本地 vLLM 或 Ollama 等。现在支持**按任务切换平台**和**多把平台 Key 隔离使用**：

```dotenv
KERYX_OPENROUTER_API_KEY=...
KERYX_ANTHROPIC_API_KEY=...
KERYX_LLM_ROUTES='{
  "review": {"provider": "openrouter", "model": "openrouter/free"},
  "diagnose": {"provider": "anthropic", "model": "claude-sonnet-4-5"}
}'
```

- OpenRouter 可用一把 Key 调多家模型，并且当前从 WSL 可直接访问；`openrouter/free`
  只是免费模型路由器，**不是某个满血模型**；
- 要固定官方/全精度端点，在任务路由里加 OpenRouter 的 `extra_body.provider`
  （例如 `only:["anthropic"]`、`allow_fallbacks:false`），Keryx 会把约束传给 OpenRouter；
- 直连 OpenAI/Anthropic/Gemini 等可能需要 VPN；可在 `.env` 设置
  `KERYX_LLM_PROXY=http://<Windows主机>:<端口>`（HTTP 代理），本地 Ollama 会自动绕过；
- 不同 provider 的 Key 不会串用；默认 Key 只会复用到同一主机；
- 当前环境没有运行中的 VPN 本地代理；VPN 账号/付费和 API Key 需要用户自行提供；
  Keryx 不会自动开户、购买额度或粘贴密钥到日志。

完整 16 个平台预设、Key 环境变量、Anthropic Messages 协议、代理和付费边界见
[`docs/模型接入.md`](docs/模型接入.md)。模型不存在、Key 过期或网络失败时，系统会
自动回退到离线引擎，并在 `meta.warnings` 里明确说明，不会静默降级。

> `.env` 已加入 `.gitignore`。不要把真实 Key 粘贴到提示词、截图或提交记录里。

### 在页面里配置模型 Key

Web 工作台、VS Code 内嵌工作台都提供 **模型与凭据** 目录项（侧栏“本机”或右侧“模型连接 → 管理模型”）：

- 显式选择提供商（DeepSeek、OpenAI、Anthropic、OpenRouter、Gemini 等 16 个预设）；可修改模型和 Base URL；
- API Key 是写一次的密码输入框；保存后只显示 `sk-••••••••1234` 这样的掩码；
- 密钥使用 Windows DPAPI 按当前用户加密保存在 `data/provider_credentials.dpapi`，不写入浏览器存储、SQLite 或 `.env`；
- 点击“测试连接”会发起一次最小模型请求；旧密钥或环境变量 Key 仍可在页面中测试；
- “删除本机配置”只删除页面保存的配置，不会修改 `.env`；删除当前提供商后回退环境变量；
- 当前提供商在服务启动时自动恢复；原 `.env` 配置继续作为没有页面配置时的来源。

Windows/WSL 可以直接使用；没有 Windows DPAPI 的环境请继续在 `.env` 配置，页面会禁用 Key 输入。这里保存的是模型提供商 Key，不是访问 Keryx 的 API Token。

## keryx CLI

`start.sh`（Linux/WSL/macOS）或 `start.bat`（Windows）会安装项目并提供 `keryx` 命令。手动安装后：

```bash
source .venv/bin/activate

keryx --version
keryx status
keryx generate "用 Python 实现二分查找" -o solution.py --explain
keryx review solution.py --fail-on high
keryx tests solution.py -o test_solution.py
keryx docs solution.py -o API.md
keryx explain solution.py
keryx diagnose "NameError: name 'total' is not defined" --code solution.py
keryx complete solution.py
keryx vivado D:/CPU_Design/project/vivado_project/project.xpr --run-tool
keryx serve              # 启动网页工作台，等价于 uvicorn app.main:app
```

- `generate` 默认把代码输出到 stdout；`-o` 写入文件；`--json` 输出完整信封；
- 除 `serve` 外的命令直接调用服务层，**不需要先启动网页服务**；
- 省略输入文件时从 stdin 读取，适合管道和 CI；
- `review --fail-on high` 会在发现 high/critical 时返回退出码 2；
- 不带子命令运行 `keryx` 会显示帮助。

## 从 VS Code 检查多个文件

在 VS Code 扩展中运行 `Keryx: 检查多个文件（跨文件）`。扩展支持三种范围：

1. 选择文件（可多选）；
2. 当前打开的文件；
3. 整个工作区（最多 80 个受支持文件）。

检查会收集源码和依赖清单，调用 `/api/workspace/review`，把结果写入 VS Code 的
“问题”面板，并自动在内置 Keryx 编辑器标签打开 `/?workspace=<session>#workspace`。工作台会
载入同一批文件和结果；会话只保存在后端内存中 30 分钟，不写 SQLite。

覆盖的问题包括：本地相对导入/模块缺失、Python 跨文件导入名称缺失、JavaScript 命名/默认导出缺失、
循环导入或 require、requirements/pyproject/package.json/pom.xml 依赖重复或版本冲突、
Java 同包类重复与包路径错误、C++ 本地头文件缺失和重复全局定义。静态规则之外，
配置模型后可获得语义级补充。

> 旧版顶部工具栏的“连接”只是 `/api/health` 健康检查。现在这个位置改为“项目”
> 入口；健康检查仍在右侧“模型连接”面板中，也可点击“重新检测”。

## 从 VS Code 检查 Vivado 工程

VSIX 1.1.2 增加了光标上下文、内置工作台和自动检查入口；1.1.3 加入了诊断感知的调用关系；1.1.4 加入 Keryx 编辑区：载入错误文件/多个文件到暂存修改稿，修改后显式写回原文件；1.1.5 把项目检查结果接到编辑区，结果页直接“在 Keryx 编辑区打开”；1.1.6 让多文件检查打开独立的 Keryx 编辑区面板并列出修改稿，不再一次弹出 7 个 Untitled，同时给样式资源加版本号避免 Webview 使用旧缓存；1.1.7 修复工作台工具目录可拖拽折叠、语言默认自动识别、结果自动滚动，并增加助手顶部“编辑当前文件”入口；1.1.8 修复助手 editFiles 消息未转发导致入口无反应的问题；1.1.9 修复编辑区视图首次加载时状态消息竞态导致已载入修改稿却显示“无修改稿”；1.2.0 让编辑区同时只保留一个修改稿编辑页/一个差异页，移除未写回修改稿时二次确认；1.3.0 拦截对暂存稿的 VS Code 任务/调试运行，提示先写回；1.3.1 将大助手会话栏的“打开完整工作台”改成绿色实心按钮；1.3.2 给左侧工作区会话栏加一键折叠箭头并记忆折叠状态；1.3.3 从助手打开工作台时强制默认展开左侧工具目录，不沿用旧的折叠状态；1.3.4 统一放大工作台、大助手和符号面板的折叠按钮；1.4.0 大助手打开时代码文件不再被自身面板抢占，自动使用最后编辑的受支持代码文件；1.5.0 接入 VS Code Chat Participant、内联快捷命令、右键子菜单和 Alt+K/Alt+Shift+K；1.6.0 增加 Quick CodeLens、诊断内联修复和内联建议载入编辑区；1.7.0 移除助手内嵌工作区和语言配置，保留网页端工作台；1.8.0 修复快捷入口误开 Copilot Chat，CodeLens/右键/热键改为打开 Keryx 助手视图；1.8.1 移除 Chat Participant 的提案字段 `locations`，消除 `chatParticipantAdditions` 报错；1.8.2 在助手生成的代码块右上角增加“复制完整代码”按钮（文档块为“复制完整文档”），并新增[使用指南](docs/使用指南.md)。1.8.14 起移除 Keryx 编辑区、暂存修改稿和覆盖写回，源代码修改全部回到 VS Code 原生编辑器。在资源管理器中右键 `.xpr` 可以：
- `Keryx: 检查当前 Vivado 工程`：自动运行静态/日志检查和 `xvlog/xelab`；
- `Keryx: 运行 Vivado 规则与时序检查`：再加 `report_methodology` 和 `check_timing`。
扩展打开 Keryx 工作台并自动加载工程；不再打开系统浏览器。规则/时序检查使用已有综合结果。

## 项目结构门禁与 draw.io

结构识别不是独立于真实工具的“猜图”，而是在全项目验证之后进行：

```text
xvlog + xelab 通过
  + Vivado 版本已验证（当前 2024.2）
  + 没有阻塞错误
        ↓
模块/实例/端口结构 → 数据通路 → 两个视图的 .drawio
```

门禁不是 `verified` 时：

- 顶层 `modules` / `module_graph` 不返回结构；
- 不生成 `.drawio`；
- Web 显示“结构门禁已阻断”或“结构未验证”，并提供跳转到第一个阻塞错误的入口。

数据通路只画出同一模块内**同名简单信号**的确定 source→sink 连接；复杂表达式、位选和
方向不完整的连接进入 `uncertain`，不会编造边。当前真实 CPU 工程有 25 个节点、74 条
数据通路连接和 56 条未推断关系。`.drawio` 由本地 Python 生成，不访问远程 CDN；下载后
可用 draw.io Desktop 或 VS Code Draw.io Integration 打开。本机没有发现这两个客户端，
因此未声称已嵌入验证。

## 项目索引、AI 上下文与流式检查

RTL 解析优先使用 tree-sitter 解析 Verilog/SystemVerilog，提取模块、端口、参数、信号和实例；原生语法不可用或解析失败时回退到轻量正则。真实 CPU 工程当前得到 17 个模块、183 个信号、16 条实例关系。

新增：

- 文件格式预检：`POST /api/file/identity` 根据内容、扩展名和当前 VS Code 语言模式判断 HTML/JSON/Python/JS/Verilog/XDC 等是否错配；工作区检查会生成 `file.format-mismatch` 根因。VS Code 打开文件时会给出“重新打开/重命名”动作。判定会优先信任扩展名与内容一致的代码文件，`README.md` 等文档中的代码片段（例如 XDC、Verilog）不会触发误报。构建期故障语料位于 `tests/error_corpus/`。
- `POST /api/vivado/context`：按查询返回有字数上限的项目上下文，包括相关模块、端口、引脚/时钟约束、日志证据和诊断问题；AI 提示词和外部 agent 可以直接使用返回的 `text`。
- 上下文检索是混合检索：BM25 词法排名 + tree-sitter 结构图（模块/端口/实例/约束）+ 查询意图 + line-level RRF 融合；命中端口/信号/实例后再做语法感知的模块声明/目标模块扩展。当前真实工程 633 个片段，检索约 10–12ms（不含 Vivado 分析），结果带 `retrieval` 字段用于解释排名。
- `POST /api/vivado/review/stream`：SSE 流式返回阶段进度；静态检查完成后先发 `partial`，编译/规则检查继续运行，最后发 `result`。
- 浏览器端显示进度条和“取消”按钮；取消会中断当前子进程（尽力而为），保留已经得到的静态结果。
- `GET /api/health` 的 `permissions` 字段明确：默认只读、诊断不自动改文件、导出和生成代码需要用户显式触发。
- 现有工具保留超时；超时/失败后可直接重新运行检查。
- 可选 `KERYX_LLM_MODEL_FAST`：补全任务使用更快的模型，其余任务继续使用 `KERYX_LLM_MODEL`；留空则复用主模型。
- `POST /api/generate` 和 `POST /api/review` 支持可选 `xpr_path`：服务端先调用 `/api/vivado/context`，把有界项目上下文注入提示词。`/api/review` 的上下文使用当前代码+静态问题作为查询。
- 本地 embedding 排序：默认用本地 `BAAI/bge-small-zh-v1.5` ONNX（`~/.cache/keryx/bge-small-zh-v1.5`，约 90MB），作为第三路排名进入 RRF。没有模型时自动退回词法+结构，不影响基本检索。
- 轻量 pairwise 学习重排器：在 `benchmarks/retrieval_queries.json` 的 8 条训练查询上学习词法/结构/embedding/意图特征。当前 4 条留出查询上 MRR 未超过 RRF（RRF 0.875，reranker 0.833），因此默认关闭；设置 `KERYX_RERANKER_ENABLED=true` 才启用。
- 本地检索评测：`scripts/eval_retrieval.py` 计算 Recall@k / MRR / nDCG@k。它只是本地小样本代理评测，不等同于 RepoEval / CrossCodeEval 官方结果。
- **未运行** RepoEval / CrossCodeEval：当前环境没有这两个 benchmark 的数据集、代码 FIM 模型和推理预算。没有伪造官方数字；只提交了本地小型检索评测结果 `benchmarks/retrieval_eval_results.json`。

## 功能与实现

| 能力 | 页面/接口 | 实现要点 |
| --- | --- | --- |
| 自然语言到代码 | `/api/generate` | LLM + RAG-lite 规范检索 + 静态检查 + 按需修复 |
| 多语言支持 | 同上 | Python、Java、JavaScript、C++、Verilog/SystemVerilog；离线示例全部自带可运行入口 |
| 代码补全 | `/api/complete` | 块结构与命名建议；支持 LLM 生成可插入文本 |
| 代码审查 | `/api/review` | Python AST + 语言模式规则；LLM 补充语义问题；合并评分 |
| 代码解释 | `/api/explain` | 结构摘要、数据流、复杂度、关键行 |
| 单元测试 | `/api/tests` | 6 个内置任务给出 pytest/Jest/JUnit/C++ 测试；LLM 推断契约 |
| API 文档 | `/api/docs` | 参数表、返回值、示例；离线结构解析 + LLM 语义文档 |
| 错误诊断与错误路径 | `/api/diagnose` + VS Code 诊断快速修复 | 读取 C/C++、Keryx 等任意 VS Code 诊断；错误路径、初学者提示、修改方法、diff 和验证步骤 |
| 多平台模型路由 | `KERYX_LLM_ROUTES` + `/api/health` | 16 个 OpenAI 兼容/Anthropic 平台预设，按任务切换 provider、隔离平台 Key、支持 HTTP 代理和 OpenRouter `extra_body` provider 固定 |
| 多文件项目检查 | `/api/workspace/review` | 本地导入/导出解析、依赖冲突、循环、Java/C++ 跨文件规则；LLM 可选补充 |
| 光标符号上下文 | `/api/symbol/insight`、`/api/symbol/outline` | tree-sitter 光标定位、Hover/CodeLens、可折叠侧边面板、诊断/关系/上下文、按需 AI 解读 |
| Vivado 工程诊断 | `/api/vivado/review` | `.xpr`/日志/RTL/XDC/真实 xvlog+xelab/产物清单 |
| Vivado 工程扫描 | `/api/vivado/projects` | 扫描 `KERYX_VIVADO_ROOTS`，供网页和 IDE 快速选择 |
| Vivado 方法学/时序 | `/api/vivado/review` + `run_reports=true` | 真实 `report_methodology`、`check_timing`，需已有 synth run |
| EGO1 确认式打包 | `/api/vivado/bundle` | 用户确认 bit/hex/(hwh/xsa)，生成带 manifest/SHA256 的 ZIP |
| keryx CLI | `keryx` | 生成、补全、审查、解释、测试、文档、诊断、Vivado 检查、状态、启动网页 |
| IDE 集成 | `ide/vscode`、`ide/intellij`、`ide/vivado` | VS Code 内置 Workbench + 侧边栏；IntelliJ JCEF 工具窗口；Vivado Tcl 菜单 |
| 本地历史 | `/api/history` | SQLite；只存动作元数据，不存代码正文或 Key |
| 项目会话 | `/api/workspace/sessions/{id}` | 仅内存临时保存已载入文件，30 分钟过期，不写 SQLite |

## 离线模式 vs 模型模式

| | 离线演示 | 接入模型 |
| --- | --- | --- |
| 开放需求 | 只给骨架，不假装理解 | 生成完整实现 |
| 内置任务 | 6 个任务 × 4 种语言，可运行 | 也可以，但由模型生成 |
| 代码审查 | 规则检查 | 规则 + 语义审查 |
| 多文件项目检查 | 本地导入/依赖/循环/结构规则 | 规则 + 模型语义补充 |
| Vivado 工程诊断 | 工程/日志/RTL/XDC 静态 + 真实 xvlog/xelab | 同样可用；模型不是必需 |
| 测试生成 | 内置用例或测试骨架 | 根据契约推断正常/边界/错误路径 |
| 隐私 | 全部本地 | 请求会发给你配置的模型服务 |
| 成本 | 0 | 按服务商计费 |

> 离线引擎的价值不是“替代模型”，而是让项目**随时可运行、可测试、可演示**，
> 并在模型失败时提供透明的安全回退。

## 截图

### 生成 + 静态检查 + 执行轨迹

![生成结果](docs/screenshots/generate.png)

### 代码审查

![代码审查](docs/screenshots/review.png)

### API 文档

![API 文档](docs/screenshots/docs.png)

### 多文件项目检查

![多文件项目检查](docs/screenshots/workspace.png)

### Vivado 工程诊断

![Vivado 工程诊断](docs/screenshots/vivado.png)

问题卡片采用 GitHub issue 样式，修复步骤分成“开始之前 / 解决步骤 / 完成后”；原始规则 ID、日志和工具输出折叠在“高级”里：

![Vivado 流式进度](docs/screenshots/vivado-stream.png)

![Vivado 问题卡片](docs/screenshots/vivado-issues.png)

### EGO1 确认式打包

![EGO1 确认式打包](docs/screenshots/vivado-bundle.png)

深色主题与移动端截图在 [`docs/screenshots/`](docs/screenshots/)。

## 系统架构

```mermaid
flowchart LR
    U[浏览器工作台] --> API[FastAPI]
    I[VS Code / IntelliJ] --> API
    CLI[keryx CLI] --> S[Keryx Service 编排层]
    API --> S[Keryx Service 编排层]

    S --> R[知识检索 RAG-lite]
    S --> P[Prompt 模板]
    S --> LLM[OpenAI 兼容 LLM]
    S --> O[离线模板/骨架]
    S --> A[静态分析]
    S --> W[多文件项目检查]
    S --> V[Vivado 工程诊断]
    S --> G[测试/文档/诊断生成]
    S --> D[(SQLite 历史)]

    A --> A1[Python AST]
    A --> A2[语言模式规则]
    V --> V1[.xpr / 日志 / RTL / XDC]
    V --> V2[真实 xvlog/xelab]
    V --> V3[EGO1 产物清单]
    C --> J[JSON 响应解析]
    G --> J
```

生成路径（Agent 流程）：

```mermaid
sequenceDiagram
    participant User as 用户
    participant API as Keryx API
    participant KB as 规范库
    participant LLM as 模型
    participant SA as 静态分析

    User->>API: prompt + language + context
    API->>KB: 检索相关工程规范（RAG-lite）
    API->>LLM: 结构化生成请求
    LLM-->>API: JSON（code + explanation）
    API->>SA: AST/规则检查
    alt 发现 critical/high 问题
        API->>LLM: 带问题列表做一次最小修复
        LLM-->>API: 修复后的 JSON
        API->>SA: 再检查一次
    end
    API-->>User: 代码 + 解释 + 轨迹 + warnings
```

关键设计：

- 统一响应信封 `{ok, data, meta}`，前端和 IDE 插件用同一套解析逻辑；
- 模型调用抽象为 OpenAI 兼容 `/chat/completions`，不绑定单一厂商；
- Python 用 AST 找确定性问题，其他语言用保守模式规则，并明确告知边界；
- 高严重度问题触发**最多一次**自动修复，避免无限循环和成本失控；
- 模型失败时回退到离线引擎，并让前端清晰看到 `fallback` 与 `warnings`；
- 历史只记录元数据，不把用户代码长期留存。

更完整的设计见 [`docs/设计报告.md`](docs/设计报告.md)，完整文档索引见 [`docs/README.md`](docs/README.md)。

## 项目结构

```text
software_design/
├── app/
│   ├── main.py                 # FastAPI 路由、静态文件、错误处理
│   ├── config.py               # 无依赖 .env 加载与运行模式
│   ├── schemas.py              # 请求/响应模型（同时是 OpenAPI 文档）
│   ├── service.py              # 编排：模型/离线/静态检查/历史
│   ├── llm.py                  # OpenAI 兼容/Anthropic 客户端与 JSON 重试
│   ├── llm_providers.py        # 16 个平台预设、Key 环境变量、健康目录
│   ├── prompts.py              # 生成、审查、测试、文档、诊断、补全提示词
│   ├── knowledge.py            # 可解释的 RAG-lite 规范检索
│   ├── offline.py              # 离线任务识别与骨架
│   ├── offline_templates.py    # 24 个经过验证的示例
│   ├── testgen.py / docgen.py  # 测试与文档生成
│   ├── diagnose.py / explain.py
│   ├── completion.py
│   ├── symbol_insight.py       # 光标符号定位、大纲、关系/诊断/上下文
│   ├── workspace_*.py          # 多文件项目检查、依赖清单、会话
│   ├── vivado/                 # .xpr、日志、RTL、XDC、真实工具、报告与 EGO1 打包
│   └── analyzers/
│       ├── python_analyzer.py  # AST 规则
│       ├── generic_analyzer.py # JS/Java/C++ 模式规则
│       └── review.py           # 合并、排序、评分
├── app/static/                 # 无构建步骤的前端 + vendor 资源
├── ide/vscode/media/symbol.*   # 光标上下文 Webview（HTML/CSS/JS）
├── app/cli.py                  # keryx CLI（直接调用服务层）
├── tests/                      # 345 个自动化测试
├── docs/                       # 设计报告、学习路线、答辩手册、截图
├── ide/vscode/                 # 已编译并打包的 VS Code 扩展
├── ide/vivado/                 # Vivado Tcl 菜单与安装器（Vivado_init.tcl）
├── ide/intellij/               # Java 0.3.0 源码；本机无 JDK/SDK，未真实构建
├── examples/                   # 提示词与 HTTP 请求示例
├── scripts/                    # 辅助脚本
├── requirements.txt
├── start.bat / start.sh
└── .env.example
```

## 首次使用演练项目

`examples/study_planner` 是一个专门用于 Keryx 首次辅助演练的中型 Python 项目（学习计划管理器）：包含模型、校验、JSON 存储、业务服务、报表、CLI、测试和初始数据，故意保留多个常见缺陷。

```powershell
cd D:\TheSubmission\software_design\examples\study_planner
python -m study_planner.app
```

第一次运行会失败；适合从“运行报错 → Keryx 诊断 → 暂存修改 → 显式写回 → 再次运行”的完整流程开始体验。项目说明见 `examples/study_planner/README.md`。

## 测试

```bash
# 先激活环境（如果还没有，运行一次 ./start.sh 再按 Ctrl+C 停止服务）
source .venv/bin/activate
pytest -q
```

当前结果是 **345 passed，0 skipped**；测试使用用户目录的便携 JDK 17，6 个 Java 模板已实际编译运行。测试覆盖：

- API 契约与错误输入；
- 6 个任务 × 4 种语言的模板编译/运行（缺工具链时自动跳过）；
- Python 生成的测试真实运行；
- Python AST 与通用规则；
- 模拟模型路径：自动修复、JSON 解析失败回退、测试语法错误回退；
- 任务级专业模型回退链：超时/结构校验/非法 JSON 触发回退、内容策略与 400 不回退、本地到云端隐私保护、同一系统提示词；
- 文风覆盖：12 个 prompt builder 中英文遍历与模型调用统一网关；
- review A/B harness：10 个缺陷样例的命中、JSON 稳定性、延迟、token/费用与回退率聚合；
- B8 本地测试执行：Python/Java/JavaScript/C++ 四语言、失败/超时/确认/源码不变；
- B9：补丁缓存跨实例、LLM 用量/成本/延迟、预算/限流、FIM keep_alive、metrics API、ask/FIM 流式 SSE、VS Code 侧栏流式/取消；
- B10：索引/流式响应上限、embedding 候选上限、SQLite 线程/进程并发、大工作区索引、10 万级长期指标查询；
- B11：可选 Token 认证、HTTP 限流、审计日志、CORS 收敛、VS Code/Web Token 支持；
- B12：提示词数据标签转义、环境密钥脱敏、输出 Schema/路径约束、模型输出不执行、Webview 转义、Markdown 防远程内容；
- CLI 的生成、文件输出、审查退出码和状态命令；
- 光标符号上下文：Hover 数据、参数/变量/字段定位、TypeScript/Java/C++、符号大纲、AI 显式生成；
- 错误路径分析：VS Code 诊断读取、C/C++ 文件作用域离线规则、错误路径/初学者提示/验证字段、诊断 Quick Fix、CodeLens 默认关闭；
- 多模型路由：平台预设、provider 级 Key 隔离、Anthropic Messages 协议、代理绕过本地地址、健康接口 provider 目录；
- 真实 Webview 冒烟：`ide/vscode/test/webview.smoke.js`（Chromium，13 项）；Web 工作台安全/位置冒烟：`ide/vscode/test/web-markdown.smoke.js`；以及 `ide/vscode/test/extension-host.test.js`（真实 VS Code 扩展宿主）；
- 多文件项目检查：Python 缺失导出/循环、JS 导出、Java 类重复/包路径、C++ 头文件/重复定义、依赖冲突；
- 工作区会话、404/422 校验、历史只存元数据；
- Vivado：XPR 工程解析、日志根因/级联/噪声、RTL 端口、XDC 冲突、方法学/时序解析、真实工具、真实 CPU 工程回归、确认式打包；
- 响应结构、历史记录、OpenAPI 路径。

详细结果和环境见 [`docs/测试报告.md`](docs/测试报告.md)。

## 先进方法：已实现与可继续探索

已实现：

1. **Agent 化闭环**：生成 → 静态验证 → 按需修复 → 再检查；
2. **RAG-lite 检索**：生成前检索团队规范，并返回命中的规范；
3. **结构化输出**：所有模型调用要求 JSON，后端做解析与校验；
4. **静态分析驱动**：Python AST、JS/Java/C++ 模式规则；
5. **输出回退**：模型不可用时保留产品可用性；
6. **可解释的 Agent 轨迹**：前端展示每一步检索/生成/检查/修复；
7. **隐私友好的历史**：只存元数据；
8. **IDE 适配层**：VS Code 内联补全 + Problems 集成 + Vivado 工程入口；
9. **真实工具链证据**：不把模型输出当结论，而是把 `xvlog/xelab` 的 exit code 与原文输出纳入报告；
10. **噪声/级联区分**：日志分析先找根因，再列出级联错误和噪声，而不是把最后一行当答案。

适合继续做的方向：

- 用 tree-sitter 解析多语言，替代部分正则规则；
- 用向量检索/混合检索替换词面 RAG-lite，并做仓库上下文分块；
- 在沙箱中真实运行测试，把“静态修复”升级为“测试驱动自修复”；
- 用 LoRA/DPO 做小型领域模型微调，或根据任务复杂度路由不同模型；
- 给代码补全做流式响应、取消和缓存，降低延迟；
- 把 Vivado 的 `report_cdc`、综合/实现运行时序和功耗报告纳入后续报告阶段（`report_methodology`/`check_timing` 已完成）；
- 为 EGO1 虚拟板补齐直接导入虚拟板工程的适配（当前已能确认式打包）；
- 增加认证、限流、审计，支持团队部署。

每种方法的直觉解释、适用场景和代价，见 [`docs/先进方法.md`](docs/先进方法.md)。

## 安全与限制

- 本服务默认面向**本机**使用，没有认证；不要直接暴露到公网；
- 模型输出是不可信输入，必须经过测试和人工审查；
- 服务端**不执行**用户代码；测试由你在本地运行；
- 光标上下文的调用关系是名称级静态解析，不处理动态派发、反射、重载；TypeScript/Java/C++ 的类型信息是语法注解，不是完整类型检查；
- 光标上下文当前覆盖 Python、JavaScript/TypeScript、Java、C/C++；Verilog 仍走 Vivado 专用视图；
- Hover 不能承载任意 Webview，真正的折叠面板只在 WebviewPanel 中提供；目前 AI 解读是显式按需触发，不在每次悬停或光标移动时自动调用；
- AI 取消是 Webview/HTTP 请求级取消，后端同步模型调用可能已经在服务端完成，只是结果不再返回界面；
- Python 之外的语法错误主要依赖 IDE/编译器，规则检查是启发式的；
- 评分是规则加权结果，不是安全认证；
- 历史只保存元数据，但提示词仍会发送给你配置的模型服务；
- IntelliJ 插件 0.3.0 增加了 JCEF 工具窗口源码，但本环境没有 JDK 17/Gradle/IntelliJ SDK，未做真实构建；VS Code 扩展 1.8.17 已编译并打包，内置侧边栏、编辑器工作台、光标上下文、诊断感知的调用关系、内联 Chat 参与者和 Quick CodeLens/CodeAction；
- Vivado 诊断默认不跑综合/实现，不替代 Vivado 的完整时序和硬件验证；
- EGO1 虚拟板目前做产物盘点和确认式 ZIP 打包，不自动选择“哪一对 bit/hex 应该烧录”，也不自动导入/烧录；
- 日志根因规则是保守的已知模式库，未知错误会明确标成“候选”，不会伪造确定根因。

安全清单和 OWASP LLM Top 10 的对应关系见设计报告。

## 配套学习文档（不属于工具界面）

如果你基础较弱，建议按下面的顺序：

1. [`docs/零基础学习路线.md`](docs/零基础学习路线.md)：7 步跑通并理解项目；
2. [`docs/先进方法.md`](docs/先进方法.md)：把“为什么要这样设计”讲清楚；
3. [`docs/答辩手册.md`](docs/答辩手册.md)：10 分钟演示脚本与问答；
4. [`docs/Vivado工程诊断.md`](docs/Vivado工程诊断.md)：真实 Vivado 工程诊断的完整说明与证据链。

> 这些学习文档独立于工具界面；工具本身只保留生成、补全、审查、解释、测试、文档、诊断、Vivado、CLI 和 IDE 这些核心工作流，不内置教学模式。

## 许可证

MIT。浏览器端 vendor 资源的许可证见
[`app/static/vendor/NOTICE.md`](app/static/vendor/NOTICE.md)。
