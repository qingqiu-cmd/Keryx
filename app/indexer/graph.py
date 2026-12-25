"""Regex/AST import graph used to pull directly related files."""
from __future__ import annotations

import posixpath
from pathlib import PurePosixPath


SUFFIXES = (".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".java", ".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx")


class ImportGraph:
    def __init__(self) -> None:
        self.files: dict[str, list[str]] = {}
        self.known: dict[str, str] = {}
        self.resolved: dict[str, list[str]] = {}

    def rebuild(self, files: dict[str, list[str]], known_paths: set[str]) -> None:
        self.files = files
        self.known = {path.lower(): path for path in known_paths}
        self.resolved = {}
        for path, imports in files.items():
            targets: list[str] = []
            for item in imports:
                target = self._resolve(path, item)
                if target and target != path and target not in targets:
                    targets.append(target)
            self.resolved[path] = targets

    def _find(self, candidates: list[str]) -> str | None:
        for candidate in candidates:
            normalized = posixpath.normpath(candidate).lstrip("./").lower()
            if normalized in self.known:
                return self.known[normalized]
        return None

    def _resolve(self, path: str, raw: str) -> str | None:
        raw = (raw or "").strip()
        if not raw:
            return None
        directory = posixpath.dirname(path)
        if raw.startswith("."):
            base = posixpath.normpath(posixpath.join(directory, raw))
            candidates = [base + suffix for suffix in SUFFIXES]
            candidates += [posixpath.join(base, "index" + suffix) for suffix in SUFFIXES if suffix in {".js", ".jsx", ".ts", ".tsx"}]
            return self._find(candidates)
        if raw.endswith(SUFFIXES):
            candidates = [
                posixpath.normpath(posixpath.join(directory, raw)),
                posixpath.normpath(raw),
            ]
            return self._find(candidates)
        if "/" in raw:
            candidates = [posixpath.normpath(posixpath.join(directory, raw)) + suffix for suffix in SUFFIXES]
            return self._find(candidates)
        # Python/Java dotted module: pkg.mod -> pkg/mod.py or Bar.java.
        dotted = raw.replace(".", "/")
        stem = raw.split(".")[-1].lower()
        candidates = [
            dotted + suffix for suffix in SUFFIXES
        ] + [
            candidate for candidate in self.known if candidate.endswith("/" + stem + ".py")
        ]
        candidates += [candidate for candidate in self.known if posixpath.basename(candidate).lower() == stem + ".java"]
        return self._find(candidates)

    def neighbors(self, path: str) -> list[str]:
        direct = list(self.resolved.get(path, []))
        # One level of transitively imported local files.
        for target in list(direct):
            for second in self.resolved.get(target, []):
                if second != path and second not in direct:
                    direct.append(second)
        return direct


class CallGraph:
    """Lightweight name-based call graph built from tree-sitter extracted calls."""

    def __init__(self) -> None:
        self.by_name: dict[str, list] = {}
        self.callers: dict[str, list] = {}
        self.edge_count = 0

    def rebuild(self, chunks: list) -> None:
        self.by_name = {}
        for chunk in chunks:
            self.by_name.setdefault(chunk.symbol, []).append(chunk)
        self.callers = {}
        pairs: set[tuple[str, str]] = set()
        for caller in chunks:
            for name in caller.calls:
                for callee in self.by_name.get(name, []):
                    if callee.id == caller.id:
                        continue
                    pairs.add((caller.id, callee.id))
                    self.callers.setdefault(callee.symbol, []).append(caller)
        self.edge_count = len(pairs)

    def caller_chunks(self, names: list[str], limit: int = 12) -> list:
        results = []
        seen: set[str] = set()
        for name in names:
            for chunk in self.callers.get(name, []):
                if chunk.id not in seen:
                    seen.add(chunk.id)
                    results.append(chunk)
                    if len(results) >= limit:
                        return results
        return results

    def callee_chunks(self, chunk_ids: list[str], limit: int = 12) -> list:
        results = []
        seen: set[str] = set()
        for chunk_id in chunk_ids:
            caller = next(
                (
                    chunk
                    for entries in self.by_name.values()
                    for chunk in entries
                    if chunk.id == chunk_id
                ),
                None,
            )
            if caller is None:
                continue
            for name in caller.calls:
                for callee in self.by_name.get(name, []):
                    if callee.id not in seen:
                        seen.add(callee.id)
                        results.append(callee)
                        if len(results) >= limit:
                            return results
        return results
