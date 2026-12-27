"""Structured knowledge base for common Vivado diagnostics.

This module is intentionally deterministic.  It records the error code, the
tool phase, a beginner-facing explanation and concrete repair steps, and it is
used both by the real-tool parser and by the log parser.  It is not a model
prompt: every entry is authored and reviewable.

The catalog is the durable part of the "training" workflow.  New real errors
can be reproduced with a test, added here, and immediately become searchable
guidance for future projects.
"""

from __future__ import annotations

import re

from typing import Any

SIMULATION_DOCS = ["https://docs.amd.com/r/en-US/ug900-vivado-logic-simulation"]
SYNTHESIS_DOCS = ["https://docs.amd.com/r/en-US/ug901-vivado-synthesis"]
CONSTRAINTS_DOCS = ["https://docs.amd.com/r/en-US/ug903-vivado-using-constraints"]
IMPLEMENTATION_DOCS = ["https://docs.amd.com/r/en-US/ug904-vivado-implementation"]
TIMING_DOCS = ["https://docs.amd.com/r/en-US/ug906-vivado-design-analysis"]
IP_DOCS = [
    "https://docs.amd.com/r/en-US/ug896-vivado-ip",
    "https://docs.amd.com/r/en-US/ug994-vivado-ip-subsystems",
]
BITSTREAM_DOCS = ["https://docs.amd.com/r/en-US/ug908-vivado-programming-debugging"]


def _entry(
    *,
    title: str,
    title_en: str,
    what: str,
    what_en: str,
    steps: list[str],
    steps_en: list[str],
    suggestion: str | None = None,
    suggestion_en: str | None = None,
    ignore: str = "如果这是有意为之，先记录设计意图并确认不会影响后续流程。",
    ignore_en: str = "If this is intentional, document the design intent and confirm it will not affect the later flow.",
    why: str = "",
    why_en: str = "",
    phase: str,
    category: str,
    severity: str = "high",
    cascade: bool = False,
    log_root: bool = False,
    noise: bool = False,
    docs: list[str] | None = None,
    difficulty: str | None = None,
    tags: list[str] | None = None,
    signature_template: str = "",
    minimal_repro: str = "",
    repro_status: str = "pending",
    fix_before: str = "",
    fix_after: str = "",
    fix_verified: bool = False,
    applicable_versions: list[str] | None = None,
    source: str = "official-doc",
) -> dict[str, Any]:
    if difficulty is None:
        if phase in {"implementation", "timing", "ip"}:
            difficulty = "advanced"
        elif phase in {"environment", "synthesis"} or category == "simulation-runtime":
            difficulty = "intermediate"
        else:
            difficulty = "beginner"
    if tags is None:
        tags = list(dict.fromkeys([
            phase,
            category,
            difficulty,
            "cascade" if cascade else "root",
        ]))
    if not signature_template:
        signature_template = "{code}|{phase}|{category}"
    return {
        "title": title,
        "title_en": title_en,
        "suggestion": suggestion or (steps[0] if steps else title),
        "suggestion_en": suggestion_en or (steps_en[0] if steps_en else title_en),
        "what": what,
        "what_en": what_en,
        "steps": list(steps),
        "steps_en": list(steps_en),
        "ignore": ignore,
        "ignore_en": ignore_en,
        "why": why,
        "why_en": why_en,
        "phase": phase,
        "category": category,
        "severity": severity,
        "cascade": bool(cascade),
        "log_root": bool(log_root),
        "noise": bool(noise),
        "docs": list(docs or []),
        "difficulty": difficulty,
        "tags": list(tags),
        "signature_template": signature_template,
        "minimal_repro": minimal_repro,
        "repro_status": repro_status,
        "fix_before": fix_before,
        "fix_after": fix_after,
        "fix_verified": bool(fix_verified),
        "applicable_versions": list(applicable_versions or ["Vivado 2024.2"]),
        "source": source,
    }


