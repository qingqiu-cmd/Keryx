"""Read-only source preview for clickable Vivado issues."""

from __future__ import annotations

from pathlib import Path

from ..config import settings as default_settings
from .common import display_path, resolve_xpr_path, windows_to_local
from .project import parse_xpr

_ALLOWED_SUFFIXES = {".v", ".sv", ".vh", ".svh", ".vhd", ".vhdl", ".xdc", ".tcl", ".log"}
_MAX_BYTES = 2_000_000


def read_source_view(
    file_path: str,
    *,
    xpr_path: str = "",
    line: int = 0,
    label: str = "",
    settings=None,
) -> dict:
    settings = settings or default_settings
    raw = windows_to_local(file_path)
    root: Path | None = None
    if xpr_path:
        try:
            xpr = resolve_xpr_path(
                xpr_path,
                tuple(getattr(settings, "vivado_project_roots", ())),
                allow_unlisted=True,
            )
            project = parse_xpr(xpr, include_artifacts=False)
            root = Path(project.get("scan_root") or xpr.parent)
        except Exception:
            root = None
    if not raw.is_absolute():
        if root is None:
            raise ValueError("相对路径需要同时提供有效的 .xpr 工程。")
        raw = root / raw
    try:
        path = raw.resolve()
    except Exception:
        path = raw
    if path.suffix.lower() not in _ALLOWED_SUFFIXES:
        raise ValueError("只允许预览 Verilog/SystemVerilog、VHDL、XDC、Tcl 和日志文件。")
    if not path.is_file():
        raise ValueError(f"找不到文件：{file_path}")
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ValueError(f"无法读取文件大小：{exc}") from exc
    if size > _MAX_BYTES:
        raise ValueError("文件过大（超过 2 MB），请直接在编辑器中打开。")
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        raise ValueError(f"无法读取文件：{exc}") from exc
    lines = content.splitlines()
    total = len(lines)
    target_line = max(0, int(line or 0))
    target_line = min(target_line, total)
    result = {
        "file": display_path(path, root) if root else path.name,
        "file_path": str(path),
        "label": label or str(path),
        "line": target_line,
        "total_lines": total,
        "content": content,
        "language": path.suffix.lower().lstrip("."),
        "display_root": str(root) if root else "",
    }
    return result
