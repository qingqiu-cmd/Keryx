"""Locate source files named in an error/traceback and collect context.

This is deliberately deterministic: it never calls a model.  The UI can show
which files a traceback points at before running a diagnosis, and can give
that context to the diagnostic model.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from .ui_language import current_ui_language

MAX_FRAMES = 24
MAX_FILES = 8
MAX_FILE_BYTES = 300_000
MAX_FILE_CHARS = 6_000
MAX_TOTAL_CHARS = 18_000
CODE_SUFFIXES = {
    ".py",
    ".pyi",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".java",
    ".kt",
    ".kts",
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hh",
    ".hpp",
    ".v",
    ".sv",
    ".vhd",
    ".vhdl",
}

_PY_FRAME = re.compile(r'File "([^"]+)", line (\d+)(?:, in ([^\n]+))?')
_JAVA_FRAME = re.compile(
    r"at\s+[\w.$]+(?:\.(?P<function>[\w$<>]+))?\((?P<path>[^()\n]+\.(?:java|kt|kts)):(?P<line>\d+)\)"
)
_NODE_FRAME = re.compile(
    r"at\s+(?:[^\n(]*\()?(?P<path>[^\s():]+):(?P<line>\d+)(?::\d+)?\)?"
)
_WINDOWS_PATH = re.compile(r"^([A-Za-z]):[\\/](.*)$")


def _normalize_root(root: str) -> Path:
    raw = (root or "").strip()
    if not raw:
        return Path.cwd().resolve()
    match = _WINDOWS_PATH.match(raw)
    if match:
        return (Path("/mnt") / match.group(1).lower() / match.group(2).replace("\\", "/")).resolve()
    return Path(raw).expanduser().resolve()


def _resolve_file(raw: str, root: Path) -> Path | None:
    text = (raw or "").strip().strip('"').strip("'")
    if not text or text.startswith("<") or text == "..." or text.endswith("?"):
        return None
    match = _WINDOWS_PATH.match(text)
    if match:
        candidate = Path("/mnt") / match.group(1).lower() / match.group(2).replace("\\", "/")
    else:
        candidate = Path(text).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        resolved = candidate.resolve()
    except OSError:
        return None
    try:
        resolved.relative_to(root)
    except ValueError:
        # The traceback can mention site-packages, stdlib or another project.
        # It is still useful to report the path; only reading is limited.
        pass
    return resolved


def _as_display_path(path: Path, windows_style: bool) -> str:
    parts = path.parts
    if windows_style and len(parts) >= 3 and parts[0] == "/" and parts[1] == "mnt":
        drive = parts[2].upper()
        return f"{drive}:\\" + "\\".join(parts[3:])
    return str(path)


def _is_test_file(path: Path) -> bool:
    name = path.name.lower()
    if name.startswith("test_") or name.endswith("_test.py") or name.endswith("test.java"):
        return True
    parts = {part.lower() for part in path.parts}
    return "tests" in parts or "test" in parts


def _within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _read_source(path: Path) -> str:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return ""
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if len(text) <= MAX_FILE_CHARS:
        return text
    lines = text.splitlines()
    if len(lines) <= 120:
        return text[:MAX_FILE_CHARS]
    # Prefer the beginning (imports) plus a generous tail; this is a fallback
    # for large files whose precise line is handled by the caller.
    return "\n".join(lines[:80]) + "\n...\n" + "\n".join(lines[-30:])


def _excerpt_around(path: Path, line: int) -> str:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return ""
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    start = max(0, line - 45)
    end = min(len(lines), line + 45)
    return "\n".join(lines[start:end])


def _project_root(path: Path, root: Path) -> Path:
    # tests/test_x.py needs its parent's parent as the import root.
    parts = list(path.parts)
    lowered = [part.lower() for part in parts]
    if "tests" in lowered:
        index = lowered.index("tests")
        if index > 0:
            return Path(*parts[:index])
    # A source file in pkg/mod.py: walk up while __init__.py exists.
    parent = path.parent
    package = parent
    while (package / "__init__.py").exists():
        package = package.parent
    if package != parent or (parent / "__init__.py").exists():
        return package
    return root


def _imported_project_files(test_file: Path, root: Path) -> list[tuple[Path, str]]:
    try:
        tree = ast.parse(test_file.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError):
        return []
    project = _project_root(test_file, root)
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    found: list[tuple[Path, str]] = []
    seen: set[Path] = set()
    for module in modules:
        relative = Path(*module.split("."))
        candidates = [
            project / relative.with_suffix(".py"),
            project / relative / "__init__.py",
            root / relative.with_suffix(".py"),
        ]
        for candidate in candidates:
            try:
                resolved = candidate.resolve()
            except OSError:
                continue
            if resolved in seen or not resolved.is_file():
                continue
            if not _within(resolved, root):
                continue
            seen.add(resolved)
            found.append((resolved, "测试文件导入的模块"))
            break
    return found


def _frames(error: str) -> list[tuple[str, int, str]]:
    frames: list[tuple[str, int, str]] = []
    seen: set[tuple[str, int, str]] = set()

    def add(path: str, line: int, function: str) -> None:
        key = (path, line, function)
        if key in seen:
            return
        seen.add(key)
        frames.append((path, line, function))

    for match in _PY_FRAME.finditer(error or ""):
        add(match.group(1), int(match.group(2)), (match.group(3) or "").strip())
    for match in _JAVA_FRAME.finditer(error or ""):
        add(match.group("path"), int(match.group("line")), match.group("function") or "")
    for match in _NODE_FRAME.finditer(error or ""):
        path = match.group("path")
        if path.startswith("node:") or path in {"http:", "https:"}:
            continue
        if ".js" in path or ".ts" in path or "/" in path or "\\" in path:
            add(path, int(match.group("line")), "")
    return frames[:MAX_FRAMES]


def locate_error(error: str, root: str = "") -> dict:
    """Return unique source files, frame lines and optional code context."""

    base = _normalize_root(root)
    raw_frames = _frames(error)
    windows_style = any(_WINDOWS_PATH.match(raw) for raw, _, _ in raw_frames)
    files: dict[Path, dict] = {}
    for raw_path, line, function in raw_frames:
        path = _resolve_file(raw_path, base)
        if path is None:
            continue
        if path.suffix.lower() not in CODE_SUFFIXES:
            continue
        entry = files.get(path)
        if entry is None:
            entry = {
                "path": str(path),
                "display_path": raw_path,
                "is_test": _is_test_file(path),
                "lines": [],
                "functions": [],
                "reason": "报错位置",
                "exists": path.is_file(),
                "readable": _within(path, base),
                "code": "",
            }
            files[path] = entry
        if line not in entry["lines"]:
            entry["lines"].append(line)
        if function and function not in entry["functions"]:
            entry["functions"].append(function)

    # For assertion failures the final frame is usually the test itself.  Add
    # the project modules it imports so the beginner can see the implementation
    # that the test is exercising.
    related: dict[Path, dict] = {}
    for path, entry in list(files.items()):
        if not entry["is_test"] or not entry["exists"] or not entry["readable"]:
            continue
        for imported, reason in _imported_project_files(path, base):
            if imported in files or imported in related:
                continue
            related[imported] = {
                "path": str(imported),
                "display_path": _as_display_path(imported, windows_style),
                "is_test": _is_test_file(imported),
                "lines": [],
                "functions": [],
                "reason": reason,
                "exists": True,
                "readable": True,
                "code": "",
            }

    all_files = {**files, **related}
    ordered = sorted(
        all_files.values(),
        key=lambda item: (
            0 if not item["is_test"] else 1,
            0 if item["reason"] == "报错位置" else 1,
            item["display_path"],
        ),
    )[:MAX_FILES]

    combined_parts: list[str] = []
    total = 0
    for entry in ordered:
        path = Path(entry["path"])
        code = ""
        if entry["exists"] and entry["readable"]:
            # Small files get the whole file; larger files get a window around
            # the first reported line.  Test files are usually small and their
            # imports are important.
            if path.stat().st_size <= MAX_FILE_CHARS:
                code = _read_source(path)
            elif entry["lines"]:
                code = _excerpt_around(path, entry["lines"][0])
            else:
                code = _read_source(path)
        entry["code"] = code
        if code:
            header = f"# --- {entry['display_path']}"
            if entry["lines"]:
                header += f" (line {entry['lines'][0]})"
            header += " ---"
            chunk = f"{header}\n{code}"
            if total + len(chunk) <= MAX_TOTAL_CHARS:
                combined_parts.append(chunk)
                total += len(chunk)

    if current_ui_language() == "en":
        message = "No source files could be located from the error text."
        if ordered:
            message = (
                f"Located {len(ordered)} file(s) from the error; "
                "for test failures, the implementation modules imported by test files are also listed."
            )
    else:
        message = "未在报错文本中找到可定位的源码文件。"
        if ordered:
            message = (
                f"根据报错定位到 {len(ordered)} 个文件；"
                "测试失败时，测试文件导入的实现模块也会列出。"
            )
    return {
        "files": ordered,
        "combined_code": "\n\n".join(combined_parts),
        "message": message,
    }
