"""Workspace symbol store and combined structural/vector retrieval.

Ranks are fused with Reciprocal Rank Fusion (RRF). Symbol matches carry the
highest precision, import graph context the highest structural relevance, and
the local embedding list fills semantic gaps.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .graph import CallGraph, ImportGraph
from .parser import CodeChunk, ParsedFile, parse_file
from .vector_store import VectorStore

SYMBOL_RE = re.compile(r"\b[A-Za-z_]\w*\b")
STOP_WORDS = {
    "if", "else", "elif", "for", "while", "try", "except", "finally", "with",
    "return", "def", "class", "import", "from", "as", "and", "or", "not", "in",
    "is", "None", "True", "False", "self", "this", "function", "const", "let",
    "var", "new", "public", "private", "static", "void", "int", "string",
}


@dataclass
class IndexedFile:
    path: str
    language: str
    chunks: list[CodeChunk]
    imports: list[str]
    parser: str


class SymbolIndex:
    def __init__(self) -> None:
        self.by_name: dict[str, list[CodeChunk]] = {}

    def remove_path(self, path: str, chunks: list[CodeChunk]) -> None:
        for chunk in chunks:
            entries = self.by_name.get(chunk.symbol)
            if entries:
                self.by_name[chunk.symbol] = [item for item in entries if item.id != chunk.id]

    def add(self, chunks: list[CodeChunk]) -> None:
        for chunk in chunks:
            self.by_name.setdefault(chunk.symbol, []).append(chunk)

    def search(self, names: list[str], limit: int = 20) -> list[CodeChunk]:
        results: list[CodeChunk] = []
        seen: set[str] = set()
        for name in names:
            for chunk in self.by_name.get(name, []):
                if chunk.id not in seen:
                    seen.add(chunk.id)
                    results.append(chunk)
                    if len(results) >= limit:
                        return results
        return results


class WorkspaceIndex:
    def __init__(self, settings, embedding_ranker=None) -> None:
        self.settings = settings
        self.files: dict[str, IndexedFile] = {}
        self.symbols = SymbolIndex()
        self.graph = ImportGraph()
        self.call_graph = CallGraph()
        self.vector = VectorStore(settings, embedding_ranker)
        self.revision = 0

    def clear(self) -> None:
        self.files.clear()
        self.symbols = SymbolIndex()
        self.graph = ImportGraph()
        self.call_graph = CallGraph()
        self.vector = VectorStore(self.settings, self.vector.ranker)

    def update(self, files: list[dict], replace: bool = False) -> dict:
        if replace:
            self.files.clear()
            self.symbols = SymbolIndex()
        for file in files:
            path = str(file.get("path") or "").replace("\\", "/").lstrip("./")
            if not path:
                continue
            old = self.files.get(path)
            if old:
                self.symbols.remove_path(path, old.chunks)
            parsed: ParsedFile = parse_file(path, str(file.get("content") or ""), file.get("language"))
            indexed = IndexedFile(
                path=path,
                language=parsed.language,
                chunks=parsed.chunks,
                imports=parsed.imports,
                parser=parsed.parser,
            )
            self.files[path] = indexed
            self.symbols.add(parsed.chunks)
        self.graph.rebuild(
            {path: item.imports for path, item in self.files.items()},
            set(self.files),
        )
        self.call_graph.rebuild(self.chunks(), self.graph.resolved)
        self.revision += 1
        return self.stats()

    def stats(self) -> dict:
        return {
            "files": len(self.files),
            "chunks": sum(len(item.chunks) for item in self.files.values()),
            "symbols": sum(len(entries) for entries in self.symbols.by_name.values()),
            "import_edges": sum(len(items) for items in self.graph.resolved.values()),
            "call_edges": self.call_graph.edge_count,
            "call_edges_name_only": self.call_graph.name_only_edges,
            "call_edges_ambiguous": self.call_graph.ambiguous_edges,
            "embedding": self.vector.info(),
        }

    def chunks(self) -> list[CodeChunk]:
        return [chunk for item in self.files.values() for chunk in item.chunks]

    @staticmethod
    def _query_symbols(prefix: str) -> list[str]:
        # Most relevant names are usually near the cursor.
        tail = prefix[-4000:]
        counts: dict[str, int] = {}
        for name in SYMBOL_RE.findall(tail):
            if name in STOP_WORDS or len(name) < 3:
                continue
            counts[name] = counts.get(name, 0) + 1
        return [name for name, _ in sorted(counts.items(), key=lambda item: (-item[1], -len(item[0])))[:20]]

    def _vector_candidates(
        self,
        chunks: list[CodeChunk],
        names: list[str],
        *,
        symbol_chunks: list[CodeChunk],
        graph_chunks: list[CodeChunk],
        call_chunks: list[CodeChunk],
        file_path: str,
        query: str,
        cursor_line: int,
    ) -> list[CodeChunk]:
        """Cap embedding work on large workspaces.

        Symbol, call, current-file and imported-file matches are prioritized
        before the generic lexical top-up.  Embeddings remain an optional
        semantic source; structural rankings still see every chunk.
        """
        limit = max(16, int(getattr(self.settings, "embedding_candidate_limit", 128) or 128))
        selected: list[CodeChunk] = []
        seen: set[str] = set()

        def add(items) -> None:
            for chunk in items:
                if len(selected) >= limit:
                    return
                if chunk.id in seen:
                    continue
                seen.add(chunk.id)
                selected.append(chunk)

        add(symbol_chunks)
        add(call_chunks)
        if file_path:
            current = sorted(
                (chunk for chunk in chunks if chunk.path == file_path),
                key=lambda chunk: abs(chunk.start_line - cursor_line),
            )
            add(current)
        add(graph_chunks)
        if len(selected) < limit:
            tokens = {name.lower() for name in names if name}
            tokens.update(
                token
                for token in re.findall(r"[A-Za-z_]\w{2,}", query.lower())
                if token not in STOP_WORDS
            )
            remaining = [chunk for chunk in chunks if chunk.id not in seen]
            if tokens:
                remaining.sort(
                    key=lambda chunk: (
                        sum(
                            1
                            for token in tokens
                            if token in chunk.symbol.lower()
                            or token in chunk.code.lower()
                        ),
                        -abs(chunk.start_line - cursor_line) if chunk.path == file_path else 0,
                    ),
                    reverse=True,
                )
            add(remaining)
        return selected

    def retrieve(
        self,
        prefix: str,
        suffix: str,
        file_path: str = "",
        language: str = "",
        top_k: int = 5,
    ) -> list[dict]:
        chunks = self.chunks()
        if not chunks:
            return []
        names = self._query_symbols(prefix)
        symbol_chunks = self.symbols.search(names, limit=16)
        neighbours = self.graph.neighbors(file_path) if file_path else []
        graph_chunks = [chunk for chunk in chunks if chunk.path in neighbours]
        query = (prefix[-3000:] + "\n" + suffix[:1200]).strip()
        caller_chunks = self.call_graph.caller_chunks(names, limit=12)
        callee_chunks = self.call_graph.callee_chunks(
            [chunk.id for chunk in symbol_chunks], limit=12
        )
        call_chunks = []
        seen_calls = set()
        for chunk in caller_chunks + callee_chunks:
            if chunk.id not in seen_calls:
                seen_calls.add(chunk.id)
                call_chunks.append(chunk)
        semantic_candidates = self._vector_candidates(
            chunks,
            names,
            symbol_chunks=symbol_chunks,
            graph_chunks=graph_chunks,
            call_chunks=call_chunks,
            file_path=file_path,
            query=query,
            cursor_line=prefix.count("\n") + 1,
        )
        semantic = self.vector.rank(semantic_candidates, query, top_k=12)

        rankings = [
            [chunk.id for chunk in symbol_chunks],
            [chunk.id for chunk in graph_chunks],
            [chunk.id for chunk in call_chunks],
            [chunk_id for chunk_id, _ in semantic],
        ]
        source_names = ["symbol", "graph", "call", "semantic"]
        scores: dict[str, float] = {}
        sources: dict[str, list[str]] = {}
        by_id = {chunk.id: chunk for chunk in chunks}
        for source_name, ranking in zip(source_names, rankings):
            for rank, chunk_id in enumerate(ranking, start=1):
                if chunk_id not in by_id:
                    continue
                scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (60.0 + rank)
                sources.setdefault(chunk_id, []).append(source_name)
        cursor_line = prefix.count("\n") + 1
        ordered = []
        for chunk_id, score in scores.items():
            chunk = by_id[chunk_id]
            distance = abs(chunk.start_line - cursor_line) if chunk.path == file_path else 0
            ordered.append((score, -distance, chunk))
        ordered.sort(key=lambda item: (item[0], item[1]), reverse=True)
        result = []
        for score, _negative_distance, chunk in ordered[:top_k]:
            result.append(
                {
                    "id": chunk.id,
                    "path": chunk.path,
                    "symbol": chunk.symbol,
                    "kind": chunk.kind,
                    "language": chunk.language,
                    "start_line": chunk.start_line,
                    "end_line": chunk.end_line,
                    "code": chunk.code,
                    "score": round(score, 6),
                    "sources": sources.get(chunk.id, []),
                }
            )
        return result

    def format_context(self, blocks: list[dict], max_chars: int = 6000) -> str:
        parts = []
        used = 0
        for block in blocks:
            text = block.get("code") or ""
            label = f"# {block.get('path')} :: {block.get('symbol')} (lines {block.get('start_line')}-{block.get('end_line')})"
            entry = f"{label}\n{text}"
            if used + len(entry) > max_chars:
                remaining = max_chars - used
                if remaining > 200:
                    parts.append(entry[:remaining])
                break
            parts.append(entry)
            used += len(entry)
        return "\n\n".join(parts)
