# 学生学习流程：Testbench 端口错误

这是一个可复现的“项目内试 TB”小工程：

- 设计顶层：`counter`，文件 `rtl/counter.v`
- 仿真顶层：`counter_tb`，文件 `sim/counter_tb.v`
- 初始错误：`sim/counter_tb.v` 里的 `.clk(clk)` 被学生误写成 `.clock(clk)`
- 错误文件：`sim/counter_tb_broken.v`

## 一步复现初始错误

把 broken 文件复制成工程当前使用的 TB：

```bash
cp sim/counter_tb_broken.v sim/counter_tb.v
```

然后在 Keryx 的 Vivado 页面打开
`vivado_project/counter_tb.xpr`，勾选“编译检查”，并保留“仿真 / TB 检查”
勾选，点击“运行检查”。Keryx 会运行：

1. 设计源 `xvlog` + `xelab`，elaboration 顶层 `counter`
2. 设计 + 仿真源 `xvlog`，elaboration 仿真顶层 `counter_tb`

仿真检查会给出 `VRFC 10-3180`（找不到端口 `clock`）和
`XSIM 43-3322`（elaboration 失败的级联）。点击错误位置可以打开
`sim/counter_tb.v` 的源码，修改方法是把 `.clock` 改成 `.clk`。

## 修复并重新检查

把 `sim/counter_tb_broken.v` 覆盖为 `sim/counter_tb.v`，或手动把：

```verilog
.clock(clk),
```

改成：

```verilog
.clk(clk),
```

然后再运行一次检查。设计检查和仿真检查都通过后，错误卡片消失，结构门禁
可以继续生成模块结构 / 数据通路和 `.drawio`。

## 为什么这个例子重要

- TB 是工程 `sim_1` 的一部分，不能只看 `sources_1` 的设计顶层；
- `.clock` 和 `.clk` 只差几个字符，但它们跨越了父模块实例和子模块端口声明，
  属于多文件接口错误；
- 修的是 Testbench 连接，不是设计模块，也不是错把整个工程当成语法错误。

这个例子也用于自动化回归：见
`tests/test_vivado_c_group.py` 中的 student testbench flow 用例。

## 第二个常见错误：设计文件缺少 timescale

这个工程的 TB 已经写了 `` `timescale 1ns/1ps ``，但设计 `counter.v` 也必须有，
否则 xelab 会在静态 elaboration 之后报：

```text
ERROR: [XSIM 43-4099] "counter.v" Line 2. Module counter doesn't have a timescale...
```

复现方法：

```bash
cp rtl/counter_no_timescale.v rtl/counter.v
```

修复方法是在 `counter.v` 的 `module counter` 前加上：

```verilog
`timescale 1ns/1ps
```

重新运行检查后，`XSIM 43-4099` 消失。它属于“一个模块有 timescale、另一个模块
没有”的多文件仿真一致性问题，Keryx 会把文件、第 2 行、原因和修复位置显示出来。

## 第三个常见错误：运行期 `$error`

Testbench 也可以不报编译错误，但在运行中 `$error`：

```bash
cp sim/counter_tb_runtime_error.v sim/counter_tb.v
```

在 Keryx 的“检查配置”抽屉里同时勾选“仿真 / TB 检查”和“运行仿真（xsim）”，
再运行检查。Keryx 会看到 xsim 运行期输出中的：

```text
Error: RUNTIME_BOOM: counter check failed
Time: ... File: .../sim/counter_tb.v Line: 20
```

并生成 `SIM.ERROR` 运行期卡片。xsim 的进程退出码可能仍是 0，因此 Keryx 不会
只看退出码；它检查运行输出。修复 Testbench 后重新检查，运行期卡片消失。

## 预期最终结果

- 设计检查：通过
- 仿真 / TB 检查：通过
- `VRFC 10-3180`、`XSIM 43-3322`、`XSIM 43-4099` 都不再出现
- 结构门禁：可以通过，并生成模块结构 / 数据通路和 `.drawio`
