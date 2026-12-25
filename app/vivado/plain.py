"""Beginner-friendly explanations for Vivado findings.

The technical fields remain in the API/CLI/JSON for experienced users. This
module adds a second layer for people who are still learning: what happened,
what to do next, and when it is safe to ignore the message.
"""

from __future__ import annotations


def _p(
    title: str,
    what: str,
    steps: list[str],
    ignore: str,
    why: str = "",
    *,
    before: str = "确认 Keryx 后端正在运行。",
    after: str = "重新运行检查。",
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
    return _p(
        "日志错误",
        "该错误未匹配到已知原因。保留原始日志和上下文。",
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


def plain_issue(issue: dict) -> dict:
    rule_id = str(issue.get("rule_id") or "")
    if rule_id.startswith("vivado.log."):
        slug = rule_id[len("vivado.log."):]
        for code, plain in ROOT_PLAIN.items():
            if code.replace(" ", "-") == slug:
                return dict(plain)
    if rule_id.startswith("vivado.methodology.") and "vivado.methodology" in ISSUE_PLAIN:
        return dict(ISSUE_PLAIN["vivado.methodology"])
    if rule_id in ISSUE_PLAIN:
        data = dict(ISSUE_PLAIN[rule_id])
        # The specific instance/file names are useful; keep them in "what"
        # while the title and steps stay friendly.
        if issue.get("message") and not data.get("what"):
            data["what"] = issue["message"]
        return data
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
            cascade["plain_title"] = CASCADE_PLAIN.get(
                str(cascade.get("code") or ""), cascade.get("title") or ""
            )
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
        "friendly_note": "检查由本地工程和 Vivado 工具生成。原始日志与命令输出见“高级”。",
    }
    return data