ERROR_CATALOG: dict[str, dict[str, Any]] = {
    "XSIM 43-4099": _entry(
        title="模块缺少 timescale",
        title_en="Module is missing a timescale",
        what="设计里至少有一个模块带 `timescale，但被报告的模块没有。xelab 在检查仿真时间单位时认为不完整，因此停止 elaboration。",
        what_en="At least one module in the design has a `timescale, but the reported module does not. xelab treats the simulation time units as incomplete and stops elaboration.",
        steps=[
            "打开报错引用的设计文件（例如 counter.v）。",
            "在 module 声明前加上 `` `timescale 1ns/1ps ``。",
            "确认工程内其它设计文件使用相同的 timescale，或都明确写出。",
            "保存后重新运行检查和仿真。",
        ],
        steps_en=[
            "Open the design file referenced by the error (for example counter.v).",
            "Add `` `timescale 1ns/1ps `` before the module declaration.",
            "Confirm other design files use the same timescale, or state it explicitly in each file.",
            "Save and rerun the check and simulation.",
        ],
        suggestion="在缺少 timescale 的设计文件开头加 `timescale，或统一所有模块的 timescale。",
        suggestion_en="Add `timescale at the top of the design file that lacks it, or make all modules use the same timescale.",
        phase="xelab",
        category="simulation",
        log_root=True,
        docs=SIMULATION_DOCS,
    ),
    "XSIM 43-3225": _entry(
        title="仿真顶层或设计单元未找到",
        title_en="Simulation top or design unit not found",
        what="xelab 找不到仿真的顶层设计单元。可能是 Testbench 没有加入 sim_1、模块名大小写不对，或 sim_1 的 TopModule 指向了不存在的模块。",
        what_en="xelab cannot find the design unit used as the simulation top. The testbench may not be in sim_1, its module name may differ in letter case, or sim_1 TopModule may point to a module that does not exist.",
        steps=[
            "打开 .xpr 的 sim_1，查看 TopModule 的名称。",
            "对照 Testbench 源文件里的 module 名称，检查大小写和拼写。",
            "确认 Testbench 文件已加入 sim_1，且文件没有被移走或改名。",
            "保存后重新运行仿真检查。",
        ],
        steps_en=[
            "Open sim_1 in the .xpr and check the TopModule name.",
            "Compare it with the module name in the testbench source, including letter case and spelling.",
            "Confirm the testbench file is in sim_1 and has not been moved or renamed.",
            "Save and rerun the simulation check.",
        ],
        phase="xelab",
        category="simulation",
        log_root=True,
        docs=SIMULATION_DOCS,
    ),
    "USF-XSim-62": _entry(
        title="仿真编译步骤失败",
        title_en="Simulation compilation step failed",
        what="Vivado 的仿真编译步骤没有通过。它通常不是独立原因，而是更早的源文件、GCC、路径或权限问题的结果。",
        what_en="Vivado's simulation compile step failed. It is usually not an independent cause; it is often the result of an earlier source, GCC, path, or permission problem.",
        steps=[
            "先查看本次编译之前的第一条 ERROR。",
            "确认 xvlog 是否有语法、include 或文件集错误。",
            "确认 GCC 与 Vivado 环境可用，路径中没有未转义的特殊字符。",
            "修复根因后重新运行仿真。",
        ],
        steps_en=[
            "Find the first ERROR before this compile-step failure.",
            "Check whether xvlog reported a syntax, include, or fileset error.",
            "Confirm GCC and the Vivado environment are available and the path has no unescaped special characters.",
            "Fix the root cause and rerun the simulation.",
        ],
        phase="simulation",
        category="simulation",
        cascade=True,
        docs=SIMULATION_DOCS,
    ),
    "Vivado 12-4473": _entry(
        title="仿真运行失败",
        title_en="Simulation run failed",
        what="仿真在启动阶段失败。常见原因是前面的编译失败，或 XSim/GCC 环境问题引起的级联。",
        what_en="The simulation failed during startup. Common causes are an earlier compile failure or a cascade from an XSim/GCC environment issue.",
        steps=[
            "先查看日志里更早的逐条 ERROR，不要只处理这一条。",
            "确认 xelab 和仿真可执行文件都已成功启动。",
            "确认没有旧的、被锁住的仿真目录或进程。",
            "修复根因后重新运行仿真。",
        ],
        steps_en=[
            "Look at earlier individual ERROR lines in the log; do not handle only this one.",
            "Confirm xelab and the simulation executable both started successfully.",
            "Confirm there is no stale locked simulation directory or process.",
            "Fix the root cause and rerun the simulation.",
        ],
        phase="simulation",
        category="simulation",
        cascade=True,
        docs=SIMULATION_DOCS,
    ),
    "Vivado 12-13340": _entry(
        title="XSim 找不到 GCC 编译器",
        title_en="XSim cannot find the GCC compiler",
        what="Vivado 仿真器无法从安装路径自动找到 GCC 可执行文件。后续的编译失败、启动失败通常由它引起，不是 RTL 逻辑错误。",
        what_en="Vivado's simulator cannot automatically find the GCC executable from the installation path. Later compile and launch failures are usually caused by this, not by RTL logic.",
        steps=[
            "关闭 Vivado，使用安装目录中的 settings64.bat 重新启动。",
            "打开 Tools → Settings → Tool Options，检查 GCC 路径。",
            "确认安装目录中的 XSim GCC 组件存在。",
            "必要时修复或重新安装 XSim 仿真组件，然后重新检查。",
        ],
        steps_en=[
            "Close Vivado and restart it from the installation's settings64.bat.",
            "Open Tools → Settings → Tool Options and check the GCC path.",
            "Confirm the XSim GCC component exists in the installation directory.",
            "If needed, repair or reinstall the XSim simulation components, then check again.",
        ],
        phase="environment",
        category="environment",
        log_root=True,
        docs=SIMULATION_DOCS,
    ),
    "Common 17-180": _entry(
        title="外部程序启动失败",
        title_en="External program failed to start",
        what="Vivado 尝试启动一个外部程序但没有成功。它本身不说明具体是哪个程序，需要结合日志中更早的环境或 GCC 错误判断。",
        what_en="Vivado tried to launch an external program but it did not start. This message alone does not identify the program; use earlier environment or GCC errors in the log.",
        steps=[
            "先找日志里更早的 ERROR，尤其是找不到 GCC、路径或权限问题。",
            "确认用 settings64.bat 启动 Vivado，外部程序路径和环境变量正确。",
            "关闭旧的 Vivado/仿真进程后重试。",
            "修好根因后再运行检查。",
        ],
        steps_en=[
            "Find earlier ERROR lines, especially missing GCC, path, or permission issues.",
            "Confirm Vivado was started from settings64.bat and the external program path and environment variables are correct.",
            "Close old Vivado or simulation processes and try again.",
            "Fix the root cause before rerunning the check.",
        ],
        phase="environment",
        category="environment",
        cascade=True,
        docs=SIMULATION_DOCS,
    ),
    "Common 17-345": _entry(
        title="Vivado 许可证未找到",
        title_en="Vivado license was not found",
        what="Vivado 请求的功能没有可用许可证，或许可证文件/服务器没有配置到当前环境。",
        what_en="No license is available for the requested Vivado feature, or the license file/server is not configured for this environment.",
        steps=[
            "确认本机是否有该器件的有效许可证。",
            "检查 XILINXD_LICENSE_FILE / LM_LICENSE_FILE 等许可证环境变量。",
            "确认许可证服务器可访问且没有过期。",
            "修复许可证环境后重新启动 Vivado 和检查。",
        ],
        steps_en=[
            "Confirm the machine has a valid license for this device.",
            "Check license environment variables such as XILINXD_LICENSE_FILE and LM_LICENSE_FILE.",
            "Confirm the license server is reachable and the license has not expired.",
            "Fix the license environment, then restart Vivado and the check.",
        ],
        phase="environment",
        category="environment",
        log_root=True,
        docs=SIMULATION_DOCS,
    ),
    "filemgmt 56-199": _entry(
        title="文件解析信息刷新警告",
        title_en="File parsing information refresh warning",
        what="Vivado 在刷新文件集时暂时拿不到完整的实时语法信息。大量重复出现时通常只是刷新噪声。",
        what_en="Vivado could not obtain complete real-time syntax information while refreshing the fileset. Repeated occurrences are usually refresh noise.",
        steps=[
            "先确认文件确实能通过 xvlog 编译。",
            "如果出现大量重复且没有实际编译失败，可把它当作噪声。",
            "如果文件本身有错误，以编译器给出的具体错误为准。",
        ],
        steps_en=[
            "First confirm the file actually compiles with xvlog.",
            "If it appears repeatedly without an actual compile failure, treat it as noise.",
            "If the file itself has errors, rely on the specific compiler error.",
        ],
        phase="simulation",
        category="simulation",
        severity="info",
        noise=True,
        docs=SIMULATION_DOCS,
    ),
    "Synth 8-439": _entry(
        title="综合时找不到模块",
        title_en="Module not found during synthesis",
        what="综合器找不到某个模块定义。可能是文件没有加入 sources_1、模块名/大小写不对，或 include/库路径缺失。",
        what_en="The synthesizer cannot find a module definition. The file may not be in sources_1, the module name/case may be wrong, or an include/library path may be missing.",
        steps=[
            "确认模块文件已加入 sources_1。",
            "检查模块名、文件名和大小写是否一致。",
            "如果是 IP 或厂商原语，确认库和 IP 文件已经生成并加入工程。",
            "保存后重新运行综合。",
        ],
        steps_en=[
            "Confirm the module file is in sources_1.",
            "Check that the module name, file name, and letter case are consistent.",
            "If it is an IP or vendor primitive, confirm its library and generated files are in the project.",
            "Save and rerun synthesis.",
        ],
        phase="synthesis",
        category="synthesis",
        log_root=True,
        docs=SYNTHESIS_DOCS,
    ),
    "Synth 8-448": _entry(
        title="综合时端口连接不存在",
        title_en="Named port connection does not exist during synthesis",
        what="实例语句使用了目标模块不存在的端口名。可能是拼写错误、端口大小写不符，或实例使用了旧版本的子模块。",
        what_en="An instance uses a named port that does not exist on the target module. It may be a spelling/case error or an old version of the submodule.",
        steps=[
            "对照子模块的端口声明检查实例里的端口名。",
            "修正拼写和大小写，或删除多余的连接。",
            "确认子模块文件是最新版本。",
            "保存后重新运行综合。",
        ],
        steps_en=[
            "Check the port names in the instance against the submodule's port declarations.",
            "Fix spelling/case or remove the extra connection.",
            "Confirm the submodule file is the current version.",
            "Save and rerun synthesis.",
        ],
        phase="synthesis",
        category="interface",
        log_root=True,
        docs=SYNTHESIS_DOCS,
    ),
    "Synth 8-327": _entry(
        title="推断出锁存器（Latch）",
        title_en="Latch inferred",
        what="综合器为某个信号推断了锁存器。通常是因为 always 组合逻辑没有覆盖所有分支，留下了未赋值的路径。",
        what_en="The synthesizer inferred a latch for a signal. This usually happens when a combinational always block does not cover every branch, leaving a path without an assignment.",
        steps=[
            "找到被报告的信号对应的 always 块。",
            "检查 if/else、case 是否覆盖所有分支。",
            "在组合时序块开头给默认值，或改为时钟驱动的时序逻辑。",
            "保存后重新运行综合。",
        ],
        steps_en=[
            "Find the always block for the reported signal.",
            "Check whether if/else and case cover every branch.",
            "Give a default assignment at the start of the combinational block, or use clocked sequential logic.",
            "Save and rerun synthesis.",
        ],
        phase="synthesis",
        category="synthesis",
        severity="medium",
        log_root=True,
        docs=SYNTHESIS_DOCS,
    ),
    "Synth 8-6014": _entry(
        title="未使用的时序元件被移除",
        title_en="Unused sequential element removed",
        what="综合器移除了没有被使用的时序元件。它通常是警告，说明该寄存器对后续逻辑没有贡献。",
        what_en="The synthesizer removed a sequential element that is not used. This is usually a warning indicating that the register does not contribute to the implemented logic.",
        steps=[
            "确认这个寄存器是否本来就应该被使用。",
            "如果需要，检查它是否被后续逻辑读取。",
            "如果确认是多余逻辑，可以保留警告或清理代码。",
        ],
        steps_en=[
            "Confirm whether this register was intended to be used.",
            "If it is needed, check whether later logic reads it.",
            "If it is redundant, keep the warning or clean up the code.",
        ],
        phase="synthesis",
        category="synthesis",
        severity="low",
        noise=True,
        docs=SYNTHESIS_DOCS,
    ),
    "DRC MDRV-1": _entry(
        title="多个驱动源驱动同一网络",
        title_en="Multiple drivers on one net",
        what="一个网络被多个源同时驱动，例如两个 always/assign 或端口同时驱动它。综合/实现无法决定最终值。",
        what_en="A net is driven by more than one source, such as two always blocks or assigns. Synthesis/implementation cannot choose the final value.",
        steps=[
            "找到被报告的网络和所有驱动它的源。",
            "确认哪一个源应该真正驱动该网络。",
            "删除或断开其它驱动源。",
            "重新运行综合和实现。",
        ],
        steps_en=[
            "Find the reported net and every source that drives it.",
            "Confirm which source should actually drive the net.",
            "Remove or disconnect the other drivers.",
            "Rerun synthesis and implementation.",
        ],
        phase="implementation",
        category="design",
        log_root=True,
        docs=IMPLEMENTATION_DOCS,
    ),
    "DRC NSTD-1": _entry(
        title="I/O 标准未指定",
        title_en="Unspecified I/O standard",
        what="有顶层端口没有设置 IOSTANDARD，写 bitstream 或布局布线时无法确定电气标准。",
        what_en="A top-level port has no IOSTANDARD, so the electrical standard is unknown during bitstream generation or placement.",
        steps=[
            "找到被报告端口对应的 XDC 约束。",
            "按开发板原理图设置正确的 IOSTANDARD（例如 LVCMOS33）。",
            "确认没有同一 Bank 的电压标准冲突。",
            "重新运行实现或写 bitstream。",
        ],
        steps_en=[
            "Find the XDC constraints for the reported ports.",
            "Set the correct IOSTANDARD (for example LVCMOS33) according to the board schematic.",
            "Confirm there is no voltage-standard conflict in the same bank.",
            "Rerun implementation or bitstream generation.",
        ],
        phase="implementation",
        category="constraints",
        log_root=True,
        docs=CONSTRAINTS_DOCS,
        ignore="如果只是内部模块的调试端口，确认它不需要上板后再处理；最终上板仍必须设置。",
        ignore_en="If it is only an internal debug port, confirm before proceeding; it still needs an IOSTANDARD for final board use.",
    ),
    "DRC UCIO-1": _entry(
        title="逻辑端口未约束",
        title_en="Unconstrained logical port",
        what="有顶层逻辑端口没有 PACKAGE_PIN 约束，布局布线/写 bitstream 时不知道它应该接到哪个物理引脚。",
        what_en="A top-level logical port has no PACKAGE_PIN, so implementation does not know which physical pin it should use.",
        steps=[
            "查看 DRC 报告里未约束的端口名。",
            "确认这个端口是否需要上板。",
            "需要的话，在 XDC 中添加 PACKAGE_PIN。",
            "重新运行实现或写 bitstream。",
        ],
        steps_en=[
            "Look at the unconstrained port names in the DRC report.",
            "Confirm whether the port is needed on the board.",
            "If yes, add PACKAGE_PIN in the XDC.",
            "Rerun implementation or bitstream generation.",
        ],
        phase="implementation",
        category="constraints",
        log_root=True,
        docs=CONSTRAINTS_DOCS,
        ignore="如果端口只用于内部观察、不准备上板，需要明确说明设计意图。",
        ignore_en="If the port is only for internal observation and not for the board, document that intent explicitly.",
    ),
    "DRC BIVC-1": _entry(
        title="Bank 的 I/O 电压标准冲突",
        title_en="I/O standard conflict in a bank",
        what="同一个 Bank 内使用了互相冲突的 IOSTANDARD/VCCO 组合，写 bitstream 时会被 DRC 拦截。",
        what_en="Conflicting IOSTANDARD/VCCO combinations are used in the same bank, and the bitstream DRC blocks it.",
        steps=[
            "查看报告里的 Bank 编号和冲突端口。",
            "确认这个 Bank 实际应该使用的电压标准。",
            "把端口改为兼容的 IOSTANDARD，或调整 Bank 分配。",
            "重新运行实现或写 bitstream。",
        ],
        steps_en=[
            "Check the bank number and conflicting ports in the report.",
            "Confirm the voltage standard that this bank should actually use.",
            "Change the ports to a compatible IOSTANDARD or move them to another bank.",
            "Rerun implementation or bitstream generation.",
        ],
        phase="implementation",
        category="constraints",
        log_root=True,
        docs=CONSTRAINTS_DOCS,
    ),
    "Place 30-99": _entry(
        title="设计无法分割到多个 SLR（资源超限）",
        title_en="Design cannot be split across SLRs (resource overutilization)",
        what="设计太大或跨 SLR 资源分配不合理，布局器无法把逻辑切分到多个 SLR。",
        what_en="The design is too large or its cross-SLR resource assignment is unsuitable, so the placer cannot split it across SLRs.",
        steps=[
            "查看报告里各 SLR 的资源占用和可用量。",
            "减少资源占用，或调整 PBLOCK/区域约束。",
            "确认是否有不必要的 IP 或重复逻辑。",
            "重新运行综合和实现。",
        ],
        steps_en=[
            "Check resource usage and availability for each SLR in the report.",
            "Reduce resource usage or adjust PBLOCK/region constraints.",
            "Check for unnecessary IP or duplicated logic.",
            "Rerun synthesis and implementation.",
        ],
        phase="implementation",
        category="design",
        log_root=True,
        docs=IMPLEMENTATION_DOCS,
    ),
    "Place 30-640": _entry(
        title="RAMB 资源不足",
        title_en="Insufficient RAMB resources",
        what="设计需要的 RAMB18/RAMB36/BRAM 单元超过了目标器件可用数量。",
        what_en="The design requires more RAMB18/RAMB36/BRAM cells than the target device provides.",
        steps=[
            "查看报告里实际需要的 RAMB 数量和可用数量。",
            "减少存储深度/位宽、改用分布式 RAM/LUTRAM，或换更大器件。",
            "检查是否有重复生成的大容量存储。",
            "重新运行综合和实现。",
        ],
        steps_en=[
            "Check the required and available RAMB count in the report.",
            "Reduce memory depth/width, use distributed RAM/LUTRAM, or move to a larger device.",
            "Check for duplicated large memories.",
            "Rerun synthesis and implementation.",
        ],
        phase="implementation",
        category="design",
        log_root=True,
        docs=IMPLEMENTATION_DOCS,
    ),
    "Place 30-58": _entry(
        title="I/O 布局不可行",
        title_en="I/O placement is infeasible",
        what="引脚/封装/时钟或 I/O 标准组合无法在目标器件中合法布局。",
        what_en="The pin, package, clock, or I/O-standard combination cannot be legally placed in the target device.",
        steps=[
            "查看报告里冲突的端口、Bank 和约束。",
            "对照开发板原理图和器件封装核对 PACKAGE_PIN。",
            "检查时钟、配置脚和 I/O 标准是否兼容。",
            "修正约束后重新运行实现。",
        ],
        steps_en=[
            "Check the conflicting ports, banks, and constraints in the report.",
            "Verify PACKAGE_PIN against the board schematic and device package.",
            "Check whether clocks, configuration pins, and I/O standards are compatible.",
            "Fix the constraints and rerun implementation.",
        ],
        phase="implementation",
        category="constraints",
        log_root=True,
        docs=IMPLEMENTATION_DOCS,
    ),
    "Timing 38-282": _entry(
        title="设计未满足时序要求",
        title_en="Design failed to meet timing requirements",
        what="实现后的设计仍有 setup/hold 等时序违例，不能把当前结果当作时序收敛。",
        what_en="The implemented design still has setup/hold or other timing violations and cannot be treated as timing-closed.",
        steps=[
            "打开 timing summary，找出 WNS/TNS 最差的路径。",
            "查看关键路径上的逻辑级数和时钟约束。",
            "优化流水线、约束或时钟方案。",
            "重新综合/实现并确认时序。",
        ],
        steps_en=[
            "Open the timing summary and find the paths with the worst WNS/TNS.",
            "Inspect logic depth and clock constraints on the critical path.",
            "Optimize pipeline stages, constraints, or the clocking scheme.",
            "Rerun synthesis/implementation and confirm timing.",
        ],
        phase="timing",
        category="timing",
        log_root=True,
        docs=TIMING_DOCS,
    ),
    "Common 17-55": _entry(
        title="set_property 没有匹配到对象",
        title_en="set_property matched no objects",
        what="约束/属性命令的 get_* 或对象表达式返回了空集合，命令不知道要修改谁。常见于端口名写错、对象尚未生成或约束顺序不对。",
        what_en="The get_* or object expression in a constraint/property command returned an empty set, so the command has nothing to modify. Common causes are a wrong port name, a missing object, or wrong constraint order.",
        steps=[
            "查看报错命令里的 get_ports / get_cells 目标和名称。",
            "确认顶层端口或单元在当前阶段确实存在。",
            "检查名称大小写和方括号写法。",
            "修正约束后重新运行。",
        ],
        steps_en=[
            "Inspect the targets and names in the failing get_ports/get_cells command.",
            "Confirm the top-level port or cell exists at this phase.",
            "Check letter case and square-bracket notation.",
            "Fix the constraint and rerun.",
        ],
        phase="constraints",
        category="constraints",
        log_root=True,
        docs=CONSTRAINTS_DOCS,
    ),
    "Constraints 18-5210": _entry(
        title="没有可写出的约束",
        title_en="No constraints selected for write",
        what="Vivado 准备写约束文件或某条命令时没有选到任何约束对象。可能是约束文件为空、get_* 没有匹配，或写错了目标。",
        what_en="Vivado had no constraints to write, so the target set was empty. The constraint file may be empty, get_* may match nothing, or the target may be wrong.",
        steps=[
            "确认当前设计中确实有约束文件，且文件不是空的。",
            "检查读取/写出目标的路径和名称。",
            "确认 get_* 能匹配到对象。",
            "修正后重新运行。",
        ],
        steps_en=[
            "Confirm the current design has a non-empty constraints file.",
            "Check the path and name of the read/write target.",
            "Confirm get_* matches actual objects.",
            "Fix it and rerun.",
        ],
        phase="constraints",
        category="constraints",
        severity="medium",
        log_root=True,
        docs=CONSTRAINTS_DOCS,
    ),
    "IP_Flow 19-3664": _entry(
        title="IP 生成文件缺失",
        title_en="IP generated file is missing",
        what="工程引用了某个 IP 的生成文件，但该文件不存在。IP 可能未生成、生成失败，或工程被移动后路径失效。",
        what_en="The project references a generated IP file that does not exist. The IP may not have been generated, its generation may have failed, or the path became invalid after moving the project.",
        steps=[
            "查看报告里缺失的具体文件名。",
            "在 Vivado 中重新生成该 IP。",
            "确认 IP 输出目录仍在工程中。",
            "重新运行综合/仿真。",
        ],
        steps_en=[
            "Check the exact missing file name in the report.",
            "Regenerate that IP in Vivado.",
            "Confirm the IP output directory is still part of the project.",
            "Rerun synthesis/simulation.",
        ],
        phase="ip",
        category="ip",
        log_root=True,
        docs=IP_DOCS,
    ),
    "BD 41-759": _entry(
        title="Block Design 验证失败",
        title_en="Block Design validation failed",
        what="Block Design 里有未连接的必需接口、地址冲突或参数错误，无法通过验证。",
        what_en="The block design has an unconnected required interface, address conflict, or parameter error, so validation fails.",
        steps=[
            "在 Vivado 中运行 Validate Design，查看具体报错。",
            "检查未连接接口、地址映射和时钟/复位。",
            "修正后重新验证并生成输出产物。",
        ],
        steps_en=[
            "Run Validate Design in Vivado and read the specific error.",
            "Check unconnected interfaces, address mapping, clocks, and resets.",
            "Fix it, validate again, and regenerate output products.",
        ],
        phase="ip",
        category="ip",
        log_root=True,
        docs=IP_DOCS,
    ),

    "SIM.ERROR": _entry(
        title="仿真运行期错误（$error / 断言）",
        title_en="Simulation run-time error ($error / assertion)",
        what="xsim 在运行 Testbench 时输出了 Error。可能是 $error、断言失败或运行期环境错误。xsim 的进程退出码有时仍然是 0，所以必须检查运行期输出是否有 Error/Fatal。",
        what_en="xsim printed Error while running the testbench. It may be $error, an assertion failure, or a run-time environment error. xsim's process exit code is sometimes still 0, so the run-time output must be inspected for Error/Fatal.",
        steps=[
            "打开仿真输出，找到第一条 Error 以及紧随其后的文件/行号。",
            "结合实际时间、作用域和波形，确认是激励、断言还是被测设计的问题。",
            "修 Testbench 或设计后重新运行 xsim。",
            "确认退出码为 0，且运行输出不再有 Error/Fatal。",
        ],
        steps_en=[
            "Open the simulation output and find the first Error with the following file/line.",
            "Use the time, scope, and waveform to decide whether it is stimulus, assertion, or design logic.",
            "Fix the testbench or design and rerun xsim.",
            "Confirm exit code 0 and no Error/Fatal in the run output.",
        ],
        phase="simulation",
        category="simulation-runtime",
        docs=SIMULATION_DOCS,
    ),
    "SIM.FATAL": _entry(
        title="仿真运行期致命错误（$fatal）",
        title_en="Simulation run-time fatal error ($fatal)",
        what="Testbench 或设计调用了 $fatal，或者断言以不可恢复方式停止仿真。",
        what_en="The testbench or design called $fatal, or an assertion stopped the simulation as unrecoverable.",
        steps=[
            "查看 Fatal 文本和它前面的文件/行号。",
            "确认为什么条件触发了 $fatal 或断言。",
            "修正后重新运行 xsim。",
        ],
        steps_en=[
            "Read the Fatal text and the preceding file/line.",
            "Identify which condition triggered $fatal or the assertion.",
            "Fix it and rerun xsim.",
        ],
        phase="simulation",
        category="simulation-runtime",
        docs=SIMULATION_DOCS,
    ),
    "SIM.ASSERTION": _entry(
        title="仿真断言失败",
        title_en="Simulation assertion failed",
        what="SystemVerilog assertion 或 testbench 自带的检查条件在仿真中失败。",
        what_en="A SystemVerilog assertion or testbench check condition failed during simulation.",
        steps=[
            "找到断言的标签、文件、行号和时间。",
            "查看断言涉及的信号和触发时刻。",
            "修正设计或激励，或更新断言条件。",
            "重新运行 xsim 确认没有新的断言失败。",
        ],
        steps_en=[
            "Find the assertion label, file, line, and time.",
            "Inspect the signals and the moment the assertion fired.",
            "Fix the design or stimulus, or update the assertion condition.",
            "Rerun xsim and confirm no assertion failure remains.",
        ],
        phase="simulation",
        category="simulation-runtime",
        docs=SIMULATION_DOCS,
    ),
    "UVM_ERROR": _entry(
        title="UVM 错误",
        title_en="UVM error",
        what="UVM testbench 报告 UVM_ERROR。它通常是验证环境或被测设计在某个事务/检查点上违反了预期。",
        what_en="The UVM testbench reported UVM_ERROR. The verification environment or DUT violated an expectation at an item or check point.",
        steps=[
            "找到 UVM_ERROR 的 file(line)、时间、组件和消息 ID。",
            "查看对应的 transaction、scoreboard 或检查逻辑。",
            "修正 DUT 或验证环境后重新运行 UVM。",
            "确认没有新的 UVM_ERROR（UVM_WARNING 需按场景判断）。",
        ],
        steps_en=[
            "Find the UVM_ERROR file(line), time, component, and message ID.",
            "Inspect the transaction, scoreboard, or checking logic.",
            "Fix the DUT or verification environment and rerun UVM.",
            "Confirm no new UVM_ERROR remains (UVM_WARNING depends on the scenario).",
        ],
        phase="simulation",
        category="simulation-runtime",
        severity="high",
        docs=SIMULATION_DOCS,
    ),
    "UVM_FATAL": _entry(
        title="UVM 致命错误",
        title_en="UVM fatal error",
        what="UVM testbench 报告 UVM_FATAL，验证流程被立即终止。",
        what_en="The UVM testbench reported UVM_FATAL and stopped the verification flow.",
        steps=[
            "找到 UVM_FATAL 的文件行、时间、组件和消息 ID。",
            "先处理更早的 UVM_ERROR 或环境错误。",
            "修正后重新运行 UVM。",
        ],
        steps_en=[
            "Find the UVM_FATAL file/line, time, component, and message ID.",
            "Fix earlier UVM_ERROR or environment errors first.",
            "Fix it and rerun UVM.",
        ],
        phase="simulation",
        category="simulation-runtime",
        severity="high",
        docs=SIMULATION_DOCS,
    ),
}

