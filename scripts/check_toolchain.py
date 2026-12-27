"""Print what this machine can verify locally.

The application itself needs only Python. Compilers and Node are optional and
only used for the "all examples compile/run" checks.
"""

from __future__ import annotations

import importlib.util
import platform
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> None:
    print(f"Python: {platform.python_version()} ({sys.executable})")
    for module in ("fastapi", "uvicorn", "httpx", "pytest", "mypy"):
        print(f"  {module}: {'installed' if importlib.util.find_spec(module) else 'missing'}")
    for executable in ("node", "tsc", "g++", "gradle", "code"):
        print(f"{executable}: {shutil.which(executable) or 'not found'}")
    try:
        from app.static_tools import tool_status

        status = tool_status()
        for name in ("ruff", "node", "tsc", "gpp", "javac", "java", "mypy"):
            print(f"static_tools.{name}: {status.get(name)}")
    except Exception as exc:  # noqa: BLE001 - diagnostic helper
        print(f"static_tools status: unavailable ({exc})")
    try:
        from app.local_tests import local_tool_status

        status = local_tool_status()
        for name in ("python", "pytest", "node", "jest", "javac", "java", "junit", "gpp"):
            print(f"local_tests.{name}: {status.get(name)}")
    except Exception as exc:  # noqa: BLE001 - diagnostic helper
        print(f"local_tests status: unavailable ({exc})")


if __name__ == "__main__":
    main()
