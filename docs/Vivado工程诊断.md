# Vivado 工程诊断：从“日志最后一行”到“可验证根因”

这份文档解释 Keryx 的 Vivado 主线功能，以及为什么它和“通用大模型问答”不是同一种东西。

## 1. 要解决的问题

用 Vivado 做 CPU/FPGA 工程时，失败经常不是一个孤立错误：

- 日志里会有几十个 ERROR；
- 同一个错误会重复出现；
- 有的 ERROR 是上游环境问题的**级联结果**；
- 还有大量 filemgmt 之类的**噪声警告**；
- 只看最后一行，很容易修错方向。

本工具要回答的问题不是“请帮我改代码”，而是：

> 当前工程到底坏在哪里？证据是什么？哪些是根因，哪些是级联？以及，真实 Vivado 工具链是否也看到同样的问题？

## 2. 为什么它不只是模型封装

工具先读取真实工程现场，再让模型（如果配置了）做解释。核心证据来自三处：

1. 真实 `.xpr`、`vivado.log`、RTL、XDC；
2. 真实 Windows Vivado 的 `xvlog` / `xelab`；
3. 真实工程文件和工具输出的原文。

大模型不是唯一能力来源；离线也可以完成工程/日志/RTL/XDC 检查。真实工具检查不依赖模型。

## 3. 处理链

```text
单个 .v/.sv ──→ 真实 xvlog ──→ 文件/行/列/错误码/原始行
                               └─→ 点击错误查看源码

.xpr
  ├─ 文件集（DesignSrcs / Constrs / SimulationSrcs）
  ├─ include 目录、define、器件、顶层、缺失必需文件
  └─ EGO1 产物盘点
        ↓
vivado.log
  ├─ 按 ERROR/CRITICAL WARNING/WARNING 分组
  ├─ 已知规则 → 根因候选
  ├─ 其他错误 → 级联 / 后续错误
  └─ 噪声 → 单独计数，不混进诊断
        ↓
RTL
  ├─ 模块定义、端口、参数、信号、实例
  ├─ 模块图、未解析模块、include 缺失
  └─ 端口/位宽/参数/多驱动补充检查
        ↓
XDC
  ├─ PACKAGE_PIN / IOSTANDARD
  ├─ create_clock
  └─ 重复引脚 / 冲突 / 未约束目标
        ↓
真实工具
  ├─ xvlog：编译设计源
  ├─ xelab：elaborate 顶层（必须有执行证据）
  ├─ report_methodology：方法学规则
  └─ check_timing：约束覆盖/时序检查
        ↓
结构门禁
  ├─ verified：模块层级 / 实例关系 / 数据通路 / 离线 .drawio
  ├─ blocked：隐藏结构，进入错误诊断
  └─ unverified：明确“结构未验证”，不输出结构
        ↓
EGO1
  ├─ 产物盘点
  └─ 用户确认后生成带 manifest 的 ZIP
```

## 3.1 报告怎么读（给初学者）

报告故意分成几层，先看人话，再看证据：

| 报告里的说法 | 你可以这样理解 |
| --- | --- |
| 摘要 | 最可能的原因和检查结论 |
| 说明 | 问题的具体含义 |
| 解决步骤 | 开始之前 → 编号步骤 → 完成后（Stripe Docs 式结构） |
| 忽略条件 | 什么情况下暂时不影响当前工作 |
| 证据 | 原始日志行，用来核对“为什么这样说” |
| 高级 | 规则 ID、原始标题、类别、完整报告和命令输出 |

几个容易混的词：

- **最可能的原因**：以前叫“根因候选”。意思是“根据目前的证据，最像源头的那一条”，不是永远正确的结论。
- **跟着出现的报错**：以前叫“级联错误”。上面的问题发生后，后面被带出来的一串报错。
- **重复提醒**：以前叫“噪声”。比如同一条文件刷新提示出现几百次，通常可以先不看。
- **规则检查**：Vivado 的 `report_methodology`。检查设计是否符合推荐做法。
- **时序检查**：Vivado 的 `check_timing`。检查时钟、输入/输出延迟有没有设置完整。
- **综合**：把 Verilog 描述变成真实电路的过程。**综合结果**就是工程里已经跑过一次综合留下的结果（synth run）。
- **约束**：告诉 Vivado 某个端口接在哪个物理引脚、时钟周期是多少。XDC 是约束文件。
- **bit 文件**：烧到开发板里的硬件配置文件，不是 CPU 程序。
- **hex 文件**：CPU 要执行的程序。

