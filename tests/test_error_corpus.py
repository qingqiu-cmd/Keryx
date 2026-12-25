from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "tests" / "error_corpus"


def _load_identity():
    spec = importlib.util.spec_from_file_location(
        "keryx_error_corpus_identity",
        CORPUS / "file_identity.py",
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_error_corpus_manifest_and_pairs_are_complete() -> None:
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["cases"]) == 20
    for case in manifest["cases"]:
        assert case["broken_files"], case["id"]
        assert case["fixed_files"], case["id"]
        for rel in case["broken_files"] + case["fixed_files"]:
            assert (CORPUS / "cases" / case["id"] / rel).is_file(), f"{case['id']}: {rel}"
        assert case["expected_root_cause"], case["id"]
        assert case["references"], case["id"]


def test_file_identity_prototype_detects_extension_mismatch() -> None:
    identity = _load_identity()
    cases = {
        "file-format/html-as-json": ("broken/cat.json", "html", True, ".html"),
        "file-format/json-as-html": ("broken/data.html", "json", True, ".json"),
        "file-format/python-as-json": ("broken/main.json", "python", True, ".py"),
        "file-format/javascript-as-python": ("broken/app.py", "javascript", True, ".js"),
        "file-format/json-with-comments": ("broken/settings.json", "jsonc", True, ".jsonc"),
        "file-format/negative-json-html-string": ("broken/valid.json", "json", False, ".json"),
    }
    for case_id, (rel, detected, mismatch, suggested) in cases.items():
        text = (CORPUS / "cases" / case_id / rel).read_text(encoding="utf-8")
        result = identity.detect_mismatch(rel, text)
        assert result["detected_language"] == detected, case_id
        assert result["mismatch"] is mismatch, case_id
        assert result["suggested_extension"] == suggested, case_id
    cpp = identity.detect_mismatch(
        "broken/shape.hpp",
        (CORPUS / "cases" / "cpp/missing-virtual-destructor" / "broken/shape.hpp").read_text(encoding="utf-8"),
    )
    assert cpp["detected_language"] == "cpp"
    assert cpp["mismatch"] is False


def test_generated_corpus_has_500_variants_and_no_duplicate_ids() -> None:
    manifest = json.loads((CORPUS / "generated" / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["cases"]) == 500
    assert len({case["id"] for case in manifest["cases"]}) == 500
    assert manifest["base_cases"] == 20
    assert manifest["variants_per_case"] == 25
    assert {case["split"] for case in manifest["cases"]} == {"train", "val", "test"}
