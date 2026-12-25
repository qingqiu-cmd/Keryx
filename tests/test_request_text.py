from __future__ import annotations

import pytest

from app.schemas import (
    CompletionRequest,
    DiagnoseRequest,
    FileIdentityRequest,
    GenerateRequest,
    IndexFile,
    ReviewRequest,
    SymbolInsightRequest,
    TestsRequest as GenerateTestsPayload,
)


RAW_CODE = "\n    value = 1\n\n"


@pytest.mark.parametrize(
    "model,field,value",
    [
        (CompletionRequest(prefix=RAW_CODE), "prefix", RAW_CODE),
        (CompletionRequest(suffix="\n}\n"), "suffix", "\n}\n"),
        (ReviewRequest(code=RAW_CODE), "code", RAW_CODE),
        (GenerateTestsPayload(code=RAW_CODE), "code", RAW_CODE),
        (DiagnoseRequest(error=RAW_CODE, code=RAW_CODE), "error", RAW_CODE),
        (DiagnoseRequest(error=RAW_CODE, code=RAW_CODE), "code", RAW_CODE),
        (GenerateRequest(prompt="x", context=RAW_CODE), "context", RAW_CODE),
        (IndexFile(path="x.py", content=RAW_CODE), "content", RAW_CODE),
        (FileIdentityRequest(path="x.py", content=RAW_CODE), "content", RAW_CODE),
        (SymbolInsightRequest(path="x.py", content=RAW_CODE), "content", RAW_CODE),
    ],
)
def test_source_text_is_not_stripped(model, field: str, value: str) -> None:
    assert getattr(model, field) == value


def test_metadata_is_trimmed_but_never_code_fields() -> None:
    completion = CompletionRequest(
        prefix="  return ",
        suffix="\n}\n",
        language=" python ",
        file_path=" main.py ",
        root=" /tmp/work ",
    )
    assert completion.prefix == "  return "
    assert completion.suffix == "\n}\n"
    assert completion.language == "python"
    assert completion.file_path == "main.py"
    assert completion.root == "/tmp/work"

    generated = GenerateRequest(prompt="  hello  ", language="python")
    assert generated.prompt == "hello"
