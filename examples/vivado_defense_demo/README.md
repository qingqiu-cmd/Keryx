# Keryx 答辩演示：Vivado 垂直工程

> 仅用于课堂答辩演示。不要修改原正确工程；本目录独立，不参与原产品功能。
> 本环境已验证 Vivado 2024.2；不同版本可能需要调整工具路径。

## 项目结构

```text
rtl/defense_counter.v                设计顶层，带 timescale，正常版本
rtl/defense_counter_fixed.v          正常版本的备份
rtl/defense_counter_no_timescale.v   可选：缺少 timescale 的设计版本
sim/defense_counter_tb.v             当前 active TB，故意写错端口名
sim/defense_counter_tb_broken.v      初始断版本的备份
sim/defense_counter_tb_fixed.v       修复后的 TB
sim/defense_counter_tb_runtime_error.v 运行期 $error 版本
board/defense_counter.xdc            EGO1 风格的引脚约束
vivado_project/defense_counter.xpr   工程文件
```

## 这个演示想说明什么

Vivado 工程的难点不是只有“RTL 语法”。至少有三类问题：

1. **跨文件接口错误**：Testbench 的 `.clock(clk)` 对不上设计端口 `.clk`；
2. **工具链一致性错误**：设计 RTL 没有 timescale，xelab 会报 `XSIM 43-4099`；
3. **运行期语义错误**：xsim 进程退出码可能是 0，但日志里仍有 `$error`，不能只看退出码。

Keryx 的价值是把 `.xpr`、文件集、日志、RTL、XDC 和真实 `xvlog/xelab/xsim` 放在一起。
模型可以解释，但根因、文件、行号和工具状态来自实际工具。

## 初始状态

`sim/defense_counter_tb.v` 当前故意写为：

```verilog
.clock(clk),
```

设计端口名是 `clk`。因此在 Keryx 中打开 `vivado_project/defense_counter.xpr` 后，
勾选“编译检查（xvlog/xelab）”和“仿真 / TB 检查（sim_1）”，运行检查，应该看到
端口不存在的错误，例如 `VRFC 10-3180` 以及后续 elaboration 级联错误。

## 演示步骤

### 第一段：端口名错误

1. 打开 Keryx Web 工作台 `http://127.0.0.1:8000/workspace#vivado`；
2. 在“工程文件”中粘贴：
   `/mnt/d/TheSubmission/software_design/examples/vivado_defense_demo/vivado_project/defense_counter.xpr`；
3. 展开“日志与工具选项”，勾选“编译检查（xvlog / xelab）”；
4. 勾选“仿真 / TB 检查（sim_1）”；
5. 点击“运行检查”；
6. 在错误列表中找到 `VRFC 10-3180`，点击错误位置，查看 `sim/defense_counter_tb.v` 的 `.clock`；
7. 说明：真正的根因是 TB 端口名，不是设计模块；`XSIM 43-3322` 是 elaboration 级联。

### 第二段：修复端口名并确认通过

1. 把 `.clock(clk)` 改为 `.clk(clk)`；
2. 再次点击“运行检查”；
3. 端口错误消失；设计编译/TB 检查通过；
4. 若结构门禁通过，可查看模块结构/数据通路/`.drawio`；这是“结构图需要真实工具通过”的证据；
5. 状态可能仍为 `warn`，因为工程没有 `vivado.log`、也没有 EGO1 的 `.bit/.hex`；这不等于编译检查失败，讲解时要把 warning 和错误分开。

### 第三段：运行期 `$error`

1. 把 `sim/defense_counter_tb.v` 临时替换为 `sim/defense_counter_tb_runtime_error.v` 的内容；
2. 保留“编译检查”和“仿真 / TB 检查”，再勾选“运行仿真（xsim）”；
3. 运行检查；
4. Keryx 应从 xsim 日志中识别 `RUNTIME_BOOM: counter check failed`，并生成 `SIM.ERROR` 运行期卡片；
5. 说明：xsim 退出码可能是 0，因此只看进程退出码会漏报；Keryx 读取运行日志。
6. 演示后恢复为 `sim/defense_counter_tb_fixed.v` 的内容。

### 第四段（可选）：缺失 timescale

1. 把 `rtl/defense_counter.v` 临时替换为 `rtl/defense_counter_no_timescale.v`；
2. 再运行编译/TB 检查，观察 `XSIM 43-4099`；
3. 说明：TB 有 timescale、设计没有，属于跨文件仿真一致性问题；
4. 在 `module defense_counter` 前加 `` `timescale 1ns/1ps `` 后复查通过。

## 演示后恢复

演示过程中如果替换了 active 文件，执行以下命令恢复初始演示状态：

```bash
cd examples/vivado_defense_demo
cp sim/defense_counter_tb_broken.v sim/defense_counter_tb.v
cp rtl/defense_counter_fixed.v rtl/defense_counter.v
```

## 注意

- 这是演示专用工程，不要把它当成产品工程修复；不要改动原正确项目；
- 当前只验证 Vivado 2024.2；
- 结构门禁依赖真实 `xvlog/xelab`，不是模型画图；
- 运行期 `$error` 不是编译器错误；它证明“xsim 退出码 0 也可能失败”；
- 如果现场 Vivado 启动慢，可先录屏/截图，但本页的答辩重点仍是真实工具证据。
