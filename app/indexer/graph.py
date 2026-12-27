"""Regex/AST import graph used to pull directly related files."""
from __future__ import annotations

import posixpath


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
    """Lightweight call graph built from tree-sitter extracted calls.

    Resolution is still static and name-based: dynamic dispatch, reflection,
    overloads and third-party type inference are not solved.  Edges carry a
    confidence so callers can distinguish same-file/imported edges from bare
    name matches that need human confirmation.
    """

    def __init__(self) -> None:
        self.by_name: dict[str, list] = {}
        self.by_id: dict[str, object] = {}
        self.callers: dict[str, list] = {}
        self.by_caller: dict[str, list] = {}
        self.edge_confidence: dict[tuple[str, str], str] = {}
        self.edge_count = 0
        self.name_only_edges = 0
        self.ambiguous_edges = 0

    @staticmethod
    def _tier(caller, callee, imported_paths: set[str]) -> str:
        if callee.path == caller.path:
            return "same_file"
        if callee.path in imported_paths:
            return "imported"
        if getattr(callee, "language", "") == getattr(caller, "language", ""):
            return "same_language"
        return "name_only"

    def rebuild(self, chunks: list, imports: dict | None = None) -> None:
        self.by_name = {}
        self.by_id = {}
        for chunk in chunks:
            self.by_name.setdefault(chunk.symbol, []).append(chunk)
            self.by_id[chunk.id] = chunk
        self.callers = {}
        self.by_caller = {}
        self.edge_confidence = {}
        self.name_only_edges = 0
        self.ambiguous_edges = 0
        pairs: set[tuple[str, str]] = set()
        imports = imports or {}
        for caller in chunks:
            imported_paths = set(imports.get(caller.path, []) or [])
            callees_for_caller: list = []
            for name in caller.calls:
                candidates = [
                    callee
                    for callee in self.by_name.get(name, [])
                    if callee.id != caller.id
                ]
                if not candidates:
                    continue
                ranked: dict[str, list] = {}
                for callee in candidates:
                    ranked.setdefault(self._tier(caller, callee, imported_paths), []).append(callee)
                # Prefer a same-file or imported definition.  Only fall back to
                # bare same-name matches when no stronger tier exists.
                chosen_tier = next(
                    (
                        tier
                        for tier in ("same_file", "imported", "same_language", "name_only")
                        if ranked.get(tier)
                    ),
                    "name_only",
                )
                chosen = ranked.get(chosen_tier, [])
                if len(chosen) > 1:
                    self.ambiguous_edges += len(chosen)
                for callee in chosen:
                    pair = (caller.id, callee.id)
                    if pair in pairs:
                        continue
                    pairs.add(pair)
                    self.edge_confidence[pair] = chosen_tier
                    if chosen_tier == "name_only":
                        self.name_only_edges += 1
                    self.callers.setdefault(callee.symbol, []).append(caller)
                    callees_for_caller.append(callee)
            self.by_caller[caller.id] = callees_for_caller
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
            for callee in self.by_caller.get(chunk_id, []):
                if callee.id not in seen:
                    seen.add(callee.id)
                    results.append(callee)
                    if len(results) >= limit:
                        return results
        return results
