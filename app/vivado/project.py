"""Vivado .xpr project introspection."""

from __future__ import annotations

import hashlib
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from .common import display_path, to_windows_path, windows_to_local


_VIVADO_VERSION_RE = re.compile(r"Product Version:\s*Vivado\s+v?([0-9.]+)")


def _resolve_xpr_file(raw: str, xpr: Path) -> Path:
    value = str(raw or "").strip()
    variables = {
        "PPRDIR": xpr.parent,
        "PSRCDIR": xpr.parent / f"{xpr.stem}.srcs",
        "PGENDIR": xpr.parent / f"{xpr.stem}.gen",
        "PCACHEDIR": xpr.parent / f"{xpr.stem}.cache",
        "PRUNDIR": xpr.parent / f"{xpr.stem}.runs",
    }
    for name, replacement in variables.items():
        value = value.replace(f"${{{name}}}", str(replacement))
        value = value.replace(f"${name}", str(replacement))
    if "$" in value:
        return Path(value)
    return windows_to_local(value).resolve()


def _file_set_role(set_type: str) -> str:
    mapping = {
        "DesignSrcs": "source",
        "Constrs": "constraint",
        "SimulationSrcs": "simulation",
    }
    return mapping.get(set_type, "other")


def _file_language(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".v":
        return "verilog"
    if suffix in {".sv", ".svh"}:
        return "systemverilog"
    if suffix in {".vh"}:
        return "verilog-header"
    if suffix in {".vhd", ".vhdl"}:
        return "vhdl"
    if suffix in {".xdc"}:
        return "xdc"
    if suffix in {".tcl"}:
        return "tcl"
    if suffix in {".xci"}:
        return "ip"
    return suffix.lstrip(".") or "file"


def _parse_xml(path: Path) -> tuple[ET.Element | None, str]:
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
        root = ET.fromstring(content)
    except Exception:
        return None, ""
    version_match = _VIVADO_VERSION_RE.search(content)
    return root, version_match.group(1) if version_match else ""


def parse_xpr(xpr: Path, *, include_artifacts: bool = True) -> dict:
    xpr = xpr.resolve()
    scan_root = xpr.parent.parent if xpr.parent.name.lower() in {"vivado_project", "vivado"} else xpr.parent
    root, vivado_version = _parse_xml(xpr)
    file_sets: list[dict] = []
    all_files: list[dict] = []
    missing: list[dict] = []
    synth_runs: list[str] = []
    impl_runs: list[str] = []

    if root is not None:
        part = ""
        board_part = ""
        for option in root.findall(".//Configuration/Option"):
            if option.get("Name") == "Part":
                part = option.get("Val") or ""
            elif option.get("Name") == "BoardPart":
                board_part = option.get("Val") or ""
        for file_set in root.findall(".//FileSet"):
            set_name = file_set.get("Name") or ""
            set_type = file_set.get("Type") or ""
            role = _file_set_role(set_type)
            top_module = ""
            set_include_dirs: list[Path] = []
            set_defines: list[str] = []
            for config in file_set.findall("Config"):
                for option in config.findall("Option"):
                    name = option.get("Name") or ""
                    value = option.get("Val") or ""
                    if name == "TopModule":
                        top_module = value
                    elif name in {"VerilogDir", "IncludeDir", "IncludeDir0", "IncludeDir1"}:
                        if value:
                            resolved_include = _resolve_xpr_file(value, xpr)
                            if resolved_include not in set_include_dirs:
                                set_include_dirs.append(resolved_include)
                for define_node in config.findall("Verilog_Define"):
                    define_name = (define_node.get("Name") or "").strip()
                    define_value = (define_node.get("Value") or "").strip()
                    if not re.fullmatch(r"[A-Za-z_]\w*", define_name):
                        continue
                    define_text = f"{define_name}={define_value}" if define_value else define_name
                    if define_text not in set_defines:
                        set_defines.append(define_text)
            files: list[dict] = []
            for file_node in file_set.findall("File"):
                raw = file_node.get("Path") or ""
                resolved = _resolve_xpr_file(raw, xpr)
                exists = resolved.is_file()
                language = _file_language(resolved)
                used_in = [
                    attr.get("Val") or ""
                    for attr in file_node.findall("FileInfo/Attr")
                    if (attr.get("Name") or "") == "UsedIn"
                ]
                include_attr = any(
                    (attr.get("Name") or "") == "IsIncludeFile"
                    and (attr.get("Val") or "").strip().lower() in {"1", "true", "yes"}
                    for attr in file_node.findall("FileInfo/Attr")
                )
                is_include = (
                    include_attr
                    or resolved.suffix.lower() in {".vh", ".svh"}
                )
                shown = display_path(resolved, scan_root)
                item = {
                    "path": str(resolved),
                    "relative_path": shown,
                    "exists": exists,
                    "language": language,
                    "kind": role,
                    "used_in": [item for item in used_in if item],
                    "source_expression": raw,
                    "is_include": is_include,
                }
                files.append(item)
                all_files.append(item)
                if not exists:
                    missing.append(item)
            # Vivado often keeps include files outside the explicit FileSet
            # (for example rtl/board_path.vh).  Every source/include directory
            # plus an explicit VerilogDir is a safe xvlog search path.
            for item in files:
                suffix = Path(item["path"]).suffix.lower()
                if suffix in {".v", ".sv", ".vh", ".svh"}:
                    parent = Path(item["path"]).parent
                    if parent not in set_include_dirs:
                        set_include_dirs.append(parent)
            file_sets.append(
                {
                    "name": set_name,
                    "type": set_type,
                    "role": role,
                    "top_module": top_module,
                    "files": files,
                    "include_dirs": [str(path) for path in set_include_dirs],
                    "defines": set_defines,
                    "include_files": [
                        item for item in files
                        if item.get("language") in {"verilog-header", "systemverilog-header"}
                        or item.get("is_include")
                    ],
                }
            )
        top_module = ""
        simulation_top_module = ""
        for file_set in file_sets:
            if file_set["role"] == "source" and file_set["top_module"] and not top_module:
                top_module = file_set["top_module"]
            if file_set["role"] == "simulation" and file_set["top_module"] and not simulation_top_module:
                simulation_top_module = file_set["top_module"]
    else:
        part = ""
        board_part = ""
        top_module = ""
        simulation_top_module = ""

    if root is not None:
        for run in root.findall(".//Run"):
            run_id = run.get("Id") or ""
            run_type = (run.get("Type") or "").lower()
            if run_id and "synth" in run_type:
                synth_runs.append(run_id)
            if run_id and "entire" in run_type:
                impl_runs.append(run_id)

    source_files = [item for item in all_files if item["kind"] == "source"]
    simulation_files = [item for item in all_files if item["kind"] == "simulation"]
    constraint_files = [item for item in all_files if item["kind"] == "constraint"]

    def _union_paths(sets: list[dict]) -> list[str]:
        result: list[str] = []
        for file_set in sets:
            for path in file_set.get("include_dirs", []):
                if path not in result:
                    result.append(path)
        return result

    def _union_defines(sets: list[dict]) -> list[str]:
        result: list[str] = []
        for file_set in sets:
            for define in file_set.get("defines", []):
                if define not in result:
                    result.append(define)
        return result

    design_sets = [item for item in file_sets if item.get("role") == "source"]
    simulation_sets = [item for item in file_sets if item.get("role") == "simulation"]
    include_dirs = _union_paths(design_sets)
    simulation_include_dirs = _union_paths(simulation_sets)
    defines = _union_defines(design_sets)
    simulation_defines = _union_defines(simulation_sets)
    include_files = [
        item for item in all_files
        if item.get("language") in {"verilog-header", "systemverilog"}
        and Path(item["path"]).suffix.lower() in {".vh", ".svh"}
    ]
    known_headers = {str(Path(item["path"]).resolve()) for item in include_files}
    for directory in list(dict.fromkeys(include_dirs + simulation_include_dirs)):
        directory_path = Path(directory)
        if not directory_path.is_dir():
            continue
        for pattern in ("*.vh", "*.svh"):
            for header in sorted(directory_path.glob(pattern)):
                try:
                    resolved_header = header.resolve()
                except Exception:
                    continue
                key = str(resolved_header)
                if key in known_headers or not resolved_header.is_file():
                    continue
                known_headers.add(key)
                include_files.append(
                    {
                        "path": str(resolved_header),
                        "relative_path": display_path(resolved_header, scan_root),
                        "exists": True,
                        "language": _file_language(resolved_header),
                        "kind": "include",
                        "used_in": [],
                        "source_expression": "",
                        "is_include": True,
                    }
                )
    if include_artifacts:
        artifacts, virtual_board = discover_artifacts(scan_root)
    else:
        artifacts, virtual_board = [], {}
    try:
        xpr_windows_path = to_windows_path(xpr)
    except Exception:
        xpr_windows_path = str(xpr)
    return {
        "name": xpr.stem,
        "xpr_path": str(xpr),
        "xpr_windows_path": xpr_windows_path,
        "scan_root": str(scan_root),
        "vivado_version": vivado_version,
        "part": part,
        "board_part": board_part,
        "top_module": top_module,
        "simulation_top_module": simulation_top_module,
        "file_sets": file_sets,
        "files": all_files,
        "missing_files": missing,
        "missing_required": [
            item for item in missing if item["kind"] in {"source", "simulation", "constraint"}
        ],
        "source_files": source_files,
        "simulation_files": simulation_files,
        "constraint_files": constraint_files,
        "include_dirs": include_dirs,
        "simulation_include_dirs": simulation_include_dirs,
        "defines": defines,
        "simulation_defines": simulation_defines,
        "include_files": include_files,
        "source_count": len(source_files),
        "simulation_count": len(simulation_files),
        "constraint_count": len(constraint_files),
        "synth_runs": synth_runs,
        "impl_runs": impl_runs,
        "synth_run": synth_runs[0] if synth_runs else "",
        "impl_run": impl_runs[0] if impl_runs else "",
        "artifacts": artifacts,
        "virtual_board": virtual_board,
    }


def discover_artifacts(scan_root: Path, *, max_depth: int = 5) -> tuple[list[dict], dict]:
    extensions = {".bit": "bit", ".hex": "hex", ".xsa": "xsa", ".hwh": "hwh"}
    found: list[dict] = []
    seen: set[str] = set()
    skip_parts = {"node_modules", ".git", "__pycache__", ".venv", "venv"}
    if scan_root.is_dir():
        for current, dirs, files in os.walk(scan_root):
            current_path = Path(current)
            depth = len(current_path.relative_to(scan_root).parts)
            dirs[:] = [
                name
                for name in dirs
                if name not in skip_parts and depth < max_depth
            ]
            for filename in files:
                path = current_path / filename
                kind = extensions.get(path.suffix.lower())
                if not kind:
                    continue
                key = str(path)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    stat = path.stat()
                except OSError:
                    continue
                found.append(
                    {
                        "kind": kind,
                        "path": str(path),
                        "relative_path": display_path(path, scan_root),
                        "size": stat.st_size,
                        "modified": datetime.fromtimestamp(
                            stat.st_mtime, tz=timezone.utc
                        ).isoformat(timespec="seconds"),
                        "sha256": "",
                    }
                )
    found.sort(key=lambda item: ({"bit": 0, "xsa": 1, "hwh": 2, "hex": 3}.get(item["kind"], 9), item["relative_path"]))
    kinds = {item["kind"] for item in found}
    has_bit = "bit" in kinds
    has_hex = "hex" in kinds
    has_hwh = "hwh" in kinds
    has_xsa = "xsa" in kinds
    return found[:60], {
        "standard_ready": bool(has_bit and has_hex),
        "configured_ready": bool(has_bit and has_hex and (has_hwh or has_xsa)),
        "has_bit": has_bit,
        "has_hex": has_hex,
        "has_hwh": has_hwh,
        "has_xsa": has_xsa,
        "needs": "标准模式要 bit + hex；配置模式再多一个 hwh 或 xsa。",
        "note": "bit 是硬件配置文件，hex 是 CPU 程序文件。此处仅检查文件是否存在；导出时需选择 bit 和 hex。",
    }


def find_project_log(xpr: Path, explicit: str = "") -> Path | None:
    if explicit:
        return windows_to_local(explicit).resolve()
    xpr = xpr.resolve()
    scan_root = xpr.parent.parent if xpr.parent.name.lower() in {"vivado_project", "vivado"} else xpr.parent
    candidates: list[Path] = []
    for path in (
        xpr.parent / "vivado.log",
        xpr.parent / "vivado.log.1",
        xpr.parent.parent / "vivado.log",
        scan_root / "vivado.log",
    ):
        if path.is_file():
            candidates.append(path)
    if xpr.parent.is_dir():
        candidates.extend(xpr.parent.rglob("vivado.log"))
    if scan_root.is_dir():
        candidates.extend(scan_root.glob("vivado.log"))
    unique = list(dict.fromkeys(path.resolve() for path in candidates if path.is_file()))
    if not unique:
        return None
    return max(unique, key=lambda path: path.stat().st_mtime)


def summarize_project(xpr: Path) -> dict:
    """Cheap summary used by the project picker.

    This intentionally does not stat every referenced source file or scan
    artifacts; those checks belong to a full review.
    """
    xpr = xpr.resolve()
    root, vivado_version = _parse_xml(xpr)
    part = ""
    top = ""
    source_count = 0
    if root is not None:
        for option in root.findall(".//Configuration/Option"):
            if option.get("Name") == "Part":
                part = option.get("Val") or ""
        for file_set in root.findall(".//FileSet"):
            set_type = file_set.get("Type") or ""
            if set_type == "DesignSrcs":
                source_count += len(file_set.findall("File"))
                for config in file_set.findall("Config"):
                    for option in config.findall("Option"):
                        if option.get("Name") == "TopModule":
                            top = option.get("Val") or ""
    return {
        "xpr_path": str(xpr),
        "name": xpr.stem,
        "part": part,
        "top_module": top,
        "source_count": source_count,
        "missing_count": 0,
        "virtual_board": {},
    }


def _iter_xprs(roots: tuple[str, ...], max_depth: int = 6) -> list[Path]:
    found: list[Path] = []
    seen: set[str] = set()
    skip_dirs = {
        ".git",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "bitstreams",
        "program",
        "experiments",
    }
    for root_text in roots:
        root = windows_to_local(root_text).resolve()
        if not root.is_dir():
            continue
        for current, dirs, files in os.walk(root):
            current_path = Path(current)
            depth = len(current_path.relative_to(root).parts)
            dirs[:] = [
                name
                for name in dirs
                if name not in skip_dirs
                and depth < max_depth
                and not name.endswith((".runs", ".cache", ".gen", ".srcs", ".sim", ".hw"))
            ]
            for filename in files:
                if not filename.lower().endswith(".xpr"):
                    continue
                path = current_path / filename
                key = str(path)
                if key not in seen:
                    seen.add(key)
                    found.append(path)
    return found


def list_projects(roots: tuple[str, ...]) -> list[dict]:
    results: list[dict] = []
    for xpr in _iter_xprs(roots):
        try:
            results.append(summarize_project(xpr))
        except Exception:
            continue
    results.sort(key=lambda item: (item["name"].lower(), item["xpr_path"]))
    return results[:100]
