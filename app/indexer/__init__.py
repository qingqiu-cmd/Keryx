"""Workspace indexing for project-aware IDE assistance."""
from .parser import CodeChunk, ParsedFile, parse_file, language_for_path

__all__ = ["CodeChunk", "ParsedFile", "parse_file", "language_for_path"]
