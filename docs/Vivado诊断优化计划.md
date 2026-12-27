# Vivado 诊断优化计划（基于评测建议）

目标：把 Vivado 错误从“保存一段中文说明”升级为**可结构化、可复现、可真实修复验证、可做保留评测**的诊断系统；确定性工具输出仍然是最重要的事实来源，LLM 只做候选整理/解释辅助，不判断对错和行号。

## 当前已完成

### 1. Testbench / 仿真单独成层

- `sim_1` 顶层解析；全项目检查先设计 `xvlog + xelab`，再编译“设计 + 仿真文件”并 elaboration 仿真顶层；
- 新增可选 xsim 运行层：`run_simulation_runtime` / `--run-simulation-runtime`；
- 解析 `$error`、`$fatal`、`UVM_ERROR`、`UVM_FATAL`、SystemVerilog assertion 失败；
- xsim 的 `$error` 进程退出码可能是 0，因此不能只看退出码；Keryx 会检查运行期输出；
- 运行期问题使用 `scope=simulation-runtime`，与编译/elaboration 的 `scope=simulation` 分开；
- 仿真编译、运行期问题都会阻断结构门禁；修复后重新检查才恢复；
- 真实例子：`$error` 运行期错误 → 修改 Testbench → xsim 通过；Testbench 端口 `.clock` → `.clk`；设计文件缺 timescale。

### 2. 结构化错误目录

`app/vivado/error_catalog.py` 当前记录 39 个工具/日志错误码（含 10 个原有工具码和 29 个目录条目），每个条目包含：

- 错误码、阶段、分类、难度、标签；
- 根因/级联、阻塞属性、兼容版本；
- 新手说明、修复步骤、忽略条件、参考文档；
- 最小复现、复现状态、来源（真实工具/官方文档）；
- 修复前/后、是否已验证修复；
- 规范化签名模板。

另有 35 个静态/报告诊断规则。真正的“最小复现和修复验证”只在真实 Vivado 运行通过后标记为 verified，不用“看起来正确”代替。

### 3. 规范化错误签名

- `issue_signature(code, phase, message, category)` 生成 `错误码|阶段|端口/模块/信号` 形式的稳定签名，例如：
  - `VRFC 10-3180|xelab|clock`
  - `VRFC 10-2063|xelab|no_such_module|u0`
  - `XSIM 43-4099|xelab|timescale`
- 原始完整日志仍单独保存在 `raw`、`evidence` 和日志文件中；签名不写死整段文案；
- 工具、运行期和日志解析都会附带 `signature`。

### 4. 真实修复验证

- `VERIFIED_FIXES` 只记录在临时副本上真实修复并重新运行通过的错误；
- 当前验证：Testbench 端口拼错、timescale 缺失、`$error` 运行期错误；
- 每次验证都要求：真实工具退出码为 0、原错误消失、没有新的阻塞错误；
- 回归测试直接复制示例工程到临时目录，修文件，重新检查，不能偷改原工程。

### 5. 保留评测（holdout）

- 干净真实工程：CPU 五级流水线工程，使用空日志隔离代码层，运行设计 + 仿真 + xsim，断言 0 误报、结构已验证；
- 错误真实工程：把 CPU 工程 Testbench 的 `.clk` 改成 `.clock`，断言 `VRFC 10-3180` 出现、结构阻断，修复后重新通过；
- 这些工程不参与本轮的规则文案编写，用作独立的误报/修复回归；
- 公开项目如 PicoRV32/Ibex/OpenTitan 的完整 holdout 需要单独处理许可证和工程体积，列入下一阶段。

### 6. 未分类和人工确认

- 不认识的工具码不再强行写成“编译/elaboration 错误”，而是显示“未分类工具错误”；
- `confidence=low`、`unclassified=true`，保留原始错误码、消息和位置；
- 错误卡片明确写“需要人工确认，Keryx 不会强行推断根因”；
- 日志中未知错误同样标为“未分类日志错误”。

### 7. 当前测试

- 真实 Vivado 2024.2：学生 Testbench 端口错误、timescale 错误、`$error` 运行期错误；
- 干净 CPU 真实工程 holdout 和 CPU Testbench 变异 holdout；
- 错误目录双语一致性、签名、未分类、修复验证标记；当前全量 **345 passed**，C 组 **36 项**。

### 8. 真实综合 / 实现 / DRC / 时序（用户确认的 B 方向）

- 新增独立的“综合 / 实现”动作，默认不运行；用户主动点击或在 API/CLI 调用后才启动；
- 在 `data/vivado_runs/` 下复制工程，**只对副本运行 Vivado**，源工程不写入；
- 真实执行 `synth_1`、`impl_1 -to_step write_bitstream`，再生成 `report_drc`、`report_timing_summary`、`report_methodology`、`check_timing`；
- 解析 Synth/Place/Route/DRC/Timing 错误、`write_bitstream` 结果、DRC 规则、时序 WNS/TNS/WHS/THS、方法学和约束检查；
- 结果页显示综合/实现状态、bitstream 是否完成、DRC/时序/方法学摘要和错误卡片，并明确“源工程未修改”；
- 问题文件路径会从临时副本映射回原工程，源码预览仍指向原文件；
- 新增 API `POST /api/vivado/implementation`、CLI `keryx vivado-implementation`、Web“综合 / 实现”按钮；
- 真实小工程验证：综合 + 实现 + write_bitstream 通过，DRC 0，时序满足（WNS 7.907ns），临时副本清理，源工程哈希/mtime 不变；
- 运行时间约 3–5 分钟（小工程），默认超时 900 秒，可配置；
- 当前仍不自动运行完整综合/实现，不改变原有快速 xvlog/xelab 检查。

