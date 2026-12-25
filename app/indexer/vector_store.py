"""Local embedding-backed vector retrieval for code chunks."""
from __future__ import annotations

from dataclasses import dataclass

from ..vivado.embedding import EmbeddingRanker


@dataclass
class _VectorCandidate:
    id: str
    text: str


class VectorStore:
    def __init__(self, settings, ranker=None) -> None:
        self.ranker = ranker if ranker is not None else EmbeddingRanker(settings)

    def rank(self, chunks: list, query: str, top_k: int = 8) -> list[tuple[str, float]]:
        if not chunks or not query.strip():
            return []
        # The local embedding model can take several seconds to cold-load.
        # Inline completion must not block on that; symbol/graph retrieval still
        # works until the background warmup finishes.
        if getattr(self.ranker, "_model", None) is None:
            return []
        candidates = [_VectorCandidate(id=chunk.id, text=chunk.code[:4000]) for chunk in chunks]
        return self.ranker.rank(candidates, query, top_k=top_k)

    def info(self) -> dict:
        return self.ranker.info()
