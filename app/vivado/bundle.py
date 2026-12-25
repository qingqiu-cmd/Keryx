"""Confirmatory EGO1 virtual-board artifact packaging.

The user must explicitly select the bitstream and program image. The tool never
guesses which pair to burn; it validates the selection, records hashes, and
packages only the confirmed files.
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from ..config import PROJECT_ROOT
from .common import VivadoPathError, display_path, resolve_xpr_path, windows_to_local
from .project import parse_xpr


class VivadoBundleError(ValueError):
    """Raised when a bundle selection is invalid or incomplete."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _under(root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _parse_bit_header(path: Path, part: str, top: str) -> dict:
    try:
        head = path.read_bytes()[:2048]
    except Exception:
        head = b""
    part_short = part.lower().removeprefix("xc").split("-", 1)[0]
    part_match = bool(part_short and part_short.encode() in head.lower())
    design_match = bool(top and top.encode() in head)
    return {
        "bitstream_header_ok": head[:2] == b"\x00\x09",
        "part_string_found": part_match,
        "design_string_found": design_match,
        "part_expected": part,
        "part_short_expected": part_short,
        "design_expected": top,
    }


def _validate_role(path: Path, role: str, expected: str) -> None:
    if not path.is_file():
        raise VivadoBundleError(f"{role} 文件不存在：{path}")
    if path.suffix.lower() != expected:
        raise VivadoBundleError(f"{role} 必须是 {expected} 文件：{path}")
    if path.stat().st_size <= 0:
        raise VivadoBundleError(f"{role} 文件为空：{path}")


def create_ego1_bundle(
    xpr_path: str,
    bit_path: str,
    hex_path: str,
    *,
    hwh_path: str = "",
    xsa_path: str = "",
    confirm: bool = False,
    note: str = "",
    settings=None,
) -> tuple[dict, dict]:
    if not confirm:
        raise VivadoBundleError(
            "必须勾选“确认这组文件用于 EGO1 虚拟板”后才能打包。"
        )
    roots = tuple(getattr(settings, "vivado_project_roots", ())) if settings else ()
    xpr = resolve_xpr_path(xpr_path, roots, allow_unlisted=True)
    project = parse_xpr(xpr, include_artifacts=False)
    scan_root = Path(project["scan_root"])

    selected: list[dict] = []
    warnings: list[str] = []
    for role, raw, suffix, required in (
        ("bit", bit_path, ".bit", True),
        ("hex", hex_path, ".hex", True),
        ("hwh", hwh_path, ".hwh", False),
        ("xsa", xsa_path, ".xsa", False),
    ):
        if not raw:
            if required:
                raise VivadoBundleError(f"缺少必选的 {role} 文件。")
            continue
        path = windows_to_local(raw).resolve()
        _validate_role(path, role, suffix)
        if not _under(scan_root, path):
            raise VivadoBundleError(
                f"{role} 文件必须位于工程目录 {scan_root} 内：{path}"
            )
        selected.append(
            {
                "role": role,
                "path": str(path),
                "relative_path": display_path(path, scan_root),
                "filename": path.name,
                "size": path.stat().st_size,
                "sha256": _sha256(path),
            }
        )

    if not any(item["role"] == "bit" for item in selected):
        raise VivadoBundleError("缺少 bitstream（.bit）。")
    if not any(item["role"] == "hex" for item in selected):
        raise VivadoBundleError("缺少程序镜像（.hex）。")

    bit_item = next(item for item in selected if item["role"] == "bit")
    bit_checks = _parse_bit_header(
        Path(bit_item["path"]), project.get("part", ""), project.get("top_module", "")
    )
    if not bit_checks["bitstream_header_ok"]:
        warnings.append("bit 文件头不是常见的 0x0009 开头，可能是非标准/损坏的 bitstream。")
    if bit_checks["part_string_found"] is False:
        warnings.append(
            f"bit 文件头没有找到器件字符串 {bit_checks['part_short_expected']}；请确认 bit 与工程器件一致。"
        )
    if bit_checks["design_string_found"] is False:
        warnings.append(
            f"bit 文件头没有找到设计名 {project.get('top_module')}；请确认 bit 与当前顶层一致。"
        )

    configured = any(item["role"] in {"hwh", "xsa"} for item in selected)
    mode = "configured" if configured else "standard"
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    bundle_id = hashlib.sha256(
        (str(xpr) + "|" + "|".join(item["path"] for item in selected) + "|" + created_at).encode(
            "utf-8"
        )
    ).hexdigest()[:16]
    out_dir = PROJECT_ROOT / "data" / "vivado_bundles"
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"{bundle_id}.zip"
    manifest = {
        "schema": "keryx.ego1.bundle.v1",
        "bundle_id": bundle_id,
        "created_at": created_at,
        "target": "EGO1 / loongarch_sim",
        "project": {
            "name": project.get("name", ""),
            "part": project.get("part", ""),
            "top_module": project.get("top_module", ""),
            "xpr_path": str(xpr),
        },
        "mode": mode,
        "confirmed_by_user": True,
        "note": note,
        "files": selected,
        "checks": {
            "bit_header": bit_checks,
            "requires": {
                "standard": [".bit", ".hex"],
                "configured": [".bit", ".hex", ".hwh or .xsa"],
            },
        },
        "warning": (
            "这是产物打包，不是自动烧录；请在虚拟板中确认导入模式。"
            ".bit 是硬件配置数据，不是 CPU 程序镜像。"
        ),
    }
    readme_lines = [
        "Keryx EGO1 virtual-board bundle",
        "===================================",
        f"Project: {project.get('name')}  Part: {project.get('part')}  Top: {project.get('top_module')}",
        f"Mode: {mode}",
        f"Created: {created_at}",
        "",
        "This ZIP contains a confirmed selection from the Vivado project.",
        "Import the .bit and .hex (and optional .hwh/.xsa for configured mode)",
        "into D:/CPU_Design/CPU_Learn/sandbox/loongarch_sim.",
        "",
        "The .bit file is hardware configuration data. The .hex file is the",
        "program image. Do not treat the .bit as a CPU program.",
        "",
        "Files:",
        *[
            f"- {item['role']}: {item['relative_path']} ({item['size']} bytes)"
            for item in selected
        ],
        "",
        "Warnings:",
    ]
    readme_lines.extend(
        [f"- {warning}" for warning in warnings] if warnings else ["- none"]
    )
    readme_lines.append("")
    readme = "\n".join(readme_lines)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        archive.writestr("README.txt", readme)
        for item in selected:
            archive.write(item["path"], arcname=f"artifacts/{item['filename']}")
    zip_size = zip_path.stat().st_size
    zip_digest = _sha256(zip_path)
    data = {
        "status": "warn" if warnings else "ok",
        "bundle_id": bundle_id,
        "filename": f"keryx-ego1-{project.get('name', 'project')}-{mode}-{bundle_id}.zip",
        "download_url": f"/api/vivado/bundles/{bundle_id}",
        "file_path": str(zip_path),
        "size": zip_size,
        "sha256": zip_digest,
        "mode": mode,
        "manifest": manifest,
        "warnings": warnings,
        "summary": (
            f"已生成 {mode} 模式的 EGO1 包：{len(selected)} 个确认产物"
            + (f"，{len(warnings)} 条确认提示" if warnings else "")
            + "。"
        ),
    }
    return data, {}