# Backward-compatible helpers used by the parser, log classifier and plain layer.
def get_catalog_entry(code: str) -> dict[str, Any] | None:
    return ERROR_CATALOG.get(str(code or ""))


def catalog_hints() -> dict[str, tuple[str, str]]:
    return {
        code: (entry["title"], entry["suggestion"])
        for code, entry in ERROR_CATALOG.items()
    }


def catalog_cascade_codes() -> set[str]:
    return {code for code, entry in ERROR_CATALOG.items() if entry.get("cascade")}


def catalog_log_rules() -> dict[str, dict[str, Any]]:
    rules: dict[str, dict[str, Any]] = {}
    for code, entry in ERROR_CATALOG.items():
        rules[code] = {
            "root": bool(entry.get("log_root")),
            "cascade": bool(entry.get("cascade")),
            "noise": bool(entry.get("noise")),
            "severity": entry.get("severity", "high"),
            "title": entry["title"],
            "message": entry["what"],
            "suggestion": entry["suggestion"],
        }
    return rules


def catalog_plain(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": entry["title"],
        "what": entry["what"],
        "steps": list(entry["steps"]),
        "ignore": entry["ignore"],
        "why": entry.get("why", ""),
        "before": "先确认标题里的文件和行号，再开始修改；一次只处理一条错误。",
        "after": "保存后重新运行检查，确认这条错误消失。",
    }


