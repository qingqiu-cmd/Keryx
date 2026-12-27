# Vivado 学生学习流程：从 Testbench 报错到无错误卡片

本文用一个真实可运行的小工程，模拟一个刚开始用 Vivado 的学生：

1. 写了一个 `counter` 和一个 `counter_tb`；
2. 在 Vivado 里试仿真，遇到一个不认识的 elaboration 错误；
3. 用 Keryx 检查工程；
4. 看错误卡片、源码位置和修改步骤；
5. 回到 Vivado/编辑器修改 Testbench；
6. 再次运行 Keryx，直到没有错误卡片；
7. 再遇到一个 timescale 一致性问题，重复同样流程。

示例工程在 [examples/vivado_student_tb](../examples/vivado_student_tb)，
真实 Vivado 2024.2 在本机执行。没有修改用户自己的工程。

## 0. 学生的工程

- 设计顶层：`counter`，端口 `clk`、`rst_n`、`en`、`count[7:0]`
- 仿真顶层：`counter_tb`
- Vivado 工程：`counter_tb.xpr`
- 工程 `sim_1` 的 TopModule 是 `counter_tb`
- 设计文件、仿真文件和 XDC 都在工程中

学生第一次运行仿真时，Keryx 发现 Testbench 里写的是：

```verilog
counter uut(
    .clock(clk),      // 错误：设计端口名是 clk
    .rst_n(rst_n),
    .en(en),
    .count(count)
);
```

## 1. 用 Keryx 检查工程

打开 Vivado 页面，选择 `counter_tb.xpr`，在“检查配置”抽屉里勾选“编译检查”。
在“日志与工具选项”里保留“仿真 / TB 检查（sim_1）”勾选，然后运行检查。

Keryx 会分别做：

- 设计源 `xvlog` + `xelab`，elaboration `counter`
- 设计 + 仿真源 `xvlog`，elaboration `sim_1` 顶层 `counter_tb`

这次设计编译通过，但仿真 elaboration 失败。

### 错误卡片

Keryx 显示：

- 根因 `[VRFC 10-3180]`，行号 `sim/counter_tb.v:9:10`
- 标题“模块上没有这个端口”
- 级联 `[XSIM 43-3322]`，标题“elaboration 没通过，先修前面的错误”
- 结构门禁被阻断，因为还有阻塞性错误

![Testbench 端口错误卡片](../screenshots/vivado-student-tb-error.png)

卡片不是只给错误码，而是写清楚：

- “实例化子模块时，命名连接里写了一个目标模块并不存在的端口”
- 如何打开父模块和子模块逐项对照
- 修改或删除这条连接
- 为什么 elaboration 按端口名连接
- 什么情况下可以忽略这条错误

## 2. 点击错误位置查看源码

点击 `sim/counter_tb.v:9:10`，页面内打开源码。错误行 9 被高亮，变量
`clock` 被列号标记，修改步骤和源码在同一个页面里。

![源码预览和修改方法](../screenshots/vivado-student-tb-source.png)

学生需要修改的是父模块里的实例连接，不是设计 `counter.v` 的端口声明：

```verilog
.clock(clk),
```

改成：

```verilog
.clk(clk),
```

## 3. 修改后重新检查

保存 Testbench 后，回到 Keryx 再运行一次检查。Keryx 会重新运行真实的
`xvlog` / `xelab`，而不是只相信学生所说的“改好了”。

这次结果：

- 设计检查：通过
- 仿真 / TB 检查：通过
- 没有错误卡片
- 结构门禁：可以通过
- 结构已验证，生成模块结构 / 数据通路和离线 `.drawio`

![Testbench 修复后的通过结果](../screenshots/vivado-student-tb-fixed.png)

## 4. 第二个常见错误：timescale

学生再犯另一个常见错误：TB 写了 `` `timescale 1ns/1ps ``，但设计
`counter.v` 没有。真实 Vivado 在静态 elaboration 之后报：

```text
ERROR: [XSIM 43-4099] "counter.v" Line 2. Module counter doesn't have a
timescale but at least one module in design has a timescale.
```

Keryx 现在会把它定位到 `rtl/counter.v` 第 2 行，而不是只显示一段原始日志：

- 标题“模块缺少 timescale”
- 根因卡片，说明是设计文件和 TB 的时间单位不一致
- 修改方法：在缺少 timescale 的设计文件开头加 `` `timescale 1ns/1ps ``
- 重新检查后这条错误消失

![timescale 错误卡片](../screenshots/vivado-student-tb-timescale.png)

这是从一个文件里的编码错误，走到多个文件之间的仿真一致性问题；Keryx 同时检查
Testbench 的端口、设计/仿真的 timescale、结构门禁和最终结构图。

## 4.0 先别把“通用语法错误”当成唯一结论

例如把 `always` 写成 `alway` 时，Vivado 往往报 `VRFC 10-4982`。这个错误码是通用的
“语法错误”，并不只会由漏分号或括号引起。卡片现在先让你检查关键字拼写
（`always/alway`、`assign`、`module`、`begin/end`），再检查分号、括号和
`begin/end` 成对。

“根因”标记表示这条是当前编译错误链中最早报出的错误，不是 Keryx 已经证明了
唯一人工原因。修复后重新运行，如果出现新的第一条错误，再从新的错误开始看。

