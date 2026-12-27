"""Path and issue helpers for the Vivado vertical."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

from ..analyzers.common import make_issue


class VivadoPathError(ValueError):
    """Raised when a supplied project path is invalid or outside roots."""


def windows_to_local(value: str) -> Path:
    raw = str(value or "").strip().strip('"').replace("\\", "/")
    drive_match = re.match(r"^([A-Za-z]):/(.*)$", raw)
    if drive_match:
        return Path(f"/mnt/{drive_match.group(1).lower()}/{drive_match.group(2)}")
    return Path(raw)


def to_windows_path(value: str | Path) -> str:
    text = str(value).replace("\\", "/")
    match = re.match(r"^/mnt/([A-Za-z])/(.*)$", text)
    if match:
        tail = match.group(2).replace("/", "\\")
        return f"{match.group(1).upper()}:\\{tail}"
    if re.match(r"^[A-Za-z]:[\\/]", text):
        return text.replace("/", "\\")
    raise VivadoPathError(f"无法把路径转换为 Windows 路径：{value}")


def resolve_xpr_path(
    value: str,
    roots: tuple[str, ...] = (),
    *,
    allow_unlisted: bool = True,
) -> Path:
    if not str(value or "").strip():
        raise VivadoPathError("Vivado 工程路径不能为空。")
    candidate = windows_to_local(value)
    if not candidate.is_absolute():
        matches = []
        for root in roots:
            root_path = windows_to_local(root)
            probe = (root_path / candidate).resolve()
            if probe.exists():
                matches.append(probe)
        if len(matches) == 1:
            candidate = matches[0]
        else:
            candidate = candidate.resolve()
    else:
        candidate = candidate.resolve()

    if candidate.is_dir():
        xprs = sorted(candidate.glob("*.xpr"))
        if len(xprs) == 1:
            candidate = xprs[0].resolve()
        else:
            raise VivadoPathError(
                "目录下必须恰好有一个 .xpr 文件；请直接填写 .xpr 路径。"
            )
    if not candidate.is_file() or candidate.suffix.lower() != ".xpr":
        raise VivadoPathError(f"找不到 Vivado .xpr 工程文件：{value}")

    if roots and not allow_unlisted:
        allowed = False
        for root in roots:
            root_path = windows_to_local(root).resolve()
            try:
                candidate.relative_to(root_path)
                allowed = True
                break
            except ValueError:
                continue
        if not allowed:
            raise VivadoPathError(
                "工程路径不在 KERYX_VIVADO_ROOTS 配置的目录中。"
            )
    return candidate


def project_scan_root(xpr: Path) -> Path:
    parent = xpr.parent
    if parent.name.lower() in {"vivado_project", "vivado"}:
        return parent.parent
    return parent


def display_path(path: Path, root: Path | None = None) -> str:
    if root:
        try:
            return str(PurePosixPath(path.resolve().relative_to(root.resolve())))
        except ValueError:
            pass
    return str(path)


def vivado_issue(
    *,
    file: str,
    line: int = 0,
    column: int = 0,
    severity: str = "medium",
    category: str = "project",
    rule_id: str = "vivado.rule",
    title: str,
    message: str,
    suggestion: str = "",
    evidence: list[dict] | None = None,
    related_files: list[str] | None = None,
    scope: str = "project",
    confidence: str = "high",
) -> dict:
    data = make_issue(
        severity=severity,
        line=line,
        category=category,
        title=title,
        message=message,
        suggestion=suggestion or "请结合日志、源码和工具输出人工确认。",
        source="vivado",
    )
    data.update(
        {
            "file": file,
            "column": column,
            "rule_id": rule_id,
            "scope": scope,
            "evidence": evidence or [],
            "related_files": related_files or [],
            "confidence": confidence,
        }
    )
    return data


def dedupe_issues(issues: list[dict]) -> list[dict]:
    seen = set()
    result = []
    for item in issues:
        key = (
            item.get("rule_id"),
            item.get("file"),
            item.get("line"),
            item.get("title"),
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def sort_issues(issues: list[dict]) -> list[dict]:
    order = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
    return sorted(
        dedupe_issues(issues),
        key=lambda item: (
            -order.get(str(item.get("severity", "info")), 0),
            # Root-cause cards must come before their cascades.  Otherwise a
            # beginner sees "module ignored due to previous errors" first and
            # clicks a line that is not the line to edit.
            bool(item.get("cascade_of")),
            item.get("file", ""),
            int(item.get("line", 0) or 0),
        ),
    )