写作和排版参考 GitHub：**摘要 → 问题卡片 → 开始之前 → 解决步骤 → 完成后 → 忽略条件 → 证据 → 高级**。修复步骤参考 Stripe Docs：先写前提，再给编号步骤，最后说明完成后怎么确认。术语第一次出现时尽量用括号解释，不把内部规则 ID 放在最显眼的位置。

## 3.2 项目索引与 AI 上下文

RTL 解析优先使用 tree-sitter 解析模块、端口、参数、信号和实例，解析失败时回退到正则。检查结果中的 `project_index` 包含：

- 顶层模块；
- 文件与模块数量；
- 模块的端口、参数、信号、实例；
- 可检索的符号列表；
- 使用正则回退时仍可用的源码文件。

`POST /api/vivado/context` 在这个索引上做混合检索，返回一个有字符预算的上下文包，包含相关模块、端口、引脚/时钟约束、日志根因、诊断问题和相关规则。

检索过程分四步：

1. **词法排名**：对模块、端口、参数、信号、实例、约束、日志和问题片段做 BM25；
2. **结构排名**：用模块/实例图、精确符号名、查询意图（错误、端口/约束、模块接口、层级、测试、文档）计算结构分数；
3. **RRF 融合**：在线级候选上做 Reciprocal Rank Fusion，而不是只看全模块相似度；
4. **语法感知后处理**：命中端口/信号/实例时补出模块声明，命中实例时补出目标模块，命中约束时补出顶层模块；最后按字符预算截断。

响应里的 `retrieval` 字段会给出意图、候选数、词法/结构/RRF 的前几名和检索耗时；`cache_hit` 表示是否命中短时缓存。真实 CPU 工程当前约 633 个片段、检索约 10–12ms（不含 Vivado 分析），AI 提示词和外部 agent 可以直接使用 `text`。

## 3.3 流式检查与取消

`POST /api/vivado/review/stream` 使用 SSE 返回：

- `progress`：工程、日志、RTL、XDC、编译、规则时序阶段；
- `partial`：静态检查完成后的部分报告，工具和规则/时序仍未运行；
- `result`：完整结果；
- `error` / `cancelled`：失败或用户取消。

浏览器端在表单下方显示进度和“取消”按钮。取消会设置取消事件，工具子进程会尽力终止；静态部分结果仍保留在页面上。工具调用仍受 `KERYX_VIVADO_TIMEOUT` 限制，失败后可以重新运行。

## 3.4 权限边界

`GET /api/health` 的 `permissions` 字段声明：

```json
{
  "read_project": true,
  "run_local_tools": true,
  "write_project_files": false,
  "auto_apply_suggestions": false,
  "requires_confirmation": ["vivado_bundle", "generate_code_insert"]
}
```

默认流程是只读诊断；生成代码需要明确触发；EGO1 导出必须经过确认。Vivado 检查只运行临时目录里的编译和只读报告，不写回工程。

## 3.5 单文件诊断：项目坏了，也能先定位一个文件

单文件诊断只调用真实 `xvlog`，不加载工程的其它文件，也不运行 `xelab`：

```bash
keryx vivado-file "D:/CPU_Design/.../rtl/alu.v"   --xpr "D:/CPU_Design/.../vivado_project/pipeline_cpu.xpr"
```

- 入口：Web 的“Vivado 工程”页、`POST /api/vivado/file`、`keryx vivado-file`；
- 文件即使不属于当前 `.xpr`，也可以单独诊断；
- 可选 `.xpr` 只用来读取 include 目录、define 和显示相对路径，不要求工程能通过；
- `.xpr` 读取失败时会退回文件所在目录，并在结果中说明，不伪造工程验证；
- 只接受 `.v/.sv`，不读取或执行其它类型文件；
- 工具没有给出列号时，Keryx 会尝试用错误原文中带引号的符号在源码行中定位，并标记为
  `derived-from-tool-token`；找不到就保持 0，不猜列号。

真实的 xvlog 原文会保留错误码、文件、行号和完整原始行。例如：

