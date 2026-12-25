#!/usr/bin/env python3
"""Download the default local BGE-small-zh ONNX embedding model.

The model is optional; retrieval falls back to lexical + structural if it is
missing. The source is the public Qdrant export of BAAI/bge-small-zh-v1.5.
"""

from __future__ import annotations

import argparse
import urllib.request
from pathlib import Path

FILES = ["model_optimized.onnx", "tokenizer.json", "config.json"]
SOURCES = [
    "https://hf-mirror.com/Qdrant/bge-small-zh-v1.5/resolve/main",
    "https://huggingface.co/Qdrant/bge-small-zh-v1.5/resolve/main",
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", default=str(Path.home() / ".cache/keryx/bge-small-zh-v1.5"))
    parser.add_argument("--source", default="")
    args = parser.parse_args()
    destination = Path(args.dest)
    destination.mkdir(parents=True, exist_ok=True)
    sources = [args.source] if args.source else SOURCES
    for filename in FILES:
        target = destination / filename
        if target.is_file() and target.stat().st_size > 0:
            print("exists", target)
            continue
        last_error = None
        for base in sources:
            url = f"{base.rstrip('/')}/{filename}"
            print("downloading", url, "->", target)
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "keryx-embedding-downloader"})
                with urllib.request.urlopen(request, timeout=180) as response:
                    target.write_bytes(response.read())
                last_error = None
                break
            except Exception as exc:
                last_error = exc
        if last_error:
            raise SystemExit(f"failed {filename}: {last_error}")


if __name__ == "__main__":
    main()