RULE_CATALOG: dict[str, dict[str, Any]] = {
    "vivado.rtl.missing-include": _entry(
        title="include 文件缺失",
        title_en="include file is missing",
        what="静态 RTL 检查发现源文件里有 `include，但当前工程的源文件目录和 include 搜索路径中都找不到这个文件。",
        what_en="The static RTL check found an `include in a source file, but the file is not present in the project source directories or include search paths.",
        steps=[
            "打开报错指向的 .v/.sv 文件，查看 include 语句的文件名。",
            "确认文件存在，并检查大小写、扩展名和相对路径。",
            "如果文件在别的目录，把该目录加入 .xpr 的 include 路径。",
            "保存后重新运行检查。",
        ],
        steps_en=[
            "Open the .v/.sv file referenced by the error and inspect the include file name.",
            "Confirm the file exists and check its letter case, extension, and relative path.",
            "If it is in another directory, add that directory to the .xpr include paths.",
            "Save and rerun the check.",
        ],
        phase="xvlog",
        category="include",
    ),
    "vivado.rtl.multiple-driver": _entry(
        title="信号存在多驱动",
        title_en="Signal has multiple drivers",
        what="同一个信号被多个 always/assign/子模块输出驱动。综合器无法确定最终值，仿真和综合结果也可能不一致。",
        what_en="The same signal is driven by multiple always blocks, assign statements, or submodule outputs. Synthesis cannot determine the final value, and simulation and synthesis may differ.",
        steps=[
            "找到被报告的信号和所有驱动它的位置。",
            "确认哪一个源应该真正驱动这个信号。",
            "删除或合并其它驱动源。",
            "保存后重新运行检查。",
        ],
        steps_en=[
            "Find the reported signal and every place that drives it.",
            "Confirm which source should actually drive it.",
            "Remove or merge the other drivers.",
            "Save and rerun the check.",
        ],
        phase="synthesis",
        category="design",
    ),
    "vivado.rtl.port-width-mismatch": _entry(
        title="端口位宽不匹配",
        title_en="Port width mismatch",
        what="实例连接的信号位宽与子模块声明不一致。高位可能被截断，或低位补零，具体取决于方向和仿真/综合规则。",
        what_en="The connected signal width differs from the submodule port declaration. Upper bits may be truncated or lower bits zero-extended, depending on direction and the rules of the flow.",
        steps=[
            "对照子模块端口声明的位宽和实例连接。",
            "确认该连接应该使用完整位宽还是有意截取。",
            "修改声明或连接位宽，或明确写出切片。",
            "保存后重新运行检查。",
        ],
        steps_en=[
            "Compare the submodule port declaration width with the instance connection.",
            "Confirm whether the full width is intended or truncation is deliberate.",
            "Change the declaration/connection width or write an explicit slice.",
            "Save and rerun the check.",
        ],
        phase="xvlog",
        category="interface",
    ),
    "vivado.rtl.unconnected-port": _entry(
        title="实例输出端口未连接",
        title_en="Instance output port is unconnected",
        what="子模块的输出端口没有连接到任何网络。之后可能需要这个结果时，会得到悬空值。",
        what_en="A submodule output port is not connected to any net. If that result is needed later, it will be dangling.",
        steps=[
            "找到实例语句里未连接的端口。",
            "确认这个输出是否需要被使用。",
            "需要的话补上连接，不需要的话写清楚原因。",
            "保存后重新运行检查。",
        ],
        steps_en=[
            "Find the unconnected port in the instance statement.",
            "Confirm whether this output is needed.",
            "Add the connection if needed; otherwise document why it is unused.",
            "Save and rerun the check.",
        ],
        phase="xvlog",
        category="interface",
        ignore="有些测试模块会故意不连接输出；正式功能中建议明确处理。",
        ignore_en="Some test modules intentionally leave outputs open; in production functionality, handle them explicitly.",
    ),
    "vivado.rtl.unknown-parameter": _entry(
        title="实例覆盖了不存在的参数",
        title_en="Instance overrides a parameter that does not exist",
        what="实例化时写了一个目标模块没有声明的参数名。Vivado 找不到它，参数覆盖不会生效，甚至直接报错。",
        what_en="The instantiation overrides a parameter that the target module does not declare. Vivado cannot find it; the override will not apply and may fail directly.",
        steps=[
            "查看实例语句中的参数覆盖。",
            "对照子模块的 parameter 声明，修正名称和大小写。",
            "确认子模块版本正确。",
            "保存后重新运行检查。",
        ],
        steps_en=[
            "Check the parameter overrides in the instance statement.",
            "Compare them with the submodule parameter declarations and fix names/case.",
            "Confirm the submodule version is correct.",
            "Save and rerun the check.",
        ],
        phase="xvlog",
        category="interface",
    ),
    "vivado.rtl.unresolved-module-candidate": _entry(
        title="源码中没有找到子模块定义",
        title_en="Submodule definition not found in the source set",
        what="实例引用了一个模块，但当前 sources_1 中找不到它的定义。可能是文件没有加入工程、模块名拼写错误，或使用了未生成的 IP。",
        what_en="An instance references a module, but its definition is not in the current sources_1. The file may not be in the project, the module name may be misspelled, or the IP may not be generated.",
        steps=[
            "确认模块文件已经加入 sources_1。",
            "检查模块名、文件名和大小写是否一致。",
            "如果是 IP，确认 IP 已生成并加入工程。",
            "保存后重新运行检查。",
        ],
        steps_en=[
            "Confirm the module file is in sources_1.",
            "Check that the module name, file name, and letter case are consistent.",
            "If it is an IP, confirm it has been generated and added to the project.",
            "Save and rerun the check.",
        ],
        phase="xvlog",
        category="module",
    ),
}


