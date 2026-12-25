"""Print what this machine can verify locally.

The application itself needs only Python. Compilers and Node are optional and
only used for the "all examples compile/run" checks.
"""

from __future__ import annotations

import importlib.util
import platform
import shutil
import sys


def main() -> None:
    print(f"Python: {platform.python_version()} ({sys.executable})")
    for module in ("fastapi", "uvicorn", "httpx", "pytest"):
        print(f"  {module}: {'installed' if importlib.util.find_spec(module) else 'missing'}")
    for executable in ("node", "g++", "javac", "java", "gradle", "code"):
        print(f"{executable}: {shutil.which(executable) or 'not found'}")


if __name__ == "__main__":
    main()
