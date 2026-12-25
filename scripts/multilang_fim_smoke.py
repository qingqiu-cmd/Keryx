#!/usr/bin/env python3
"""Live multi-language FIM smoke test (JavaScript, Java, C++)."""
from __future__ import annotations

import os
import sys

import httpx

BACKEND = os.environ.get("KERYX_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
CASES = [
    {
        "name": "javascript",
        "root": "fim-js-smoke",
        "files": [
            {"path": "helpers.js", "content": "export function normalize(value) { return value.trim().toLowerCase(); }\n"},
            {"path": "main.js", "content": "import { normalize } from './helpers';\n\nexport function run(value) {\n  return \n}\n"},
        ],
        "prefix": "import { normalize } from './helpers';\n\nexport function run(value) {\n  return ",
        "suffix": "\n}\n",
        "file_path": "main.js",
        "language": "javascript",
        "symbol": "normalize",
    },
    {
        "name": "java",
        "root": "fim-java-smoke",
        "files": [
            {"path": "Helper.java", "content": "public class Helper { public static int add(int a, int b) { return a + b; } }\n"},
            {"path": "Main.java", "content": "public class Main {\n    public int run(int a, int b) {\n        // Delegate to Helper.add.\n        return \n    }\n}\n"},
        ],
        "prefix": "public class Main {\n    public int run(int a, int b) {\n        // Delegate to Helper.add.\n        return ",
        "suffix": ";\n    }\n}\n",
        "file_path": "Main.java",
        "language": "java",
        "symbol": "add",
    },
    {
        "name": "cpp",
        "root": "fim-cpp-smoke",
        "files": [
            {"path": "math.hpp", "content": "#pragma once\ninline int square(int x) { return x * x; }\n"},
            {"path": "main.cpp", "content": '#include "math.hpp"\nint use(int x) {\n    return ;\n}\n'},
        ],
        "prefix": '#include "math.hpp"\nint use(int x) {\n    return ',
        "suffix": ";\n}\n",
        "file_path": "main.cpp",
        "language": "cpp",
        "symbol": "square",
    },
]


def main() -> int:
    failures = 0
    with httpx.Client(timeout=120) as client:
        client.post(f"{BACKEND}/api/completion/cache/clear")
        for case in CASES:
            index = client.post(
                f"{BACKEND}/api/index",
                json={"root": case["root"], "files": case["files"], "replace": True},
            )
            index.raise_for_status()
            response = client.post(
                f"{BACKEND}/api/completion",
                json={
                    "prefix": case["prefix"],
                    "suffix": case["suffix"],
                    "language": case["language"],
                    "file_path": case["file_path"],
                    "root": case["root"],
                },
            )
            response.raise_for_status()
            payload = response.json()
            data = payload["data"]
            symbols = [item["symbol"] for item in data.get("context_used", [])]
            completion = str(data.get("completion") or "")
            ok = (
                data.get("mode") == "fim"
                and case["symbol"] in symbols
                and bool(completion.strip())
                and "```" not in completion
                and len(completion) <= 2000
            )
            failures += 0 if ok else 1
            print(
                case["name"],
                "mode=", data.get("mode"),
                "symbols=", symbols,
                "completion=", repr(completion),
                "elapsed_ms=", payload["meta"].get("elapsed_ms"),
                "PASS" if ok else "FAIL",
            )
    print("ALL PASS" if failures == 0 else f"{failures} FAILED")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