def catalog_rule_plain(rule_id: str) -> dict[str, Any] | None:
    entry = RULE_CATALOG.get(str(rule_id or ""))
    return catalog_plain(entry) if entry else None


def issue_signature(code: str, phase: str, message: str, category: str = "") -> str:
    """Return a stable signature without the full prose or file path.

    The code and phase are the primary keys; quoted identifiers add the
    module/port/signal dimension.  This is intentionally not a hash of the
    whole message, so small wording changes do not invalidate a rule.
    """
    code = str(code or "").strip()
    phase = str(phase or "unknown").strip()
    text = str(message or "")
    lower = text.lower()
    parts = [part for part in (code, phase) if part]
    if "timescale" in lower:
        parts.append("timescale")
    if "assert" in lower:
        parts.append("assertion")
    token_re = re.compile(r"['\"]([^'\"]+)['\"]")
    tokens: list[str] = []
    for token in token_re.findall(text):
        token = token.strip()
        if not token or len(token) > 120:
            continue
        if "/" in token or "\\" in token:
            continue
        if token.lower().endswith((".v", ".sv", ".vh", ".svh", ".txt", ".log")):
            continue
        if token.lower() in {"error", "fatal", "warning", "module", "port", "signal", "net"}:
            continue
        if token not in tokens:
            tokens.append(token)
    parts.extend(tokens[:2])
    if len(parts) == 2 and category:
        parts.append(category)
    return "|".join(parts)


