#!/usr/bin/env python3
"""Collect file features and optional Keryx workspace results for the corpus."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import file_identity  # noqa: E402
from app.workspace_analysis import analyze_workspace  # noqa: E402


def _tool_probe(path: Path) -> dict:
    suffix = path.suffix.lower()
    command: list[str] | None = None
    if suffix in {".js", ".mjs", ".cjs"}:
        command = ["node", "--check", str(path)]
    elif suffix == ".py":
        command = [sys.executable, "-m", "py_compile", str(path)]
    elif suffix in {".cpp", ".cc", ".cxx"}:
        command = ["g++", "-fsyntax-only", "-std=c++17", str(path)]
    if command is None:
        return {"tool": None, "ok": None, "detail": "no configured tool probe"}
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=30)
    except Exception as exc:
        return {"tool": command[0], "ok": None, "detail": f"{type(exc).__name__}: {exc}"}
    detail = (completed.stderr or completed.stdout or "").strip()
    return {
        "tool": command[0],
        "ok": completed.returncode == 0,
        "returncode": completed.returncode,
        "detail": detail[:800],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default=str(HERE / "manifest.json"))
    parser.add_argument("--cases-dir", default=str(HERE / "cases"))
    parser.add_argument("--output", default=str(HERE / "collected" / "features.jsonl"))
    parser.add_argument("--summary", default=str(HERE / "collected" / "summary.json"))
    parser.add_argument("--with-keryx", action="store_true")
    parser.add_argument("--with-tools", action="store_true")
    args = parser.parse_args()

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    cases_dir = Path(args.cases_dir)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    summary = {"cases": len(manifest["cases"]), "detected_mismatches": 0, "keryx_cases": 0, "tool_cases": 0}
    rows = []
    for case in manifest["cases"]:
        case_dir = cases_dir / case["id"]
        broken_files = []
        for rel in case["broken_files"]:
            path = case_dir / rel
            text = path.read_text(encoding="utf-8")
            identity = file_identity.detect_mismatch(rel, text)
            item = {
                "path": rel,
                "identity": identity,
                "probes": identity["probes"],
            }
            if args.with_tools:
                item["tool_probe"] = _tool_probe(path)
                summary["tool_cases"] += 1
            broken_files.append(item)
            if identity["mismatch"]:
                summary["detected_mismatches"] += 1
        workspace = None
        if args.with_keryx:
            files = [
                {"path": rel, "content": (case_dir / rel).read_text(encoding="utf-8"), "language": "auto"}
                for rel in case["broken_files"]
            ]
            result = analyze_workspace(files)
            workspace = {
                "issues": [
                    {
                        "rule_id": item.get("rule_id"),
                        "severity": item.get("severity"),
                        "file": item.get("file"),
                        "line": item.get("line"),
                        "title": item.get("title"),
                    }
                    for item in result.get("issues", [])
                ],
                "file_count": len(result.get("files", [])),
            }
            summary["keryx_cases"] += 1
        rows.append(
            {
                "id": case["id"],
                "title": case["title"],
                "category": case["category"],
                "difficulty": case["difficulty"],
                "language": case["language"],
                "vscode_language_id": case["vscode_language_id"],
                "expected_language": case["expected_language"],
                "expected_root_cause": case["expected_root_cause"],
                "should_flag": case["should_flag"],
                "fix": case["fix"],
                "split": case.get("split", ""),
                "base_case": case.get("base_case", ""),
                "variant": case.get("variant", 0),
                "generated": bool(case.get("generated", False)),
                "broken_files": broken_files,
                "workspace": workspace,
            }
        )
    with output.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    Path(args.summary).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
