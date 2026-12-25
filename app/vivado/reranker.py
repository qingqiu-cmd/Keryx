"""Small pairwise-learned reranker for retrieved Vivado candidates.

This is a pure-Python logistic ranker, not a neural cross-encoder. It is
trained from a local query/relevance set and learns weights for lexical,
structural, embedding, intent and exact-symbol features. It keeps the
retrieval stack GPU-free and inspectable.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from .retrieval import _intent, _tokens


FEATURES = [
    "base", "lex_recip", "struct_recip", "embed_recip", "intent_match",
    "exact_module", "exact_symbol", "top_module", "kind_module",
    "kind_port", "kind_signal", "kind_instance", "kind_log",
    "kind_constraint", "kind_other",
]

INTENT_KINDS = {
    "error": {"log_root", "log_line", "issue"},
    "constraint": {"pin", "clock", "false_path"},
    "interface": {"module", "port", "parameter", "signal", "instance"},
    "hierarchy": {"instance", "module"},
    "test": {"module", "issue"},
    "docs": {"module", "port", "parameter"},
}


def feature_row(item: dict, query: str, intents: list[str], top: str) -> list[float]:
    query_tokens = set(_tokens(query))
    module_tokens = set(_tokens(str(item.get("module") or "")))
    name_tokens = set(_tokens(str(item.get("name") or "")))
    kind = str(item.get("kind") or "")
    intent_match = 1.0 if any(kind in INTENT_KINDS.get(intent, set()) for intent in intents) else 0.0
    values = [
        float(item.get("score") or 0.0),
        1.0 / (60.0 + item["lexical_rank"]) if item.get("lexical_rank") else 0.0,
        1.0 / (60.0 + item["structural_rank"]) if item.get("structural_rank") else 0.0,
        1.0 / (60.0 + item["embedding_rank"]) if item.get("embedding_rank") else 0.0,
        intent_match,
        1.0 if module_tokens and module_tokens <= query_tokens else 0.0,
        1.0 if name_tokens and name_tokens <= query_tokens else 0.0,
        1.0 if top and item.get("module") == top else 0.0,
    ]
    values.append(1.0 if kind == "module" else 0.0)
    values.append(1.0 if kind == "port" else 0.0)
    values.append(1.0 if kind == "signal" else 0.0)
    values.append(1.0 if kind == "instance" else 0.0)
    values.append(1.0 if kind in {"log_root", "log_line"} else 0.0)
    values.append(1.0 if kind in {"pin", "clock", "false_path"} else 0.0)
    values.append(1.0 if kind not in {"module", "port", "signal", "instance", "log_root", "log_line", "pin", "clock", "false_path"} else 0.0)
    return values


class LinearReranker:
    def __init__(self, weights_path: str | Path | None = None) -> None:
        self.weights_path = Path(weights_path) if weights_path else None
        self.weights: list[float] = []
        self.bias = 0.0
        self._load()

    def _load(self) -> None:
        candidates = [self.weights_path] if self.weights_path else []
        candidates.append(Path(__file__).with_name("reranker_weights.json"))
        for path in candidates:
            if path and path.is_file():
                try:
                    payload = json.loads(path.read_text(encoding="utf-8"))
                    weights = [float(value) for value in payload.get("weights", [])]
                    if len(weights) == len(FEATURES):
                        self.weights = weights
                        self.bias = float(payload.get("bias", 0.0))
                        self.weights_path = path
                        return
                except Exception:
                    continue

    @property
    def available(self) -> bool:
        return len(self.weights) == len(FEATURES)

    def score(self, item: dict, query: str, intents: list[str], top: str) -> float:
        if not self.available:
            return 0.0
        row = feature_row(item, query, intents, top)
        return self.bias + sum(weight * value for weight, value in zip(self.weights, row))

    def rerank(self, ranked: list[dict], query: str, intents: list[str], top: str) -> list[dict]:
        for item in ranked:
            learned = self.score(item, query, intents, top)
            item["learned_score"] = learned
            item["score"] = float(item.get("score") or 0.0) + 0.015 * learned
        ranked.sort(key=lambda item: (-item["score"], item["id"]))
        return ranked

    def info(self) -> dict:
        return {
            "type": "pairwise_linear",
            "available": self.available,
            "weights": str(self.weights_path) if self.weights_path else "",
            "features": FEATURES,
        }
