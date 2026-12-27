# Keryx for VS Code

当前版本 **1.8.15**。这个扩展把本地 Keryx 后端接进 VS Code。扩展本身不直接调用云端服务，也不保存
API Key；模型配置全部在后端的 `.env` 里完成。

## 新的助手布局

扩展在活动栏提供 **Keryx** 视图，包含两种形态：

- **助手**：类似 Copilot/DSH 的聊天式侧边栏，顶部选择工作区，底部输入框显示当前文件 chip；可切换深色/浅色；右上角 `⤢` 在编辑器标签打开“大助手”；
- **工作区**：完整 Keryx 工作台，适合编辑代码；
- **大助手**：编辑器标签中的大聊天页面，左侧显示会话列表，右侧是聊天与输入框；
- 生成代码/测试时，“在 VS Code 打开”把结果放进 VS Code 编辑器；编辑时点击“在工作区编辑”或 `▣` 切换到工作台布局；
- 侧边栏和完整工作台都保留 Keryx 的配色和视觉语义。

## 功能

| 命令 | 作用 |
| --- | --- |
| `Keryx: 生成代码` | 输入需求，生成后在新文件打开，或插入光标处（可配置） |
| `Keryx: 在光标处补全` | 根据光标前最多 6000 个字符补全 |
| `Keryx: 审查选中代码` | 把问题写入 VS Code 的“问题”面板 |
| `Keryx: 为选中代码生成单元测试` | 在新文件中打开生成的测试 |
| `Keryx: 生成 API 文档` | 在新 Markdown 文件中打开文档 |
| `Keryx: 解释选中代码` | 生成解释 Markdown |
| `Keryx: 诊断错误信息` | 先用鼠标选中错误/堆栈，再运行诊断 |
| `Keryx: 分析当前文件的错误` | 列出当前文件的 VS Code 诊断并打开初学者错误路径分析 |
| `Keryx: 检查多个文件（跨文件）` | 选择文件/当前打开/整个工作区，检查跨文件问题，显示在“问题”面板并打开内置工作台 |
| `Keryx: 检查当前 Vivado 工程` | 在资源管理器中右键 `.xpr`，在内置编辑器打开并自动运行编译检查（xvlog/xelab） |
| `Keryx: 运行 Vivado 规则与时序检查` | 在内置编辑器打开并自动运行编译、report_methodology 和 check_timing |
| `Keryx: 打开 Keryx 助手` | 打开侧边栏助手/工作区双模式 |
| `Keryx: 在编辑器标签打开大助手` | 打开大助手聊天页面 |
| `Keryx: 在编辑器标签打开工作台` | 在编辑器标签打开完整工作台 |
| `Keryx: 查看连接状态` | 查看当前是 LLM 还是离线模式 |
| `Keryx: 打开光标上下文` | 在编辑器侧边打开当前符号的可折叠上下文面板（默认 `Ctrl+Alt+K`） |

还包含：

- 内联补全（`InlineCompletionItemProvider`），带防抖和取消检查；
- 代码审查结果写入 `DiagnosticCollection`，可以在“问题”面板查看；
- 状态栏显示 `LLM` / `离线` / `未连接`；
- 不提供 Keryx 暂存编辑区或覆盖写回，修改源代码请使用 VS Code 原生编辑器；
- 光标悬停 Hover、顶层声明 CodeLens（默认关闭，防止代码行上下跳动）、命令 `Keryx: 打开光标上下文`（`Ctrl+Alt+K`，macOS `Cmd+Alt+K`）、编辑器右键菜单；
- 诊断快速修复：在 C/C++ 等任意 VS Code 诊断的“快速修复”中选择 `Keryx：分析错误路径并给出修改方法`；
- 光标上下文面板：当前符号、调用关系、诊断、相关上下文、按需 AI 解读；区块可折叠并记忆状态；
- 命令面板、编辑器右键菜单、快捷键 `Ctrl+Alt+G`（macOS 为 `Cmd+Alt+G`）；
- Explorer 标题栏的“检查多个文件”入口；检查结果会写入独立的 `keryx-workspace`
  诊断集合，不会覆盖单文件审查的诊断。

## 光标上下文

在受支持的代码文件（Python、JavaScript/TypeScript、Java、C/C++）里：

- 把鼠标悬停在函数、方法、类、接口、变量或参数名上，会显示签名、类型、文档、调用计数和
  “打开完整上下文”链接；
- 顶层函数/类/接口/类型上方有 `Keryx 上下文` CodeLens（默认关闭，可在设置中开启）；
- 命令面板运行 `Keryx: 打开光标上下文`，或按 `Ctrl+Alt+K` / 右键菜单；
- 展开后在编辑器右侧打开 WebviewPanel，支持折叠全部、跟随光标/固定当前符号、定位、
  生成测试入口和打开完整助手。