```text
ERROR: [VRFC 10-4982] syntax error near 'endmodule' [D:/.../top.v:7]
ERROR: [VRFC 10-2989] 'missing_signal' is not declared [D:/.../top.v:2]
ERROR: [VRFC 10-3195] cannot open include file 'not_there.vh' [D:/.../top.v:1]
```

单文件通过只说明这个文件能被 xvlog 解析；它不代表整工程能 elaboration。

## 3.6 真实工具证据与错误归因

全项目检查运行：

```text
xvlog --sv --work worklib -i ... -d ... 设计源...
xelab worklib.<top> -s keryx_check -L unisims_ver -L secureip -L xpm
```

实现细节：

- 通过 `KERYX_VIVADO_HOME/settings64.bat` 加载环境，WSL 经 `cmd.exe` 调用 Windows 工具；
- Vivado 的 `.bat` 包装器会结束当前批处理，所以 xvlog / xelab 都以 `cmd /c` 嵌套调用；
  批处理会检查退出码，并要求看到 `Starting static elaboration` / `Built simulation snapshot`
  一类证据才认为 xelab 真正执行；
- 如果 xvlog 已成功但 xelab 没有执行证据，工具结果直接判为失败，并给出
  `vivado.tool.xelab-not-run`，不允许“看起来通过”；
- 解析 `ERROR` / `CRITICAL WARNING` / `WARNING`，保留错误码和原始行；
- `VRFC 10-8530`（模块因前面错误被忽略）、`XSIM 43-3322`（顶层 elaboration 失败）
  会按级联处理；同一行上后续的编译器消息也会关联到该行第一个根因，避免把同一语法问题
  说成多个独立根因；
- `blocking=true` 只用于真实工具 ERROR 或明确的阻塞性静态结构问题；
- 真实工具通过后，静态规则中只有工具可能漏掉的“结构完整性”问题仍可阻断：重复模块、
  缺失顶层、缺失 include、多驱动；
- 位宽、未连接端口、参数名等静态补充项不会伪造成 xvlog 结论。真实 xvlog/xelab 对
  位宽不一致和多驱动常常不报错，这类静态提示会明确标注“需人工确认”。

错误码、文件、行号、列号和原始输出以工具输出为准；模型不参与事实判定，也不负责编造行号。

## 3.7 结构门禁、数据通路与离线 draw.io

结构识别只在完成真实全项目验证后进行。门禁有三种状态：

| 状态 | 条件 | 结果 |
| --- | --- | --- |
| `verified` | xvlog + xelab 通过、Vivado 版本已验证、没有阻塞项 | 输出模块层级、数据通路和 `.drawio` |
| `blocked` | 工具失败，或存在阻塞性结构问题 | 不输出模块/实例结构，不生成图，跳到错误诊断 |
| `unverified` | 没有运行真实工具、xelab 未确认，或版本未验证 | 明确显示“结构未验证”，不输出结构 |

只要门禁不是 `verified`，顶层的 `modules` 和 `module_graph` 都是空的，结构对象会列出
原因；不会先展示一部分结构再让用户误以为完整。没有阻塞性错误但门禁为 `verified` 时，
warning 仍可附在结构结果里，但不掩盖阻塞错误。

结构内容：

- 顶层、模块、文件/行号、端口、参数、信号、实例和实例连接表达式；
- 父模块到子模块的实例关系；
- 数据通路的节点、边、所属模块分组，以及无法确定方向的连接列表；
- 数据通路只把**同一模块内同名简单信号**的 source→sink 端口画成边。复杂表达式、
  位选和方向不完整的连接不会编造方向，而是进入 `uncertain`；
- 当前真实 CPU 工程得到 17 个模块、16 条实例关系、25 个数据通路节点、74 条连接，
  另有 56 条未推断关系。这些数字是本次真实工程输出，不是固定承诺。

`draw.io` 使用本地生成的 `.mxfile`，不依赖 CDN 或付费渲染服务：

- 一个 `.drawio` 文件内含两个 diagram：`项目模块结构` 和 `数据通路`；
- 模块节点和边来自已通过门禁的结构，节点带真实文件/行号；
- 模块层次图采用自顶向下树形布局：父模块居中于子树、同级等距；节点字体 16.5/12.5/12px，
  实例边标签 12px；
- 数据通路图采用从左到右的分层信号流：输入端口在左、输出端口在右；长连接走顶部/底部总线
  通道，避免穿过节点；同一对节点的多条信号合并，端口名已经在节点上时不再重复标边；
