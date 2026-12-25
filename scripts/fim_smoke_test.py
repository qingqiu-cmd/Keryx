#!/usr/bin/env python3
"""Live end-to-end FIM smoke test.

Requires the backend and a reachable Ollama model (default qwen2.5-coder:3b).
It indexes a tiny two-file project, asks for a completion, and asserts that the
helper definition was retrieved and the completion used FIM mode.
"""
from __future__ import annotations

import os
import sys

import httpx

BACKEND = os.environ.get("KERYX_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
ROOT = "fim-smoke"


def main() -> int:
    files = [
        {"path": "helpers.py", "content": "def normalize(value):\n    return value.strip().lower()\n"},
        {"path": "main.py", "content": "from helpers import normalize\n\ndef run(value):\n    return \n"},
    ]
    with httpx.Client(timeout=120) as client:
        health = client.get(f"{BACKEND}/api/health").json()["data"]
        print("health", health.get("version"), health.get("fim"))
        index = client.post(
            f"{BACKEND}/api/index",
            json={"root": ROOT, "files": files, "replace": True},
        )
        index.raise_for_status()
        print("index", index.json()["data"])
        response = client.post(
            f"{BACKEND}/api/completion",
            json={
                "prefix": "from helpers import normalize\n\ndef run(value):\n    return ",
                "suffix": "\n",
                "language": "python",
                "file_path": "main.py",
                "root": ROOT,
            },
        )
        response.raise_for_status()
        payload = response.json()
        data = payload["data"]
        print("mode", data.get("mode"))
        print("completion", repr(data.get("completion")))
        print("context", [(item["path"], item["symbol"]) for item in data.get("context_used", [])])
        print("elapsed_ms", payload["meta"].get("elapsed_ms"))
        print("warnings", payload["meta"].get("warnings"))
        symbols = {item["symbol"] for item in data.get("context_used", [])}
        ok = (
            data.get("mode") == "fim"
            and "normalize" in symbols
            and bool(str(data.get("completion") or "").strip())
        )
        print("PASS" if ok else "FAIL")
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
