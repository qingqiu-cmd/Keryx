#!/usr/bin/env python3
"""Measure a real Ollama cold start for Keryx FIM.

WARNING: this script intentionally unloads the configured FIM model from
Ollama (keep_alive=0) and then performs one completion.  Run it manually, not
during active use.  It verifies that the backend's FIM timeout is large enough
for a cold 3B CPU load and that completion still returns mode=fim.
"""
from __future__ import annotations

import os
import time

import httpx

BACKEND = os.environ.get("KERYX_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")


def main() -> int:
    with httpx.Client(timeout=180) as client:
        health = client.get(f"{BACKEND}/api/health")
        health.raise_for_status()
        fim = (health.json().get("data") or {}).get("fim") or {}
        base_url = str(fim.get("base_url") or "").rstrip("/")
        model = str(fim.get("model") or "")
        timeout = float(fim.get("timeout") or 12.0)
        print("fim", {"base_url": base_url, "model": model, "server_timeout": timeout})
        if not base_url or not model:
            print("FAIL FIM is not configured")
            return 1

        unload = client.post(
            f"{base_url}/api/generate",
            json={
                "model": model,
                "prompt": " ",
                "raw": True,
                "stream": False,
                "keep_alive": 0,
                "options": {"num_predict": 1, "temperature": 0},
            },
        )
        print("unload", unload.status_code)
        time.sleep(1.5)
        loaded = client.get(f"{base_url}/api/ps").json().get("models", [])
        print("models_loaded_before_request", [item.get("name") for item in loaded])
        if loaded:
            print("WARNING model still loaded; cold-start measurement is not clean")

        client.post(f"{BACKEND}/api/completion/cache/clear")
        started = time.perf_counter()
        response = client.post(
            f"{BACKEND}/api/completion",
            json={
                "prefix": "def cold_add(a: int, b: int) -> int:\n    return ",
                "suffix": "\n",
                "language": "python",
                "file_path": "cold.py",
                "root": "fim-cold-smoke",
            },
        )
        elapsed = time.perf_counter() - started
        response.raise_for_status()
        payload = response.json()
        data = payload["data"]
        completion = str(data.get("completion") or "")
        print("mode", data.get("mode"), "elapsed_s", round(elapsed, 2))
        print("completion", repr(completion))
        print("warnings", payload["meta"].get("warnings"))
        ok = (
            data.get("mode") == "fim"
            and bool(completion.strip())
            and "```" not in completion
            and elapsed <= max(timeout, 15.0)
        )
        print("PASS" if ok else "FAIL")
        return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
