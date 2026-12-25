"""Prototype file identity detector for the build-time fault corpus.

This is deliberately deterministic and does not call a model. It answers the
question: "Does this file's *content* look like the language implied by its
extension and the current VS Code language mode?"
"""

from __future__ import annotations

import ast
import json
import re
from html.parser import HTMLParser
from pathlib import PurePosixPath


EXTENSION_LANGUAGE = {
    ".json": "json",
    ".jsonc": "jsonc",
    ".html": "html",
    ".htm": "html",
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".c": "cpp",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".h": "cpp",
    ".hh": "cpp",
    ".hpp": "cpp",
    ".hxx": "cpp",
    ".v": "verilog",
    ".sv": "verilog",
    ".vh": "verilog",
    ".svh": "verilog",
    ".xdc": "xdc",
    ".md": "markdown",
    ".txt": "text",
}

VSCODE_LANGUAGE = {
    ".json": "json",
    ".jsonc": "jsonc",
    ".html": "html",
    ".htm": "html",
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".c": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".h": "c",
    ".hh": "cpp",
    ".hpp": "cpp",
    ".hxx": "cpp",
    ".v": "verilog",
    ".sv": "systemverilog",
    ".vh": "verilog",
    ".svh": "systemverilog",
    ".xdc": "tcl",
    ".md": "markdown",
    ".txt": "plaintext",
}

CONTENT_TO_VSCODE = {
    "json": "json",
    "jsonc": "jsonc",
    "html": "html",
    "python": "python",
    "javascript": "javascript",
    "typescript": "typescript",
    "java": "java",
    "cpp": "cpp",
    "verilog": "verilog",
    "xdc": "tcl",
    "markdown": "markdown",
    "text": "plaintext",
}

LANGUAGE_ID_ALIASES = {
    "javascriptreact": "javascript",
    "typescriptreact": "typescript",
    "systemverilog": "verilog",
    "verilog-systemverilog": "verilog",
    "c": "cpp",
    "c++": "cpp",
    "plaintext": "text",
}

LANGUAGE_EXTENSION = {
    "json": ".json",
    "jsonc": ".jsonc",
    "html": ".html",
    "python": ".py",
    "javascript": ".js",
    "typescript": ".ts",
    "java": ".java",
    "cpp": ".cpp",
    "verilog": ".v",
    "xdc": ".xdc",
    "markdown": ".md",
    "text": ".txt",
}


class _TagParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        self.tags.append(tag.lower())


def _json_probe(text: str) -> bool:
    try:
        json.loads(text)
        return True
    except Exception:
        return False


def _jsonc_probe(text: str) -> bool:
    stripped = re.sub(r"^\s*(?://[^\n]*\n|/\*.*?\*/\s*)+", "", text, flags=re.S)
    return bool(
        stripped.lstrip().startswith(("{", "["))
        and re.search(r"//|/\*", text)
        and not _json_probe(text)
    )


def _html_probe(text: str) -> bool:
    lowered = text.lstrip().lower()
    if lowered.startswith(("<!doctype", "<html", "<head", "<body")):
        return True
    parser = _TagParser()
    try:
        parser.feed(text)
    except Exception:
        return False
    return any(tag in {"html", "head", "body", "script", "style"} for tag in parser.tags)


def _python_probe(text: str) -> bool:
    try:
        ast.parse(text)
        return True
    except Exception:
        return False


def _javascript_probe(text: str) -> bool:
    return bool(
        re.search(r"\b(const|let|function)\b|=>|console\.log|\b(import|export)\b.*\bfrom\b|\bexport\s+(default|const|let|function|class)\b", text)
    )


def _typescript_probe(text: str) -> bool:
    return bool(
        _javascript_probe(text)
        or re.search(
            r"\b(interface|type|enum|namespace)\s+\w+|\b(public|private|protected|readonly)\s+\w+|"
            r":\s*(string|number|boolean|void|any|unknown|never|object)\b",
            text,
        )
    )


def _java_probe(text: str) -> bool:
    return bool(re.search(r"\b(public\s+class|class)\s+\w+", text))


def _verilog_probe(text: str) -> bool:
    return bool(
        re.search(r"\b(module|endmodule)\b|always_ff|always_comb|always\s*@", text)
    )


_XDC_COMMAND_LINE = re.compile(
    r"^\s*(?:set_property|set_false_path|create_clock|create_generated_clock|"
    r"set_max_delay|set_min_delay|set_input_delay|set_output_delay|"
    r"set_clock_groups|set_multicycle_path|set_clock_uncertainty|set_clock_latency|"
    r"set_disable_timing|set_case_analysis|set_dont_touch|set_ideal_network|"
    r"set_load|set_driving_cell|set_fanout_load|set_max_fanout|"
    r"set_max_transition|set_max_capacitance|set_slew)\b"
)


