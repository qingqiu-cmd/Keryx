#!/usr/bin/env python3
"""Install or remove the Keryx Vivado startup hook.

The hook is written to Vivado_init.tcl. Two scopes are supported:

* user    -> %APPDATA%/Xilinx/Vivado/Vivado_init.tcl (safe, recommended)
* install -> <Vivado>/scripts/Vivado_init.tcl (global for this installation)
* both
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
from pathlib import Path

BEGIN = "# >>> Keryx Vivado integration >>>"
END = "# <<< Keryx Vivado integration <<<"


def _windows_path(path: Path, from_wsl: bool = True) -> str:
    text = str(path.resolve()).replace("\\", "/")
    if from_wsl:
        match = re.match(r"^/mnt/([A-Za-z])/(.*)$", text)
        if match:
            return f"{match.group(1).upper()}:/{match.group(2)}"
    return text


def _command_output(command: list[str]) -> str:
    try:
        return subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


def _appdata_dir() -> Path:
    if os.name == "nt":
        raw = os.environ.get("APPDATA", "")
        return Path(raw) if raw else Path.home() / "AppData" / "Roaming"
    raw = _command_output(["cmd.exe", "/c", "echo", "%APPDATA%"])
    if raw:
        match = re.match(r"^([A-Za-z]):[\\/](.*)$", raw)
        if match:
            return Path(f"/mnt/{match.group(1).lower()}/{match.group(2).replace(chr(92), '/')}")
    return Path.home() / "AppData" / "Roaming"


def _vivado_home() -> Path:
    raw = os.environ.get("KERYX_VIVADO_HOME", "/mnt/e/Xilinx/Vivado/Vivado/2024.2")
    if raw.lower().startswith(("c:", "d:", "e:")):
        match = re.match(r"^([A-Za-z]):[\\/](.*)$", raw)
        if match:
            return Path(f"/mnt/{match.group(1).lower()}/{match.group(2).replace(chr(92), '/')}")
    return Path(raw)


def _block(source_windows: str) -> str:
    return "\n".join(
        [
            BEGIN,
            "# Managed by Keryx; source the Vivado Tcl integration.",
            f"set _keryx_tcl {{{source_windows}}}",
            "if {[file exists $_keryx_tcl]} {",
            "  if {[catch {source $_keryx_tcl} _keryx_err]} {",
            '    puts "Keryx: failed to load Vivado integration: $_keryx_err"',
            "  }",
            "} else {",
            '  puts "Keryx: integration file not found: $_keryx_tcl"',
            "}",
            "unset _keryx_tcl",
            END,
        ]
    )


def _update_file(path: Path, block: str | None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    pattern = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\s*", re.S)
    if block is None:
        updated = pattern.sub("", existing).rstrip() + ("\n" if existing else "")
    else:
        if pattern.search(existing):
            updated = pattern.sub(block + "\n", existing)
        else:
            updated = (existing.rstrip() + "\n\n" if existing.strip() else "") + block + "\n"
    if path.exists():
        backup = path.with_suffix(path.suffix + ".keryx.bak")
        backup.write_text(existing, encoding="utf-8")
    path.write_text(updated, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=["user", "install", "both"], default="user")
    parser.add_argument("--remove", action="store_true", help="Remove the Keryx hook")
    parser.add_argument("--vivado-home", default="", help="Vivado installation directory")
    args = parser.parse_args()

    repo = Path(__file__).resolve().parents[2]
    source = repo / "ide" / "vivado" / "keryx_vivado.tcl"
    if not source.is_file():
        raise SystemExit(f"找不到 Tcl 集成文件：{source}")
    source_windows = _windows_path(source)

    endpoints: list[Path] = []
    if args.scope in {"user", "both"}:
        endpoints.append(_appdata_dir() / "Xilinx" / "Vivado" / "Vivado_init.tcl")
    if args.scope in {"install", "both"}:
        home = Path(args.vivado_home) if args.vivado_home else _vivado_home()
        endpoints.append(home / "scripts" / "Vivado_init.tcl")

    block = None if args.remove else _block(source_windows)
    for path in endpoints:
        if args.scope == "install" or args.scope == "both":
            if not path.parent.parent.exists():
                raise SystemExit(f"Vivado 安装目录不存在：{path.parent.parent}")
        _update_file(path, block)
        print(f"Keryx: {'removed' if args.remove else 'installed'} {path}")
    if not args.remove:
        print(f"Keryx Tcl: {source}")
        print(f"Vivado Windows path: {source_windows}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
