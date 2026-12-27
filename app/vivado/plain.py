"""Beginner-friendly explanations for Vivado findings.

The technical fields remain in the API/CLI/JSON for experienced users. This
module adds a second layer for people who are still learning: what happened,
what to do next, and when it is safe to ignore the message.
"""

from __future__ import annotations

import difflib
import re
from pathlib import Path

from .error_catalog import ERROR_CATALOG, RULE_CATALOG, catalog_plain, get_catalog_entry


def _p(
    title: str,
    what: str,
    steps: list[str],
    ignore: str,
    why: str = "",
    *,
    before: str = "先确认标题里的文件和行号，再开始修改；一次只处理一条错误。",
    after: str = "保存后重新运行检查，确认这条错误消失。",
) -> dict:
    return {
        "title": title,
        "what": what,
        "steps": [item for item in steps if item],
        "ignore": ignore,
        "why": why,
        "before": before,
        "after": after,
    }


ROOT_PLAIN = {
    "Vivado 12-13340": _p(
        "未找到 GCC",
        "Vivado 在启动仿真时找不到 GCC。后续的启动失败、编译失败和仿真失败与该问题相关。",
        [
            "关闭 Vivado。",
            "使用安装目录中的 settings64.bat 重新启动 Vivado。",
            "打开 Tools → Settings → Tool Options，检查 GCC 路径。",
            "修复或重装 XSim 仿真组件。",
            "重新运行检查。",
        ],
        "当前不运行仿真时可暂不处理。运行仿真前需修复。",
        "日志先出现 GCC 缺失，随后出现启动失败、编译失败和仿真失败。",
        before="确认 Keryx 后端正在运行。修改 Vivado 安装组件前先关闭 Vivado。",
        after="重新运行 Check current project，确认 `Vivado 12-13340` 不再出现。",
    ),
    "Common 17-180": _p(
        "外部程序启动失败",
        "Vivado 想运行一个外部程序，但是没有运行起来。这个错误本身不说明是哪个程序。",
        [
            "先找日志里更早的报错，看有没有“找不到 GCC”之类的提示。",
            "确认用 settings64.bat 启动 Vivado。",
            "检查外部程序的路径、权限和环境变量。",
            "修好前面的原因后，再重新检查。",
        ],
        "如果这个错误是在修好更早的环境问题后自己消失的，就不用单独处理它。",
        "“启动失败”往往是结果，不是原因。先修前面的问题。",
    ),
    "Synth 8-439": _p(
        "模块未找到",
        "Vivado 在把 Verilog 变成电路时，找不到一个模块的定义。",
        [
            "检查模块名是不是写错了。",
            "检查这个模块的文件有没有加入工程的 sources。",
            "检查文件名和模块名是否一致。",
            "重新检查。",
        ],
        "如果只是一次误操作后出现，先确认文件是否被移走或改名。",
    ),
    "Synth 8-448": _p(
        "端口不匹配",
        "实例化子模块时，端口名或端口数量对不上。",
        [
            "打开父模块和子模块，逐个比较端口名。",
            "检查是不是用了旧版本的子模块。",
            "把端口名改成定义里的名字。",
        ],
        "如果只是警告且端口连接已确认，可继续；提交前仍需核对。",
    ),
}


def plain_root(root: dict) -> dict:
    code = str(root.get("code") or "")
    if code in ROOT_PLAIN:
        return dict(ROOT_PLAIN[code])
    entry = get_catalog_entry(code)
    if entry:
        return catalog_plain(entry)
    return _p(
        "未分类日志错误",
        "该错误未匹配到已知原因。保留原始日志和上下文，并需要人工确认；Keryx 不强行给出确定根因。",
        [
            "把这条报错和它前面 20 行日志一起保存。",
            "确认这是不是第一条 ERROR；后面的报错可能是它引起的。",
            "检查工程文件是否完整、Vivado 环境是否正常。",
            "如果还看不出来，再请教同学或老师。",
        ],
        "当前不运行对应流程时可暂不处理。",
        "对不认识的错误，我们只把它当作“候选原因”，不假装知道确定答案。",
    )


