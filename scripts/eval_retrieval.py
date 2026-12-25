#!/usr/bin/env python3
"""Local retrieval evaluation: Recall@k, MRR and nDCG@k."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from app.config import settings
from app.vivado.context import build_context
from app.vivado.embedding import EmbeddingRanker
from app.vivado.report import analyze_vivado_project
from app.vivado.reranker import LinearReranker

PROJECT = "/mnt/d/CPU_Design/FiveStagedPipilineCPU_20261217_seg/vivado_project/pipeline_cpu.xpr"
QUERIES = Path("benchmarks/retrieval_queries.json")


def relevant(item: dict, query: dict) -> bool:
    return item["module"] in query.get("modules", []) or item["kind"] in query.get("kinds", [])


def ranking(items: list[dict], key: str) -> list[dict]:
    def value(item: dict) -> float:
        if key == "lexical_rank":
            return -item.get("lexical_rank", 1e9) if item.get("lexical_rank") else -1e9
        if key == "structural_rank":
            return -item.get("structural_rank", 1e9) if item.get("structural_rank") else -1e9
        if key == "embedding_rank":
            return -item.get("embedding_rank", 1e9) if item.get("embedding_rank") else -1e9
        if key == "base_score":
            return item.get("base_score", 0.0)
        return item.get("score", 0.0)
    return sorted(items, key=lambda item: (-value(item), item["id"]))


def metrics(order: list[dict], query: dict) -> dict:
    relevant_ids = [item["id"] for item in order if relevant(item, query)]
    relevant_set = set(relevant_ids)
    if not relevant_set:
        return {"recall@1": 0.0, "recall@3": 0.0, "recall@5": 0.0, "recall@10": 0.0, "mrr": 0.0, "ndcg@10": 0.0}
    result = {}
    for k in (1, 3, 5, 10):
        result[f"recall@{k}"] = len({item["id"] for item in order[:k]} & relevant_set) / len(relevant_set)
    first = next((index + 1 for index, item in enumerate(order) if item["id"] in relevant_set), 0)
    result["mrr"] = 1.0 / first if first else 0.0
    dcg = sum(
        (1.0 / math.log2(index + 2))
        for index, item in enumerate(order[:10])
        if item["id"] in relevant_set
    )
    ideal = sum(1.0 / math.log2(index + 2) for index in range(min(10, len(relevant_set))))
    result["ndcg@10"] = dcg / ideal if ideal else 0.0
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="test", choices=["train", "test", "all"])
    args = parser.parse_args()
    queries = [
        row
        for row in json.loads(QUERIES.read_text(encoding="utf-8"))
        if args.split == "all" or row.get("split") == args.split
    ]
    report = analyze_vivado_project(PROJECT)
    embedder = EmbeddingRanker(settings)
    reranker = LinearReranker()
    method_keys = {
        "lexical": "lexical_rank",
        "structural": "structural_rank",
        "embedding": "embedding_rank",
        "rrf": "base_score",
        "reranker": "score",
    }
    totals = {method: {} for method in method_keys}
    for query in queries:
        context = build_context(
            report,
            query["query"],
            max_chars=6000,
            embedding_ranker=embedder,
            reranker=reranker,
        )
        ranked = context["retrieval"]["ranked"]
        print(query["id"], "intent", context["retrieval"]["intent"], "candidates", len(ranked))
        for method, key in method_keys.items():
            metrics_row = metrics(ranking(ranked, key), query)
            for metric, value in metrics_row.items():
                totals[method].setdefault(metric, []).append(value)
                print(f"  {method:10s} {metric:9s} {value:.3f}")
    summary = {
        method: {metric: sum(values) / len(values) for metric, values in metrics_by_name.items()}
        for method, metrics_by_name in totals.items()
    }
    payload = {
        "split": args.split,
        "queries": len(queries),
        "embedding": embedder.info(),
        "reranker": reranker.info(),
        "summary": summary,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    Path("benchmarks/retrieval_eval_results.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