def _xdc_probe(text: str) -> bool:
    # XDC is a constraint file: its commands should start real lines, not just
    # appear inside a Python string, a comment, or a Markdown code example.
    lines = [
        line
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not lines:
        return False
    hits = sum(1 for line in lines if _XDC_COMMAND_LINE.match(line))
    return hits > 0 and hits >= max(1, len(lines) / 2)


def _cpp_probe(text: str) -> bool:
    return bool(
        re.search(r"^\s*#include\s*[<\"]|std::|virtual\s+~?\w*|\bstruct\s+\w+", text, re.M)
    )


def probe(text: str, extension: str = "") -> dict:
    text = text or ""
    extension = extension.lower()
    return {
        "json": _json_probe(text),
        "jsonc": _jsonc_probe(text),
        "html": _html_probe(text),
        "python": _python_probe(text),
        "javascript": _javascript_probe(text),
        "verilog": _verilog_probe(text),
        "xdc": _xdc_probe(text),
        "cpp": _cpp_probe(text),
        "bom": text.startswith("\ufeff"),
        "first_line": text.splitlines()[0][:160] if text.strip() else "",
        "extension": extension,
        "byte_length": len(text.encode("utf-8")),
    }


_DETECTION_CONFIDENCE = {
    "json": 0.99,
    "jsonc": 0.95,
    "html": 0.98,
    "python": 0.9,
    "javascript": 0.85,
    "typescript": 0.85,
    "java": 0.75,
    "cpp": 0.75,
    "verilog": 0.95,
    "xdc": 0.95,
    "markdown": 0.99,
}


def _content_matches_language(language: str, text: str, checks: dict) -> bool:
    if language == "typescript":
        return _typescript_probe(text)
    if language == "java":
        return _java_probe(text)
    return bool(checks.get(language))


def detect_content_language(text: str, extension: str = "") -> tuple[str | None, float, dict]:
    checks = probe(text, extension)
    expected = EXTENSION_LANGUAGE.get(extension.lower())

    # Markdown and plain text are container formats: a README may legitimately
    # quote Python, XDC, Verilog, HTML, and other languages, and a .txt file may
    # contain generated metadata or notes. Treat code-like snippets there as
    # documentation content, never as evidence that the file's extension is
    # wrong. (Markdown code fences are explicit examples; plain text has no
    # language service that could derive syntax errors from them.)
    if expected in {"markdown", "text"}:
        return expected, 0.99, checks

    # Trust the declared language first when the content actually fits it.
    # Keyword probes for other languages often fire on strings and comments;
    # e.g. a Python file that contains "set_property" or "module" is still a
    # valid Python file and must not be reported as XDC or Verilog.
    if expected and _content_matches_language(expected, text, checks):
        return expected, _DETECTION_CONFIDENCE.get(expected, 0.85), checks

    if checks["json"]:
        return "json", 0.99, checks
    if checks["jsonc"]:
        return "jsonc", 0.95, checks
    if checks["html"]:
        return "html", 0.98, checks
    if checks["xdc"]:
        return "xdc", 0.95, checks
    if checks["verilog"]:
        return "verilog", 0.95, checks
    if checks["python"]:
        return "python", 0.9, checks
    if checks["cpp"]:
        return "cpp", 0.75, checks
    if checks["javascript"]:
        return "javascript", 0.85, checks
    if _java_probe(text):
        return "java", 0.75, checks
    if re.search(r"^#\s+", text, re.M):
        return "markdown", 0.7, checks
    return None, 0.0, checks


def extension_language(path: str) -> str | None:
    suffix = PurePosixPath(path).suffix.lower()
    return EXTENSION_LANGUAGE.get(suffix)


def vscode_language(path: str) -> str | None:
    suffix = PurePosixPath(path).suffix.lower()
    return VSCODE_LANGUAGE.get(suffix)


def detect_mismatch(path: str, text: str) -> dict:
    expected = extension_language(path)
    detected, confidence, checks = detect_content_language(text, PurePosixPath(path).suffix.lower())
    mismatch = bool(
        expected
        and detected
        and expected != detected
        and not (expected == "cpp" and detected == "cpp")
    )
    return {
        "path": path,
        "extension": PurePosixPath(path).suffix.lower(),
        "extension_language": expected,
        "vscode_language": vscode_language(path),
        "detected_language": detected,
        "confidence": confidence,
        "mismatch": mismatch,
        "suggested_extension": LANGUAGE_EXTENSION.get(detected or "", ""),
        "probes": checks,
    }


def language_id_matches(detected: str | None, language_id: str) -> bool:
    """Does the editor's current language mode already match the content?"""
    if not detected:
        return True
    normalized = (language_id or "").strip().lower()
    normalized = LANGUAGE_ID_ALIASES.get(normalized, normalized)
    expected = CONTENT_TO_VSCODE.get(detected, detected)
    expected = LANGUAGE_ID_ALIASES.get(expected, expected)
    return normalized == expected


def evaluate(path: str, text: str, language_id: str = "") -> dict:
    """Extension API view: include the editor's current language mode."""
    result = detect_mismatch(path, text)
    result["language_id"] = language_id
    result["suggested_language_id"] = CONTENT_TO_VSCODE.get(
        result.get("detected_language") or "", ""
    )
    result["language_id_matches"] = language_id_matches(
        result.get("detected_language"), language_id
    )
    return result