# rule_id -> beginner explanation. The text deliberately avoids jargon in the
# "what" and "steps" fields; technical details stay in "高级" on the page.
ISSUE_PLAIN = {
    "vivado.rtl.duplicate-module": _p(
        "模块重复定义",
        "工程里有两个同名的模块，Vivado 不知道应该用哪一个。",
        ["在工程里搜索这个模块名。", "只保留真正要用的那份。", "如果两份都要，就给其中一个改名。"],
        "如果其中一个文件已经不再使用，可以删除或暂时移出工程。",
    ),
    "vivado.rtl.missing-top": _p(
        "顶层模块未找到",
        "工程设置里指定了顶层模块，但源码里没有找到它。",
        [
            "检查顶层模块名是不是写错了，注意大小写。",
            "检查这个文件有没有加入工程。",
            "在 Vivado 的 Sources 里重新设置顶层。",
        ],
        "如果工程本来就没有顶层（例如只看某个子模块），可以换一个顶层或说明原因。",
    ),
    "vivado.rtl.unknown-port": _p(
        "端口连接不存在",
        "实例化子模块时，连接了一个子模块定义里没有的端口。",
        [
            "打开父模块和子模块，逐个比较端口名。",
            "检查是不是用了旧版本的子模块。",
            "把端口名改成定义里的名字；如果端口不需要，就删掉这条连接。",
        ],
        "如果工具已经通过编译，只是静态检查提醒，也建议在提交前确认。",
    ),
    "vivado.rtl.duplicate-port-connection": _p(
        "端口重复连接",
        "在实例化子模块时，同一个端口写了两次连接。后面的连接可能覆盖前面的。",
        ["删除重复的 .端口名(...) 连接。", "只保留最终使用的连接。"],
        "如果第二次连接用于改线，修改第一条连接。",
    ),
    "vivado.rtl.unconnected-input": _p(
        "输入端口未连接",
        "实例化子模块时，有些输入端口没有连接。",
        ["确认这些输入是不是本来就不需要。", "如果需要，补上连接。", "如果暂时不用，写清楚原因。"],
        "有些测试模块会故意不接输入；正式功能里建议明确处理。",
    ),
    "vivado.rtl.too-many-positional-ports": _p(
        "位置端口数量超出",
        "用位置方式连接子模块时，连接的数量超过了子模块的端口数量。",
        ["改成按端口名连接，例如 .a(a)。", "重新核对端口数量。"],
        "初学者建议尽量使用按名字连接，更容易看懂。",
    ),
    "vivado.xdc.port-pin-conflict": _p(
        "PACKAGE_PIN 冲突",
        "同一个端口（或端口位）在 XDC 里写了两条不同的 PACKAGE_PIN 约束。",
        [
            "在 XDC 里找到这两行。",
            "对照开发板原理图，确认实际接的是哪个引脚。",
            "删掉另一行，再重新检查。",
        ],
        "如果两条约束是不同版本的文件互相覆盖，建议只保留一个权威版本。",
    ),
    "vivado.xdc.pin-conflict": _p(
        "引脚重复分配",
        "多个端口被绑定到了同一个物理引脚。",
        ["在 XDC 里搜索这个引脚名。", "只保留一个端口使用它。", "其他端口换到正确的引脚。"],
        "如果两个端口本来就该接在一起，需要确认这是设计意图，而不是误写。",
    ),
    "vivado.xdc.iostandard-conflict": _p(
        "IOSTANDARD 冲突",
        "同一个端口组在 XDC 里用了不同的 IOSTANDARD。",
        ["检查这个端口组对应的 Bank。", "确认应该使用的电平标准。", "统一 IOSTANDARD。"],
        "如果两个端口确实在不同 Bank，可以分别设置；但同一端口组要谨慎。",
    ),
    "vivado.xdc.unconstrained-top-port": _p(
        "顶层端口未约束",
        "这个顶层端口在 XDC 里没有找到 PACKAGE_PIN 约束。",
        ["确认这个端口是否需要接到开发板。", "需要的话加上 PACKAGE_PIN。", "不需要的话，说明为什么可以忽略。"],
        "内部观察信号或不准备上板的端口，可确认后处理。",
    ),
    "vivado.xdc.unknown-port": _p(
        "未知端口引用",
        "XDC 里的 get_ports 名称和顶层模块的端口名不一致。",
        ["对照顶层模块的端口名。", "修正 XDC 里的名称，注意大小写和方括号。"],
        "如果顶层模块改过名字，旧约束可能还留在文件里，可以一起清理。",
    ),
    "vivado.xdc.clock-target-missing": _p(
        "时钟目标不存在",
        "create_clock 里的端口名在顶层模块里找不到。",
        ["检查时钟端口名。", "检查顶层模块是否改了名字。", "修正 create_clock 的目标。"],
        "如果这个时钟已经从设计里移除，也可以删掉这条约束。",
    ),
    "vivado.xdc.missing-clock": _p(
        "缺少时钟约束",
        "顶层有时钟输入，但 XDC 里没有对应的 create_clock。",
        ["找到时钟端口。", "添加 create_clock，写明周期。", "如果输入是分频后的时钟，再检查生成时钟约束。"],
        "如果这个端口不是时钟（只是名字里带 clk），请把它改名或确认。",
    ),
    "vivado.xdc.no-constraints": _p(
        "缺少 XDC",
        "工程里没有 XDC 约束文件，引脚、时钟和时序检查都无法进行。",
        ["在 Vivado 的 constrs_1 中加入 XDC。", "至少先设置时钟和引脚。", "再重新检查。"],
        "如果只做纯仿真，可以暂时不跑上板约束；但上板前必须补上。",
    ),
    "vivado.project.missing-file": _p(
        "文件缺失",
        "xpr 里引用了一个文件，但这个文件不在磁盘上。",
        ["在 Vivado 的 Sources 里找到这个文件。", "恢复文件，或者重新添加正确路径。"],
        "如果这个文件已经不需要，可以从工程里移除。",
    ),
    "vivado.timing.no_input_delay": _p(
        "输入端口缺少输入延迟",
        "部分输入端口未设置输入延迟；这些端口已标记为不需要普通时序检查。",
        [
            "确认这些端口是否为手动开关或复位。",
            "如果仍按固定时钟采样，补充 set_input_delay。",
            "如果只用于手动输入，可保留现有的 false_path 约束。",
        ],
        "手动开关或复位通常不需要补充输入延迟。",
        before="确认这些端口是否需要时序约束。",
        after="重新运行 Methodology and timing checks。",
    ),
    "vivado.timing.no_output_delay": _p(
        "输出端口缺少输出延迟",
        "部分输出端口未设置输出延迟；这些端口已标记为不需要普通时序检查。",
        [
            "确认这些端口是否为 LED、七段数码管等观察信号。",
            "如果仍与外部器件按固定时序通信，补充 set_output_delay。",
            "如果只用于显示，可保留现有的 false_path 约束。",
        ],
        "LED、七段数码管等观察信号通常不需要补充输出延迟。",
        before="确认这些端口是否需要时序约束。",
        after="重新运行 Methodology and timing checks。",
    ),
    "vivado.timing.no_clock": _p(
        "寄存器缺少时钟",
        "Vivado 发现一些寄存器没有时钟，因此无法做正常的时序分析。",
        ["检查这些寄存器的时钟引脚。", "确认时钟网络是否接上。", "检查 create_clock 是否写对。"],
        "如果这个寄存器只作为异步逻辑，请确认设计意图，并考虑加约束。",
    ),
    "vivado.timing.loops": _p(
        "组合逻辑环路",
        "组合逻辑里出现了反馈环，信号可能一直绕圈。",
        ["找到报告里列出的连接。", "确认是不是无意中把输出接回了输入。", "打断环路，或改成时序逻辑。"],
        "如果这是异步电路，需要专门分析；普通同步设计里应尽量避免。",
    ),
    "vivado.timing.multiple_clock": _p(
        "多时钟冲突",
        "同一个寄存器时钟引脚上有多个时钟到达，Vivado 不确定该用哪一个。",
        ["确认这个寄存器实际属于哪个时钟域。", "如果需要切换时钟，检查 set_case_analysis 或时钟选择逻辑。"],
        "如果是预期切换，请加约束说明；否则要修正时钟连接。",
    ),
    "vivado.timing.generated_clocks": _p(
        "生成时钟定义异常",
        "生成时钟和它的源时钟之间可能存在环路或定义问题。",
        ["检查 create_generated_clock 的源和分频/倍频关系。", "确认没有两个生成时钟互相引用。"],
        "如果设计里没有生成时钟，检查是不是多余约束。",
    ),
    "vivado.timing.partial_input_delay": _p(
        "输入延迟约束不完整",
        "一个输入端口只写了 max 或 min 其中一个。",
        ["补上另一个方向的 input delay。", "或者用不区分 min/max 的写法。"],
        "如果这个端口已经用 set_false_path 关闭时序检查，可以确认后忽略。",
    ),
    "vivado.timing.partial_output_delay": _p(
        "输出延迟约束不完整",
        "一个输出端口只写了 max 或 min 其中一个。",
        ["补上另一个方向的 output delay。", "或者用不区分 min/max 的写法。"],
        "如果这个端口已经用 set_false_path 关闭时序检查，可以确认后忽略。",
    ),
    "vivado.timing.unconstrained_internal_endpoints": _p(
        "寄存器缺少时序约束",
        "一些寄存器的数据路径没有被时序约束覆盖。",
        ["检查 missing clock 或没有时钟的寄存器。", "确认时钟约束是否覆盖到这些路径。"],
        "如果这些寄存器是异步逻辑，需要单独约束。",
    ),
    "vivado.timing.constant_clock": _p(
        "有时钟信号接成了常量",
        "Vivado 发现时钟信号可能接到了常量电平。",
        ["检查时钟输入和电源/地是否接错。", "检查时钟网络有没有被误连。"],
        "如果这是故意关掉的时钟，请加约束说明。",
    ),
    "vivado.timing.pulse_width_clock": _p(
        "时钟缺少脉宽检查",
        "这些时钟没有 setup/hold 检查，只做了脉宽检查。",
        ["确认时钟定义是否完整。", "检查是否有寄存器真正使用这个时钟。"],
        "如果没有寄存器使用这个时钟，可能是多余约束。",
    ),
    "vivado.timing.latch_loops": _p(
        "Latch 环路",
        "Latch 的组合逻辑形成了环路。",
        ["找到报告里的 latch 连接。", "确认是不是锁存器环路。", "改成正常的时序逻辑。"],
        "如果这是特殊电路，需要单独分析。",
    ),
    "vivado.tool.vrfc-10-1280": _p(
        "输出信号被当成了变量赋值",
        "Verilog 里，wire 表示一根连线，通常由 assign 语句或子模块的输出驱动；reg 表示可以保存值的变量，才能在 always 块里用 <= 赋值。这个文件里的 led 被声明成了 wire，但后面的 always 块却给 led 赋值，所以编译器报错。",
        [
            "打开报错指向的 .v 文件，找到被报错的输出或信号声明，例如 `output wire [7:0] led`。",
            "确认这个信号确实是由 always 块用 <= 赋值的；如果是，把声明里的 wire 改成 reg，例如 `output reg [7:0] led`。",
            "保存文件，回到 Keryx 重新运行 Check current project。",
            "先确认这条 VRFC 10-1280 消失；如果看到 VRFC 10-8530，先不要单独改它。",
        ],
        "如果这个信号本来就应该由 assign 或子模块输出驱动，不要把它放进 always；这时应该删除 always 中的赋值，而不是改声明。",
        "wire 是连线，不能保存 always 过程赋值的结果；reg 才是变量，可以在 always 中被赋值。",
        before="先确认文件和行号。只改声明类型，不要顺手改 always 里的逻辑。",
        after="保存并重新运行后，VRFC 10-1280 应该消失；级联提示通常会跟着消失。",
    ),
    "vivado.tool.vrfc-10-8530": _p(
        "级联提示：这条是前面的错误连带的",
        "xvlog 在同一个模块里已经发现错误后，会停止继续分析这个模块，于是给出“module ... is ignored due to previous errors”。这条消息不是新的根因，通常不需要修改它指向的 module 声明行。",
        [
            "不要从这条级联开始改。先回到本页上面的“根因”卡片。",
            "按根因卡片的“修改方法”处理；本工程里通常是 VRFC 10-1280：把 output wire 改成 output reg。",
            "保存文件后重新运行 Keryx 检查。",
            "确认 VRFC 10-8530 是否随根因一起消失。",
        ],
        "不要忽略它背后的根因；这条级联本身不需要单独修复。",
        "前面的错误让编译器放弃分析这个模块，所以才会出现模块被忽略的连带消息。",
        before="先看“根因”卡片，不要从这条级联开始改。",
        after="根因修复后，级联应该自动消失；如果还在，说明前面的错误还没修完。",
    ),
    "vivado.tool.vrfc-10-4982": _p(
        "语法错误：先查关键字拼写和语句结构",
        "Vivado 报的是通用语法错误，不等于只缺分号。先看报错行和上一行：常见是关键字拼写（always/alway、assign、module、begin/end）、漏分号、括号/begin/end 未成对，或语句不完整。",
        [
            "打开报错行和上一行，先检查关键字拼写：always 是不是写成了 alway，assign/module/begin/end 是否拼对。",
            "再检查上一行末尾有没有分号，本行及附近的括号、begin/end 是否成对。",
            "一次只改一处，保存后重新运行 Keryx 检查。",
            "如果第一条错误消失但出现新的第一条错误，再从新的错误开始看。",
        ],
        "这是编译错误，不能忽略。",
        "VRFC 10-4982 是通用语法错误，编译器可能在读到后面的关键字时才发现前面语句不完整；错误码本身不能确定唯一原因。",
        before="先看报错行和上一行，从关键字拼写和最明显的一处开始，不要一次改整个文件。",
        after="重新检查后，这条语法错误应该消失；如果出现新的第一条错误，再从新的错误开始看。",
    ),
    "vivado.tool.vrfc-10-2989": _p(
        "名字还没有声明",
        "代码使用了一个信号、变量或模块名，但前面没有声明它，或者拼写、大小写和声明处不一致。",
        [
            "在报错行找到错误信息里带引号的名字。",
            "在本模块中查找 input、output、wire、reg、parameter 等声明。",
            "对照声明检查拼写和大小写；确实需要时补上声明。",
            "保存后重新运行 Keryx 检查。",
        ],
        "如果是故意使用的外部宏或子模块，先确认 include、define 和文件集是否完整。",
        "Verilog 不会自动为所有名字创建变量；先声明，后使用。",
        before="先在当前文件里搜索这个名字，确认是不是拼写不一致。",
        after="重新检查后，这条未声明错误应该消失。",
    ),
    "vivado.tool.vrfc-10-3195": _p(
        "找不到 include 文件",
        "源文件里有 `include “文件名”`，但编译器在源文件同目录和工程配置的 include 目录中都没有找到它。",
        [
            "打开报错指向的 .v 文件，查看 include 语句里的文件名。",
            "确认文件确实存在，并检查大小写、扩展名和相对路径。",
            "如果它在别的目录，在 .xpr 或工程设置的 VerilogDir/include 目录中加入该目录。",
            "保存后重新运行 Keryx 检查。",
        ],
        "如果这个 include 已经不使用，可以删除对应语句；不要在找不到文件时继续忽略错误。",
        "include 相当于把另一个文件原地插入；找不到文件，编译器就无法展开宏或定义。",
        before="先确认 include 文件名和实际文件名完全一致。",
        after="重新检查后，include 错误应消失，后续编译才能继续。",
    ),
    "vivado.tool.vrfc-10-2063": _p(
        "找不到模块",
        "实例化了一个模块，但在当前设计源文件集、include 或可用库中找不到它的定义。",
        [
            "确认模块名的大小写和拼写。",
            "确认模块所在的 .v/.sv 文件已经加入 sources_1。",
            "如果是 IP 或厂商原语，确认相关文件/库已经生成并加入工程。",
            "保存后重新运行 Keryx 检查。",
        ],
        "如果是工程本来就不打算使用的旧实例，可以删除实例；不要用空模块掩盖缺少实现。",
        "elaboration 需要把每个实例和它的模块定义连接起来，找不到定义就无法继续。",
        before="先在 Sources 里搜索模块名，确认文件是否真的在工程中。",
        after="重新检查后，模块未找到错误应消失；然后确认 elaboration 是否通过。",
    ),
    "vivado.tool.vrfc-10-3180": _p(
        "模块上没有这个端口",
        "实例化子模块时，命名连接里写了一个目标模块并不存在的端口；也可能是端口名大小写不一致，或子模块用了旧版本。",
        [
            "打开父模块中的实例语句和子模块的端口声明。",
            "逐项对照端口名，检查大小写和拼写。",
            "删除不存在的连接，或把子模块端口名改成一致。",
            "保存后重新运行 Keryx 检查。",
        ],
        "如果只是连接多余，可以删除；如果是子模块少了端口，需要在子模块中补上声明和连线。",
        "elaboration 按端口名把父子模块连接起来，端口名对不上就无法建立连接。",
        before="先对照实例语句和子模块声明，不要只看报错行。",
        after="重新检查后，端口错误应消失。",
    ),
    "vivado.tool.vrfc-10-8549": _p(
        "关键字出现在错误的位置",
        "编译器遇到了一个 Verilog 关键字，但它出现在不允许的位置。常见原因是前面的语句没有结束，或者 begin/end 没有配对。",
        [
            "查看报错行和上一行。",
            "检查上一行是否漏了分号、左括号或 begin。",
            "确认 end 和 endmodule 的数量、位置是否正确。",
            "保存后重新运行 Keryx 检查。",
        ],
        "这是语法错误，不能忽略。",
        "前面的语句没有闭合时，后面的关键字就会被当成错误位置的一部分。",
        before="先看报错行前后两行，不要只盯关键字本身。",
        after="保存重跑后，该错误应消失。",
    ),
    "vivado.tool.vrfc-10-3609": _p(
        "同一个模块被定义了两次",
        "工程的两个源文件里出现了同名模块。Vivado 会保留其中一个并覆盖另一个，导致仿真和综合可能使用不同版本。",
        [
            "根据提示找到两个同名模块所在的文件。",
            "确认哪一个是当前要用的实现。",
            "删除或移出旧文件，或者给旧模块改名。",
            "保存后重新运行 Keryx 检查。",
        ],
        "如果两个文件是不同实验的备份，不要同时放进 sources_1。",
        "同名模块只能有一个权威定义，否则后续分析会使用哪一个是不确定的。",
        before="先比较两个文件的内容和修改时间，确认哪个是有效版本。",
        after="重新检查后，重复模块警告应消失；保留的模块应能被正常 elaboration。",
    ),
    "vivado.tool.xsim-43-3322": _p(
        "elaboration 没通过，先修前面的错误",
        "xelab 在连接顶层设计时失败了。这条通常是最后的总失败信息，真正的原因在前面那些模块、端口或参数错误里。",
        [
            "回到本页最上面的真实工具错误卡片。",
            "先修复第一条根因，不要从这条总结性错误开始改。",
            "保存后重新运行 Keryx 检查。",
            "确认 xvlog 和 xelab 都通过。",
        ],
        "不要忽略它；它表示 elaboration 尚未通过，当前不能把结构结果当成已验证。",
        "elaboration 必须把整个顶层设计连接起来，任何一个模块或端口问题都会让最后由这条消息收尾。",
        before="先找到前面的根因卡片，再把这条当作结果。",
        after="前面的根因消失后，这条错误也应该消失；如果还在，查看新的第一条错误。",
    ),
    "vivado.tool.xvlog-xelab": _p(
        "编译检查失败",
        "这是 Vivado 自己编译或连接设计时给出的错误，应该优先按这条处理。",
        ["查看原始错误行。", "定位到对应文件和行。", "修改后重新运行检查。"],
        "以真实工具原文为准。",
    ),
    "vivado.tool.failed": _p(
        "工具检查失败",
        "Vivado 编译检查没有正常结束。",
        ["展开“Vivado 原始输出”看原因。", "确认 Vivado 是否被别的程序占用。", "确认工程路径和环境变量。", "重新检查。"],
        "静态检查结果仍然可以参考，但“实际编译通过”这件事还没有得到确认。",
    ),
    "vivado.tool.timeout": _p(
        "工具检查超时",
        "检查等了很久还没有结束。",
        ["检查 Vivado 是否有弹窗或等待许可。", "确认工程规模。", "关闭其他 Vivado 任务后重试。"],
        "超时不等于代码错了，它只表示这次检查没有跑完。",
    ),
    "vivado.report.skipped": _p(
        "规则/时序检查不可用",
        "工程里没有已有的综合结果，或者 Vivado 报告命令没有跑成功。",
        ["在 Vivado 里先跑一次综合（synth_1）。", "确认工程有可用的 synth run。", "再勾选“运行 report_methodology + check_timing”。"],
        "如果还没准备综合，只做日志/代码检查也可以。",
    ),
    "vivado.methodology": _p(
        "规则检查发现违规",
        "Vivado 的方法学检查（report_methodology）发现了一条规则没有满足。",
        ["展开原始报告，看规则名和受影响的 cell/port。", "对照 UG906 或规则说明。", "修正后重新运行报告。"],
        "如果这是有意为之，可以在 Vivado 里创建 waiver；但需要写清楚原因。",
    ),
}


