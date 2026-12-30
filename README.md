# Keryx

**The herald of executable thought.**

Keryx 是一个本地优先、能够理解当前项目的 AI 编程工作台。它把自然语言代码生成、
补全、审查、解释、单元测试、API 文档、错误诊断、跨文件项目检查和 Vivado 工程诊断
放在同一套工作流中。

在实现上，Keryx 将模型输出、静态分析和真实工具链的结果分开处理，并使用统一的
`{ok, data, meta}` 响应结构。大模型是可选的解释层；项目索引、静态检查和
`xvlog`/`xelab` 等本地工具提供可验证的证据。没有配置模型时，仍然可以使用
内置演示任务、静态检查和 Vivado 工程分析；开放式的自然语言任务则需要配置模型。

![Keryx 签名页](docs/screenshots/hairline-signature-preview.png)

## 目录

- [当前版本](#当前版本)
- [功能概览](#功能概览)
- [安装与启动](#安装与启动)
- [配置模型](#配置模型)
- [使用方式](#使用方式)
- [Vivado 工程诊断](#vivado-工程诊断)
- [测试](#测试)
- [项目结构](#项目结构)
- [安全与限制](#安全与限制)
- [文档](#文档)
- [参与开发](#参与开发)
- [许可证](#许可证)

## 当前版本

| 组件 | 当前版本 | 说明 |
| --- | --- | --- |
| FastAPI 后端 | 2.12.5 | Python 3.10+；提供 HTTP API、网页工作台和 CLI 服务层 |
| VS Code 扩展 | 1.8.17 | 已编译打包，安装包为 `ide/vscode/keryx-1.8.17.vsix` |
| Web 工作台 | 2.8.53 | 无前端构建步骤的静态页面 |
| IntelliJ 插件 | 0.3.0 | 源码位于 `ide/intellij/`，本环境未真实构建 |
| 后端测试 | 346 passed | 详见 [测试报告](docs/测试报告.md) |

本 README 介绍当前已经实现的功能。历史版本和逐次变更可以查看
[更新说明索引](docs/README.md)。

## 功能概览

Keryx 的代码任务可以分成三类：需要模型参与的生成与理解任务，依赖静态分析的
检查任务，以及依赖本地工具链的工程验证任务。它们共用同一个服务层和响应格式。

| 能力 | 使用位置 | 说明 |
| --- | --- | --- |
| 自然语言生成代码 | Web、VS Code、CLI | 生成代码、解释和静态检查结果 |
| 代码补全 | Web、VS Code、CLI | 支持块结构补全、本地 FIM 模型和流式补全 |
| 代码审查 | Web、VS Code、CLI | Python AST/规则检查，可通过模型补充语义问题 |
| 代码解释 | Web、VS Code、CLI | 结构摘要、数据流、复杂度和关键行 |
| 单元测试 | Web、VS Code、CLI | 生成 pytest、Jest、JUnit 或 C++ 测试 |
| API 文档 | Web、VS Code、CLI | 根据代码生成 Markdown API 文档 |
| 错误诊断 | Web、VS Code、CLI | 错误路径、原因、修改建议和验证步骤 |
| 多文件项目检查 | Web、VS Code | 导入/导出、依赖冲突、循环、跨文件引用和文件格式检查 |
| 光标上下文 | VS Code | Hover、CodeLens、函数/类签名、调用关系、诊断和相关代码 |
| Vivado 工程诊断 | Web、VS Code、CLI | 工程、日志、RTL、约束、真实 `xvlog`/`xelab` 和报告 |
| 模型路由 | 服务端配置 | 按任务选择平台、模型和失败回退链 |
| API 文档与测试 | `/api/docs`、`pytest` | Swagger UI、接口测试和真实 Webview 冒烟测试 |

Keryx 支持的代码语言包括 Python、Java、JavaScript、C++ 和
Verilog/SystemVerilog。不同任务的支持程度不同：Python 使用 AST 做确定性检查；
其他语言以保守的规则检查为主。光标上下文的符号分析当前覆盖 Python、
JavaScript/TypeScript、Java 和 C/C++。

## 安装与启动

### 开始之前

运行 Keryx 只需要 Python 3.10 或更高版本。离线演示不需要 Node.js、Java、
C++ 工具链或网络。以下组件是可选依赖：

- 如果要运行 Java 模板测试，需要 Java 17；
- 如果要构建 VS Code 扩展或运行 Webview 测试，需要 Node.js；
- 如果要进行真实 Vivado 工具验证，需要本机安装 Vivado（当前已验证 2024.2）；
- 如果要使用本地代码补全，需要在本机运行兼容 FIM 的模型服务，例如 Ollama。

### 使用启动脚本（推荐）

在 Linux、WSL 或 macOS 上：

```bash
./start.sh
```

在 Windows 上：

```bat
start.bat
```

启动脚本会创建 `.venv`、安装依赖，然后启动 `uvicorn`。启动后可以访问：

- 封面：<http://127.0.0.1:8000>
- 工作台：<http://127.0.0.1:8000/workspace>
- API 文档：<http://127.0.0.1:8000/api/docs>

封面上的 **进入工作区**（英文界面为 **Enter Workspace**）进入工作台，**View Docs** 打开 Swagger UI。
工作台默认显示“错误诊断”，左侧工具目录可以切换到生成、补全、审查、测试、
文档、项目检查、Vivado 工程和历史等页面。

### 手动启动

如果你想手动创建环境，可以使用下面的命令：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -e .
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Windows 下把激活命令换成 `.venv\Scripts\activate`。如果系统只有 `python3`
而没有 `python`，请使用 `python3`。如果 `venv` 创建失败，Ubuntu/WSL 可以先安装
`python3-venv`，或者使用 `uv`：

```bash
uv venv
source .venv/bin/activate
uv pip install -r requirements.txt -e .
```

> **提示**
>
> 不配置任何模型也可以启动 Keryx。此时内置的 6 类演示任务（4 种语言）和静态检查可以运行；
> 如果希望处理开放的自然语言需求，请按照下一节配置模型。

## 配置模型

### 基础配置

把示例配置复制为 `.env`：

```bash
cp .env.example .env
```

然后在 `.env` 中填写模型服务和密钥：

```dotenv
KERYX_PROVIDER=auto
KERYX_LLM_BASE_URL=https://api.deepseek.com/v1
KERYX_LLM_MODEL=deepseek-chat
KERYX_LLM_API_KEY=sk-your-key-here
```

Keryx 支持任意 OpenAI Chat Completions 兼容服务，也支持 Anthropic Messages
协议。内置预设包括 OpenAI、DeepSeek、OpenRouter、Anthropic、Gemini、
SiliconFlow、DashScope、Moonshot、智谱、Groq、Together、Mistral、xAI、
Ollama、LM Studio 和 vLLM。完整列表和平台 Key 的环境变量名见
[模型接入](docs/模型接入.md)。

### 多平台与任务级路由

如果不同任务需要使用不同的平台或模型，可以设置 `KERYX_LLM_ROUTES`。例如：

```dotenv
KERYX_LLM_ROUTES='{
  "review": {"provider": "openrouter", "model": "openrouter/free"},
  "diagnose": {"provider": "anthropic", "model": "claude-sonnet-4-5"}
}'
```

路由可以为单个任务指定 `fallback` 或 `fallbacks`，最多回退两层。超时、网络错误、
401/403、429、5xx、空响应、非 JSON、JSON 解析失败或结构校验失败会按顺序尝试下一层；
取消请求和内容策略拒绝不会自动切换模型。本地主路由默认不会把代码静默发到云端，
确需远程回退时必须显式设置 `"allow_remote_fallback": true`。

每次模型调用都会在 `meta.attempts` 中记录实际 provider、model 和尝试结果；发生回退时
会给出 `meta.fallback_used` 与 `warnings`。如果模型不可用，Keryx 会明确显示降级原因，
而不是在没有说明的情况下切换到离线结果。

### 在网页中保存模型密钥

在 Windows 上，可以使用工作台的“模型与凭据”页面保存提供商密钥。密钥使用 Windows
DPAPI 按当前用户加密，保存在本地数据文件中，不写入浏览器存储、SQLite 或 `.env`。
没有 Windows DPAPI 的环境请继续使用 `.env`。页面保存的是模型提供商 Key，不是
访问 Keryx API 的 Token。

### 本地模型

本地 Ollama、LM Studio 或 vLLM 可以作为 `KERYX_LLM_*` 的主服务，也可以通过
`KERYX_LLM_ROUTES` 按任务使用。Ollama 路由必须显式写 `base_url`；从 WSL 访问
Windows 主机上的 Ollama 时，应填写 Windows 主机在 WSL 中的地址。

代码补全默认可以使用单独的 FIM 配置：

```dotenv
KERYX_FIM_ENABLED=true
KERYX_FIM_BASE_URL=http://127.0.0.1:11434
KERYX_FIM_MODEL=qwen2.5-coder:3b
```

FIM 模型不可用时，补全会回退到指令模型。默认的 3B FIM 模型使用 Qwen Research
License；在公开发布或商用之前，请用 `ollama show <model>` 复核模型许可证。

### 访问令牌与配置边界

`.env` 已经被 `.gitignore` 忽略。请不要把真实密钥提交到仓库、截图或聊天记录中。

默认情况下，Keryx 只面向本机使用，不启用访问认证。如果需要对 API 增加一层保护，
可以设置 `KERYX_API_TOKEN`。设置后，除 `/api/health` 外的 `/api/*` 请求需要
`Authorization: Bearer <token>` 或 `X-Keryx-Token`。这个 Token 与模型提供商 Key
是两套不同的凭据。

## 使用方式

### Web 工作台

Web 工作台是一个无需前端构建的静态页面，包含左侧工具目录、中央工作区和右侧
上下文面板。主要入口包括：

- **生成代码**：输入需求，查看代码、解释、静态检查和执行轨迹；
- **代码补全**：使用本地 FIM 或指令模型，在编辑区查看补全结果；
- **代码审查**：查看问题、评分和修改建议；
- **代码解释**：查看结构摘要、数据流和复杂度；
- **单元测试**：生成测试代码和运行方式；
- **API 文档**：生成 Markdown 文档；
- **错误诊断**：粘贴错误信息或 traceback，查看错误路径、修复顺序和验证步骤；
- **项目检查**：载入文件夹或多文件项目，检查跨文件引用、依赖和文件格式；
- **Vivado 工程**：进行工程、日志、RTL、XDC、真实工具和报告检查；
- **历史与模型配置**：查看本地历史记录，管理模型凭据和路由。

工作台是未载入文件的静态页面，项目检查可以显式选择工作区。打开项目检查结果时，
Keryx 会把本次会话的文件和结果保存在内存中，默认 30 分钟后过期，不写入 SQLite。

### VS Code 扩展

扩展已经预先编译为：

```text
ide/vscode/keryx-1.8.17.vsix
```

可以在 VS Code 中通过“扩展”视图安装，也可以使用命令行：

```powershell
cd .\ide\vscode
code --install-extension .\keryx-1.8.17.vsix --force
```

安装后执行 `Developer: Reload Window`，然后确认扩展版本为 **1.8.17**。扩展默认连接
`http://127.0.0.1:8000`；如果后端运行在其他地址，可以修改设置 `keryx.endpoint`。

![Keryx 助手](docs/screenshots/assistant-redesign-dark.png)

VS Code 中常用的入口包括：

- 活动栏的 **Keryx 助手**：快捷问答、生成、解释、审查、测试、文档、诊断；
- 编辑器内的 **Keryx 快捷 CodeLens**：解释当前函数、生成测试；
- 右键菜单：询问此处、解释、修复当前诊断、生成测试、生成文档、审查、按指令改写；
- **Keryx: 检查多个文件（跨文件）**：检查当前文件、多选文件或当前工作区；
- **Keryx: 检查当前 Vivado 工程**：检查 `.xpr`、源码、约束、日志和真实工具链；
- **Keryx: 打开光标上下文**：查看符号签名、调用关系、诊断和相关代码；
- **Keryx: 在编辑器标签打开工作台**：在工作台查看项目检查和 Vivado 结果。

光标悬停不调用模型，只做本地符号分析。光标上下文面板中的 AI 解读需要显式触发。
VS Code 扩展可以通过设置统一关闭或调整这些入口，例如：

```json
{
  "keryx.quickCodeLens": false,
  "keryx.indexWorkspaceOnStartup": true,
  "keryx.workspaceAutoLoad": true
}
```

> **注意**
>
> Keryx 不会自动覆盖源代码。修复、改写和生成结果会以建议或 diff 的形式显示，
> 请回到 VS Code 原生编辑器确认并应用修改。生成结果的正确性仍需要人工审查。

### 命令行

安装项目后可以使用 `keryx` 命令。除 `serve` 外，命令行任务直接调用服务层，
不需要先启动网页服务。

```bash
keryx --version
keryx status
keryx generate "用 Python 实现二分查找" -o solution.py --explain
keryx review solution.py --fail-on high
keryx tests solution.py -o test_solution.py
keryx docs solution.py -o API.md
keryx explain solution.py
keryx diagnose "NameError: name 'total' is not defined" --code solution.py
keryx complete solution.py
keryx vivado ./project.xpr --run-tool
keryx serve
```

常用行为如下：

- `generate` 默认输出到标准输出，使用 `-o` 写入文件，使用 `--json` 输出完整响应；
- `review --fail-on high` 在发现 high 或 critical 问题时返回退出码 2；
- 省略输入文件时从标准输入读取，便于管道和 CI；
- `run-tests` 需要显式确认，会在临时目录中运行 Python、Java、JavaScript 或 C++ 测试；
- `vivado --run-tool` 会运行真实的 `xvlog`/`xelab`；其他情况只做静态分析。

## Vivado 工程诊断

Vivado 工程诊断是 Keryx 当前最重要的专用工作流。它读取真实的 `.xpr`、日志、
Verilog/SystemVerilog 和 XDC，对工程、源码和工具输出进行检查，并在需要时调用
真实的 Vivado XSim 工具。

主要能力包括：

- 解析 `.xpr` 工程、RTL 模块/端口/参数/信号/实例和 XDC 约束；
- 从日志中区分根因、级联错误和噪声，给出文件、行号、错误码和修复建议；
- 使用真实 `xvlog` 和 `xelab` 编译/展开 Verilog/SystemVerilog；
- 版本验证通过且没有阻塞错误后，输出模块层级、数据通路和两个视图的 `.drawio`；
- 通过已有综合结果运行 `report_methodology` 和 `check_timing`；
- 对 EGO1 虚拟板产物进行确认式打包，生成带 manifest 和 SHA256 的 ZIP；
- 在临时副本上运行综合、实现、`write_bitstream`、DRC 和时序检查；
- 在 VS Code 中检查当前 `.xpr` 工程、运行规则与时序检查。

真实工具验证不是“模型猜测”。检查结果会记录工具版本、退出码、原始输出和结构
门禁状态。当前只有 Vivado 2024.2 被视为已验证版本；其他版本会提示未验证并暂停
生成结构结果。日志根因规则是一个保守的已知模式库，未知错误会被标记为候选，而
不是被描述为确定根因。

EGO1 打包和 Vivado 实现不会自动选择需要烧录的 bit/hex，也不会自动烧录或导入
虚拟板工程；这些动作需要用户明确确认。完整的字段、规则和真实工程证据见
[Vivado 工程诊断](docs/Vivado工程诊断.md)。

## API 与自动化

Keryx 使用 FastAPI，统一的响应结构为：

```json
{
  "ok": true,
  "data": {},
  "meta": {}
}
```

主要接口如下：

| 接口 | 用途 |
| --- | --- |
| `POST /api/generate` | 自然语言生成代码 |
| `POST /api/review` | 审查代码 |
| `POST /api/explain` | 解释代码 |
| `POST /api/tests` | 生成测试 |
| `POST /api/docs` | 生成 API 文档 |
| `POST /api/diagnose` | 诊断错误和 traceback |
| `POST /api/workspace/review` | 检查多个文件 |
| `POST /api/symbol/insight` | 光标符号上下文 |
| `POST /api/vivado/review` | 检查 Vivado 工程 |
| `POST /api/vivado/implementation` | 在临时副本上运行实现 |
| `POST /api/vivado/bundle` | EGO1 确认式打包 |
| `GET /api/health` | 服务、模型和权限状态 |
| `GET /api/history` | 本地历史记录 |

完整的请求和响应模型可以在 <http://127.0.0.1:8000/api/docs> 查看。Swagger UI 的
CSS 和 JavaScript 已经随项目放在 `app/static/vendor/swagger-ui/` 中，因此在没有外网
的本地环境也可以打开；`View Docs` 按钮指向的正是这个页面。

历史记录只保存动作元数据，不保存代码正文或模型密钥。工作台临时会话保存在内存中，
默认 30 分钟过期。

## 测试

运行后端测试：

```bash
source .venv/bin/activate
pytest -q
```

当前工作区中的后端测试结果为 **346 passed，0 skipped**。测试覆盖 API 契约、静态
分析、模型与回退路径、项目检查、光标上下文、命令行、Vivado 工程和 Webview 等。

运行 VS Code Webview 冒烟测试：

```bash
cd ide/vscode
npm install
npm run test:webview
```

Webview 冒烟测试使用真实 Chromium，覆盖助手主题/语言同步、发送/停止、补全流式输出、
输出转义、诊断位置、320px 紧凑视口和符号上下文面板等 13 项行为。测试结果会自动
加载项目使用的真实 HTML、CSS 和 JavaScript，不依赖后端服务。

> **注意**
>
> 测试中的 Vivado、Java 或模型调用需要相应的本机工具或密钥。缺少这些工具时，
> 相关测试会跳过或在报告中明确标出；不要将“测试通过”理解为已经验证了所有外部
> 工具链。

## 项目结构

```text
.
├── app/
│   ├── main.py                 # FastAPI 路由、静态资源、错误处理
│   ├── service.py              # 生成、审查、诊断等任务编排
│   ├── llm.py                  # OpenAI 兼容/Anthropic 客户端
│   ├── static/                 # Web 工作台、签名页、vendor 资源
│   ├── vivado/                 # .xpr、日志、RTL、XDC、工具链与打包
│   └── cli.py                  # keryx 命令行
├── ide/
│   ├── vscode/                 # VS Code 助手、Webview 和 VSIX
│   ├── intellij/               # IntelliJ 插件源码
│   └── vivado/                 # Vivado Tcl 菜单
├── tests/                      # 后端、Vivado 和回归测试
├── docs/                       # 设计、使用、测试和更新文档
├── examples/                   # 演练项目和示例
├── scripts/                    # 评测和辅助脚本
├── start.sh / start.bat
├── requirements.txt
└── .env.example
```

## 安全与限制

- Keryx 默认面向本机使用，**不启用认证**。不要把未加保护的实例直接暴露到公网；
- 可以通过 `KERYX_API_TOKEN` 启用 API Token，通过 `KERYX_HTTP_RATE_LIMIT_PER_MINUTE`
  启用 HTTP 限流，通过 `KERYX_AUDIT_ENABLED` 记录访问审计；
- 服务端不执行用户提交的代码。`keryx run-tests` 在显式确认后于临时目录中运行测试，
  默认尝试使用 `unshare` 隔离网络；
- 模型输出属于不可信输入，必须经过测试和人工审查。静态评分不是安全认证；
- 模型请求会发送到你配置的服务。使用云端模型时，请先确认代码、日志和上下文是否
  允许外发；本地模型路由默认不会静默回退到云端；
- 光标上下文的调用关系是名称级静态解析，不处理动态派发、反射或重载；其他语言的
  规则检查是启发式的；
- IntelliJ 插件 0.3.0 只在本仓库保留源码，本环境没有 JDK 17、Gradle 和 IntelliJ SDK，
  未进行真实构建；
- Vivado 诊断默认不运行综合/实现，不替代完整的时序分析和硬件验证；EGO1 打包也不会
  自动决定烧录哪一组 bit/hex。

## 文档

- [使用指南](docs/使用指南.md)：安装、三个主要界面、VS Code 快捷入口和工作流；
- [模型接入](docs/模型接入.md)：平台预设、Key、Anthropic Messages、代理和模型路由；
- [Vivado 工程诊断](docs/Vivado工程诊断.md)：工程、日志、RTL、XDC、真实工具和打包；
- [课程设计报告](docs/课程设计报告.md)：问题、开发过程、实践设置、结果分析和工程日志；
- [开发教材](docs/开发教材.md)：从终端、HTTP、模型到 Keryx 代码的入门教材；
- [PPT 演示材料](docs/PPT演示材料.md)：产品演示的叙事、转场、逐页脚本和 Planlist；
- [审优答辩口述与演示](docs/审优答辩口述与演示.md)：21 页逐页口述、现场演示步骤和 Vivado 补充页；
- [设计报告](docs/设计报告.md)：工程历史、需求、架构、详细设计和安全；
- [测试报告](docs/测试报告.md)：当前测试结果、环境说明和已知限制；
- [更新说明](docs/README.md)：历史版本和逐次变更；
- [零基础学习路线](docs/零基础学习路线.md)：适合第一次接触项目的读者。

## 参与开发

提交问题或修改前，建议先阅读相关设计和使用文档，并运行对应的测试。修改前端资源后，
请至少运行一次 `npm run test:webview`；修改后端后，请运行相关的 `pytest` 用例。
项目使用 MIT 许可证，欢迎通过 Issue 和 Pull Request 参与改进。

## 许可证

Keryx 使用 [MIT 许可证](LICENSE)。浏览器端第三方资源的许可证见
[`app/static/vendor/NOTICE.md`](app/static/vendor/NOTICE.md)。
