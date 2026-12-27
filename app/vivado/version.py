"""Vivado version adaptation metadata.

Only versions explicitly exercised by the local regression suite are treated
as verified.  Other versions still produce evidence, but are labelled as
unsupported/unverified rather than silently treated as 2024.2.
"""

from __future__ import annotations

import re
from pathlib import Path

VERIFIED_VIVADO_VERSIONS = ("2024.2",)
SUPPORTED_VIVADO_VERSIONS = VERIFIED_VIVADO_VERSIONS

_VERSION_RE = re.compile(r"(20\d{2}\.\d+)")


def detect_version_from_path(value: str | Path) -> str:
    match = _VERSION_RE.search(str(value or "").replace("\\", "/"))
    return match.group(1) if match else ""


def version_info(project_version: str = "", vivado_home: str = "") -> dict:
    declared = str(project_version or "").strip()
    installed = detect_version_from_path(vivado_home)
    effective = declared or installed
    supported = effective in SUPPORTED_VIVADO_VERSIONS
    if not effective:
        status = "unknown"
        message = "无法从 .xpr 或 Vivado 安装路径判断版本；按未验证处理。"
    elif supported:
        status = "verified"
        message = f"Vivado {effective} 是本机已验证版本。"
    else:
        status = "unverified"
        message = (
            f"Vivado {effective} 未经过本项目真实回归；仅验证过 "
            + "、".join(SUPPORTED_VIVADO_VERSIONS)
            + "。工具证据仍保留，但结构验证按未验证处理。"
        )
    mismatch = bool(declared and installed and declared != installed)
    if mismatch:
        message += f" .xpr 声明 {declared}，安装路径为 {installed}，版本不一致。"
    return {
        "project_version": declared,
        "installed_version": installed,
        "effective_version": effective,
        "supported": supported,
        "verified": bool(supported and not mismatch),
        "status": status if not mismatch else "mismatch",
        "message": message,
        "verified_versions": list(VERIFIED_VIVADO_VERSIONS),
        "mismatch": mismatch,
    }
