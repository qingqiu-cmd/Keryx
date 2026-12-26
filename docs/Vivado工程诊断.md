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
.xpr
  ├─ 文件集（DesignSrcs / Constrs / SimulationSrcs）
  ├─ 器件、顶层、缺失必需文件
  └─ EGO1 产物盘点
        ↓
vivado.log
  ├─ 按 ERROR/CRITICAL WARNING/WARNING 分组
  ├─ 已知规则 → 根因候选
  ├─ 其他错误 → 级联 / 后续错误
  └─ 噪声 → 单独计数，不混进诊断
        ↓
RTL
  ├─ 模块定义、端口、实例
  ├─ 模块图
  └─ 端口不匹配 / 重复模块 / 未连接输入
        ↓
XDC
  ├─ PACKAGE_PIN / IOSTANDARD
  ├─ create_clock
  └─ 重复引脚 / 冲突 / 未约束目标
        ↓
真实工具（可选）
  ├─ xvlog：编译设计源
  ├─ xelab：elaborate 顶层
  ├─ report_methodology：方法学规则
  └─ check_timing：约束覆盖/时序检查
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

- 模块重复定义；
- 顶层模块缺失；
- 实例连接了目标模块不存在的端口；
- 同一个端口被重复命名连接；
- 目标模块输入端口可能遗漏；
- 位置端口数量超过目标端口数量。

17 个模块、16 条实例关系的真实 CPU 工程检查结果是没有明显端口连接问题。这个结果用于降低误报，不用于宣称“逻辑完全正确”。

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
- WSL 中通过 `cmd.exe` 调用；
- 只做编译/elaborate，不运行综合和实现；
- 工作目录在 `data/vivado_runs/` 下，结束后清理；
- 结果保存 exit code、耗时、stdout/stderr 摘要和 ERROR 原文行。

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
- 当前工程路径来自 `get_property DIRECTORY` / `NAME`；
- 菜单打开 `http://127.0.0.1:8000/workspace`，不伪造分析，也不上传工程；
- 安装器写入用户级和安装级两份 `Vivado_init.tcl`，升级 Vivado 后重新执行即可。

这部分属于“Vivado 自定义命令 + 浏览器工作台”的集成，不是把整个聊天窗口嵌进 Vivado。
它目前不把整个工程源码注入生成提示词，生成/审查仍由工作台完成。

## 6. 当前边界

明确不做：

- 不替代 Vivado 做综合、布局布线、时序收敛；
- 不自动选择 EGO1 应该烧录哪一对 `.bit/.hex`；
- 不把 `.bit` 当成程序镜像；
- 不声称仅凭日志能判断所有硬件问题；
- 不做 Rust 内核方向。

当前已完成：

1. 真实工程的读取与证据模型；
2. 日志根因/级联/噪声；
3. RTL/XDC 跨文件检查；
4. 真实 `xvlog/xelab` 调用；
5. 真实 `report_methodology`、`check_timing`；
6. EGO1 确认式 manifest/ZIP 打包；
7. Web/CLI/API/VS Code/Vivado Tcl 菜单入口；
8. 真实 CPU 工程回归测试；
9. 终端式日志展示和结构化报告排版。

## 7. 你可以怎么验证

```bash
cd /mnt/d/TheSubmission/software_design
source .venv/bin/activate

# 静态 + 日志
keryx vivado "D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr"

# 加真实工具
keryx vivado "D:/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr" --run-tool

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
4. 勾选“调用 Vivado xvlog/xelab”；
5. 点击“检查工程”。

## 8. 低基础学习时只需要抓住的五件事

你不需要先学完 Vivado 全部内容，先抓住：

1. `.xpr` 是工程入口，不是源码文件；
2. `vivado.log` 是过程输出，最后一行不等于根因；
3. Verilog 模块/端口是“跨文件连接”的关键；
4. XDC 把顶层端口绑定到物理引脚和时钟；
5. “真实工具通过”比“模型说没问题”更可信。

后续如果继续做 Vivado，可再补：

- `report_cdc`（跨时钟域）；
- 真实的综合/实现运行时序报告和功耗报告；
- EGO1 虚拟板工程的直接导入/自动化适配；
- 把方法学/时序问题与 RTL 修改建议关联起来。

这些能力比“多接几个大模型”更难，但也更接近真实工程价值。

## 9. 参考

- Vivado Design Analysis (UG906): <https://docs.amd.com/r/en-US/ug906-vivado-design-analysis>
- Vivado 工程文件与 Tcl 命令以当前安装的 2024.2 文档为准。
- 本机虚拟板说明：`D:\CPU_Design\CPU_Learn\sandbox\loongarch_sim\README.md`。
