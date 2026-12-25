"""Small subprocess wrapper with timeout and cooperative cancellation."""

from __future__ import annotations

import subprocess
import tempfile
import time
from typing import Any


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=2.0)
    except Exception:
        try:
            process.kill()
            process.wait(timeout=2.0)
        except Exception:
            pass


def run_command(command: list[str], timeout: float, cancel_event=None) -> dict[str, Any]:
    """Run a command and return text output plus timeout/cancel state.

    The child is given temporary files instead of pipes, so a chatty compiler
    cannot deadlock while the parent polls for cancellation or timeout.
    """
    started = time.perf_counter()
    stdout_file = tempfile.TemporaryFile()
    stderr_file = tempfile.TemporaryFile()
    timed_out = False
    cancelled = False
    exit_code = -1
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=stdout_file,
            stderr=stderr_file,
        )
        deadline = started + max(0.1, float(timeout))
        while True:
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                _stop(process)
                break
            if time.monotonic() >= deadline:
                timed_out = True
                _stop(process)
                break
            code = process.poll()
            if code is not None:
                exit_code = int(code)
                break
            time.sleep(0.1)
        if cancelled or timed_out:
            _stop(process)
            exit_code = int(process.returncode) if process.returncode is not None else -1
        else:
            process.wait()
            exit_code = int(process.returncode)
        stdout_file.seek(0)
        stderr_file.seek(0)
        stdout = stdout_file.read().decode("utf-8", errors="replace")
        stderr = stderr_file.read().decode("utf-8", errors="replace")
    finally:
        stdout_file.close()
        stderr_file.close()
    return {
        "exit_code": exit_code,
        "stdout": stdout,
        "stderr": stderr,
        "timed_out": timed_out,
        "cancelled": cancelled,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
    }