悬停只调用确定性后端接口，不请求大模型；AI 解读在面板里按需点击，异步加载、可取消。
调用关系是名称级静态解析，TypeScript/Java/C++ 的类型信息不是完整类型检查；当前用例覆盖
支持的代码语言，Verilog 仍使用 Vivado 专用视图。

## 错误路径分析

Keryx 不替代编译器。VS Code 里的 `C/C++(141)` 一类诊断来自 C/C++ 扩展，Keryx 现在
可以读取它们并解释：

1. 把光标放在有问题的代码行，或在 Problems 面板中打开诊断；
2. 在错误气泡/Problems 的“快速修复”中选择 **Keryx：分析错误路径并给出修改方法**，
   或在命令面板运行 `Keryx: 分析当前文件的错误` 后选择具体 Error/Warning；
3. Keryx 侧边栏会显示：给初学者的提示、错误路径（编译器如何理解代码 → 哪一步违反规则 → 证据）、
   最可能原因、编号修改方法、修改前后 GitHub 风格 diff、修改后验证和接下来检查。

Keryx 只提交诊断信息与当前文件（大文件取错误附近窗口），不会自动修改源文件；
修改后仍需用户自己确认并重新编译。当前为截图中的 C 顶层语句错误提供了离线规则。

## 跨文件项目检查

在 VS Code 中按 `Ctrl+Shift+P`，运行 `Keryx: 检查多个文件（跨文件）`，
然后选择：

1. 选择文件（可多选）：从工作区的源码和依赖清单中选择几个文件；
2. 当前打开的文件：检查当前编辑器里打开的相关文件；
3. 整个工作区：最多载入 80 个受支持文件。

扩展会收集文件内容，调用 `POST /api/workspace/review`，把结果写入“问题”面板，
并自动在内置 Keryx 编辑器标签打开 `/?workspace=<session>#workspace`。工作台会从后端内存会话
载入同一批文件和检查结果；会话 30 分钟后过期，不会写入 SQLite 历史。

可检查的类型包括：本地模块/相对导入缺失、跨文件导入的名称/默认导出缺失、
循环导入/循环 require、requirements/pyproject/package.json/pom.xml 的重复依赖
和版本冲突、Java 同包类重复与包路径不一致、C++ 本地头文件缺失和重复全局定义。
实际能力边界见项目根目录的 `docs/设计报告.md`（该文件不随 VSIX 打包）。

## Vivado 工程

在 VS Code 资源管理器中找到 `.xpr` 文件，右键选择：

- `Keryx: 检查当前 Vivado 工程`：打开 Keryx 工作台加载工程并运行静态/日志检查和 `xvlog/xelab`；
- `Keryx: 运行 Vivado 规则与时序检查`：在内置工作台再加 `report_methodology` 和 `check_timing`。

后端在临时目录中做真实编译和 elaboration，不会改写原工程，也不会自动运行综合/实现。
规则/时序检查使用工程里已有的综合结果，不会重新综合。

网页报告会展示：

- `.xpr` 工程、器件、顶层、文件集与缺失必需文件；
- `vivado.log` 的根因候选、级联错误和噪声去重，并保留原行证据；
- Verilog/SystemVerilog 模块、实例关系和端口连接问题；
- XDC 引脚/时钟/约束冲突；
- 可选的真实工具输出；
- EGO1 虚拟板 `.bit/.hex/.hwh/.xsa` 产物盘点。

> Vivado 分析需要后端与 Windows Vivado 在同一台机器上（WSL 下通过 `cmd.exe`
> 调用 `settings64.bat`）。具体环境变量见根目录 `.env.example`。

## 先启动后端

```bash
# 在项目根目录，Linux/WSL 可用
./start.sh

# 或激活虚拟环境后
source .venv/bin/activate
python -m pip install -r requirements.txt -e .
python -m uvicorn app.main:app --reload --port 8000
```

打开 `<http://127.0.0.1:8000>` 确认服务可用。VS Code 扩展默认连接
`http://127.0.0.1:8000`。

## 构建并试用

```bash
cd ide/vscode
npm install
npm test          # tsc + Chromium Webview 冒烟
npm run compile
```

`test/extension-host.test.js` 还需要本机 VS Code GUI 和后端，用于验证真实
`HoverProvider`、`CodeLensProvider` 与 `keryx.openSymbolInsight`。

然后用 VS Code 打开 `ide/vscode` 文件夹，按 `F5` 启动“扩展开发宿主”。
在新窗口里打开一个 `.py` / `.java` / `.js` / `.cpp` 文件，按 `Ctrl+Shift+P`，
搜索 `Keryx`。