def catalog_english_pairs() -> dict[str, str]:
    pairs: dict[str, str] = {}
    for entry in list(ERROR_CATALOG.values()) + list(RULE_CATALOG.values()):
        for field in ("title", "suggestion", "what", "ignore", "why"):
            zh = str(entry.get(field) or "")
            en = str(entry.get(f"{field}_en") or "")
            if zh and en:
                pairs[zh] = en
        for zh, en in zip(entry.get("steps", []), entry.get("steps_en", [])):
            if zh and en:
                pairs[str(zh)] = str(en)
    return pairs


def catalog_codes() -> list[str]:
    return sorted(ERROR_CATALOG)


# Metadata for cases that were reproduced and fixed in real Vivado runs.  A
# case is only listed here after a temporary-copy fix run has shown: exit code
# 0, the original code gone, and no new blocking issues.  Tests pin these cases.
VERIFIED_FIXES = {
    "VRFC 10-3180": {
        "case": "student_tb_port_typo",
        "fix": "把 Testbench 实例端口 .clock(clk) 改成设计声明的 .clk(clk)",
        "test": "tests/test_vivado_c_group.py::test_student_testbench_flow_finds_interface_error_and_recovers",
    },
    "XSIM 43-4099": {
        "case": "missing_timescale",
        "fix": "在缺少 timescale 的设计文件 module 声明前加 `timescale 1ns/1ps",
        "test": "tests/test_vivado_c_group.py::test_missing_timescale_is_located_and_explained",
    },
    "SIM.ERROR": {
        "case": "student_runtime_error",
        "fix": "移除或修正触发 $error 的 Testbench 条件/激励",
        "test": "tests/test_vivado_c_group.py::test_runtime_error_requires_xsim_and_recovers",
    },
}

