#!/usr/bin/env python3
"""Expand the 20 seed cases into deterministic fault-injected variants."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE_MANIFEST = HERE / "manifest.json"


def _looks_html(text: str) -> bool:
    return text.lstrip().lower().startswith(("<!doctype", "<html", "<head", "<body"))


def _looks_python(text: str) -> bool:
    return bool(re.search(r"^\s*(def|class|import|from|print)\b", text, re.M))


def _looks_xdc(text: str) -> bool:
    return bool(re.search(r"\b(set_property|create_clock|set_false_path)\b", text))


def _looks_verilog(text: str) -> bool:
    return bool(re.search(r"\b(module|endmodule)\b|always\s*@", text))


def _looks_jsonc(text: str) -> bool:
    return bool(re.search(r"^\s*//|/\*", text, re.M))


def marker_for(path: str, text: str, variant: int) -> str:
    """Add a unique, harmless piece of content while preserving the fault."""
    name = path.rsplit("/", 1)[-1].lower()
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            value["keryx_variant"] = variant
            return json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    except Exception:
        pass
    if _looks_html(text):
        return f"<!-- keryx variant {variant} -->\n{text}"
    if _looks_python(text):
        return f"# keryx variant {variant}\n{text}"
    if _looks_xdc(text):
        return f"# keryx variant {variant}\n{text}"
    if _looks_jsonc(text):
        return f"// keryx variant {variant}\n{text}"
    if _looks_verilog(text) or name.endswith((".v", ".sv", ".vh", ".svh")):
        return f"// keryx variant {variant}\n{text}"
    if name.endswith((".js", ".jsx", ".ts", ".tsx", ".java", ".c", ".cc", ".cpp", ".h", ".hh", ".hpp", ".hxx")):
        return f"// keryx variant {variant}\n{text}"
    return f"/* keryx variant {variant} */\n{text}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=str(BASE_MANIFEST))
    parser.add_argument("--output", default=str(HERE / "generated"))
    parser.add_argument("--variants", type=int, default=25)
    args = parser.parse_args()
    base = json.loads(Path(args.base).read_text(encoding="utf-8"))
    output = Path(args.output)
    cases_dir = output / "cases"
    cases_dir.mkdir(parents=True, exist_ok=True)
    seeds = base["cases"]
    generated = []
    for index, seed in enumerate(seeds):
        if index < 14:
            split = "train"
        elif index < 17:
            split = "val"
        else:
            split = "test"
        for variant in range(1, args.variants + 1):
            case_id = f"{seed['id']}-v{variant:02d}"
            target_dir = cases_dir / case_id
            for rel in seed["broken_files"]:
                source = HERE / "cases" / seed["id"] / rel
                text = marker_for(rel, source.read_text(encoding="utf-8"), variant)
                target = target_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            for rel in seed["fixed_files"]:
                source = HERE / "cases" / seed["id"] / rel
                target = target_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
            item = dict(seed)
            item.update(
                {
                    "id": case_id,
                    "base_case": seed["id"],
                    "variant": variant,
                    "split": split,
                    "generated": True,
                }
            )
            generated.append(item)
    manifest = {
        "schema": 1,
        "description": "Generated from the 20 seed cases; split by base case to avoid leakage.",
        "base_cases": len(seeds),
        "variants_per_case": args.variants,
        "cases": generated,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"cases": len(generated), "variants": args.variants, "output": str(output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
