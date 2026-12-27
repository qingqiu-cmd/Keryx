# Vivado 错误知识库

这是 Keryx 对 Vivado 错误的结构化记录，用于错误卡片、日志根因识别和后续回归测试。条目由人工维护，不是模型临时生成；真实工具确认后加入。

## 覆盖范围

- **39 个工具/日志错误码**：xvlog/xelab、XSim、综合、实现、约束、时序、IP/Block Design、许可证和环境；
- **35 个静态/报告诊断规则**：RTL、XDC、时序、工程文件和方法学；
- Testbench：支持 `sim_1` 顶层，先做设计检查，再编译设计+仿真并做仿真 elaboration；
- 每个工具码包含阶段、分类、根因/级联、新手说明、修改步骤、忽略条件和参考文档。

## 工具与日志错误码

| 错误码 | 阶段 | 分类 | 类型 | 新手标题 | 难度 | 来源 | 最小复现 | 参考 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `Common 17-55` | constraints | constraints | 根因 | set_property 没有匹配到对象 | beginner | official-doc |  | [UG903](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints) |
| `Constraints 18-5210` | constraints | constraints | 根因 | 没有可写出的约束 | beginner | official-doc |  | [UG903](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints) |
| `Common 17-180` | environment | environment | 级联 | 外部程序启动失败 | intermediate | official-doc |  | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `Common 17-345` | environment | environment | 根因 | Vivado 许可证未找到 | intermediate | official-doc |  | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `Vivado 12-13340` | environment | environment | 根因 | XSim 找不到 GCC 编译器 | intermediate | official-doc |  | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `DRC BIVC-1` | implementation | constraints | 根因 | Bank 的 I/O 电压标准冲突 | advanced | official-doc |  | [UG903](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints) |
| `DRC MDRV-1` | implementation | design | 根因 | 多个驱动源驱动同一网络 | advanced | official-doc |  | [UG904](https://docs.amd.com/r/en-US/ug904-vivado-implementation) |
| `DRC NSTD-1` | implementation | constraints | 根因 | I/O 标准未指定 | advanced | official-doc |  | [UG903](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints) |
| `DRC UCIO-1` | implementation | constraints | 根因 | 逻辑端口未约束 | advanced | official-doc |  | [UG903](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints) |
| `Place 30-58` | implementation | constraints | 根因 | I/O 布局不可行 | advanced | official-doc |  | [UG904](https://docs.amd.com/r/en-US/ug904-vivado-implementation) |
| `Place 30-640` | implementation | design | 根因 | RAMB 资源不足 | advanced | official-doc |  | [UG904](https://docs.amd.com/r/en-US/ug904-vivado-implementation) |
| `Place 30-99` | implementation | design | 根因 | 设计无法分割到多个 SLR（资源超限） | advanced | official-doc |  | [UG904](https://docs.amd.com/r/en-US/ug904-vivado-implementation) |
| `BD 41-759` | ip | ip | 根因 | Block Design 验证失败 | advanced | official-doc |  | [UG896](https://docs.amd.com/r/en-US/ug896-vivado-ip) |
| `IP_Flow 19-3664` | ip | ip | 根因 | IP 生成文件缺失 | advanced | official-doc |  | [UG896](https://docs.amd.com/r/en-US/ug896-vivado-ip) |
| `SIM.ASSERTION` | simulation | simulation-runtime | 根因 | 仿真断言失败 | intermediate | real-tool | 在 Testbench 中加入一个会失败的 SystemVerilog assertion | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `SIM.ERROR` | simulation | simulation-runtime | 根因 | 仿真运行期错误（$error / 断言） | intermediate | real-tool | examples/vivado_student_tb：在 counter_tb 中加入 #10 $error("...") | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `SIM.FATAL` | simulation | simulation-runtime | 根因 | 仿真运行期致命错误（$fatal） | intermediate | real-tool | 在 Testbench 中调用 $fatal | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `USF-XSim-62` | simulation | simulation | 级联 | 仿真编译步骤失败 | beginner | official-doc |  | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `UVM_ERROR` | simulation | simulation-runtime | 根因 | UVM 错误 | intermediate | official-doc | 运行一个带 UVM_ERROR 的 UVM testbench | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `UVM_FATAL` | simulation | simulation-runtime | 根因 | UVM 致命错误 | intermediate | official-doc | 运行一个带 UVM_FATAL 的 UVM testbench | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `Vivado 12-4473` | simulation | simulation | 级联 | 仿真运行失败 | beginner | official-doc |  | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `filemgmt 56-199` | simulation | simulation | 噪声 | 文件解析信息刷新警告 | beginner | official-doc |  | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `Synth 8-327` | synthesis | synthesis | 根因 | 推断出锁存器（Latch） | intermediate | official-doc |  | [UG901](https://docs.amd.com/r/en-US/ug901-vivado-synthesis) |
| `Synth 8-439` | synthesis | synthesis | 根因 | 综合时找不到模块 | intermediate | official-doc |  | [UG901](https://docs.amd.com/r/en-US/ug901-vivado-synthesis) |
| `Synth 8-448` | synthesis | interface | 根因 | 综合时端口连接不存在 | intermediate | official-doc |  | [UG901](https://docs.amd.com/r/en-US/ug901-vivado-synthesis) |
| `Synth 8-6014` | synthesis | synthesis | 噪声 | 未使用的时序元件被移除 | intermediate | official-doc |  | [UG901](https://docs.amd.com/r/en-US/ug901-vivado-synthesis) |
| `Timing 38-282` | timing | timing | 根因 | 设计未满足时序要求 | advanced | official-doc |  | [UG906](https://docs.amd.com/r/en-US/ug906-vivado-design-analysis) |
| `VRFC 10-2063` | xelab | module | 根因 | 模块未找到 | beginner | real-tool | tests/fixtures/vivado/xelab_missing_module.txt | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `VRFC 10-3180` | xelab | interface | 根因 | 端口不存在 | beginner | real-tool | examples/vivado_student_tb：把 TB 的 .clk 改成 .clock | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `XSIM 43-3225` | xelab | simulation | 根因 | 仿真顶层或设计单元未找到 | beginner | real-tool | 把 sim_1 的 TopModule 指向一个不存在的模块名 | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `XSIM 43-3322` | xelab | simulation | 级联 | 静态 elaboration 失败 | intermediate | real-tool | tests/fixtures/vivado/xelab_missing_module.txt 的顶层失败级联 | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `XSIM 43-4099` | xelab | simulation | 根因 | 模块缺少 timescale | beginner | real-tool | examples/vivado_student_tb：用 rtl/counter_no_timescale.v 替换 rtl/counter.v | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `VRFC 10-1280` | xvlog | procedural | 根因 | wire 不能在 always 中赋值 | beginner | real-tool | tests/fixtures/vivado/xvlog_10_1280_wire.txt | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `VRFC 10-2989` | xvlog | declaration | 根因 | 标识符未声明 | beginner | real-tool | tests/test_vivado_c_group.py 的未声明标识符夹具 | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `VRFC 10-3195` | xvlog | include | 根因 | include 文件缺失 | beginner | real-tool | tests/test_vivado_c_group.py 的缺 include 夹具 | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `VRFC 10-3609` | xvlog | module | 根因 | 模块重复定义 | beginner | real-tool | tests/test_vivado_c_group.py 的重复模块夹具 | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `VRFC 10-4982` | xvlog | syntax | 根因 | 语法错误 | beginner | real-tool | tests/fixtures/vivado/xvlog_syntax.txt | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `VRFC 10-8530` | xvlog | simulation | 级联 | 模块因前面的错误被忽略 | intermediate | real-tool | tests/fixtures/vivado/xvlog_syntax.txt（同一次 xvlog 输出中的级联） | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |
| `VRFC 10-8549` | xvlog | syntax | 根因 | 关键字位置错误 | beginner | real-tool | tests/fixtures/vivado/xvlog_syntax.txt（同一语法错误后的关键字级联） | [UG900](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation) |

### 重点新增

### XSIM 43-3225 · 仿真顶层或设计单元未找到

xelab 找不到仿真的顶层设计单元。可能是 Testbench 没有加入 sim_1、模块名大小写不对，或 sim_1 的 TopModule 指向了不存在的模块。

修复步骤：
1. 打开 .xpr 的 sim_1，查看 TopModule 的名称。
2. 对照 Testbench 源文件里的 module 名称，检查大小写和拼写。
3. 确认 Testbench 文件已加入 sim_1，且文件没有被移走或改名。
4. 保存后重新运行仿真检查。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation)

### XSIM 43-4099 · 模块缺少 timescale

设计里至少有一个模块带 `timescale，但被报告的模块没有。xelab 在检查仿真时间单位时认为不完整，因此停止 elaboration。

修复步骤：
1. 打开报错引用的设计文件（例如 counter.v）。
2. 在 module 声明前加上 `` `timescale 1ns/1ps ``。
3. 确认工程内其它设计文件使用相同的 timescale，或都明确写出。
4. 保存后重新运行检查和仿真。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation)

### SIM.ERROR · 仿真运行期错误（$error / 断言）

xsim 在运行 Testbench 时输出了 Error。可能是 $error、断言失败或运行期环境错误。xsim 的进程退出码有时仍然是 0，所以必须检查运行期输出是否有 Error/Fatal。

修复步骤：
1. 打开仿真输出，找到第一条 Error 以及紧随其后的文件/行号。
2. 结合实际时间、作用域和波形，确认是激励、断言还是被测设计的问题。
3. 修 Testbench 或设计后重新运行 xsim。
4. 确认退出码为 0，且运行输出不再有 Error/Fatal。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation)

### SIM.FATAL · 仿真运行期致命错误（$fatal）

Testbench 或设计调用了 $fatal，或者断言以不可恢复方式停止仿真。

修复步骤：
1. 查看 Fatal 文本和它前面的文件/行号。
2. 确认为什么条件触发了 $fatal 或断言。
3. 修正后重新运行 xsim。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation)

### SIM.ASSERTION · 仿真断言失败

SystemVerilog assertion 或 testbench 自带的检查条件在仿真中失败。

修复步骤：
1. 找到断言的标签、文件、行号和时间。
2. 查看断言涉及的信号和触发时刻。
3. 修正设计或激励，或更新断言条件。
4. 重新运行 xsim 确认没有新的断言失败。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation)

### UVM_ERROR · UVM 错误

UVM testbench 报告 UVM_ERROR。它通常是验证环境或被测设计在某个事务/检查点上违反了预期。

修复步骤：
1. 找到 UVM_ERROR 的 file(line)、时间、组件和消息 ID。
2. 查看对应的 transaction、scoreboard 或检查逻辑。
3. 修正 DUT 或验证环境后重新运行 UVM。
4. 确认没有新的 UVM_ERROR（UVM_WARNING 需按场景判断）。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation)

### UVM_FATAL · UVM 致命错误

UVM testbench 报告 UVM_FATAL，验证流程被立即终止。

修复步骤：
1. 找到 UVM_FATAL 的文件行、时间、组件和消息 ID。
2. 先处理更早的 UVM_ERROR 或环境错误。
3. 修正后重新运行 UVM。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation)

### Synth 8-439 · 综合时找不到模块

综合器找不到某个模块定义。可能是文件没有加入 sources_1、模块名/大小写不对，或 include/库路径缺失。

修复步骤：
1. 确认模块文件已加入 sources_1。
2. 检查模块名、文件名和大小写是否一致。
3. 如果是 IP 或厂商原语，确认库和 IP 文件已经生成并加入工程。
4. 保存后重新运行综合。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug901-vivado-synthesis](https://docs.amd.com/r/en-US/ug901-vivado-synthesis)

### Synth 8-448 · 综合时端口连接不存在

实例语句使用了目标模块不存在的端口名。可能是拼写错误、端口大小写不符，或实例使用了旧版本的子模块。

修复步骤：
1. 对照子模块的端口声明检查实例里的端口名。
2. 修正拼写和大小写，或删除多余的连接。
3. 确认子模块文件是最新版本。
4. 保存后重新运行综合。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug901-vivado-synthesis](https://docs.amd.com/r/en-US/ug901-vivado-synthesis)

### Synth 8-327 · 推断出锁存器（Latch）

综合器为某个信号推断了锁存器。通常是因为 always 组合逻辑没有覆盖所有分支，留下了未赋值的路径。

修复步骤：
1. 找到被报告的信号对应的 always 块。
2. 检查 if/else、case 是否覆盖所有分支。
3. 在组合时序块开头给默认值，或改为时钟驱动的时序逻辑。
4. 保存后重新运行综合。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug901-vivado-synthesis](https://docs.amd.com/r/en-US/ug901-vivado-synthesis)

### DRC MDRV-1 · 多个驱动源驱动同一网络

一个网络被多个源同时驱动，例如两个 always/assign 或端口同时驱动它。综合/实现无法决定最终值。

修复步骤：
1. 找到被报告的网络和所有驱动它的源。
2. 确认哪一个源应该真正驱动该网络。
3. 删除或断开其它驱动源。
4. 重新运行综合和实现。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug904-vivado-implementation](https://docs.amd.com/r/en-US/ug904-vivado-implementation)

### DRC NSTD-1 · I/O 标准未指定

有顶层端口没有设置 IOSTANDARD，写 bitstream 或布局布线时无法确定电气标准。

修复步骤：
1. 找到被报告端口对应的 XDC 约束。
2. 按开发板原理图设置正确的 IOSTANDARD（例如 LVCMOS33）。
3. 确认没有同一 Bank 的电压标准冲突。
4. 重新运行实现或写 bitstream。

可以忽略的情况：如果只是内部模块的调试端口，确认它不需要上板后再处理；最终上板仍必须设置。

参考：[https://docs.amd.com/r/en-US/ug903-vivado-using-constraints](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints)

### DRC UCIO-1 · 逻辑端口未约束

有顶层逻辑端口没有 PACKAGE_PIN 约束，布局布线/写 bitstream 时不知道它应该接到哪个物理引脚。

修复步骤：
1. 查看 DRC 报告里未约束的端口名。
2. 确认这个端口是否需要上板。
3. 需要的话，在 XDC 中添加 PACKAGE_PIN。
4. 重新运行实现或写 bitstream。

可以忽略的情况：如果端口只用于内部观察、不准备上板，需要明确说明设计意图。

参考：[https://docs.amd.com/r/en-US/ug903-vivado-using-constraints](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints)

### Common 17-55 · set_property 没有匹配到对象

约束/属性命令的 get_* 或对象表达式返回了空集合，命令不知道要修改谁。常见于端口名写错、对象尚未生成或约束顺序不对。

修复步骤：
1. 查看报错命令里的 get_ports / get_cells 目标和名称。
2. 确认顶层端口或单元在当前阶段确实存在。
3. 检查名称大小写和方括号写法。
4. 修正约束后重新运行。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug903-vivado-using-constraints](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints)

### Timing 38-282 · 设计未满足时序要求

实现后的设计仍有 setup/hold 等时序违例，不能把当前结果当作时序收敛。

修复步骤：
1. 打开 timing summary，找出 WNS/TNS 最差的路径。
2. 查看关键路径上的逻辑级数和时钟约束。
3. 优化流水线、约束或时钟方案。
4. 重新综合/实现并确认时序。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug906-vivado-design-analysis](https://docs.amd.com/r/en-US/ug906-vivado-design-analysis)

### IP_Flow 19-3664 · IP 生成文件缺失

工程引用了某个 IP 的生成文件，但该文件不存在。IP 可能未生成、生成失败，或工程被移动后路径失效。

修复步骤：
1. 查看报告里缺失的具体文件名。
2. 在 Vivado 中重新生成该 IP。
3. 确认 IP 输出目录仍在工程中。
4. 重新运行综合/仿真。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug896-vivado-ip](https://docs.amd.com/r/en-US/ug896-vivado-ip)；[https://docs.amd.com/r/en-US/ug994-vivado-ip-subsystems](https://docs.amd.com/r/en-US/ug994-vivado-ip-subsystems)

### BD 41-759 · Block Design 验证失败

Block Design 里有未连接的必需接口、地址冲突或参数错误，无法通过验证。

修复步骤：
1. 在 Vivado 中运行 Validate Design，查看具体报错。
2. 检查未连接接口、地址映射和时钟/复位。
3. 修正后重新验证并生成输出产物。

可以忽略的情况：如果这是有意为之，先记录设计意图并确认不会影响后续流程。

参考：[https://docs.amd.com/r/en-US/ug896-vivado-ip](https://docs.amd.com/r/en-US/ug896-vivado-ip)；[https://docs.amd.com/r/en-US/ug994-vivado-ip-subsystems](https://docs.amd.com/r/en-US/ug994-vivado-ip-subsystems)

## 已验证修复（真实工具重跑）

只有以下案例在临时副本中真实修复并重新运行通过后，才标记为已验证；其余条目的 `fix_verified` 保持 false。

| 错误码 | 案例 | 修复 | 回归 |
| --- | --- | --- | --- |
| `VRFC 10-3180` | student_tb_port_typo | 把 Testbench 实例端口 .clock(clk) 改成设计声明的 .clk(clk) | `tests/test_vivado_c_group.py::test_student_testbench_flow_finds_interface_error_and_recovers` |
| `XSIM 43-4099` | missing_timescale | 在缺少 timescale 的设计文件 module 声明前加 `timescale 1ns/1ps | `tests/test_vivado_c_group.py::test_missing_timescale_is_located_and_explained` |
| `SIM.ERROR` | student_runtime_error | 移除或修正触发 $error 的 Testbench 条件/激励 | `tests/test_vivado_c_group.py::test_runtime_error_requires_xsim_and_recovers` |

## 静态设计/时序诊断规则

这些规则由 Keryx 在不运行综合的情况下根据 RTL、XDC 和工程文件分析得到；它们和真实工具错误可以同时出现。

| 规则 | 标题 | 说明 |
| --- | --- | --- |
| `vivado.rtl.duplicate-module` | 模块重复定义 | 工程里有两个同名的模块，Vivado 不知道应该用哪一个。 |
| `vivado.rtl.missing-top` | 顶层模块未找到 | 工程设置里指定了顶层模块，但源码里没有找到它。 |
| `vivado.rtl.unknown-port` | 端口连接不存在 | 实例化子模块时，连接了一个子模块定义里没有的端口。 |
| `vivado.rtl.duplicate-port-connection` | 端口重复连接 | 在实例化子模块时，同一个端口写了两次连接。后面的连接可能覆盖前面的。 |
| `vivado.rtl.unconnected-input` | 输入端口未连接 | 实例化子模块时，有些输入端口没有连接。 |
| `vivado.rtl.too-many-positional-ports` | 位置端口数量超出 | 用位置方式连接子模块时，连接的数量超过了子模块的端口数量。 |
| `vivado.xdc.port-pin-conflict` | PACKAGE_PIN 冲突 | 同一个端口（或端口位）在 XDC 里写了两条不同的 PACKAGE_PIN 约束。 |
| `vivado.xdc.pin-conflict` | 引脚重复分配 | 多个端口被绑定到了同一个物理引脚。 |
| `vivado.xdc.iostandard-conflict` | IOSTANDARD 冲突 | 同一个端口组在 XDC 里用了不同的 IOSTANDARD。 |
| `vivado.xdc.unconstrained-top-port` | 顶层端口未约束 | 这个顶层端口在 XDC 里没有找到 PACKAGE_PIN 约束。 |
| `vivado.xdc.unknown-port` | 未知端口引用 | XDC 里的 get_ports 名称和顶层模块的端口名不一致。 |
| `vivado.xdc.clock-target-missing` | 时钟目标不存在 | create_clock 里的端口名在顶层模块里找不到。 |
| `vivado.xdc.missing-clock` | 缺少时钟约束 | 顶层有时钟输入，但 XDC 里没有对应的 create_clock。 |
| `vivado.xdc.no-constraints` | 缺少 XDC | 工程里没有 XDC 约束文件，引脚、时钟和时序检查都无法进行。 |
| `vivado.project.missing-file` | 文件缺失 | xpr 里引用了一个文件，但这个文件不在磁盘上。 |
| `vivado.timing.no_input_delay` | 输入端口缺少输入延迟 | 部分输入端口未设置输入延迟；这些端口已标记为不需要普通时序检查。 |
| `vivado.timing.no_output_delay` | 输出端口缺少输出延迟 | 部分输出端口未设置输出延迟；这些端口已标记为不需要普通时序检查。 |
| `vivado.timing.no_clock` | 寄存器缺少时钟 | Vivado 发现一些寄存器没有时钟，因此无法做正常的时序分析。 |
| `vivado.timing.loops` | 组合逻辑环路 | 组合逻辑里出现了反馈环，信号可能一直绕圈。 |
| `vivado.timing.multiple_clock` | 多时钟冲突 | 同一个寄存器时钟引脚上有多个时钟到达，Vivado 不确定该用哪一个。 |
| `vivado.timing.generated_clocks` | 生成时钟定义异常 | 生成时钟和它的源时钟之间可能存在环路或定义问题。 |
| `vivado.timing.partial_input_delay` | 输入延迟约束不完整 | 一个输入端口只写了 max 或 min 其中一个。 |
| `vivado.timing.partial_output_delay` | 输出延迟约束不完整 | 一个输出端口只写了 max 或 min 其中一个。 |
| `vivado.timing.unconstrained_internal_endpoints` | 寄存器缺少时序约束 | 一些寄存器的数据路径没有被时序约束覆盖。 |
| `vivado.timing.constant_clock` | 有时钟信号接成了常量 | Vivado 发现时钟信号可能接到了常量电平。 |
| `vivado.timing.pulse_width_clock` | 时钟缺少脉宽检查 | 这些时钟没有 setup/hold 检查，只做了脉宽检查。 |
| `vivado.timing.latch_loops` | Latch 环路 | Latch 的组合逻辑形成了环路。 |
| `vivado.report.skipped` | 规则/时序检查不可用 | 工程里没有已有的综合结果，或者 Vivado 报告命令没有跑成功。 |
| `vivado.methodology` | 规则检查发现违规 | Vivado 的方法学检查（report_methodology）发现了一条规则没有满足。 |
| `vivado.rtl.missing-include` | include 文件缺失 | 静态 RTL 检查发现源文件里有 `include，但当前工程的源文件目录和 include 搜索路径中都找不到这个文件。 |
| `vivado.rtl.multiple-driver` | 信号存在多驱动 | 同一个信号被多个 always/assign/子模块输出驱动。综合器无法确定最终值，仿真和综合结果也可能不一致。 |
| `vivado.rtl.port-width-mismatch` | 端口位宽不匹配 | 实例连接的信号位宽与子模块声明不一致。高位可能被截断，或低位补零，具体取决于方向和仿真/综合规则。 |
| `vivado.rtl.unconnected-port` | 实例输出端口未连接 | 子模块的输出端口没有连接到任何网络。之后可能需要这个结果时，会得到悬空值。 |
| `vivado.rtl.unknown-parameter` | 实例覆盖了不存在的参数 | 实例化时写了一个目标模块没有声明的参数名。Vivado 找不到它，参数覆盖不会生效，甚至直接报错。 |
| `vivado.rtl.unresolved-module-candidate` | 源码中没有找到子模块定义 | 实例引用了一个模块，但当前 sources_1 中找不到它的定义。可能是文件没有加入工程、模块名拼写错误，或使用了未生成的 IP。 |

## 一个错误如何进入知识库

1. 用一个真实工程或最小夹具复现，保留真实 Vivado 输出；
2. 在 `app/vivado/error_catalog.py` 记录错误码、阶段、原因、步骤、忽略条件和文档；
3. 让 `tool_errors.py` / `logs.py` / `plain.py` 通过统一入口读取，避免卡片和解析器各写一份；
4. 用真实工具测试“错误 → 修改 → 通过”，并把失败、修复后的结果都断言；
5. 同步中英文，确保 `plain`、`fix`、标题和报告不混用语言。

## 参考文档

- [AMD UG900 · Logic Simulation](https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation)
- [AMD UG901 · Synthesis](https://docs.amd.com/r/en-US/ug901-vivado-synthesis)
- [AMD UG903 · Constraints](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints)
- [AMD UG904 · Implementation](https://docs.amd.com/r/en-US/ug904-vivado-implementation)
- [AMD UG906 · Design Analysis](https://docs.amd.com/r/en-US/ug906-vivado-design-analysis)
- [AMD UG908 · Programming and Debugging](https://docs.amd.com/r/en-US/ug908-vivado-programming-debugging)
- [AMD UG896 · IP](https://docs.amd.com/r/en-US/ug896-vivado-ip)
- [AMD UG994 · IP Subsystems](https://docs.amd.com/r/en-US/ug994-vivado-ip-subsystems)
- [AMD 支持文章 000036841 · 未声明信号线导致仿真失败](https://adaptivesupport.amd.com/s/article/000036841?language=en_US)

具体错误示例和完整学生流程见 [Vivado 学生学习流程](Vivado学生学习流程.md)。
