"""Request-scoped UI language.

The UI language controls the language of human-facing model output.  It is
separate from the programming language of the code being handled.
"""

from contextvars import ContextVar

ui_language: ContextVar[str] = ContextVar("keryx_ui_language", default="zh")


def current_ui_language() -> str:
    return "en" if ui_language.get() == "en" else "zh"
