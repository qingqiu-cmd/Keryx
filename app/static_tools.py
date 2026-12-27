"""Optional deterministic static checks (ruff / Node / compilers / type checkers).

These checks only parse, compile or type-analyze; they never execute user code.
Missing tools are skipped so the service remains usable on a minimal machine.
Compiler output is treated as diagnostics only: no generated binary is run.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .utils import normalize_language

# Tools that can execute code through environment options or plugins are
# removed before spawning.  The temporary directory is also used as HOME.
_UNSAFE_ENV_KEYS = (
    "NODE_OPTIONS",
    "JAVA_TOOL_OPTIONS",
    "_JAVA_OPTIONS",
    "JDK_JAVA_OPTIONS",
    "PYTHONSTARTUP",
    "PYTHONPATH",
    "GCC_EXEC_PREFIX",
    "COMPILER_PATH",
)


def _root() -> Path:
    return Path(__file__).resolve().parent.parent


def _ruff_path() -> str | None:
    found = shutil.which("ruff")
    if found:
        return found
    candidate = Path(sys.executable).with_name("ruff")
    return str(candidate) if candidate.is_file() else None


def _tsc_path() -> str | None:
    found = shutil.which("tsc")
    if found:
        return found
    for candidate in (
        _root() / "ide" / "vscode" / "node_modules" / ".bin" / "tsc",
        _root() / "node_modules" / ".bin" / "tsc",
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def _mypy_path() -> str | None:
    found = shutil.which("mypy")
    if found:
        return found
    candidate = Path(sys.executable).with_name("mypy")
    return str(candidate) if candidate.is_file() else None


def _gpp_path() -> str | None:
    # The C++ driver may be named c++ on some systems.
    return shutil.which("g++") or shutil.which("c++")


def _portable_jdk_bin(name: str) -> str | None:
    """Find a user-local JDK without requiring a system-wide install."""
    candidates: list[Path] = []
    java_home = os.environ.get("JAVA_HOME", "").strip()
    if java_home:
        candidates.append(Path(java_home) / "bin" / name)
    for base in (
        Path.home() / ".local" / "share" / "keryx-tools",
        _root() / ".tools",
    ):
        try:
            for jdk in sorted(base.glob("jdk-*")):
                candidates.append(jdk / "bin" / name)
        except OSError:
            continue
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def gpp_path() -> str | None:
    return _gpp_path()


def _javac_path() -> str | None:
    return shutil.which("javac") or _portable_jdk_bin("javac")


def _java_path() -> str | None:
    return shutil.which("java") or _portable_jdk_bin("java")


def javac_path() -> str | None:
    return _javac_path()


def java_path() -> str | None:
    return _java_path()


def tool_status() -> dict:
    return {
        "ruff": bool(_ruff_path()),
        "node": bool(shutil.which("node")),
        "tsc": bool(_tsc_path()),
        "gpp": bool(_gpp_path()),
        "javac": bool(_javac_path()),
        "java": bool(_java_path()),
        "mypy": bool(_mypy_path()),
    }


def _safe_env(tempdir: str) -> dict:
    env = dict(os.environ)
    for key in _UNSAFE_ENV_KEYS:
        env.pop(key, None)
    env["PYTHONNOUSERSITE"] = "1"
    env["HOME"] = tempdir
    env["TMPDIR"] = tempdir
    env.setdefault("LANG", "C.UTF-8")
    env.setdefault("LC_ALL", "C.UTF-8")
    return env


def _type_issue(
    *,
    source: str,
    severity: str,
    line: int,
    message: str,
    suggestion: str,
    error_severity: str = "high",
) -> dict:
    return {
        "severity": error_severity if severity == "error" else "low",
        "line": max(0, int(line or 0)),
        "category": "type",
        "title": f"{source}: {message[:180]}",
        "message": message[:800],
        "suggestion": suggestion,
        "source": source,
    }


_TSC_RE = re.compile(
    r"^(?P<file>.+?)\((?P<line>\d+),(?P<col>\d+)\):\s*(?P<severity>error|warning)\s+"
    r"(?P<code>TS\d+):\s*(?P<message>.+)$"
)
_COMPILER_RE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+)(?::(?P<col>\d+))?:\s*"
    r"(?P<severity>(?:fatal\s+)?error|warning|note):\s*(?P<message>.+)$"
)
_TSC_IGNORED_CODES = {"TS2307"}


def parse_tsc_output(raw: str) -> list[dict]:
    issues: list[dict] = []
    for line in (raw or "").splitlines():
        match = _TSC_RE.match(line.strip())
        if not match:
            continue
        if match.group("code") in _TSC_IGNORED_CODES:
            # A single-file review has no project module resolution; "cannot
            # find module" would otherwise drown out real type errors.
            continue
        issues.append(
            _type_issue(
                source="tsc",
                severity=match.group("severity"),
                line=int(match.group("line")),
                message=f"{match.group('code')}: {match.group('message')}",
                suggestion="按 TypeScript 编译器的类型提示修正；这里只做类型检查，没有执行代码。",
            )
        )
    return issues


def parse_compiler_output(
    raw: str, source: str, error_severity: str = "high"
) -> list[dict]:
    issues: list[dict] = []
    for line in (raw or "").splitlines():
        match = _COMPILER_RE.match(line.strip())
        if not match:
            continue
        severity = match.group("severity")
        if severity == "note":
            continue
        if "error" in severity:
            severity = "error"
        issues.append(
            _type_issue(
                source=source,
                severity=severity,
                line=int(match.group("line")),
                message=match.group("message"),
                suggestion=(
                    "按编译器输出修正语法或类型；编译过程中没有运行这段代码，"
                    "不把“编译通过”当成运行结果。"
                ),
                error_severity=error_severity,
            )
        )
    return issues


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


def _run_tsc(code: str, tsx: bool = False, timeout: float = 25.0) -> list[dict]:
    binary = _tsc_path()
    if not binary or not (code or "").strip():
        return []
    suffix = ".tsx" if tsx else ".ts"
    with tempfile.TemporaryDirectory(prefix="keryx-tsc-") as tempdir:
        path = Path(tempdir) / f"snippet{suffix}"
        path.write_text(code, encoding="utf-8")
        command = [
            binary,
            "--noEmit",
            "--pretty",
            "false",
            "--skipLibCheck",
            "--target",
            "ES2020",
            "--module",
            "ES2020",
            "--moduleResolution",
            "node",
            "--lib",
            "ES2020,DOM",
            "--allowJs",
            "false",
        ]
        if tsx:
            command += ["--jsx", "react-jsx"]
        command.append(str(path))
        try:
            result = subprocess.run(
                command,
                cwd=tempdir,
                env=_safe_env(tempdir),
                text=True,
                capture_output=True,
                timeout=timeout,
            )
        except Exception:
            return []
        raw = (result.stdout or "") + "\n" + (result.stderr or "")
        return parse_tsc_output(raw)[:40]


def _run_gpp(code: str, timeout: float = 20.0) -> list[dict]:
    binary = _gpp_path()
    if not binary or not (code or "").strip():
        return []
    with tempfile.TemporaryDirectory(prefix="keryx-gpp-") as tempdir:
        path = Path(tempdir) / "snippet.cpp"
        path.write_text(code, encoding="utf-8")
        try:
            result = subprocess.run(
                [
                    binary,
                    "-std=c++17",
                    "-fsyntax-only",
                    "-fno-diagnostics-color",
                    "-fmax-errors=20",
                    str(path),
                ],
                cwd=tempdir,
                env=_safe_env(tempdir),
                text=True,
                capture_output=True,
                timeout=timeout,
            )
        except Exception:
            return []
        raw = (result.stdout or "") + "\n" + (result.stderr or "")
        return parse_compiler_output(raw, "g++")[:40]


def _run_javac(code: str, timeout: float = 25.0) -> list[dict]:
    binary = _javac_path()
    if not binary or not (code or "").strip():
        return []
    public = re.search(
        r"\bpublic\s+(?:(?:final|abstract|sealed|non-sealed)\s+)*"
        r"(?:class|interface|enum|record)\s+(\w+)",
        code,
    )
    name = public.group(1) if public else "Snippet"
    with tempfile.TemporaryDirectory(prefix="keryx-javac-") as tempdir:
        path = Path(tempdir) / f"{name}.java"
        path.write_text(code, encoding="utf-8")
        outdir = Path(tempdir) / "classes"
        outdir.mkdir()
        try:
            result = subprocess.run(
                [
                    binary,
                    "-proc:none",
                    "-Xlint:none",
                    "-encoding",
                    "UTF-8",
                    "-d",
                    str(outdir),
                    str(path),
                ],
                cwd=tempdir,
                env=_safe_env(tempdir),
                text=True,
                capture_output=True,
                timeout=timeout,
            )
        except Exception:
            return []
        raw = (result.stdout or "") + "\n" + (result.stderr or "")
        return parse_compiler_output(raw, "javac")[:40]


def _python_has_type_hints(code: str) -> bool:
    """Mypy startup is expensive; run it only when the snippet has annotations."""
    import ast

    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns is not None:
                return True
            args = list(node.args.args) + list(node.args.kwonlyargs)
            if node.args.vararg is not None:
                args.append(node.args.vararg)
            if node.args.kwarg is not None:
                args.append(node.args.kwarg)
            if any(arg.annotation is not None for arg in args):
                return True
        elif isinstance(node, ast.AnnAssign):
            return True
        elif isinstance(node, getattr(ast, "TypeAlias", ())):
            return True
    return False


def _run_mypy(code: str, timeout: float = 30.0) -> list[dict]:
    binary = _mypy_path()
    if not binary or not (code or "").strip():
        return []
    with tempfile.TemporaryDirectory(prefix="keryx-mypy-") as tempdir:
        path = Path(tempdir) / "snippet.py"
        path.write_text(code, encoding="utf-8")
        config = Path(tempdir) / "mypy.ini"
        config.write_text(
            "[mypy]\nignore_missing_imports = True\nfollow_imports = skip\n",
            encoding="utf-8",
        )
        try:
            result = subprocess.run(
                [
                    binary,
                    "--config-file",
                    str(config),
                    "--cache-dir",
                    str(Path(tempdir) / ".mypy_cache"),
                    "--ignore-missing-imports",
                    "--follow-imports=skip",
                    "--no-error-summary",
                    str(path),
                ],
                cwd=tempdir,
                env=_safe_env(tempdir),
                text=True,
                capture_output=True,
                timeout=timeout,
            )
        except Exception:
            return []
        raw = (result.stdout or "") + "\n" + (result.stderr or "")
        return parse_compiler_output(raw, "mypy", error_severity="medium")[:40]


def run_static_tools(code: str, language: str) -> list[dict]:
    value = (language or "").strip().lower()
    if value in {"typescript", "ts", "tsx"}:
        issues = _run_tsc(code, tsx=value == "tsx")
        return issues
    language = normalize_language(language)
    if language == "python":
        issues = _run_ruff(code)
        if _python_has_type_hints(code):
            issues += _run_mypy(code)
        return issues
    if language == "javascript":
        return _run_node_syntax(code)
    if language == "java":
        return _run_javac(code)
    if language == "cpp":
        return _run_gpp(code)
    return []