### 9. 真实 DRC / 时序失败 holdout

- 在临时工程上真实制造失败：短时钟 + 移除引脚约束；
- 捕获 `DRC NSTD-1`、`DRC UCIO-1`、`Timing 38-282` 和 write_bitstream 失败；
- 失败时报告未生成明确显示 `DRC N/A` 和“报告未生成”，不伪装成通过；
- 恢复约束后重新运行通过；源工程不变；
- 验证：全量 **336 passed**，C 组 **36 项**。

### 10. 客户测试后的语法卡片修正

- `VRFC 10-4982` 是通用语法错误，卡片不再把“漏分号/括号”当成唯一原因；
- 首步检查 `always/alway`、`assign/module/begin/end` 等关键字拼写；
- 说明“根因”是错误链中的最早错误，不等于人工确认的唯一原因；
- 验证：全量 **337 passed**，C 组 **36 项**；Web 静态资源 **2.8.46**。

### 11. 客户测试后的源码按钮可见性

- 错误卡片文件位置改为带“查看源码”、代码图标、路径和箭头的按钮；
- 保持结构模块列表的紧凑链接；
- 验证：全量 **338 passed**，C 组 **36 项**；Web 静态资源 **2.8.47**。

### 12. 客户测试后的具体错误名字上提

- `VRFC 10-2989` 从原始消息提取 `ticky`，主卡片标题/说明显示具体标识符；
- 当前文件有相近已声明名字时提示 `tick`，但标注为“可能是拼写错误”；
- 验证：全量 **339 passed**，C 组 **36 项**；Web 静态资源 **2.8.48**。

### 13. 客户测试后的级联根因 chip 定位

- 级联根因 chip 只跳到错误卡片高亮，不打开顶部源码；
- 主结果区和源码预览内都生效；
- 验证：全量 **340 passed**，C 组 **36 项**；Web 静态资源 **2.8.49**。

### 14. 上下文缓存与按需注入（客户测试后）

- 工程分析/候选索引仅按文件签名缓存；query 每次重排；
- 普通 Python 生成不再附带 `.xpr`；Verilog 或硬件 prompt 才使用；
- 后台预热、生成上下文 2500 字符、审查 4000 字符；
- 上下文耗时/缓存命中/字符数写入 `meta.context`，Web 显示徽章；
- 工作区索引保持一次性，启动增加进度通知，不随每次生成重载；
- 验证：后端 **344 passed**，C 组 **36 项**；扩展 1.8.15；Web **2.8.50**。

## 下一阶段（按优先级）

1. **公开保留集**：在许可证允许的情况下引入 PicoRV32、Ibex 或 OpenTitan 的裁剪版本；把真实日志去掉路径和隐私信息后归档；区分规则开发集和最终评测集；
2. **UVM/SVA 真实验证**：本轮 UVM/SVA 解析器有合成用例，真实 UVM 和 SVA 断言案例仍标为待补；
3. **通用修复验证器**：把“临时副本 + 补丁 + 重跑 + 退出码/原错误/新阻塞三项检查”抽成不依赖具体示例的 API；
4. **LLM 辅助层**：模型只生成候选说明、变异样例或未知错误摘要；必须由真实工具确认后才能标记 verified，未知情况保持“未分类/需要人工确认”。

## 参考与来源

- AMD [UG900 Logic Simulation](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation)
- AMD [UG901 Synthesis](https://docs.amd.com/r/en-US/ug901-vivado-synthesis)
- AMD [UG903 Constraints](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints)
- AMD [UG904 Implementation](https://docs.amd.com/r/en-US/ug904-vivado-implementation)
- AMD [UG906 Design Analysis](https://docs.amd.com/r/en-US/ug906-vivado-design-analysis)
- AMD [UG908 Programming and Debugging](https://docs.amd.com/r/en-US/ug908-vivado-programming-debugging)
- AMD [UG896 IP](https://docs.amd.com/r/en-US/ug896-vivado-ip)
- AMD [UG994 IP Subsystems](https://docs.amd.com/r/en-US/ug994-vivado-ip-subsystems)
- Xilinx [ross-ai-assistant · vivado-rtl-elaboration-analysis](https://github.com/Xilinx/ross-ai-assistant/tree/main/skills/vivado-rtl-elaboration-analysis)
- llm4hw [Towards LLM-based Root Cause Analysis of Hardware Design Failures](https://ar5iv.labs.arxiv.org/html/2507.06512)
- [VeriBugBench](https://export.arxiv.org/abs/2609.18022)
- [Dataset for LLM-aided explanations of EDA synthesis errors](https://zenodo.org/records/10937409)
- AMD 支持文章 [000036841 · 未声明信号线导致仿真失败](https://adaptivesupport.amd.com/s/article/000036841?language=en_US)

说明：本机 Vivado 2024.2 的 `data/msg/` 是二进制打包消息库，不能当纯文本语料直接抽取；仍然以官方文档、真实工具输出和可复现案例为准。
