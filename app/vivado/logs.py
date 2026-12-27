"""Vivado log parsing, grouping and root-cause classification."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .common import display_path, vivado_issue
from .error_catalog import catalog_log_rules, issue_signature


_MESSAGE_RE = re.compile(r"^(ERROR|CRITICAL WARNING|WARNING):\s*\[([^\]]+)\]\s*(.*)$")
_FILE_REF_RE = re.compile(
    r"\[([A-Za-z]:[^\]\n]*?\.(?:v|sv|vhd|vhdl|xdc|tcl|vhd))(?::(\d+))?\]",
    re.I,
)
_PATH_REF_RE = re.compile(r"\[([A-Za-z]:[^\]\n]*?)\](?:\s*$|,)")


def _file_refs(line: str) -> list[dict]:
    refs: list[dict] = []
    for match in _FILE_REF_RE.finditer(line):
        refs.append({"path": match.group(1), "line": int(match.group(2) or 0)})
    return refs


def _rule(code: str, *, root: bool = False, cascade: bool = False, noise: bool = False, severity: str = "medium", title: str = "", message: str = "", suggestion: str = "") -> dict:
    return {
        "code": code,
        "root": root,
        "cascade": cascade,
        "noise": noise,
        "severity": severity,
        "title": title or code,
        "message": message or "",
        "suggestion": suggestion or "",
    }


RULES = {
    "Vivado 12-13340": _rule(
        "Vivado 12-13340",
        root=True,
        severity="high",
        title="XSim 找不到 GCC 编译器",
        message=(
            "Vivado 的仿真器无法从安装路径自动找到 GCC 可执行文件。"
            "仿真 compile 步骤随后可能 spawn 失败，这通常是环境/安装问题，不是 RTL 逻辑错误。"
        ),
        suggestion=(
            "确认 Vivado 安装目录中的 XSim GCC 路径存在，并通过 settings64.bat 启动；"
            "检查 Tools > Settings > Tool Options 中的 GCC 路径；必要时修复或重装 Vivado 的 XSim/仿真组件。"
        ),
    ),
    "USF-XSim-62": _rule(
        "USF-XSim-62",
        cascade=True,
        title="XSim 编译步骤失败",
        message="compile 步骤失败；通常是更早期外部程序/环境或源文件错误的结果。",
        suggestion="先修复日志中的根因，再重新运行仿真。",
    ),
    "Vivado 12-4473": _rule(
        "Vivado 12-4473",
        cascade=True,
        title="仿真运行失败",
        message="仿真在启动阶段失败；通常由 compile 步骤或 XSim 环境问题级联产生。",
        suggestion="查看前面的根因错误，不要只处理这一条。",
    ),
    "filemgmt 56-199": _rule(
        "filemgmt 56-199",
        noise=True,
        severity="info",
        title="文件解析信息刷新警告",
        message="Vivado 在刷新文件集时无法取得完整的实时语法信息；大量重复出现时通常只是噪声。",
        suggestion="如果文件确实编译失败，再以编译器/综合器的具体错误为准。",
    ),
    "Synth 8-439": _rule(
        "Synth 8-439",
        root=True,
        severity="high",
        title="模块未找到",
        message="综合器找不到某个模块定义，可能是文件未加入文件集、模块名/大小写错误或 include 路径缺失。",
        suggestion="核对 xpr 的 sources_1 文件集、模块名拼写和 include 目录。",
    ),
    "Synth 8-448": _rule(
        "Synth 8-448",
        root=True,
        severity="high",
        title="端口连接问题",
        message="综合器发现实例化端口不存在、重复或无法匹配。",
        suggestion="对照模块定义检查端口名、参数和文件版本。",
    ),
}


# The parser has a small set of hand-written rules; the structured catalog adds
# the wider simulation/synthesis/implementation coverage while keeping one
# source of truth for future entries.
RULES = {**RULES, **catalog_log_rules()}

def parse_log(path: Path, scan_root: Path | None = None) -> dict:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        return {
            "path": str(path),
            "display_path": display_path(path, scan_root),
            "error": str(exc),
            "error_count": 0,
            "critical_warning_count": 0,
            "warning_count": 0,
            "root_causes": [],
            "cascades": [],
            "noise": [],
            "groups": [],
            "summary": f"无法读取日志：{exc}",
            "issues": [],
        }

    records: list[dict] = []
    for number, line in enumerate(text.splitlines(), start=1):
        match = _MESSAGE_RE.match(line)
        if not match:
            continue
        records.append(
            {
                "level": match.group(1),
                "code": match.group(2),
                "message": match.group(3).strip(),
                "line": number,
                "text": line.strip(),
                "file_refs": _file_refs(line),
            }
        )

    groups: dict[tuple[str, str], list[dict]] = {}
    for record in records:
        groups.setdefault((record["level"], record["code"]), []).append(record)

    group_list: list[dict] = []
    for (level, code), items in sorted(groups.items(), key=lambda item: item[1][0]["line"]):
        group_list.append(
            {
                "level": level,
                "code": code,
                "count": len(items),
                "first_line": items[0]["line"],
                "last_line": items[-1]["line"],
                "message": items[0]["message"],
                "sample": items[0]["text"],
                "file_refs": items[0].get("file_refs", []),
                "rule": RULES.get(code),
            }
        )

    error_groups = [item for item in group_list if item["level"] == "ERROR"]
    warning_groups = [item for item in group_list if item["level"] == "WARNING"]
    critical_groups = [
        item for item in group_list if item["level"] == "CRITICAL WARNING"
    ]
    gcc_groups = [item for item in group_list if item["code"] == "Vivado 12-13340"]
    known_roots = [
        item for item in group_list if item["rule"] and item["rule"]["root"]
    ]

    root_ids: set[str] = {item["code"] for item in known_roots}
    if error_groups and not root_ids:
        # Unknown error: the earliest error code is the most useful initial
        # root candidate; later errors are kept separate until we have better
        # evidence.
        earliest = min(error_groups, key=lambda item: item["first_line"])
        root_ids.add(earliest["code"])

    root_causes: list[dict] = []
    cascades: list[dict] = []
    noise: list[dict] = []
    for item in group_list:
        rule = item["rule"]
        if rule and rule["noise"]:
            noise.append(
                {
                    "code": item["code"],
                    "count": item["count"],
                    "first_line": item["first_line"],
                    "title": rule["title"],
                    "message": rule["message"],
                    "suggestion": rule["suggestion"],
                }
            )
            continue
        if item["code"] in root_ids:
            evidence = [
                {
                    "file": str(path),
                    "line": record["line"],
                    "text": record["text"],
                }
                for record in groups[(item["level"], item["code"])][:8]
            ]
            root_causes.append(
                {
                    "code": item["code"],
                    "level": item["level"],
                    "count": item["count"],
                    "first_line": item["first_line"],
                    "title": rule["title"] if rule else item["code"],
                    "message": rule["message"] if rule else item["message"],
                    "suggestion": rule["suggestion"] if rule else "检查该错误的首个出现位置及上下文。",
                    "severity": rule["severity"] if rule else "high",
                    "evidence": evidence,
                    "file_refs": item["file_refs"],
                }
            )
        elif rule and rule["cascade"] or (item["code"] == "Common 17-180" and gcc_groups):
            cascades.append(
                {
                    "code": item["code"],
                    "level": item["level"],
                    "count": item["count"],
                    "first_line": item["first_line"],
                    "title": rule["title"] if rule else "Spawn 失败",
                    "message": (
                        rule["message"]
                        if rule
                        else "外部程序启动失败；可能与日志中更早的环境错误有关。"
                    ),
                    "suggestion": (
                        rule["suggestion"]
                        if rule
                        else "先处理根因，再重试。"
                    ),
                    "likely_cause": sorted(root_ids)[0] if root_ids else "",
                }
            )
        elif item["level"] == "ERROR":
            cascades.append(
                {
                    "code": item["code"],
                    "level": item["level"],
                    "count": item["count"],
                    "first_line": item["first_line"],
                    "title": rule["title"] if rule else "后续错误",
                    "message": rule["message"] if rule else item["message"],
                    "suggestion": "先修复时间上更早的 ERROR，再观察是否仍然出现。",
                    "likely_cause": sorted(root_ids)[0] if root_ids else "",
                }
            )

    error_count = sum(1 for item in records if item["level"] == "ERROR")
    critical_count = sum(1 for item in records if item["level"] == "CRITICAL WARNING")
    warning_count = sum(1 for item in records if item["level"] == "WARNING")
    noise_count = sum(item["count"] for item in noise)
    issues: list[dict] = []
    for root in root_causes:
        issues.append(
            vivado_issue(
                file=str(path),
                line=root["first_line"],
                severity=root["severity"],
                category="log",
                rule_id=f"vivado.log.{root['code'].replace(' ', '-')}",
                title=f"日志根因：{root['title']}",
                message=root["message"],
                suggestion=root["suggestion"],
                evidence=root["evidence"],
                scope="log",
                confidence="high" if root["code"] in RULES else "low",
            )
        )
        issues[-1]["signature"] = issue_signature(root["code"], "log", root.get("message", ""), "log")
        issues[-1]["unclassified"] = root["code"] not in RULES

    if not error_count and not critical_count:
        summary = (
            f"日志中未发现 ERROR/CRITICAL WARNING；{warning_count} 条 warning"
            + (f"（其中 {noise_count} 条是 filemgmt 报告刷新噪声）" if noise_count else "")
            + "。"
        )
    else:
        root_text = "、".join(
            f"[{item['code']}] {item['title']}×{item['count']}"
            for item in root_causes
        )
        cascade_text = "、".join(
            f"[{item['code']}]×{item['count']}" for item in cascades
        )
        summary = (
            f"日志有 {error_count} 个 ERROR、{critical_count} 个 CRITICAL WARNING。"
            + (f"疑似根因：{root_text}。" if root_text else "")
            + (f"级联错误：{cascade_text}。" if cascade_text else "")
            + (f"另有 {noise_count} 条高频文件解析警告。" if noise_count else "")
        )

    return {
        "path": str(path),
        "display_path": display_path(path, scan_root),
        "error_count": error_count,
        "critical_warning_count": critical_count,
        "warning_count": warning_count,
        "noise_count": noise_count,
        "groups": group_list,
        "root_causes": root_causes,
        "cascades": cascades,
        "noise": noise,
        "summary": summary,
        "issues": issues,
        "file_refs": [ref for item in group_list for ref in item["file_refs"]][:40],
    }