- 图内不放验证段或方法段，也不放图例；只保留模块、实例、端口、信号等必要标注；
- 生成文件保存在 `data/vivado_diagrams/<工程>_<hash>.drawio`；
- Web 提供“下载 .drawio”，API 为 `GET /api/vivado/diagrams/<id>`；
- 文档图片使用 diagrams.net 静态查看器核对生成文件；Keryx 不在页面内嵌 draw.io 编辑器，
  下载后用本机客户端打开或编辑；
- EGO1 示例：[`docs/examples/vivado/keryx_ego1_structure.drawio`](examples/vivado/keryx_ego1_structure.drawio)；
- 真实 CPU 工程示例：[`docs/examples/vivado/pipeline_cpu-structure.drawio`](examples/vivado/pipeline_cpu-structure.drawio)；
- 真实工具版本、退出码和原始输出记录：[`docs/examples/vivado/real-tool-evidence-2026-12-26.txt`](examples/vivado/real-tool-evidence-2026-12-26.txt)。

![模块层次图](screenshots/vivado-module-hierarchy.png)

![数据通路图](screenshots/vivado-data-path.png)

## 3.8 初学者错误卡片与源码修改指引

错误卡片不再只是“贴出工具原文”，而是按初次使用者的操作顺序重新组织：

- **先根因，后级联**：同一严重级别下，根因卡片排在级联卡片前面；“跳到第一个阻塞错误”会先到根因。
- **修改方法高亮**：根因卡片显示“修改方法”，给出开始之前、改前代码、改后代码、按步骤修改、为什么这样改、完成后和注意项。
- **源码按修改位置定位**：点击错误后，源码预览同时标出错误行、修改行和根因行；如果修改行与报错行不同，会优先滚动到修改行，并在顶部写出“错误行/修改行/根因行”。
- **级联不再单独改**：级联卡片明确说明“不是新的根因，不要先改这里指向的 module 行”，并列出前面的根因位置。
- **静态中文解释**：常见 `VRFC`/`XSIM` 错误码的解释、步骤和代码例子由人维护的规则库提供（`app/vivado/plain.py`、`app/vivado/tool_errors.py`），不是每次临时调用模型生成；模型只在用户显式请求 AI 解释/生成时参与。
- **字号和层级**：错误标题、正文、修改方法和修改步骤使用更大的字号与更明确的颜色层级，方便第一次阅读时抓住重点。
- **操作按钮可点击性**：灰底次要按钮、迷你按钮、预设 chip 和根因位置按钮统一改为绿色，避免被误认为不可点击的标签；主操作保留主按钮样式，危险操作保留红色。

当前重点覆盖 `VRFC 10-1280`（`wire` 在 `always` 中赋值）、`VRFC 10-8530`（模块被忽略的级联）、`VRFC 10-4982`、`VRFC 10-2989`、`VRFC 10-3195`、`VRFC 10-2063`、`VRFC 10-3180`、`VRFC 10-8549`、`VRFC 10-3609` 和 `XSIM 43-3322`。没有命中的错误仍保留原始工具输出，但不会用模型猜根因。

![初学者根因卡片](screenshots/vivado-beginner-issue.png)

![源码预览中的修改方法](screenshots/vivado-beginner-source.png)

![绿色阻塞门禁按钮](screenshots/vivado-green-gate-button.png)

### 3.9 设计检查、仿真 / TB 检查和错误知识库

真实工具链现在分两段：

1. **设计检查**：使用 `sources_1`，编译设计源并 elaboration 设计顶层；
2. **仿真 / TB 检查**：如果 `run_simulation` 打开且有 `sim_1` 顶层，编译“设计 + 仿真”文件，
   再 elaboration 仿真顶层。

两步是独立的。设计检查通过、TB elaboration 失败时，错误会标为 `scope=simulation`，并阻断
结构门禁；它不会被误报成设计模块错误，也不会因为设计通过就隐藏 TB 问题。修复 TB 后重新检查，
结构门禁才会恢复。配置入口：

- Web：在“检查配置”抽屉的“日志与工具选项”里保留“仿真 / TB 检查（sim_1）”，
  需要运行期检查时再勾选“运行仿真（xsim）”；
