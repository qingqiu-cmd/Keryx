"""Local, confirmation-gated execution of generated tests.

This module is intentionally **not** exposed as an HTTP endpoint.  The FastAPI
service never executes user code; only the local CLI (or a local script) calls
this module after an explicit confirmation.  Test code and the solution are
copied into a temporary directory, optionally run inside a network-isolated
user namespace, and the user's source files are never modified.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path

from .static_tools import gpp_path, java_path, javac_path
from .testgen import FRAMEWORKS

SUPPORTED_LANGUAGES = {"python", "java", "javascript", "cpp"}
_LANGUAGE_ALIASES = {
    "py": "python",
    "python3": "python",
    "js": "javascript",
    "node": "javascript",
    "nodejs": "javascript",
    "c++": "cpp",
    "cxx": "cpp",
    "cc": "cpp",
}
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


class LocalTestError(RuntimeError):
    """A user-facing error for the local test runner."""


def _root() -> Path:
    return Path(__file__).resolve().parent.parent


def _normalize_language(language: str) -> str:
    value = (language or "").strip().lower()
    return _LANGUAGE_ALIASES.get(value, value)


def jest_path() -> str | None:
    """Find a user-local or project-local Jest executable."""
    configured = os.environ.get("KERYX_JEST_BIN", "").strip()
    if configured and Path(configured).is_file():
        return configured
    home = Path.home() / ".local" / "share" / "keryx-tools" / "jest"
    candidates = [
        shutil.which("jest"),
        _root() / "node_modules" / ".bin" / "jest",
        _root() / "ide" / "vscode" / "node_modules" / ".bin" / "jest",
        home / "node_modules" / ".bin" / "jest",
        home / "node_modules" / "jest" / "bin" / "jest.js",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(candidate)
    return None


def junit_jar() -> str | None:
    """Find the JUnit Platform Console standalone jar."""
    configured = os.environ.get("KERYX_JUNIT_JAR", "").strip()
    if configured and Path(configured).is_file():
        return configured
    for base in (
        Path.home() / ".local" / "share" / "keryx-tools",
        _root() / ".tools",
    ):
        try:
            jars = sorted(base.glob("junit-platform-console-standalone*.jar"), reverse=True)
        except OSError:
            jars = []
        if jars:
            return str(jars[0])
    return None


def local_tool_status() -> dict:
    return {
        "python": True,
        "pytest": importlib.util.find_spec("pytest") is not None,
        "node": bool(shutil.which("node")),
        "jest": bool(jest_path()),
        "javac": bool(javac_path()),
        "java": bool(java_path()),
        "junit": bool(junit_jar()),
        "gpp": bool(gpp_path()),
    }


@lru_cache(maxsize=1)
def _unshare_available() -> bool:
    binary = shutil.which("unshare")
    if not binary:
        return False
    try:
        result = subprocess.run(
            [binary, "-Urn", "true"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except Exception:
        return False
    return result.returncode == 0


def _sandbox_prefix(requested: str) -> tuple[str, list[str]]:
    mode = (requested or "auto").strip().lower()
    if mode == "auto":
        mode = "unshare" if _unshare_available() else "none"
    if mode == "unshare":
        binary = shutil.which("unshare")
        if not binary or not _unshare_available():
            raise LocalTestError(
                "本机不支持 unshare 用户/网络命名空间；请改用 --sandbox none，"
                "或自行在容器/虚拟机中运行。"
            )
        return "unshare", [binary, "-Urn"]
    if mode == "none":
        return "none", []
    raise LocalTestError(f"未知 sandbox 模式：{requested}")


def _runner_env(tempdir: str) -> dict:
    env = dict(os.environ)
    for key in _UNSAFE_ENV_KEYS:
        env.pop(key, None)
    env["HOME"] = tempdir
    env["TMPDIR"] = tempdir
    env["TEMP"] = tempdir
    env["TMP"] = tempdir
    env["PYTHONNOUSERSITE"] = "1"
    env.setdefault("LANG", "C.UTF-8")
    env.setdefault("LC_ALL", "C.UTF-8")
    return env


def _resource_limits(timeout: float):
    """Return a POSIX preexec hook limiting CPU/file-size damage, if available."""
    try:
        import resource
    except Exception:  # pragma: no cover - Windows
        return None

    def limit() -> None:
        try:
            cpu = max(1, int(timeout) + 5)
            resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            size = 128 * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
        except Exception:
            pass

    return limit


def _decode(value) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value or "")


def _run(
    command: list[str],
    cwd: str,
    *,
    timeout: float,
    sandbox: str,
) -> dict:
    mode, prefix = _sandbox_prefix(sandbox)
    started = time.perf_counter()
    env = _runner_env(cwd)
    preexec = _resource_limits(timeout) if os.name == "posix" else None
    try:
        result = subprocess.run(
            prefix + command,
            cwd=cwd,
            env=env,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=timeout,
            preexec_fn=preexec,
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "status": "timeout",
            "exit_code": None,
            "duration_ms": max(0, int((time.perf_counter() - started) * 1000)),
            "stdout": _decode(exc.stdout)[-6000:],
            "stderr": _decode(exc.stderr)[-6000:],
            "sandbox": mode,
            "command": command,
        }
    except OSError as exc:
        return {
            "status": "error",
            "exit_code": None,
            "duration_ms": max(0, int((time.perf_counter() - started) * 1000)),
            "stdout": "",
            "stderr": str(exc)[-2000:],
            "sandbox": mode,
            "command": command,
        }
    status = "passed" if result.returncode == 0 else "failed"
    return {
        "status": status,
        "exit_code": result.returncode,
        "duration_ms": max(0, int((time.perf_counter() - started) * 1000)),
        "stdout": (result.stdout or "")[-6000:],
        "stderr": (result.stderr or "")[-6000:],
        "sandbox": mode,
        "command": command,
    }


def _skipped(language: str, framework: str, reason: str, sandbox: str) -> dict:
    return {
        "status": "skipped",
        "language": language,
        "framework": framework,
        "reason": reason,
        "exit_code": None,
        "duration_ms": 0,
        "stdout": "",
        "stderr": "",
        "sandbox": sandbox,
        "command": [],
    }


def _python_module_name(test_code: str) -> str:
    stdlib = getattr(sys, "stdlib_module_names", set())
    for match in re.finditer(
        r"^\s*(?:from\s+([A-Za-z_]\w*)|import\s+([A-Za-z_]\w*))",
        test_code,
        re.M,
    ):
        name = match.group(1) or match.group(2)
        if name and name not in stdlib and name not in {"pytest", "unittest"}:
            return name
    return "solution"


def _javascript_module_name(test_code: str) -> str:
    patterns = (
        r"require\s*\(\s*['\"]\./([^'\"/]+)['\"]\s*\)",
        r"from\s+['\"]\./([^'\"/]+)['\"]",
    )
    for pattern in patterns:
        match = re.search(pattern, test_code)
        if match:
            name = Path(match.group(1)).stem
            if re.fullmatch(r"[A-Za-z_]\w*", name):
                return name
    return "solution"


def _java_type_name(code: str, default: str) -> str:
    public = re.search(
        r"\bpublic\s+(?:(?:final|abstract|sealed|non-sealed)\s+)*"
        r"(?:class|interface|enum|record)\s+(\w+)",
        code,
    )
    if public:
        return public.group(1)
    first = re.search(r"\b(?:class|interface|enum|record)\s+(\w+)", code)
    return first.group(1) if first else default


def _java_package(code: str) -> str:
    match = re.search(r"^\s*package\s+([\w.]+)\s*;", code, re.M)
    return match.group(1) if match else ""


def _java_dir(base: Path, package: str) -> Path:
    if not package:
        return base
    target = base.joinpath(*package.split("."))
    target.mkdir(parents=True, exist_ok=True)
    return target


def _includes_solution(test_code: str, filename: str) -> bool:
    return bool(
        re.search(
            rf'#\s*include\s*["<]\s*{re.escape(filename)}\s*[">]',
            test_code,
        )
    )


def run_generated_tests(
    solution: str,
    test_code: str,
    language: str,
    *,
    framework: str = "",
    timeout: float = 60.0,
    sandbox: str = "auto",
    confirm: bool = False,
    keep_temp: bool = False,
) -> dict:
    """Run generated tests in a temporary directory.

    ``confirm`` must be true; the caller (CLI/extension) is responsible for
    showing the user what will be executed.  The FastAPI service never calls
    this function.
    """
    if not confirm:
        raise LocalTestError(
            "运行生成的测试会执行用户代码，必须显式确认（CLI 使用 --confirm）。"
        )
    language = _normalize_language(language)
    if language not in SUPPORTED_LANGUAGES:
        raise LocalTestError(
            f"本地测试运行暂不支持语言 {language!r}；支持 Python、Java、JavaScript、C++。"
        )
    if not (solution or "").strip() or not (test_code or "").strip():
        raise LocalTestError("被测代码和测试代码都不能为空。")
    framework = (framework or FRAMEWORKS.get(language, "")).strip()
    try:
        timeout_value = float(timeout)
    except (TypeError, ValueError) as exc:
        raise LocalTestError("timeout 必须是正数秒。") from exc
    if timeout_value <= 0 or timeout_value > 600:
        raise LocalTestError("timeout 必须在 1 到 600 秒之间。")

    temp_root = Path(tempfile.mkdtemp(prefix="keryx-local-tests-"))
    try:
        if language == "python":
            if importlib.util.find_spec("pytest") is None:
                return _skipped(
                    language,
                    framework,
                    "pytest 未安装；安装后重试：python -m pip install pytest",
                    "none",
                )
            module = _python_module_name(test_code)
            (temp_root / f"{module}.py").write_text(solution, encoding="utf-8")
            (temp_root / "test_generated.py").write_text(test_code, encoding="utf-8")
            command = [sys.executable, "-m", "pytest", "-q", "test_generated.py"]
        elif language == "javascript":
            node = shutil.which("node")
            jest = jest_path()
            if not node or not jest:
                return _skipped(
                    language,
                    framework,
                    "需要 Node.js 与 Jest；已尝试项目内和 ~/.local/share/keryx-tools/jest。",
                    "none",
                )
            module = _javascript_module_name(test_code)
            (temp_root / f"{module}.js").write_text(solution, encoding="utf-8")
            (temp_root / "generated.test.js").write_text(test_code, encoding="utf-8")
            (temp_root / "jest.config.cjs").write_text(
                "module.exports = { testEnvironment: 'node', "
                "testMatch: ['**/*.test.js'], cacheDirectory: './.jest-cache' };\n",
                encoding="utf-8",
            )
            jest_target = Path(jest).resolve()
            if jest_target.suffix == ".js":
                command = [
                    node,
                    str(jest_target),
                    "--runInBand",
                    "--config",
                    "jest.config.cjs",
                ]
            else:
                command = [jest, "--runInBand", "--config", "jest.config.cjs"]
        elif language == "java":
            javac = javac_path()
            java = java_path()
            junit = junit_jar()
            if not javac or not java or not junit:
                return _skipped(
                    language,
                    framework,
                    "需要 JDK 17+ 与 junit-platform-console-standalone jar；"
                    "当前 javac/java/junit 不完整。",
                    "none",
                )
            solution_package = _java_package(solution)
            test_package = _java_package(test_code)
            solution_name = _java_type_name(solution, "Solution")
            test_name = _java_type_name(test_code, "GeneratedTest")
            solution_dir = _java_dir(temp_root, solution_package)
            test_dir = _java_dir(temp_root, test_package)
            solution_path = solution_dir / f"{solution_name}.java"
            test_path = test_dir / f"{test_name}.java"
            solution_path.write_text(solution, encoding="utf-8")
            test_path.write_text(test_code, encoding="utf-8")
            classes = temp_root / "classes"
            classes.mkdir()
            command = [
                javac,
                "-proc:none",
                "-encoding",
                "UTF-8",
                "-cp",
                junit,
                "-d",
                str(classes),
                str(solution_path),
                str(test_path),
            ]
            compile_result = _run(command, str(temp_root), timeout=timeout_value, sandbox=sandbox)
            if compile_result["status"] != "passed":
                compile_result.update(
                    {
                        "language": language,
                        "framework": framework,
                        "stage": "compile",
                        "workdir": str(temp_root) if keep_temp else "",
                    }
                )
                return compile_result
            command = [
                java,
                "-jar",
                junit,
                "--class-path",
                str(classes),
                "--scan-class-path",
                "--disable-banner",
            ]
            result = _run(command, str(temp_root), timeout=timeout_value, sandbox=sandbox)
            result.update(
                {
                    "language": language,
                    "framework": framework,
                    "stage": "run",
                    "workdir": str(temp_root) if keep_temp else "",
                }
            )
            return result
        else:  # cpp
            binary = gpp_path()
            if not binary:
                return _skipped(
                    language,
                    framework,
                    "g++ 未安装。",
                    "none",
                )
            includes_cpp = _includes_solution(test_code, "solution.cpp")
            includes_header = _includes_solution(test_code, "solution.h")
            if includes_header:
                (temp_root / "solution.h").write_text(solution, encoding="utf-8")
            else:
                (temp_root / "solution.cpp").write_text(solution, encoding="utf-8")
            (temp_root / "test_generated.cpp").write_text(test_code, encoding="utf-8")
            binary_path = temp_root / "test_bin"
            compile_command = [binary, "-std=c++17", "-O0", "test_generated.cpp", "-o", str(binary_path)]
            if not includes_cpp and not includes_header:
                compile_command.append("solution.cpp")
            compile_result = _run(
                compile_command,
                str(temp_root),
                timeout=timeout_value,
                sandbox=sandbox,
            )
            if compile_result["status"] != "passed":
                compile_result.update(
                    {
                        "language": language,
                        "framework": framework,
                        "stage": "compile",
                        "workdir": str(temp_root) if keep_temp else "",
                    }
                )
                return compile_result
            result = _run(
                [str(binary_path)],
                str(temp_root),
                timeout=timeout_value,
                sandbox=sandbox,
            )
            result.update(
                {
                    "language": language,
                    "framework": framework,
                    "stage": "run",
                    "workdir": str(temp_root) if keep_temp else "",
                }
            )
            return result

        result = _run(command, str(temp_root), timeout=timeout_value, sandbox=sandbox)
        result.update(
            {
                "language": language,
                "framework": framework,
                "stage": "run",
                "workdir": str(temp_root) if keep_temp else "",
            }
        )
        return result
    finally:
        if not keep_temp:
            shutil.rmtree(temp_root, ignore_errors=True)