for _code, _meta in {
    "XSIM 43-4099": {
        "minimal_repro": "examples/vivado_student_tb：用 rtl/counter_no_timescale.v 替换 rtl/counter.v",
        "repro_status": "available",
        "fix_before": "",
        "fix_after": "`timescale 1ns/1ps",
        "source": "real-tool",
        "fix_verified": True,
        "signature_template": "XSIM 43-4099|xelab|timescale",
        "tags": ["simulation", "timescale", "testbench", "beginner"],
    },
    "XSIM 43-3225": {
        "minimal_repro": "把 sim_1 的 TopModule 指向一个不存在的模块名",
        "repro_status": "available",
        "source": "real-tool",
        "signature_template": "XSIM 43-3225|xelab|top_module",
    },
    "SIM.ERROR": {
        "minimal_repro": "examples/vivado_student_tb：在 counter_tb 中加入 #10 $error(\"...\")",
        "repro_status": "available",
        "fix_verified": True,
        "source": "real-tool",
        "signature_template": "SIM.ERROR|simulation|$error",
        "tags": ["simulation", "runtime", "$error", "intermediate"],
    },
    "SIM.FATAL": {
        "minimal_repro": "在 Testbench 中调用 $fatal",
        "repro_status": "available",
        "source": "real-tool",
        "signature_template": "SIM.FATAL|simulation|$fatal",
    },
    "SIM.ASSERTION": {
        "minimal_repro": "在 Testbench 中加入一个会失败的 SystemVerilog assertion",
        "repro_status": "pending",
        "source": "real-tool",
        "signature_template": "SIM.ASSERTION|simulation|assertion",
    },
    "UVM_ERROR": {
        "minimal_repro": "运行一个带 UVM_ERROR 的 UVM testbench",
        "repro_status": "pending",
        "source": "official-doc",
        "signature_template": "UVM_ERROR|simulation|component",
    },
    "UVM_FATAL": {
        "minimal_repro": "运行一个带 UVM_FATAL 的 UVM testbench",
        "repro_status": "pending",
        "source": "official-doc",
        "signature_template": "UVM_FATAL|simulation|component",
    },
}.items():
    ERROR_CATALOG[_code].update(_meta)

