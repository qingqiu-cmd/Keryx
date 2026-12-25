"""Optional deterministic static checks (ruff / Node syntax) for review.

These checks only parse or lint; they never execute user code. Missing tools
are skipped so the service remains usable on a minimal machine.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .utils import normalize_language


def _ruff_path() -> str | None:
    found = shutil.which("ruff")
    if found:
        return found
    candidate = Path(sys.executable).with_name("ruff")
    return str(candidate) if candidate.is_file() else None


def tool_status() -> dict:
    return {
        "ruff": bool(_ruff_path()),
        "node": bool(shutil.which("node")),
    }


def _severity_for_ruff(code: str) -> str:
    code = (code or "").upper()
    # Ruff's F prefix is mostly correctness, but unused imports/variables and
    # f-string bookkeeping are style hints.  Do not let those drown out real
    # bugs as "high" in the low-risk card UI.
    if code.startswith("E9"):
        return "high"
    if code in {"F401", "F841", "F811", "F541"}:
        return "low"
    if code.startswith("F"):
        # F632 ("Use == to compare constant literals") is a correctness hint
        # rather than a hard runtime failure.
        return "medium" if code == "F632" else "high"
    if code.startswith("BLE"):
        return "low"
    if code.startswith("B"):
        return "medium"
    if code.startswith("S"):
        # Hardcoded secrets / dangerous exec/serialization are high; the
        # silent-except and general bandit hints are medium.
        hard = {
            "S102", "S105", "S106", "S107", "S301", "S302", "S307",
            "S320", "S501", "S502", "S506", "S601", "S602", "S605",
            "S608", "S609", "S610",
        }
        return "high" if code in hard else "medium"
    if code.startswith(("E", "W")):
        return "medium"
    return "low"


def parse_ruff_json(raw: str) -> list[dict]:
    try:
        payload = json.loads(raw or "[]")
    except Exception:
        return []
    issues: list[dict] = []
    for item in payload if isinstance(payload, list) else []:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "RUFF")
        message = str(item.get("message") or "").strip()
        location = item.get("location") or {}
        fix = item.get("fix") or {}
        if not message:
            continue
        suggestion = str(fix.get("message") or "").strip()
        if suggestion:
            suggestion = f"可安全修复：{suggestion}。"
        else:
            suggestion = "按 ruff 提示修正；不要盲目忽略规则。"
        issues.append(
            {
                "severity": _severity_for_ruff(code),
                "line": max(0, int(location.get("row") or 0)),
                "category": "lint",
                "title": f"ruff {code}: {message}",
                "message": message,
                "suggestion": suggestion,
                "source": "ruff",
            }
        )
    return issues


def _run_ruff(code: str, timeout: float = 12.0) -> list[dict]:
    binary = _ruff_path()
    if not binary:
        return []
    try:
        result = subprocess.run(
            [
                binary,
                "check",
                "--stdin-filename",
                "snippet.py",
                "--output-format",
                "json",
                "--no-cache",
                "-",
            ],
            input=code,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    except Exception:
        return []
    return parse_ruff_json(result.stdout)


def _run_node_syntax(code: str, timeout: float = 8.0) -> list[dict]:
    binary = shutil.which("node")
    if not binary or not code.strip():
        return []
    path = ""
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as handle:
            handle.write(code)
            path = handle.name
        result = subprocess.run(
            [binary, "--check", path],
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    except Exception:
        return []
    finally:
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except Exception:
                pass
    if result.returncode == 0:
        return []
    stderr = result.stderr or result.stdout or ""
    match = re.search(r":(\d+)\s*$", stderr, re.M) or re.search(r"\.mjs:(\d+)", stderr)
    line = int(match.group(1)) if match else 0
    lines = [line.strip() for line in stderr.strip().splitlines() if line.strip()]
    message = next(
        (line for line in lines if line.startswith(("SyntaxError", "ReferenceError", "TypeError"))),
        lines[-1] if lines else "Node 语法检查失败",
    )[:500]
    return [
        {
            "severity": "high",
            "line": line,
            "category": "syntax",
            "title": "Node 语法错误",
            "message": message,
            "suggestion": "按 Node 指出的位置修正语法；这段代码没有被执行。",
            "source": "node",
        }
    ]


def run_static_tools(code: str, language: str) -> list[dict]:
    language = normalize_language(language)
    if language == "python":
        return _run_ruff(code)
    if language == "javascript":
        return _run_node_syntax(code)
    return []