也可以打包：

```bash
npm install -g @vscode/vsce
vsce package
```

项目根目录的 `ide/vscode/keryx-1.8.15.vsix` 是预构建版本（如果存在），
可以通过“扩展 → 从 VSIX 安装”安装。1.1.3 增加了诊断感知的调用关系；1.1.4 增加了 Keryx 编辑区；1.1.5 在项目检查报告右上角增加“在 Keryx 编辑区打开”，一键载入本次检查的全部文件；1.1.6 多文件改为打开“Keryx 编辑区”面板列出修改稿，不再批量弹出 Untitled 标签；1.1.7 语言默认自动识别，助手顶部增加“编辑当前文件”，会话侧栏明确标注当前对话不保存；1.1.8 修复助手 editFiles 消息未转发导致“编辑当前文件/编辑错误文件”无反应；1.1.9 修复编辑区视图首次加载竞态；1.2.0 限制编辑区同一时间只有一个修改稿编辑页和一个差异页，移除未写回修改稿需确认；1.3.0 拦截对暂存稿的 VS Code 任务/调试运行并提示先写回原文件；1.3.1 把大助手会话栏“打开完整工作台”改成醒目实心按钮；1.3.2 给左侧工作区会话栏加折叠箭头；1.3.3 助手入口默认展开工作台左侧工具目录；1.3.4 放大并强化所有自定义折叠按钮；1.4.0 修复大助手面板激活时“未打开支持的代码文件”的问题；1.5.0 接入 Chat Participant、内联快捷命令、右键子菜单和快捷键；1.6.0 增加 Quick CodeLens、诊断内联修复和内联建议载入编辑区；1.7.0 移除助手内嵌工作区和语言配置，网页端工作台保留；1.8.0 修复快捷入口误开 Copilot Chat，CodeLens/右键/热键改为打开 Keryx 助手视图；1.8.1 移除 Chat Participant 的提案字段 locations，消除 chatParticipantAdditions 报错；1.8.2 在助手生成的代码块右上角增加“复制完整代码”按钮。1.8.14 起移除 Keryx 编辑区、暂存修改稿和覆盖写回，源代码修改统一回到 VS Code 原生编辑器。

## 设置

| 设置 | 默认值 | 说明 |
| --- | --- | --- |
| `keryx.endpoint` | `http://127.0.0.1:8000` | 后端地址 |
| `keryx.enableInlineCompletion` | `true` | 是否启用内联补全 |
| `keryx.inlineCompletionDelay` | `300` | 内联补全防抖毫秒数 |
| `keryx.inlineCompletionTimeout` | `15000` | 内联补全 HTTP 超时；3B FIM 冷启动约 6 秒，默认 15 秒，最大 30 秒 |
| `keryx.generatedCodeAction` | `openNew` | 生成代码后新开文件或插入光标处 |
| `keryx.workspaceOpenBrowser` | `true` | 项目检查完成后自动打开内置 Keryx 工作台（字段名保留兼容） |
| `keryx.symbolHover` | `true` | 光标悬停显示符号签名/文档/调用摘要（不调用大模型） |
| `keryx.symbolCodeLens` | `false` | 顶层声明上方显示 `Keryx 上下文` CodeLens；会占用额外行并可能引起代码行上下跳动，默认关闭 |

修改后端地址后，状态栏会自动重新检测。

## 工作流建议

1. 先在网页或 VS Code 中选择“生成代码”，把需求写清；
2. 把生成的代码送进“审查”和“单元测试”；
3. 修正测试断言，再人工读一遍代码；
4. 只有通过测试和审查的代码才提交。

生成结果是不可信输入，不要把未经审查的代码直接放进生产分支。

## 限制

- 没有 Chat 侧边栏，生成命令使用一个单行输入框；
- 内联补全会自动采用第一个候选，质量有限时建议手动调用“在光标处补全”；
- 离线模式只支持内置任务和块级补全；
- 生成后的“问题”面板行号按当前文档计算；选中片段审查时，诊断会偏移到选区起始行；
- 模型语义能力完全取决于后端配置的 Provider；
- 项目检查只分析已载入文件，不下载依赖、不执行代码，也不替代编译器/类型检查器；
- 大型工作区超过 80 个候选文件时需要分批选择文件；
- Vivado 检查不运行综合、布局布线或时序收敛；RTL 端口检查是保守的轻量解析，最终以 xvlog/xelab 和 Vivado 报告为准；
- Vivado 日志根因规则不能覆盖所有 AMD 错误码；对未知错误会给出保守的“首个错误”候选，而不是编造根因。