for _code, _meta in VERIFIED_FIXES.items():
    if _code in ERROR_CATALOG:
        ERROR_CATALOG[_code]["fix_verified"] = True


# The original ten xvlog/xelab/xsim guides were authored before the structured
# catalog existed.  Keep their rich hand-written plain text, but expose the
# same structured metadata for lookup, reporting and evaluation.
LEGACY_CODE_METADATA = {
    "VRFC 10-4982": {
        "difficulty": "beginner",
        "tags": ["xvlog", "syntax", "keyword", "beginner"],
        "source": "real-tool",
        "minimal_repro": "tests/fixtures/vivado/xvlog_syntax.txt",
        "repro_status": "available",
        "signature_template": "VRFC 10-4982|xvlog|syntax",
    },
    "VRFC 10-8549": {
        "difficulty": "beginner",
        "tags": ["xvlog", "syntax", "keyword", "beginner"],
        "source": "real-tool",
        "minimal_repro": "tests/fixtures/vivado/xvlog_syntax.txt（同一语法错误后的关键字级联）",
        "repro_status": "available",
        "signature_template": "VRFC 10-8549|xvlog|keyword",
    },
    "VRFC 10-2989": {
        "difficulty": "beginner",
        "tags": ["xvlog", "declaration", "identifier", "beginner"],
        "source": "real-tool",
        "minimal_repro": "tests/test_vivado_c_group.py 的未声明标识符夹具",
        "repro_status": "available",
        "signature_template": "VRFC 10-2989|xvlog|identifier",
    },
    "VRFC 10-3195": {
        "difficulty": "beginner",
        "tags": ["xvlog", "include", "beginner"],
        "source": "real-tool",
        "minimal_repro": "tests/test_vivado_c_group.py 的缺 include 夹具",
        "repro_status": "available",
        "signature_template": "VRFC 10-3195|xvlog|include",
    },
    "VRFC 10-3609": {
        "difficulty": "beginner",
        "tags": ["xvlog", "module", "duplicate", "beginner"],
        "source": "real-tool",
        "minimal_repro": "tests/test_vivado_c_group.py 的重复模块夹具",
        "repro_status": "available",
        "signature_template": "VRFC 10-3609|xvlog|module",
    },
    "VRFC 10-2063": {
        "difficulty": "beginner",
        "tags": ["xelab", "module", "interface", "beginner"],
        "source": "real-tool",
        "minimal_repro": "tests/fixtures/vivado/xelab_missing_module.txt",
        "repro_status": "available",
        "signature_template": "VRFC 10-2063|xelab|module",
    },
    "VRFC 10-3180": {
        "difficulty": "beginner",
        "tags": ["xelab", "interface", "port", "testbench", "beginner"],
        "source": "real-tool",
        "minimal_repro": "examples/vivado_student_tb：把 TB 的 .clk 改成 .clock",
        "repro_status": "available",
        "fix_before": ".clock(clk),",
        "fix_after": ".clk(clk),",
        "fix_verified": True,
        "signature_template": "VRFC 10-3180|xelab|port",
    },
    "VRFC 10-1280": {
        "difficulty": "beginner",
        "tags": ["xvlog", "procedural", "wire", "reg", "beginner"],
        "source": "real-tool",
        "minimal_repro": "tests/fixtures/vivado/xvlog_10_1280_wire.txt",
        "repro_status": "available",
        "signature_template": "VRFC 10-1280|xvlog|wire-reg",
    },
    "VRFC 10-8530": {
        "difficulty": "intermediate",
        "tags": ["xvlog", "module", "cascade"],
        "source": "real-tool",
        "minimal_repro": "tests/fixtures/vivado/xvlog_syntax.txt（同一次 xvlog 输出中的级联）",
        "repro_status": "available",
        "signature_template": "VRFC 10-8530|xvlog|module-ignored",
    },
    "XSIM 43-3322": {
        "difficulty": "intermediate",
        "tags": ["xelab", "simulation", "cascade"],
        "source": "real-tool",
        "minimal_repro": "tests/fixtures/vivado/xelab_missing_module.txt 的顶层失败级联",
        "repro_status": "available",
        "signature_template": "XSIM 43-3322|xelab|elaboration",
    },
}


def all_code_metadata() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for code, entry in ERROR_CATALOG.items():
        result[code] = {
            "code": code,
            "difficulty": entry.get("difficulty", ""),
            "tags": list(entry.get("tags") or []),
            "source": entry.get("source", ""),
            "minimal_repro": entry.get("minimal_repro", ""),
            "repro_status": entry.get("repro_status", ""),
            "fix_before": entry.get("fix_before", ""),
            "fix_after": entry.get("fix_after", ""),
            "fix_verified": bool(entry.get("fix_verified")),
            "signature_template": entry.get("signature_template", ""),
            "applicable_versions": list(entry.get("applicable_versions") or []),
        }
    for code, meta in LEGACY_CODE_METADATA.items():
        entry = ERROR_CATALOG.get(code, {})
        result[code] = {
            "code": code,
            "difficulty": entry.get("difficulty", meta.get("difficulty", "")),
            "tags": list(entry.get("tags") or meta.get("tags") or []),
            "source": entry.get("source", meta.get("source", "")),
            "minimal_repro": entry.get("minimal_repro", meta.get("minimal_repro", "")),
            "repro_status": entry.get("repro_status", meta.get("repro_status", "")),
            "fix_before": entry.get("fix_before", meta.get("fix_before", "")),
            "fix_after": entry.get("fix_after", meta.get("fix_after", "")),
            "fix_verified": bool(entry.get("fix_verified", meta.get("fix_verified", False))),
            "signature_template": entry.get("signature_template", meta.get("signature_template", "")),
            "applicable_versions": list(entry.get("applicable_versions") or ["Vivado 2024.2"]),
        }
    return result