- API：`POST /api/vivado/review` 的 `run_simulation=true`，可选
  `run_simulation_runtime=true`；
- CLI：`keryx vivado ... --run-tool --run-simulation --run-simulation-runtime`。

`app/vivado/error_catalog.py` 是确定性的 Vivado 错误知识库，当前记录 39 个工具/日志错误码，
覆盖 xvlog/xelab、XSim 编译/运行、综合、实现、约束、时序、IP/Block Design、GCC/Spawn 和许可证；
另有 35 个静态/报告规则。每条包含阶段、分类、根因/级联、逐步修复、忽略条件和参考文档。
工具解析器、日志根因解析和初学者错误卡片都读取同一份库。详细列表见
[Vivado 错误知识库](Vivado错误知识库.md)。

Testbench 流程示例见 [Vivado 学生学习流程](Vivado学生学习流程.md)：负例 `VRFC 10-3180`
（Testbench 端口名拼错）、`XSIM 43-4099`（设计文件缺 timescale）会给出文件/行号和修复步骤，
修好后最终无错误卡片、结构验证通过。

### 3.10 真实综合 / 实现 / DRC / 时序（默认不运行）

这一层和快速 xvlog/xelab 检查分开，默认不启动。点击“综合 / 实现”后：

1. 复制工程到 `data/vivado_runs/implementation-*`；
2. 在副本上真实执行 `synth_1`、`impl_1 -to_step write_bitstream`；
3. 打开实现结果，生成 `report_drc`、`report_timing_summary`、`report_methodology`、
   `check_timing`；
4. 解析 Synth/Place/Route/DRC/Timing 错误、bitstream 结果、WNS/TNS/WHS/THS、
   DRC 规则、方法学和 check_timing；
5. 把临时副本中的文件路径映射回原工程；源码预览仍指向原工程；
6. 删除临时副本。

API 为 `POST /api/vivado/implementation`，CLI 为
`keryx vivado-implementation <xpr>`。默认超时
`KERYX_VIVADO_IMPLEMENTATION_TIMEOUT=900` 秒。Web 的按钮是独立的，不改变
“运行检查”的快速路径。真实小工程验证结果：write_bitstream 完成、DRC 0、
时序满足（WNS 7.907ns）、源工程 mtime/size 不变。

当前仍不自动启动完整综合/实现。已补充真实失败 holdout：短时钟 + 缺失引脚约束
会在临时副本上触发 `DRC NSTD-1`、`DRC UCIO-1`、`Timing 38-282` 和 write_bitstream
失败；当报告未生成时，结果显示 `DRC N/A` / `Timing Not generated`，恢复约束后
重新运行通过，源工程不变。

## 4. 真实案例

真实工程：`D:\CPU_Design\FiveStagedPipilineCPU_20261217_seg`

- 工程：`vivado_project/pipeline_cpu.xpr`
- 器件：`xc7a35tcsg324-1`
- 顶层：`fpga_top`
- 日志：工程根目录 `vivado.log`

日志结果：

```text
ERROR: 21
CRITICAL WARNING: 0
WARNING: 241
根因候选: [Vivado 12-13340] XSim 找不到 GCC ×13
级联: [Common 17-180] ×13, [USF-XSim-62] ×4, [Vivado 12-4473] ×4
噪声: [filemgmt 56-199] ×228
```

为什么说 `Vivado 12-13340` 更像根因：

- 它报告 XSim 找不到 GCC；
- 随后出现的外部程序启动失败 `Common 17-180`；
- 再往后才是 compile 失败 `USF-XSim-62` 和仿真失败 `Vivado 12-4473`；
- 最后这 21 个 ERROR 都可以被同一个上游环境问题解释。

工具没有把这 21 个 ERROR 都当成独立问题，而是：

- 显示根因候选；
- 把其余 ERROR 标成级联并给出 likely_cause；
- 把 228 条 filemgmt 警告标成噪声计数。

之后再做真实工具验证（使用已有 `synth_1`，只读打开工程）：

```text
xvlog + xelab: passed
exit code: 0

report_methodology: Checks found 0，违规规则 0 类
check_timing: no_input_delay=9，no_output_delay=38
              共 47 项 MEDIUM（9 + 38，均带 false_path）
```

