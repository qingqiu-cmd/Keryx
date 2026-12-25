from app.utils import extract_json_object


def test_extract_json_object_keeps_markdown_code_fences_inside_json_string():
    response = '{"title":"API","doc_markdown":"```python\\nprint(1)\\n```","api_count":1}'
    payload = extract_json_object(response)
    assert payload["title"] == "API"
    assert "```python" in payload["doc_markdown"]


def test_extract_json_object_handles_outer_json_fence_with_inner_python_fence():
    response = '```json\n{"title":"API","doc_markdown":"```python\\nprint(1)\\n```"}\n```'
    payload = extract_json_object(response)
    assert payload["doc_markdown"].startswith("```python")


def test_extract_json_object_handles_preamble():
    response = '以下是结果：\n{"title":"API","doc_markdown":"body"}'
    assert extract_json_object(response)["title"] == "API"
