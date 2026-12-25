#!/usr/bin/env python3
"""Train the small pairwise logistic reranker from benchmarks/retrieval_queries.json."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from app.config import settings
from app.vivado.context import build_context
from app.vivado.embedding import EmbeddingRanker
from app.vivado.report import analyze_vivado_project
from app.vivado.reranker import FEATURES, feature_row

PROJECT = "/mnt/d/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr"
QUERIES = Path("benchmarks/retrieval_queries.json")


def load_queries(split: str) -> list[dict]:
    rows = json.loads(QUERIES.read_text(encoding="utf-8"))
    return [row for row in rows if split == "all" or row.get("split") == split]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="train", choices=["train", "test", "all"])
    parser.add_argument("--output", default="app/vivado/reranker_weights.json")
    parser.add_argument("--epochs", type=int, default=250)
    parser.add_argument("--lr", type=float, default=0.05)
    args = parser.parse_args()

    report = analyze_vivado_project(PROJECT)
    ranker = EmbeddingRanker(settings)
    rows = load_queries(args.split)
    pairs: list[tuple[list[float], list[float]]] = []
    for item in rows:
        context = build_context(
            report,
            item["query"],
            max_chars=6000,
            embedding_ranker=ranker,
        )
        ranked = context["retrieval"]["ranked"]
        intents = context["retrieval"]["intent"]
        top = report.get("top_module") or ""
        positives = [
            candidate
            for candidate in ranked
            if candidate["module"] in item.get("modules", [])
            or candidate["kind"] in item.get("kinds", [])
        ]
        negatives = [
            candidate
            for candidate in ranked
            if candidate["module"] not in item.get("modules", [])
            and candidate["kind"] not in item.get("kinds", [])
        ]
        for positive in positives[:8]:
            for negative in negatives[:10]:
                pairs.append(
                    (
                        feature_row(positive, item["query"], intents, top),
                        feature_row(negative, item["query"], intents, top),
                    )
                )
    print(f"queries={len(rows)} pairs={len(pairs)}")
    weights = [0.0] * len(FEATURES)
    bias = 0.0
    for epoch in range(args.epochs):
        for positive, negative in pairs:
            difference = sum(w * (a - b) for w, a, b in zip(weights, positive, negative))
            probability = 1.0 / (1.0 + math.exp(-difference))
            for index, (a, b) in enumerate(zip(positive, negative)):
                weights[index] += args.lr * (1.0 - probability) * (a - b) - 0.001 * weights[index]
            bias += args.lr * (1.0 - probability)
    payload = {
        "features": FEATURES,
        "weights": weights,
        "bias": bias,
        "training": {"split": args.split, "queries": len(rows), "pairs": len(pairs)},
    }
    Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("saved", args.output)


if __name__ == "__main__":
    main()