这说明**RTL 编译/elaboration 本身没有报错**，日志中的失败更接近 XSim/GCC 环境问题，而不是 CPU 逻辑问题。
`check_timing` 的 47 项不是“47 个未知 Bug”，而是 9 个拨码/复位输入和 38 个 LED/七段输出没有 input/output delay，
但已经用 `set_false_path` 标为异步 I/O；报告保留 MEDIUM，提醒使用者确认这是预期约束。这就是“证据”和“猜测”的差别。

## 5. 各模块当前做了什么

### 5.1 `.xpr` 工程模型

读取 `FileSets`，解析：

- `$PPRDIR`、`$PSRCDIR`、`$PGENDIR` 等 Vivado 路径变量；
- DesignSrcs / Constrs / SimulationSrcs；
- TopModule、Part、文件是否存在；
- 设计源/仿真/约束计数；
- `VerilogDir`/include 目录、配置中的 `Verilog_Define`、源目录中的 `.vh/.svh`；
- `.bit` / `.hex` / `.xsa` / `.hwh` 文件清单。

### 5.2 日志分流

当前内置的已知规则里：

- `Vivado 12-13340` → 根因候选（XSim GCC 路径）；
- `USF-XSim-62`、`Vivado 12-4473` → 级联；
- `Common 17-180` → 在出现 GCC 相关警告时按级联处理；
- `filemgmt 56-199` → 噪声；
- `Synth 8-439`、`Synth 8-448` → 综合阶段的根因候选。

对未知 ERROR，工具会把时间上最早的 ERROR 当作保守候选，并明确标为候选，而不编造确定根因。

### 5.3 RTL 跨文件检查

这是轻量、保守的静态解析，不是替代完整 Verilog 解析器：

- 模块重复定义、顶层模块缺失；
- 当前源文件集中未解析的模块候选（库原语会跳过，真实工具仍是权威）；
- include 文件缺失；
- 实例连接了目标模块不存在的端口、参数名不存在；
- 同一个端口被重复命名连接；
- 输入端口可能遗漏、输出端口可能未连接；
- 位置端口数量超过目标端口数量；
- 两个数值位宽可确定的端口连接位宽不一致；
- 同一模块中多条 `assign` / 多个 `always` 块对重叠位产生多个驱动。

17 个模块、16 条实例关系的真实 CPU 工程静态检查没有明显问题；当前实现也没有把真实的
CPU 设计误报成多驱动。这个结果用于补充真实工具，不用于宣称“逻辑完全正确”。
`xvlog/xelab` 通常不会报位宽不一致和多驱动，因此这两类会明确标记为静态补充。

### 5.4 XDC 约束

- 同一端口/端口位多个 PACKAGE_PIN；
- 同一 PACKAGE_PIN 被多个端口占用；
- IOSTANDARD 冲突；
- `create_clock` 目标不在顶层；
- 时钟类端口没有 create_clock；
- 顶层端口没有 PACKAGE_PIN；
- XDC 引用顶层不存在的端口。

真实 CPU 工程有 50 条引脚约束、1 条时钟约束（`sys_clk_in`, 10 ns）和 3 条 false path。

### 5.5 真实 Vivado 工具链

在临时目录中调用：

```text
xvlog --sv --work worklib ...设计源...
xelab worklib.fpga_top -s keryx_check -L unisims_ver -L secureip -L xpm --debug typical
```

特点：

- 使用 Windows 的 `settings64.bat` 设置 Vivado 环境；
- WSL 中通过 `cmd.exe` 调用；xelab 通过嵌套 `cmd /c` 执行，避免被 xvlog 的批处理包装器提前结束；
- 只做编译/elaborate，不运行综合和实现；
- 编译/elaboration 命令会带 `-i` include 目录和 `-d` define；
- 工具输出解析到错误码、文件、行号、列号（无列号时按工具原文符号推导）和原始行；
- 必须看到 xelab 实际启动/生成 snapshot 的证据，否则即使进程退出码为 0 也判为失败；
- 工作目录在 `data/vivado_runs/` 下，结束后清理；
- 结果保存 exit code、耗时、stdout/stderr 摘要和 ERROR 原文行；
- 版本适配层当前只把 Vivado 2024.2 标为已验证；其它版本会明确提示未验证，并阻止结构输出。

### 5.6 方法学与时序检查

真实调用：

```text
open_project -read_only <xpr>
open_run <synth_run>              # 只用已有综合结果；不启动综合
report_methodology -file <rpt>
check_timing -verbose -file <rpt>
```

