"""The ``keryx`` command line interface.

The CLI talks to the same service layer as the web workbench, so it works
without starting an HTTP server. ``keryx serve`` starts the browser workbench.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import settings
from .db import HistoryStore
from .local_tests import LocalTestError, run_generated_tests
from .service import KeryxService

LANGUAGES = ["auto", "python", "java", "javascript", "cpp"]
LANGUAGE_BY_SUFFIX = {
    ".py": "python",
    ".java": "java",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "javascript",
    ".tsx": "javascript",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".h": "cpp",
    ".hpp": "cpp",
}
SEVERITY_ORDER = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
    "info": 0,
}
SEVERITY_LABEL = {
    "critical": "严重",
    "high": "高",
    "medium": "中",
    "low": "低",
    "info": "提示",
}


class CliError(RuntimeError):
    """A user-facing CLI error."""


def _service() -> KeryxService:
    return KeryxService(settings, HistoryStore(settings.database_path))


def _read_input(source: str | None, label: str) -> str:
    if source in (None, "-"):
        if sys.stdin.isatty():
            raise CliError(
                f"缺少{label}。请把内容通过管道传入，或用参数提供文件路径。"
            )
        text = sys.stdin.read()
    else:
        path = Path(source)
        if not path.exists():
            raise CliError(f"文件不存在：{source}")
        text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise CliError(f"{label}为空。")
    return text


def _language_for(source: str | None, explicit: str) -> str:
    if explicit != "auto":
        return explicit
    if source and source not in (None, "-"):
        mapped = LANGUAGE_BY_SUFFIX.get(Path(source).suffix.lower())
        if mapped:
            return mapped
    return "auto"


def _print_warnings(meta: dict) -> None:
    for warning in meta.get("warnings", []):
        print(f"keryx: {warning}", file=sys.stderr)


def _print_json(data: dict, meta: dict) -> None:
    print(json.dumps({"ok": True, "data": data, "meta": meta}, ensure_ascii=False, indent=2))


def _emit(text: str, output: str | None) -> None:
    if output:
        path = Path(output)
        if path.parent and str(path.parent) not in {"", "."}:
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"keryx: 已写入 {path}", file=sys.stderr)
        return
    sys.stdout.write(text)
    if text and not text.endswith("\n"):
        sys.stdout.write("\n")


def _emit_result(data: dict, output: str | None, field: str) -> None:
    _emit(data.get(field, ""), output)


def _selected_language(args: argparse.Namespace, source: str | None) -> str:
    return _language_for(source, getattr(args, "language", "auto"))


def command_generate(args: argparse.Namespace) -> int:
    prompt = " ".join(args.prompt).strip() if args.prompt else ""
    if not prompt:
        prompt = _read_input(None, "需求").strip()
    context = args.context or ""
    if args.context_file:
        context = _read_input(args.context_file, "上下文")
    data, meta = _service().generate(
        prompt,
        _language_for(None, args.language),
        context,
    )
    if args.json:
        _print_json(data, meta)
        return 0
    if not data.get("code"):
        print("keryx: 模型没有返回代码。", file=sys.stderr)
        _print_warnings(meta)
        if data.get("explanation"):
            print(data["explanation"], file=sys.stderr)
        return 1
    if args.explain and data.get("explanation"):
        print(data["explanation"], file=sys.stderr)
    _emit_result(data, args.output, "code")
    _print_warnings(meta)
    return 0


def command_complete(args: argparse.Namespace) -> int:
    source = args.file
    code = _read_input(source, "代码")
    data, meta = _service().complete(code, _selected_language(args, source))
    if args.json:
        _print_json(data, meta)
        return 0
    _print_warnings(meta)
    if not data.get("completion"):
        print("keryx: 当前上下文没有补全建议。", file=sys.stderr)
        return 1
    _emit_result(data, args.output, "completion")
    return 0


def format_review(data: dict) -> str:
    lines = [f"评分：{data.get('score', 0)}/100", "", data.get("summary", ""), ""]
    issues = data.get("issues") or []
    if issues:
        lines.append("问题：")
        for issue in issues:
            severity = issue.get("severity", "info")
            line_no = issue.get("line", 0)
            location = f"第 {line_no} 行" if line_no else "整体"
            lines.append(
                f"- [{SEVERITY_LABEL.get(severity, severity)}] {location} {issue.get('title', '')}"
            )
            if issue.get("message"):
                lines.append(f"  {issue['message']}")
            if issue.get("suggestion"):
                lines.append(f"  建议：{issue['suggestion']}")
    else:
        lines.append("没有发现明显问题。")
    optimizations = data.get("optimizations") or []
    if optimizations:
        lines.extend(["", "优化建议："])
        lines.extend(f"- {item}" for item in optimizations)
    if data.get("refactor_note"):
        lines.extend(["", f"优先重构：{data['refactor_note']}"])
    if data.get("notes"):
        lines.extend(["", data["notes"]])
    return "\n".join(lines).strip() + "\n"


def command_review(args: argparse.Namespace) -> int:
    code = _read_input(args.file, "代码")
    data, meta = _service().review(code, _selected_language(args, args.file))
    if args.json:
        _print_json(data, meta)
    else:
        _print_warnings(meta)
        _emit(format_review(data), None)

    if args.fail_on:
        threshold = SEVERITY_ORDER[args.fail_on]
        offending = [
            issue
            for issue in data.get("issues", [])
            if SEVERITY_ORDER.get(issue.get("severity", "info"), 0) >= threshold
        ]
        if offending:
            print(
                f"keryx: 发现 {len(offending)} 个达到 {args.fail_on} 阈值的问题。",
                file=sys.stderr,
            )
            return 2
    return 0


def command_explain(args: argparse.Namespace) -> int:
    code = _read_input(args.file, "代码")
    data, meta = _service().explain(code, _selected_language(args, args.file))
    if args.json:
        _print_json(data, meta)
        return 0

    _print_warnings(meta)
    lines = [data.get("summary", ""), ""]
    if data.get("complexity"):
        lines.append(f"复杂度：{data['complexity']}")
    points = data.get("points") or []
    if points:
        lines.extend(["", "关键点："])
        for point in points:
            line_no = point.get("line", 0)
            prefix = f"第 {line_no} 行" if line_no else "整体"
            lines.append(f"- {prefix}：{point.get('text', '')}")
    _emit("\n".join(lines).strip() + "\n", None)
    return 0


def command_tests(args: argparse.Namespace) -> int:
    code = _read_input(args.file, "代码")
    data, meta = _service().tests(
        code,
        _selected_language(args, args.file),
        args.requirement or "",
    )
    if args.json:
        _print_json(data, meta)
        return 0
    print(f"框架：{data.get('framework', '')}", file=sys.stderr)
    if data.get("how_to_run"):
        print(f"运行：{data['how_to_run']}", file=sys.stderr)
    _print_warnings(meta)
    _emit_result(data, args.output, "test_code")
    return 0


def _plain_test_status(value: str) -> str:
    return {
        "passed": "通过",
        "failed": "失败",
        "timeout": "超时",
        "skipped": "已跳过",
        "error": "无法运行",
    }.get(value, value or "未运行")


def command_run_tests(args: argparse.Namespace) -> int:
    solution = _read_input(args.solution, "被测代码")
    test_code = _read_input(args.test, "测试代码")
    language = _language_for(args.solution, args.language)
    if language == "auto":
        language = _language_for(args.test, "auto")
    if language == "auto":
        raise CliError("无法从文件扩展名识别语言，请用 --language 指定。")
    if not args.confirm:
        if sys.stdin.isatty() and not args.json:
            answer = input(
                "Keryx 将在本地临时目录运行生成的测试，这会执行代码并可能产生副作用。继续? [y/N] "
            ).strip().lower()
            if answer not in {"y", "yes"}:
                return 2
        else:
            print(
                "keryx: 运行生成的测试会执行用户代码，非交互模式需要 --confirm。",
                file=sys.stderr,
            )
            return 2
    try:
        result = run_generated_tests(
            solution,
            test_code,
            language,
            framework=args.framework,
            timeout=args.timeout,
            sandbox=args.sandbox,
            confirm=True,
            keep_temp=args.keep_temp,
        )
    except LocalTestError as exc:
        raise CliError(str(exc)) from exc
    if args.json:
        print(
            json.dumps(
                {"ok": result.get("status") == "passed", "data": result},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"测试结果：{_plain_test_status(str(result.get('status') or ''))}")
        print(f"语言：{result.get('language', language)}    框架：{result.get('framework', '')}")
        print(
            f"隔离：{result.get('sandbox', '')}    耗时：{result.get('duration_ms', 0)} ms"
        )
        if result.get("command"):
            print("命令：" + " ".join(str(item) for item in result["command"]))
        if result.get("reason"):
            print(f"原因：{result['reason']}")
        if result.get("workdir"):
            print(f"临时目录（已保留）：{result['workdir']}")
        for label, key in (("标准输出", "stdout"), ("标准错误", "stderr")):
            text = str(result.get(key) or "").strip()
            if text:
                print(f"{label}：")
                print(text)
    status = str(result.get("status") or "")
    if status == "passed":
        return 0
    if status == "skipped":
        return 2
    return 1


def command_docs(args: argparse.Namespace) -> int:
    code = _read_input(args.file, "代码")
    data, meta = _service().docs(code, _selected_language(args, args.file))
    if args.json:
        _print_json(data, meta)
        return 0
    _print_warnings(meta)
    _emit_result(data, args.output, "doc_markdown")
    return 0


def format_diagnose(data: dict) -> str:
    lines = [data.get("summary", ""), ""]
    causes = data.get("likely_causes") or []
    if causes:
        lines.append("可能原因：")
        for cause in causes:
            confidence = float(cause.get("confidence", 0)) * 100
            lines.append(
                f"- {cause.get('cause', '')}（置信度 {confidence:.0f}%）：{cause.get('explanation', '')}"
            )
        lines.append("")
    fixes = data.get("fixes") or []
    if fixes:
        lines.append("修复顺序：")
        lines.extend(f"{index}. {fix}" for index, fix in enumerate(fixes, start=1))
        lines.append("")
    example = data.get("example")
    if example:
        lines.extend(["错误写法：", example.get("before", ""), "", "修复写法：", example.get("after", ""), ""])
    checklist = data.get("checklist") or []
    if checklist:
        lines.append("接下来检查：")
        lines.extend(f"- {item}" for item in checklist)
    return "\n".join(lines).strip() + "\n"


def command_diagnose(args: argparse.Namespace) -> int:
    error = args.error or _read_input(None, "错误信息")
    code = _read_input(args.code, "代码") if args.code else ""
    data, meta = _service().diagnose(error, code, _language_for(args.code, args.language))
    if args.json:
        _print_json(data, meta)
        return 0
    _print_warnings(meta)
    _emit(format_diagnose(data), None)
    return 0


def _plain_skip_reason(reason: str) -> str:
    text = str(reason or "")
    if not text:
        return "这次没有运行。"
    if "KERYX_VIVADO_RUN_ENABLED" in text:
        return "本机关掉了 Vivado 的实际检查。"
    if "请求未启用" in text:
        return "这次没有勾选实际检查。"
    if "synth" in text or "综合结果" in text:
        return "工程里还没有可用的综合结果。先在 Vivado 里跑一次综合。"
    if "settings64.bat" in text:
        return "找不到 Vivado 的启动脚本 settings64.bat。"
    if "超时" in text:
        return "这次检查等得太久，已经停止。"
    return "具体原因可以展开原始输出看。"


def _plain_run_status(value: str) -> str:
    return {
        "passed": "通过",
        "failed": "没通过",
        "skipped": "已跳过",
        "not_run": "还没运行",
    }.get(value, value or "还没运行")


def format_vivado(data: dict) -> str:
    project = data.get("project") or {}
    logs = data.get("logs")
    report = data.get("report_run") or {}
    tool = data.get("tool_run") or {}
    lines = [
        f"Vivado 工程：{project.get('name', '')}",
        f"芯片：{project.get('part', '')}    顶层模块：{data.get('top_module', '')}",
        f"文件：源码 {project.get('source_count', 0)} / 仿真 {project.get('simulation_count', 0)} / "
        f"约束 {project.get('constraint_count', 0)} / 缺少必需文件 {len(project.get('missing_required', []))}",
    ]
    verdict = (data.get("plain") or {}).get("verdict") or []
    if verdict:
        lines.append("")
        lines.append("摘要：")
        lines.extend(f"  - {item}" for item in verdict)

    if logs:
        lines.extend(
            [
                "",
                f"Vivado 日志：{logs.get('display_path', logs.get('path', ''))}",
                f"  错误 {logs.get('error_count', 0)} / 严重警告 {logs.get('critical_warning_count', 0)} / "
                f"警告 {logs.get('warning_count', 0)}",
            ]
        )
        for item in logs.get("root_causes", []):
            plain = item.get("plain") or {}
            lines.append(
                f"  原因：{plain.get('title') or item.get('title')} "
                f"（{item.get('count')} 次，第一次在第 {item.get('first_line')} 行，错误码 {item.get('code')}）"
            )
            if plain.get("what"):
                lines.append(f"    说明：{plain['what']}")
            for evidence in (item.get("evidence") or [])[:3]:
                lines.append(f"    {evidence.get('line', 0):>5}  {evidence.get('text', '')}")
            if plain.get("steps"):
                lines.append("    解决步骤：")
                if plain.get("before"):
                    lines.append(f"      开始之前：{plain['before']}")
                for index, step in enumerate(plain["steps"], start=1):
                    lines.append(f"      {index}. {step}")
                if plain.get("after"):
                    lines.append(f"      完成后：{plain['after']}")
            if plain.get("ignore"):
                lines.append(f"    忽略条件：{plain['ignore']}")
        for item in logs.get("cascades", []):
            lines.append(
                f"  关联错误：{item.get('plain_title') or item.get('title')} ×{item.get('count')}"
            )
        if logs.get("noise_count"):
            lines.append(
                f"  重复警告：{logs.get('noise_count')} 条（"
                + "、".join(f"[{item.get('code')}]×{item.get('count')}" for item in logs.get("noise", []))
                + "）"
            )
    else:
        lines.extend(["", "没有找到 vivado.log，现在只能检查源码和约束。"])

    issues = [item for item in (data.get("issues") or []) if item.get("scope") != "log"]
    if issues:
        lines.extend(["", "问题："])
        for issue in issues:
            plain = issue.get("plain") or {}
            lines.append(f"  - {plain.get('title') or issue.get('title', '')}")
            if plain.get("what"):
                lines.append(f"    说明：{plain['what']}")
            steps = plain.get("steps") or []
            if steps:
                lines.append("    解决步骤：")
                if plain.get("before"):
                    lines.append(f"      开始之前：{plain['before']}")
                for index, step in enumerate(steps, start=1):
                    lines.append(f"      {index}. {step}")
                if plain.get("after"):
                    lines.append(f"      完成后：{plain['after']}")
            if plain.get("ignore"):
                lines.append(f"    忽略条件：{plain['ignore']}")

    if report and report.get("status") not in {"not_run", None}:
        lines.extend(["", f"规则/时序检查：{_plain_run_status(report.get('status'))}"])
        methodology = report.get("methodology") or {}
        timing = report.get("check_timing") or {}
        if methodology:
            lines.append(f"  规则检查：发现 {methodology.get('checks_found', 0)} 个问题")
        if timing:
            names = []
            for item in timing.get("checks", []):
                names.append(f"{item.get('plain_name') or item.get('name')} {item.get('count')} 条")
            lines.append("  时序检查：" + ("，".join(names) if names else "没有提醒"))
        if report.get("reason"):
            lines.append(f"  本次跳过原因：{_plain_skip_reason(report['reason'])}")

    lines.extend(["", f"编译检查：{_plain_run_status(tool.get('status', 'not_run'))}"])
    if tool.get("reason"):
        lines.append(f"  原因：{_plain_skip_reason(tool['reason'])}")
    if tool.get("exit_code") is not None:
        lines.append(f"  耗时 {tool.get('elapsed_ms', 0)} 毫秒，退出码 {tool.get('exit_code')}")
    if tool.get("xelab_ran") is not None:
        lines.append(f"  xelab 实际执行：{'是' if tool.get('xelab_ran') else '否'}")
    structure = data.get("structure") or {}
    if structure:
        lines.append("")
        lines.append(f"结构门禁：{structure.get('status', '')} — {structure.get('reason', '')}")
        if structure.get("available"):
            data_path = structure.get("data_path") or {}
            lines.append(
                f"  已识别 {len(structure.get('modules') or [])} 个模块、"
                f"{len((structure.get('module_graph') or {}).get('edges') or [])} 条实例关系、"
                f"{data_path.get('node_count', 0)} 个数据通路节点、"
                f"{data_path.get('edge_count', 0)} 条数据通路连接"
            )
            if structure.get("blocking_issue_count"):
                lines.append(f"  阻塞错误：{structure.get('blocking_issue_count')} 个")
            diagram = structure.get("diagram") or {}
            if diagram:
                lines.append(f"  .drawio 文件：{diagram.get('file_path', '')}")
                lines.append(f"  下载地址：{diagram.get('download_url', '')}")
                lines.append(f"  视图：{'、'.join(diagram.get('views') or [])}")
    virtual = data.get("virtual_board") or {}
    if virtual:
        lines.extend(
            [
                "",
                f"产物：标准模式={'可用' if virtual.get('standard_ready') else '缺少'}，"
                f"配置模式={'可用' if virtual.get('configured_ready') else '缺少'}",
                f"  bit={'有' if virtual.get('has_bit') else '缺'} "
                f"hex={'有' if virtual.get('has_hex') else '缺'} "
                f"hwh={'有' if virtual.get('has_hwh') else '缺'} "
                f"xsa={'有' if virtual.get('has_xsa') else '缺'}",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def format_vivado_file(data: dict) -> str:
    tool = data.get("tool_run") or {}
    lines = [
        f"文件：{data.get('file', '')}",
        f"状态：{data.get('status', '')} {data.get('summary', '')}",
        f"真实工具：{tool.get('tool', '')} · {tool.get('status', '')}"
        + (f"（exit={tool.get('exit_code')}）" if tool.get("exit_code") is not None else ""),
    ]
    if data.get("xpr_path"):
        lines.append(f"工程：{data.get('xpr_path')}")
    if data.get("xpr_error"):
        lines.append(f"xpr 提示：{data.get('xpr_error')}")
    issues = data.get("issues") or []
    if issues:
        lines.append("")
        lines.append("诊断：")
        for issue in issues:
            location = f"{issue.get('file', '')}"
            if issue.get("line"):
                location += f":{issue.get('line')}"
            if issue.get("column"):
                location += f":{issue.get('column')}"
            flags = []
            if issue.get("blocking"):
                flags.append("阻塞")
            if issue.get("cascade_of"):
                flags.append(f"级联自 {issue.get('cascade_of')}")
            elif issue.get("root"):
                flags.append("根因")
            suffix = f" [{' / '.join(flags)}]" if flags else ""
            code = f"[{issue.get('code')}] " if issue.get("code") else ""
            lines.append(f"  - {code}{issue.get('title', '')} {location}{suffix}")
            if issue.get("raw"):
                lines.append(f"    原始：{issue.get('raw')}")
            if issue.get("suggestion"):
                lines.append(f"    建议：{issue.get('suggestion')}")
            for step in issue.get("next_steps") or []:
                lines.append(f"    下一步：{step}")
    else:
        lines.append("")
        lines.append("诊断：没有发现 xvlog 错误或警告。")
    for step in data.get("next_steps") or []:
        lines.append(f"下一步：{step}")
    lines.extend(["", f"说明：{data.get('notes', '')}"])
    return "\n".join(lines).strip() + "\n"


def command_vivado_file(args: argparse.Namespace) -> int:
    data, meta = _service().vivado_file(args.file, args.xpr or "")
    if args.json:
        _print_json(data, meta)
        return 0
    _print_warnings(meta)
    _emit(format_vivado_file(data), None)
    return 0


def command_vivado(args: argparse.Namespace) -> int:
    data, meta = _service().vivado_review(
        args.xpr,
        args.log or "",
        run_tool=args.run_tool,
        run_simulation=args.run_simulation,
        run_simulation_runtime=args.run_simulation_runtime,
        run_reports=args.run_reports,
    )
    if args.json:
        _print_json(data, meta)
        return 0
    _print_warnings(meta)
    _emit(format_vivado(data), None)
    return 0


def format_vivado_implementation(data: dict) -> str:
    run = data.get("implementation_run") or {}
    lines = [
        "Vivado 综合 / 实现（临时项目副本）",
        f"工程：{(data.get('project') or {}).get('name', '')}",
        f"状态：{run.get('status', 'unknown')}",
        f"综合：{run.get('synth_status') or run.get('synth_progress') or 'unknown'}",
        f"实现：{run.get('impl_status') or run.get('impl_progress') or 'unknown'}",
        f"写 bitstream：{'完成' if run.get('write_bitstream_complete') else '未确认'}",
        f"DRC：{(run.get('drc') or {}).get('summary', '')}",
        f"时序：{(run.get('timing') or {}).get('summary', '')}",
        f"方法学：{(run.get('methodology') or {}).get('summary', '')}",
        f"check_timing：{(run.get('check_timing') or {}).get('summary', '')}",
    ]
    issues = data.get("issues") or []
    if issues:
        lines.extend(["", "问题："])
        for issue in issues:
            plain = issue.get("plain") or {}
            lines.append(f"  - {plain.get('title') or issue.get('title', '')}")
            if issue.get("code"):
                lines.append(f"    错误码：{issue.get('code')}")
            if issue.get("file"):
                lines.append(f"    位置：{issue.get('file')}:{issue.get('line', 0)}")
            if plain.get("what"):
                lines.append(f"    说明：{plain['what']}")
            if plain.get("steps"):
                lines.append("    修复步骤：")
                for index, step in enumerate(plain["steps"], start=1):
                    lines.append(f"      {index}. {step}")
    return "\n".join(lines)


def command_vivado_implementation(args: argparse.Namespace) -> int:
    data, meta = _service().vivado_implementation(args.xpr)
    if args.json:
        _print_json(data, meta)
        return 0
    _print_warnings(meta)
    _emit(format_vivado_implementation(data), None)
    return 0


def command_vivado_bundle(args: argparse.Namespace) -> int:
    data, meta = _service().vivado_bundle(
        args.xpr,
        args.bit,
        args.hex,
        hwh_path=args.hwh or "",
        xsa_path=args.xsa or "",
        confirm=args.confirm,
        note=args.note or "",
    )
    if args.json:
        _print_json(data, meta)
        return 0
    _print_warnings(meta)
    print(data.get("summary", ""))
    print(f"模式：{data.get('mode')}")
    print(f"文件：{data.get('file_path')}")
    print(f"SHA256：{data.get('sha256')}")
    for warning in data.get("warnings", []):
        print(f"提示：{warning}")
    return 0


def command_status(args: argparse.Namespace) -> int:
    data, meta = _service().health()
    if args.json:
        _print_json(data, meta)
        return 0
    print(f"keryx {settings.version} — Keryx")
    print(f"provider : {data['provider']}")
    print(f"requested: {data['requested_provider']}")
    print(f"model    : {data['model']}")
    print(f"api key  : {'configured' if data['llm_ready'] else 'not configured'}")
    print(f"note     : {data['note']}")
    return 0


def command_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="keryx",
        description="Keryx — The herald of executable thought. 智能代码生成与辅助工具。",
        epilog=(
            "示例：\n"
            '  keryx generate "用 Python 实现二分查找" -o solution.py\n'
            "  keryx review solution.py --fail-on high\n"
            "  keryx tests solution.py -o test_solution.py\n"
      "  keryx run-tests --solution solution.py --test test_solution.py --confirm\n"
            "  keryx vivado D:/CPU_Design/project/vivado_project/project.xpr --run-tool\n"
            "  keryx status\n"
            "  keryx serve"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"keryx {settings.version}")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("generate", help="自然语言生成代码")
    p.add_argument("prompt", nargs="*", help="需求。省略时从 stdin 读取")
    p.add_argument("-l", "--language", choices=LANGUAGES, default="auto")
    p.add_argument("--context", default="", help="额外上下文文本")
    p.add_argument("--context-file", help="从文件读取上下文")
    p.add_argument("--explain", action="store_true", help="把解释输出到 stderr")
    p.add_argument("--json", action="store_true", help="输出完整 JSON")
    p.add_argument("-o", "--output", help="输出代码文件")
    p.set_defaults(func=command_generate)

    p = sub.add_parser("complete", help="在代码末尾补全")
    p.add_argument("file", nargs="?", help="代码文件；省略时从 stdin 读取")
    p.add_argument("-l", "--language", choices=LANGUAGES, default="auto")
    p.add_argument("--json", action="store_true")
    p.add_argument("-o", "--output", help="输出补全文本")
    p.set_defaults(func=command_complete)

    p = sub.add_parser("review", help="静态/语义代码审查")
    p.add_argument("file", nargs="?", help="代码文件；省略时从 stdin 读取")
    p.add_argument("-l", "--language", choices=LANGUAGES, default="auto")
    p.add_argument("--json", action="store_true")
    p.add_argument("--fail-on", choices=["critical", "high", "medium", "low", "info"])
    p.set_defaults(func=command_review)

    p = sub.add_parser("explain", help="解释代码结构和复杂度")
    p.add_argument("file", nargs="?", help="代码文件；省略时从 stdin 读取")
    p.add_argument("-l", "--language", choices=LANGUAGES, default="auto")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=command_explain)

    p = sub.add_parser("tests", aliases=["test"], help="生成单元测试")
    p.add_argument("file", nargs="?", help="代码文件；省略时从 stdin 读取")
    p.add_argument("-l", "--language", choices=LANGUAGES, default="auto")
    p.add_argument("--requirement", default="", help="可选功能契约/需求")
    p.add_argument("--json", action="store_true")
    p.add_argument("-o", "--output", help="输出测试文件")
    p.set_defaults(func=command_tests)

    p = sub.add_parser(
        "run-tests",
        aliases=["run-generated-tests"],
        help="在本地隔离临时目录运行生成的测试（需确认）",
    )
    p.add_argument("--solution", required=True, help="被测代码文件")
    p.add_argument("--test", required=True, help="生成的测试文件")
    p.add_argument("-l", "--language", choices=LANGUAGES, default="auto")
    p.add_argument("--framework", default="", help="可选的测试框架名称")
    p.add_argument("--timeout", type=float, default=60.0, help="超时秒数（1-600）")
    p.add_argument("--sandbox", choices=["auto", "unshare", "none"], default="auto")
    p.add_argument("--confirm", action="store_true", help="确认在本地执行生成的测试")
    p.add_argument("--keep-temp", action="store_true", help="保留临时目录以便排查")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=command_run_tests)

    p = sub.add_parser("docs", help="生成 API 文档")
    p.add_argument("file", nargs="?", help="代码文件；省略时从 stdin 读取")
    p.add_argument("-l", "--language", choices=LANGUAGES, default="auto")
    p.add_argument("--json", action="store_true")
    p.add_argument("-o", "--output", help="输出 Markdown 文件")
    p.set_defaults(func=command_docs)

    p = sub.add_parser("diagnose", help="诊断报错/堆栈")
    p.add_argument("error", nargs="?", help="错误信息；省略时从 stdin 读取")
    p.add_argument("--code", help="相关代码文件")
    p.add_argument("-l", "--language", choices=LANGUAGES, default="auto")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=command_diagnose)

    p = sub.add_parser("vivado-file", help="用真实 xvlog 诊断单个 Verilog/SystemVerilog 文件")
    p.add_argument("file", help="要诊断的 .v/.sv 文件（WSL 或 Windows 路径）")
    p.add_argument("--xpr", default="", help="可选的 .xpr，用于读取 include/define 和显示路径")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=command_vivado_file)

    p = sub.add_parser("vivado", help="检查 Vivado 工程与真实工具链")
    p.add_argument("xpr", help="Vivado .xpr 路径（WSL 或 Windows 路径）")
    p.add_argument("--log", default="", help="可选的 vivado.log 路径")
    p.add_argument("--run-tool", action="store_true", help="运行 xvlog/xelab 做真实编译和 elaboration")
    p.add_argument("--run-simulation", action="store_true", help="同时编译设计+仿真文件并 elaboration sim_1 顶层")
    p.add_argument("--run-simulation-runtime", action="store_true", help="在仿真 elaboration 后运行 xsim，检查运行期错误")
    p.add_argument("--run-reports", action="store_true", help="运行 report_methodology 与 check_timing")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=command_vivado)

    p = sub.add_parser("vivado-implementation", help="在临时副本上运行真实综合/实现/write_bitstream 与 DRC/时序")
    p.add_argument("xpr", help="Vivado .xpr 路径")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=command_vivado_implementation)

    p = sub.add_parser("vivado-bundle", help="确认式打包 EGO1 虚拟板产物")
    p.add_argument("xpr", help="Vivado .xpr 路径")
    p.add_argument("--bit", required=True, help="选定的 .bit 文件")
    p.add_argument("--hex", required=True, help="选定的 .hex 程序镜像")
    p.add_argument("--hwh", default="", help="可选的 .hwh 文件")
    p.add_argument("--xsa", default="", help="可选的 .xsa 文件")
    p.add_argument("--confirm", action="store_true", help="确认这组文件用于 EGO1 虚拟板")
    p.add_argument("--note", default="", help="写入 manifest 的说明")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=command_vivado_bundle)

    p = sub.add_parser("status", help="查看模型/离线模式和配置状态")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=command_status)

    p = sub.add_parser("serve", aliases=["ui"], help="启动网页工作台")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true")
    p.set_defaults(func=command_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    try:
        return int(args.func(args) or 0)
    except CliError as exc:
        print(f"keryx: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"keryx: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