# Add catalog-backed guides for internal design checks that have no hand-written
# entry yet.  Hand-written entries stay authoritative.
for _rule_id, _entry in RULE_CATALOG.items():
    if _rule_id not in ISSUE_PLAIN:
        ISSUE_PLAIN[_rule_id] = catalog_plain(_entry)


_DECL_KEYWORDS = {
    "input", "output", "inout", "wire", "reg", "logic", "bit", "signed", "unsigned",
    "parameter", "localparam", "integer", "genvar", "real", "time", "supply0", "supply1",
}


def _declared_identifiers(file_path: str) -> set[str]:
    if not file_path:
        return set()
    try:
        text = Path(file_path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return set()
    names: set[str] = set()
    for line in text.splitlines():
        code = line.split("//", 1)[0]
        if not re.search(r"\b(input|output|inout|wire|reg|logic|parameter|localparam|integer|genvar)\b", code):
            continue
        for name in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", code):
            if name not in _DECL_KEYWORDS:
                names.add(name)
    return names


def _undeclared_plain(issue: dict) -> dict:
    base = dict(ISSUE_PLAIN["vivado.tool.vrfc-10-2989"])
    message = str(issue.get("message") or "").strip()
    match = re.search(r"['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s+is not declared", message, re.I)
    if not match:
        return base
    symbol = match.group(1)
    candidates = _declared_identifiers(str(issue.get("file_path") or ""))
    near_matches = difflib.get_close_matches(symbol, sorted(candidates), n=1, cutoff=0.75)
    near = near_matches[0] if near_matches else ""
    title = f"名字 '{symbol}' 还没有声明"
    what = f"Vivado 原始说明：{message}。当前作用域没有看到 {symbol} 的声明。"
    if near:
        what += f" 当前文件里有相近的已声明名字 {near}；如果这是拼写错误，可先改成它。"
    if near:
        steps = [
            f"在报错行确认名字是 {symbol}。",
            f"在当前文件搜索 {near} 或 {symbol} 的声明，对照拼写和大小写。",
            "如果它应是新信号，补上 input/output/wire/reg/logic 声明；如果来自其他文件，检查作用域、宏/include 或连线名称。",
            "保存后重新运行 Keryx 检查。",
        ]
    else:
        steps = [
            f"在报错行找到 {symbol}，并在当前文件搜索它的声明。",
            "检查拼写、大小写、作用域、宏/include 和连线名称；确实需要时补上声明。",
            "保存后重新运行 Keryx 检查。",
        ]
    return {
        "title": title,
        "what": what,
        "steps": steps,
        "ignore": base["ignore"],
        "why": "Vivado 在当前作用域里没有找到这个标识符；这可能是拼写、大小写、漏声明、作用域、宏/include 或连线名称问题。报错本身不能确定是哪一种，所以需要对照源码确认。",
        "before": "先在当前文件搜索这个标识符；如果是拼写问题，对照已有声明修改，不要同时新增信号。",
        "after": base["after"],
    }


def plain_issue(issue: dict) -> dict:
    rule_id = str(issue.get("rule_id") or "")
    if rule_id.startswith("vivado.log."):
        slug = rule_id[len("vivado.log."):]
        for code, plain in ROOT_PLAIN.items():
            if code.replace(" ", "-") == slug:
                return dict(plain)
        for code, entry in ERROR_CATALOG.items():
            if code.replace(" ", "-") == slug:
                return catalog_plain(entry)
    if rule_id.startswith("vivado.methodology.") and "vivado.methodology" in ISSUE_PLAIN:
        return dict(ISSUE_PLAIN["vivado.methodology"])
    if rule_id == "vivado.tool.vrfc-10-2989":
        return _undeclared_plain(issue)
    if rule_id in ISSUE_PLAIN:
        data = dict(ISSUE_PLAIN[rule_id])
        # The specific instance/file names are useful; keep them in "what"
        # while the title and steps stay friendly.
        if issue.get("message") and not data.get("what"):
            data["what"] = issue["message"]
        return data
    entry = get_catalog_entry(issue.get("code"))
    if entry:
        return catalog_plain(entry)
    return _p(
        issue.get("title") or "这里有一条需要确认的提示",
        issue.get("message") or "该提示暂无中文说明。查看原始信息。",
        [issue["suggestion"]] if issue.get("suggestion") else ["查看原始信息后决定是否修改。"],
        "不影响当前功能时可暂不处理。",
    )


CASCADE_PLAIN = {
    "Common 17-180": "外部程序启动失败",
    "USF-XSim-62": "仿真编译失败",
    "Vivado 12-4473": "仿真运行失败",
}


TIMING_PLAIN = {
    "no_clock": "有寄存器没有时钟",
    "constant_clock": "时钟好像接成了常量",
    "pulse_width_clock": "时钟只做了脉宽检查",
    "unconstrained_internal_endpoints": "寄存器缺少时序约束",
    "no_input_delay": "输入端口缺少输入延迟",
    "no_output_delay": "输出端口缺少输出延迟",
    "multiple_clock": "同一寄存器存在多个时钟",
    "generated_clocks": "生成时钟定义异常",
    "loops": "组合逻辑环路",
    "partial_input_delay": "输入延迟约束不完整",
    "partial_output_delay": "输出延迟约束不完整",
    "latch_loops": "Latch 环路",
}


def _verdict(data: dict) -> list[str]:
    logs = data.get("logs") or {}
    roots = logs.get("root_causes") or []
    tool = data.get("tool_run") or {}
    simulation_run = data.get("simulation_run") or {}
    simulation_issues = [
        item
        for item in data.get("issues", [])
        if item.get("scope") in {"simulation", "simulation-runtime"}
    ]
    report = data.get("report_run") or {}
    rtl_issues = [item for item in data.get("issues", []) if item.get("scope") == "rtl"]
    xdc_issues = [item for item in data.get("issues", []) if item.get("scope") == "xdc"]
    sentences: list[str] = []

    if roots:
        root = roots[0]
        plain = root.get("plain") or plain_root(root)
        sentences.append(f"原因：{plain.get('title', '')}。")
        if tool.get("status") == "passed":
            sentences.append("编译检查通过。")
        else:
            sentences.append("编译检查未运行或未通过。")
        if logs.get("error_count"):
            sentences.append(f"日志中有 {logs.get('error_count')} 个错误。")
    elif logs.get("error_count"):
        sentences.append(f"日志中有 {logs.get('error_count')} 个错误，未匹配到已知原因。")
    elif logs:
        sentences.append("日志无 ERROR 或 CRITICAL WARNING。")
    else:
        sentences.append("未找到 vivado.log。")

    if simulation_run and simulation_run.get("status") not in {"", "not_run"}:
        runtime = simulation_run.get("runtime") or {}
        runtime_status = runtime.get("status")
        runtime_count = sum(
            1
            for item in data.get("issues", [])
            if item.get("scope") == "simulation-runtime"
        )
        if runtime_status == "failed":
            sentences.append(f"仿真运行（xsim）失败，发现 {runtime_count} 个运行期问题。")
        elif runtime_status == "passed":
            sentences.append("仿真运行（xsim）通过。")
        sim_status = simulation_run.get("status")
        sim_top = simulation_run.get("simulation_top_module") or simulation_run.get("top_module") or "未配置"
        if sim_status == "passed":
            sentences.append(f"仿真/TB 检查（{sim_top}）通过。")
        elif sim_status == "failed":
            sentences.append(
                f"仿真/TB 检查（{sim_top}）失败，发现 {len(simulation_issues)} 个诊断项。"
            )
        elif sim_status == "skipped":
            sentences.append(
                f"仿真/TB 检查（{sim_top}）已跳过：{simulation_run.get('reason') or '没有可用的仿真顶层'}。"
            )

    if rtl_issues or xdc_issues:
        parts = []
        if rtl_issues:
            parts.append(f"RTL {len(rtl_issues)} 项")
        if xdc_issues:
            parts.append(f"XDC {len(xdc_issues)} 项")
        sentences.append("检查发现" + "、".join(parts) + "问题。")
    else:
        sentences.append("RTL 与 XDC 检查未发现问题。")

    if report.get("status") == "passed":
        methodology = report.get("methodology") or {}
        timing = report.get("check_timing") or {}
        checks = int(methodology.get("checks_found") or 0)
        total = int(timing.get("total") or 0)
        sentences.append("规则检查通过。" if not checks else f"规则检查发现 {checks} 个问题。")
        if total:
            names = []
            for item in timing.get("checks", []):
                name = item.get("plain_name") or TIMING_PLAIN.get(item.get("name"), item.get("name", ""))
                names.append(f"{name} {item.get('count')} 条")
            sentences.append(f"时序检查：{total} 条提醒（{'，'.join(names)}）。多数为提醒，无需全部修改。")
        else:
            sentences.append("时序检查未发现提醒。")
    elif report.get("status") == "skipped":
        sentences.append("规则/时序检查已跳过：" + str(report.get("reason") or "没有可用综合结果") + "。")
    elif report:
        sentences.append("规则/时序检查尚未运行。")
    return sentences


def attach_plain(data: dict) -> dict:
    """Attach the beginner-friendly layer in place."""
    logs = data.get("logs")
    if logs:
        for root in logs.get("root_causes", []):
            root["plain"] = plain_root(root)
        for cascade in logs.get("cascades", []):
            cascade_title = CASCADE_PLAIN.get(str(cascade.get("code") or ""))
            if not cascade_title:
                entry = get_catalog_entry(cascade.get("code"))
                cascade_title = entry.get("title") if entry else ""
            cascade["plain_title"] = cascade_title or cascade.get("title") or ""
    report = data.get("report_run")
    if report:
        for check in (report.get("check_timing") or {}).get("checks", []):
            check["plain_name"] = TIMING_PLAIN.get(
                str(check.get("name") or ""), check.get("name") or ""
            )
    for issue in data.get("issues", []):
        issue["plain"] = plain_issue(issue)
    data["plain"] = {
        "verdict": _verdict(data),
        "how_to_read": "报告包含摘要、日志、检查结果和修复步骤。",
    }
    return data