解析结果：

- `report_methodology` 的 `Checks found` 和规则表；
- `check_timing` 的 12 类检查计数、严重级别、受影响的端口/寄存器。

本机真实结果：

- `report_methodology`：`Checks found 0`；
- `check_timing`：`no_input_delay=9`（sw_pin[0..7] + sys_rst_n）、`no_output_delay=38`（LED/SEG），
  均为 `false_path` 标记下的 MEDIUM。

界面把这些信息放在“Vivado 自己的检查（规则 + 时序）”区域，不把它们混进 `vivado.log` 的最可能原因。
需要已有 `synth run`；没有综合结果时明确 skip，绝不偷偷启动综合。

### 5.7 EGO1 确认式打包

用户必须显式选择并确认：

- 必选：`.bit` + `.hex`；
- 可选：`.hwh` / `.xsa`（有则进入配置模式，否则标准模式）；
- 勾选“我确认这组文件用于 EGO1 虚拟板”。

打包前检查：

- 路径必须在工程目录内、类型/非空正确；
- `.bit` 文件头包含常见 bitstream 开头、器件字符串和顶层设计名时记录通过；
- 每个文件写 SHA256、大小、原始相对路径。

生成的 ZIP 包含：

```text
manifest.json
README.txt
artifacts/<bit>
artifacts/<hex>
artifacts/<hwh/xsa>   # 可选
```

`manifest.json` 记录：

- `schema`、`bundle_id`、创建时间、目标 `EGO1 / loongarch_sim`；
- 模式（standard/configured）；
- 用户确认标记；
- 所选文件、hash、大小；
- `.bit` 头检查结果；
- “这是打包，不是自动烧录”的边界说明。

工具**不会**自动选择哪一对 bit/hex，也不会自动导入/烧录虚拟板。

### 5.8 在 Vivado 内使用

通过 Vivado 的启动钩子 `Vivado_init.tcl`，可以把 Keryx 注册成 Vivado 内部菜单：

```text
Tools > Custom Commands
  ├─ Keryx: Check current project
  ├─ Keryx: Run methodology and timing checks
  ├─ Keryx: Generate code
  └─ Keryx: Open Keryx
```

实现方式：

- `ide/vivado/keryx_vivado.tcl` 定义 `keryx_current_xpr`、URL 编码、后端检查和菜单命令；
- `create_gui_custom_command` 在工具栏/菜单注册；
- 启动时清理遗留的四个 `Motocode` 自定义命令名；Vivado 的 `commands.xml` 会持久化旧菜单，
  只删这四个失效项，不触碰其它项目（例如 CPU 工程的 TB/PERF 仿真命令）；旧 CPU 菜单会继续保留；
- 当前工程路径来自 `get_property DIRECTORY` / `NAME`；
- 菜单打开 `http://127.0.0.1:8000/workspace`，不伪造分析，也不上传工程；
- 安装器写入用户级和安装级两份 `Vivado_init.tcl`，升级 Vivado 后重新执行即可。

这部分属于“Vivado 自定义命令 + 浏览器工作台”的集成，不是把整个聊天窗口嵌进 Vivado。
它目前不把整个工程源码注入生成提示词，生成/审查仍由工作台完成。

### 5.9 单文件诊断、严格门禁和 draw.io

- 单文件：Web 表单、`POST /api/vivado/file`、`keryx vivado-file`；独立真实 xvlog；
- 全项目：`POST /api/vivado/review` / `/review/stream`，真实 xvlog + xelab 后再检查结构门禁；
- 错误卡片：文件、行号、列号、错误码、原始证据、根因/级联、修改建议、下一步检验，
  点击后在 Web 内查看对应源码行并标出列；
- 运行中的全项目检查显示不可取消的模态遮罩“Keryx 正在努力检查项目中”；完成、错误、取消或
  异常后自动关闭，检查期间背景不可操作；
- 门禁：非 `verified` 时不返回模块/实例结构，不生成结构图；Web 显示门禁原因并可跳到
  第一个阻塞错误；
- 图：离线 `.mxfile`，两个视图；`data/vivado_diagrams/` 生成文件，Web 下载链接和
  `GET /api/vivado/diagrams/<id>` 同时可用；
