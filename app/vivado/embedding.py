"""Local embedding ranking (fastembed/ONNX) for the Vivado retrieval stack.

It is a third ranked list for RRF, never the only retriever. The model is
loaded lazily and candidate vectors are cached in-process. The preferred
backend is a local ONNX cache (for example a local BGE-M3 model); fastembed is
used when its model can be downloaded. Both paths are optional.
"""

from __future__ import annotations

import glob
import math
import os
from collections import OrderedDict
from pathlib import Path
from typing import Any


class EmbeddingRanker:
    def __init__(self, settings) -> None:
        self.enabled = bool(getattr(settings, "embedding_enabled", True))
        self.model_name = str(getattr(settings, "embedding_model", "") or "")
        self.model_path = str(getattr(settings, "embedding_model_path", "") or "")
        self.tokenizer_path = str(getattr(settings, "embedding_tokenizer_path", "") or "")
        self._backend = ""
        self._model: Any = None
        self._model_inputs: set[str] = set()
        self._tokenizer: Any = None
        # Query prefixes are unique, and a large workspace has thousands of
        # chunk vectors.  An unbounded dict eventually OOMs a 7.6 GB WSL box.
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._cache_limit = 4096
        self._batch_size = 16
        self._error = ""
        self._failed = False

    @staticmethod
    def _cache_root() -> Path:
        return Path(os.path.expanduser("~/.cache/huggingface/hub"))

    def _local_files(self) -> tuple[str, str] | None:
        if self.model_path:
            tokenizer = self.tokenizer_path or str(
                Path(self.model_path).with_name("tokenizer.json")
            )
            if Path(self.model_path).is_file() and Path(tokenizer).is_file():
                return self.model_path, tokenizer
        # Project-local ONNX cache: ~/.cache/keryx/<model slug>
        slug = self.model_name.split("/")[-1] if self.model_name else ""
        local_root = Path(os.path.expanduser("~/.cache/keryx")) / slug
        for model in glob.glob(str(local_root / "model*.onnx")):
            tokenizer = str(Path(model).with_name("tokenizer.json"))
            if Path(tokenizer).is_file():
                return model, tokenizer
        cache = self._cache_root()
        model_key = self.model_name.replace("/", "--")
        exact = cache / f"models--{model_key}" / "snapshots" / "*" / "model*.onnx"
        candidates = glob.glob(str(exact))
        if not candidates:
            # The local cache may contain a compact BGE-M3 even when the
            # configured fastembed name is unavailable (for example offline).
            candidates = glob.glob(str(cache / "models--*" / "snapshots" / "*" / "model*.onnx"))
        for model in candidates:
            tokenizer = str(Path(model).with_name("tokenizer.json"))
            if Path(tokenizer).is_file():
                return model, tokenizer
        return None

    def _load(self):
        if self._model is not None or self._failed:
            return self._model
        if not self.enabled or not self.model_name:
            return None
        local = self._local_files()
        if local:
            try:
                import onnxruntime as ort
                from tokenizers import Tokenizer

                model_path, tokenizer_path = local
                self._tokenizer = Tokenizer.from_file(tokenizer_path)
                self._tokenizer.enable_truncation(max_length=512)
                self._tokenizer.enable_padding()
                self._model = ort.InferenceSession(
                    model_path,
                    providers=["CPUExecutionProvider"],
                )
                self._model_inputs = {item.name for item in self._model.get_inputs()}
                self._backend = "onnx"
                return self._model
            except Exception as exc:
                self._error = f"local onnx: {type(exc).__name__}: {exc}"
        try:
            from fastembed import TextEmbedding

            self._model = TextEmbedding(model_name=self.model_name)
            self._tokenizer = None
            self._backend = "fastembed"
            return self._model
        except Exception as exc:
            self._failed = True
            self._error = f"{type(exc).__name__}: {exc}"
            return None

    @staticmethod
    def _cosine(left: list[float], right: list[float]) -> float:
        if not left or not right:
            return 0.0
        dot = sum(a * b for a, b in zip(left, right))
        left_norm = math.sqrt(sum(a * a for a in left))
        right_norm = math.sqrt(sum(b * b for b in right))
        if left_norm == 0 or right_norm == 0:
            return 0.0
        return dot / (left_norm * right_norm)

    def _embed_onnx(self, texts: list[str]) -> list[list[float]]:
        import numpy as np

        encodings = self._tokenizer.encode_batch(texts)
        input_ids = np.array([item.ids for item in encodings], dtype=np.int64)
        attention = np.array([item.attention_mask for item in encodings], dtype=np.int64)
        feed = {"input_ids": input_ids, "attention_mask": attention}
        if "token_type_ids" in self._model_inputs:
            feed["token_type_ids"] = np.array(
                [item.type_ids for item in encodings], dtype=np.int64
            )
        outputs = self._model.run(None, feed)
        vectors = outputs[0]
        if getattr(vectors, "ndim", 0) == 3:
            # BGE-style token-level output: use the CLS token.
            vectors = vectors[:, 0]
        return [[float(value) for value in row] for row in vectors]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if self._backend == "onnx":
            return self._embed_onnx(texts)
        # fastembed
        return [
            [float(value) for value in vector]
            for vector in self._model.embed(texts)
        ]

    def _cache_get(self, text: str) -> list[float] | None:
        vector = self._cache.get(text)
        if vector is not None:
            self._cache.move_to_end(text)
        return vector

    def _cache_set(self, text: str, vector: list[float]) -> None:
        if text in self._cache:
            self._cache.move_to_end(text)
        self._cache[text] = vector
        while len(self._cache) > self._cache_limit:
            self._cache.popitem(last=False)

    def _embedding(self, text: str) -> list[float] | None:
        cached = self._cache_get(text)
        if cached is not None:
            return cached
        try:
            vectors = self._embed([text])
        except Exception as exc:
            self._error = f"embed: {type(exc).__name__}: {exc}"
            return None
        if not vectors:
            return None
        self._cache_set(text, vectors[0])
        return vectors[0]

    def rank(
        self,
        candidates,
        query: str,
        top_k: int = 200,
        candidate_ids: set[str] | None = None,
    ) -> list[tuple[str, float]]:
        if not query.strip() or not self.enabled:
            return []
        model = self._load()
        if model is None:
            return []
        subset = [
            candidate
            for candidate in candidates
            if candidate_ids is None or candidate.id in candidate_ids
        ]
        pending = [candidate for candidate in subset if candidate.text not in self._cache]
        try:
            for start in range(0, len(pending), self._batch_size):
                batch = pending[start : start + self._batch_size]
                vectors = self._embed([candidate.text for candidate in batch])
                for candidate, vector in zip(batch, vectors):
                    self._cache_set(candidate.text, vector)
            query_vector = self._embedding(query)
        except Exception as exc:
            self._error = f"embed: {type(exc).__name__}: {exc}"
            return []
        if query_vector is None:
            return []
        scored = []
        for candidate in subset:
            vector = self._cache_get(candidate.text)
            if vector:
                scored.append((candidate.id, self._cosine(query_vector, vector)))
        scored.sort(key=lambda item: (-item[1], item[0]))
        return scored[:top_k]

    def warm(self) -> None:
        """Load the local model; safe to call from a background warmup thread."""
        if self.enabled:
            self._load()

    def info(self) -> dict:
        return {
            "enabled": self.enabled,
            "model": self.model_name,
            "backend": self._backend,
            "loaded": self._model is not None,
            "cached_candidates": len(self._cache),
            "error": self._error,
        }
