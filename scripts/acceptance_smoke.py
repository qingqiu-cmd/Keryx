#!/usr/bin/env python3
"""End-to-end acceptance smoke for the IDE-style Keryx stack.

Requires a running backend, a reachable FIM model and the configured
instruction model. It checks completion, review, generated tests (executed),
docs, chat generation, diagnosis, and Keep Rate feedback.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx

BACKEND = os.environ.get("KERYX_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
ROOT = "acceptance-smoke"


def require(condition: bool, name: str) -> bool:
    print(("PASS" if condition else "FAIL"), name)
    return condition


def main() -> int:
    failures = 0
    with httpx.Client(timeout=180) as client:
        health = client.get(f"{BACKEND}/api/health")
        health.raise_for_status()
        hdata = health.json()["data"]
        print("health", hdata.get("version"), "fim", (hdata.get("fim") or {}).get("available"))
        failures += not require(bool(hdata.get("fim", {}).get("model")), "FIM configured")

        files = [
            {"path": "helpers.py", "content": "def normalize(value):\n    return value.strip().lower()\n"},
            {"path": "main.py", "content": "from helpers import normalize\n\ndef run(value):\n    return \n"},
        ]
        index = client.post(f"{BACKEND}/api/index", json={"root": ROOT, "files": files, "replace": True})
        index.raise_for_status()
        print("index", index.json()["data"])

        completion_body = {
            "prefix": "from helpers import normalize\n\ndef run(value):\n    return ",
            "suffix": "\n",
            "language": "python",
            "file_path": "main.py",
            "root": ROOT,
        }
        completion = client.post(f"{BACKEND}/api/completion", json=completion_body)
        completion.raise_for_status()
        cdata = completion.json()["data"]
        symbols = {item["symbol"] for item in cdata.get("context_used", [])}
        print("completion", cdata.get("mode"), repr(cdata.get("completion")), symbols)
        failures += not require(
            cdata.get("mode") == "fim" and "normalize" in symbols,
            "FIM completion with project context",
        )

        review_code = "import os\n\ndef average(values):\n    total = 0\n    for value in values:\n        total += value\n    return total / len(values)\n"
        review = client.post(
            f"{BACKEND}/api/review",
            json={"code": review_code, "language": "python", "root": ROOT, "file_path": "main.py"},
        )
        review.raise_for_status()
        review_data = review.json()["data"]
        review_meta = review.json()["meta"]
        sources = {issue.get("source") for issue in review_data.get("issues", [])}
        print(
            "review sources",
            sources,
            "issues",
            len(review_data.get("issues", [])),
            "meta",
            {"provider": review_meta.get("provider"), "fallback": review_meta.get("fallback")},
        )
        failures += not require("ruff" in sources, "review includes deterministic ruff result")
        # Semantic issue count is model-dependent. The product guarantee is that
        # the LLM review path was actually used (not a fake static-only result).
        failures += not require(
            review_meta.get("provider") == "llm" and review_meta.get("fallback") is False,
            "review used LLM semantic path (issue count may vary)",
        )

        add_code = (
            "def add(a: int, b: int) -> int:\n"
            "    if not isinstance(a, int) or not isinstance(b, int):\n"
            "        raise TypeError('integers only')\n"
            "    return a + b\n"
        )
        tests = client.post(
            f"{BACKEND}/api/tests",
            json={"code": add_code, "language": "python", "requirement": "覆盖正常与负数输入", "root": ROOT, "file_path": "main.py"},
        )
        tests.raise_for_status()
        test_data = tests.json()["data"]
        test_code = test_data.get("test_code") or ""
        print("tests", test_data.get("framework"), test_data.get("how_to_run"))
        with tempfile.TemporaryDirectory() as tmp:
            # The model's how_to_run may ask for a concrete module name. Follow
            # the import it actually generated; fall back to main.py.
            from_match = re.search(r"from\s+([A-Za-z_][\w.]*)\s+import", test_code)
            direct_match = re.search(r"^\s*import\s+([A-Za-z_][\w.]*)", test_code, re.M)
            module = (from_match or direct_match).group(1) if (from_match or direct_match) else "main"
            module_path = Path(tmp) / (module.replace(".", "/") + ".py")
            module_path.parent.mkdir(parents=True, exist_ok=True)
            module_path.write_text(add_code, encoding="utf-8")
            (Path(tmp) / "test_add.py").write_text(test_code, encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "test_add.py"],
                cwd=tmp,
                text=True,
                capture_output=True,
                timeout=90,
            )
            print(run.stdout[-1200:].strip())
            failures += not require(run.returncode == 0, "generated pytest file executes and passes")

        typed_code = (
            "def multiply(a: int, b: int) -> int:\n"
            "    return a * b\n"
        )
        typed_tests = client.post(
            f"{BACKEND}/api/tests",
            json={
                "code": typed_code,
                "language": "python",
                "requirement": "覆盖正常、零值和负数；只测试实际实现的行为，不要为类型注解添加异常断言",
                "root": ROOT,
                "file_path": "multiply.py",
            },
        )
        typed_tests.raise_for_status()
        typed_data = typed_tests.json()["data"]
        typed_test_code = typed_data.get("test_code") or ""
        print("typed tests", typed_data.get("framework"), typed_data.get("notes", "")[:220])
        with tempfile.TemporaryDirectory() as tmp:
            from_match = re.search(r"from\s+([A-Za-z_][\w.]*)\s+import", typed_test_code)
            direct_match = re.search(
                r"^\s*import\s+([A-Za-z_][\w.]*)", typed_test_code, re.M
            )
            module = (
                (from_match or direct_match).group(1)
                if (from_match or direct_match)
                else "multiply"
            )
            module_path = Path(tmp) / (module.replace(".", "/") + ".py")
            module_path.parent.mkdir(parents=True, exist_ok=True)
            module_path.write_text(typed_code, encoding="utf-8")
            (Path(tmp) / "test_typed.py").write_text(typed_test_code, encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "test_typed.py"],
                cwd=tmp,
                text=True,
                capture_output=True,
                timeout=90,
            )
            print(run.stdout[-1200:].strip())
            failures += not require(
                run.returncode == 0,
                "typed generated pytest executes and passes without invented type checks",
            )

        docs = client.post(
            f"{BACKEND}/api/docs",
            json={"code": add_code, "language": "python", "root": ROOT},
        )
        docs.raise_for_status()
        doc_markdown = docs.json()["data"].get("doc_markdown") or ""
        failures += not require("add" in doc_markdown and "参数" in doc_markdown, "API docs include params")

        generated = client.post(
            f"{BACKEND}/api/generate",
            json={"prompt": "用 Python 实现二分查找，处理空数组并说明复杂度", "language": "python", "root": ROOT},
        )
        generated.raise_for_status()
        gdata = generated.json()["data"]
        failures += not require(bool((gdata.get("code") or "").strip()), "chat/natural-language generation")

        diagnose = client.post(
            f"{BACKEND}/api/diagnose",
            json={"error": "NameError: name 'foo' is not defined", "code": "", "language": "python", "root": ROOT},
        )
        diagnose.raise_for_status()
        ddata = diagnose.json()["data"]
        failures += not require(bool(ddata.get("fixes")), "error diagnosis returns fixes")

        before = client.get(f"{BACKEND}/api/completion/stats").json()["data"]
        accepted = client.post(
            f"{BACKEND}/api/completion/feedback",
            json={"accepted": True, "mode": cdata.get("mode"), "model": cdata.get("model")},
        )
        accepted.raise_for_status()
        after = accepted.json()["data"]
        print("keep_rate", after)
        failures += not require(after["accepted"] > before["accepted"], "Keep Rate feedback recorded")

    print("ACCEPTANCE PASS" if failures == 0 else f"ACCEPTANCE FAILED ({failures})")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