错误卡片右侧的“查看源码”现在是明确的按钮：带代码图标、文件/行号和箭头，点击后在
当前页面打开对应源码行；结构模块列表里的紧凑链接仍保持轻量样式。

## 4.1 第三个常见错误：运行期 `$error`

前面两个错误都在编译/elaboration 阶段。测试还会遇到“编译通过、仿真运行时才失败”的情况：

- 设计、TB 语法都没问题，xelab 也通过；
- TB 运行到某个时刻调用 `$error`，或者 UVM/断言失败；
- xsim 进程退出码有时仍然是 0，因此不能只看退出码。

示例里使用 `sim/counter_tb_runtime_error.v`，在 Testbench 运行时故意调用：

```verilog
#10 $error("RUNTIME_BOOM: counter check failed");
```

Keryx 在“检查配置”里同时勾选“运行仿真（xsim）”后会：

- 运行真实 xsim；
- 解析 `Error:` 后的 `File: ... Line: ...`；
- 显示 `SIM.ERROR` 运行期卡片，定位到 `sim/counter_tb.v` 第 20 行；
- 阻断结构门禁，避免把“编译通过”误认为“仿真通过”；
- 修正 Testbench 后重新运行，直到没有运行期错误。

这是与编译器错误分开的 `scope=simulation-runtime` 层。UVM_ERROR/UVM_FATAL 和
SystemVerilog 断言失败也使用同一层；当前解析器有合成回归，真实 UVM/断言工程
仍在后续 holdout 计划中。

![运行期 $error 错误卡片](../screenshots/vivado-student-tb-runtime.png)

## 4.2 设计阶段：综合 / 实现 / DRC / 时序

学生 TB 流程通过后，不代表设计能直接上板。需要检查“综合/实现”时，点击
“综合 / 实现”按钮：

- Keryx 复制工程到临时目录，在副本上运行真实 Vivado；
- 依次做综合、实现、write_bitstream；
- 再生成 DRC、时序、方法学和 check_timing 报告；
- 源工程不修改，临时副本结束后清理；
- 结果页会显示综合/实现状态、bitstream、DRC 数量、时序 WNS/TNS 和错误卡片。

这一步比较慢，小工程约 3–5 分钟；所以它默认不运行。它是可选的“设计阶段”
检查，不是每次改完 Testbench 都要跑。当前已用真实小工程验证通过路径；
真实失败 holdout 已补充：短时钟 + 缺失引脚约束会触发 `DRC NSTD-1`、`DRC UCIO-1`、`Timing 38-282`，
此时报告没有生成，结果明确显示 `DRC N/A`、`Timing Not generated`，不会伪装成通过；
恢复约束后重新运行通过。

![综合 / 实现结果](../screenshots/vivado-implementation.png)

真实 DRC / 时序失败时的结果（报告未生成时显示 N/A）：

![真实 DRC / 时序失败](../screenshots/vivado-implementation-failure.png)

## 5. 最终状态

再次修复后，最终运行结果：

- 0 个错误卡片
- 设计检查通过
- 仿真 / TB 检查通过
- RTL 检查：未发现模块连接问题
- XDC 检查：未发现引脚和时钟冲突
- 结构门禁：结构已验证

![最终无错误卡片](../screenshots/vivado-student-tb-final.png)

## 6. 这次流程中 Keryx 改了什么

- 增加 `sim_1` 顶层识别和真实仿真检查，避免只有设计 `sources_1` 时漏掉 TB；
- 把仿真检查作为独立阶段，使用“设计 + 仿真文件”编译并 elaboration `sim_1`
  顶层；设计检查通过但 TB 失败时不会把设计结构误当成整个工程已通过；
- 仿真失败会阻断结构门禁，修复后重新通过；
- 把 `XSIM 43-3225`、`XSIM 43-4099` 等仿真错误加入结构化错误库；
- 修复 `[XSIM 43-4099] "file" Line N` 这种文件/行号引用无法定位的问题；
- 修复没有具体源码行的顶层级联卡片显示“第 0 行”的问题；
- 增加真实 Testbench 回归：先检查错误，再改文件，再检查通过。

## 7. 错误类型库

完整错误类型、阶段、原因、修复步骤和参考文档见
[Vivado 错误知识库](Vivado错误知识库.md)。

目前已记录 39 个工具/日志错误码，覆盖：

- xvlog / xelab：语法、声明、模块、端口、include、wire/reg、timescale、重复定义；
- XSim 运行期：`$error`、`$fatal`、UVM_ERROR/UVM_FATAL、断言失败；
- XSim 编译/运行/环境：GCC、Spawn、编译步骤、仿真运行、顶层找不到；
- 综合：模块缺失、端口不匹配、Latch、未使用时序元件；
- 实现/约束：多驱动、I/O 标准、未约束端口、Bank 电压冲突、SLR 资源、RAMB、
  I/O 布局、timing、`set_property`、没有可写约束；
- IP / Block Design：生成文件缺失、验证失败；
- 静态设计规则：RTL 12 条、XDC 8 条，以及工程文件检查。

这些条目不是模型临时生成的，而是可审查、可测试的确定性规则；真实错误验证后
再加入库。