- 测试：真实 CPU 工程、临时错误夹具、录制真实输出的解析测试和浏览器交互冒烟分开记录，
  不把夹具测试说成真实工具测试。

![运行检查模态遮罩](screenshots/vivado-checking-modal.png)

![Vivado 结构与 draw.io](screenshots/vivado-structure.png)

## 6. 当前边界

明确不做：

- 不替代 Vivado 做综合、布局布线、时序收敛；
- 不自动选择 EGO1 应该烧录哪一对 `.bit/.hex`；
- 不把 `.bit` 当成程序镜像；
- 不声称仅凭日志能判断所有硬件问题；
- 不做 Rust 内核方向。

当前已完成：

1. 真实工程的读取与证据模型（含 include/define 元数据）；
2. 日志根因/级联/噪声；
3. RTL/XDC 跨文件检查；
4. 真实 `xvlog/xelab` 调用，且 xelab 实际执行有证据；
5. 真实 `report_methodology`、`check_timing`；
6. EGO1 确认式 manifest/ZIP 打包；
7. Web/CLI/API/VS Code/Vivado Tcl 菜单入口；
8. 真实 CPU 工程回归测试；
9. 终端式日志展示和结构化报告排版；
10. 单文件真实 xvlog 诊断与可点击源码定位；
11. 工具错误归因到文件/行号/列号/错误码，并区分根因/级联；
12. 严格结构门禁、模块层级、实例关系和数据通路结构；
13. 离线 `.drawio`（模块结构 + 数据通路）生成、下载和 Web 入口。

## 7. 你可以怎么验证

```bash
cd /mnt/d/TheSubmission/software_design
source .venv/bin/activate

# 静态 + 日志
keryx vivado "D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr"

# 加真实工具；通过结构门禁后会生成 .drawio
keryx vivado "D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr" --run-tool

# 同时检查 Testbench
keryx vivado "D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr" --run-tool --run-simulation

# 只诊断一个文件，不要求整个工程通过
keryx vivado-file "D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/rtl/alu.v" \
  --xpr "D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr"

# 方法学/时序（需要已有 synth run）
keryx vivado "D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr" --run-reports

# 确认式 EGO1 打包
keryx vivado-bundle "D:/CPU_Design/.../pipeline_cpu.xpr" \
  --bit "D:/CPU_Design/.../bitstreams/fpga_top_main_seg.bit" \
  --hex "D:/CPU_Design/.../program/program.hex" --confirm
```

网页：

1. 打开 `http://127.0.0.1:8000/workspace`；
2. 左侧默认进入 `Vivado 工程`；
3. 选择 `pipeline_cpu`；
4. 在“检查配置”抽屉中勾选“编译检查（xvlog / xelab）”；需要检查 Testbench 时保留
   “仿真 / TB 检查（sim_1）”勾选；
5. 点击“运行检查”；
6. 结构通过门禁后会显示模块列表、数据通路统计和“下载 .drawio”；
7. 如果门禁阻断，点击“跳到第一个阻塞错误”，再点错误卡片的文件/行号查看源码；
8. 单文件诊断在左侧“单文件诊断”折叠区，不需要整工程先通过。

## 8. 低基础学习时只需要抓住的五件事

你不需要先学完 Vivado 全部内容，先抓住：

1. `.xpr` 是工程入口，不是源码文件；
2. `vivado.log` 是过程输出，最后一行不等于根因；
3. Verilog 模块/端口是“跨文件连接”的关键；
4. XDC 把顶层端口绑定到物理引脚和时钟；
5. “真实工具通过”比“模型说没问题”更可信。

本轮明确没有做、后续可再补：

- `report_cdc`（跨时钟域）；
- 真实的综合/实现运行时序报告和功耗报告；
- EGO1 / `loongarch_sim` 的文件交付、直接导入或自动化适配；
- 把方法学/时序问题与 RTL 修改建议关联起来。

这些能力仍属于后续阶段。本轮的范围是“错误定位 + 项目结构识别 + 严格门禁 + draw.io 可视化”。

## 9. 参考

- Vivado Design Analysis (UG906): <https://docs.amd.com/r/en-US/ug906-vivado-design-analysis>
- Vivado 工程文件与 Tcl 命令以当前安装的 2024.2 文档为准。
- 本机虚拟板说明：`D:\CPU_Design\CPU_Learn\sandbox\loongarch_sim\README.md`。
