"""Pydantic request/response schemas.

Response models double as API documentation in Swagger UI (/docs). The
service layer is still allowed to add fields, but keeping these models in one
place makes the contract explicit for the web client and IDE plugins.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from .utils import normalize_language


# These fields carry source text, diff text or FIM boundaries.  Trimming them
# changes indentation, line numbers and the actual splice point.  Many earlier
# request models inherited a global ``str_strip_whitespace`` rule, which made
# the FIM suffix disappear and shifted symbol-insight line/column positions.
_RAW_TEXT_FIELDS = frozenset(
    {
        "code",
        "content",
        "prefix",
        "suffix",
        "error",
        "context",
    }
)


class RequestBase(BaseModel):
    """Request base: trim routing metadata, preserve source text verbatim."""

    model_config = ConfigDict(extra="ignore")

    @field_validator("*", mode="before")
    @classmethod
    def _trim_metadata(cls, value, info: ValidationInfo):
        if isinstance(value, str) and info.field_name not in _RAW_TEXT_FIELDS:
            return value.strip()
        return value


class GenerateRequest(RequestBase):
    prompt: str = Field(min_length=1, max_length=5000)
    language: str = Field(default="python", max_length=20)
    context: str = Field(default="", max_length=12000)
    root: str = Field(default="", max_length=2000)
    file_path: str = Field(default="", max_length=2000)
    xpr_path: str = Field(default="", max_length=2000)

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return normalize_language(value)


class CompleteRequest(RequestBase):
    code: str = Field(min_length=1, max_length=20000)
    language: str = Field(default="python", max_length=20)

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return normalize_language(value)


class IndexFile(RequestBase):
    path: str = Field(min_length=1, max_length=1000)
    content: str = Field(default="", max_length=500000)
    language: str = Field(default="", max_length=30)


class IndexRequest(RequestBase):
    root: str = Field(default="", max_length=2000)
    files: list[IndexFile] = Field(default_factory=list, max_length=500)
    replace: bool = True

    @field_validator("files")
    @classmethod
    def _files(cls, value: list[IndexFile]) -> list[IndexFile]:
        total = sum(len(item.content or "") for item in value)
        if total > 4_000_000:
            raise ValueError("索引文件总字符数不能超过 4000000，请减少文件或分批索引。")
        return value


class CompletionRequest(RequestBase):
    prefix: str = Field(default="", max_length=30000)
    suffix: str = Field(default="", max_length=30000)
    language: str = Field(default="python", max_length=20)
    file_path: str = Field(default="", max_length=2000)
    root: str = Field(default="", max_length=2000)
    max_tokens: int = Field(default=0, ge=0, le=2048)


class IndexData(BaseModel):
    root: str
    files: int = 0
    chunks: int = 0
    symbols: int = 0
    import_edges: int = 0
    call_edges: int = 0
    call_edges_name_only: int = 0
    call_edges_ambiguous: int = 0
    embedding: dict = Field(default_factory=dict)
    files_indexed: list[str] = Field(default_factory=list)


class IndexResponse(BaseModel):
    ok: bool = True
    data: IndexData
    meta: Meta


class CompletionData(BaseModel):
    completion: str = ""
    mode: Literal["fim", "chat-fallback", "offline"] = "offline"
    model: str = ""
    language: str
    language_label: str = ""
    context_used: list[dict] = Field(default_factory=list)
    context_chars: int = 0
    index: dict = Field(default_factory=dict)
    cache_hit: bool = False
    patch_cache: bool = False


class CompletionResponse(BaseModel):
    ok: bool = True
    data: CompletionData
    meta: Meta


class CompletionCacheData(BaseModel):
    items: int = 0
    ttl_seconds: float = 0.0
    max_items: int = 0
    cleared: bool = False
    patch_hits: int = 0


class CompletionCacheResponse(BaseModel):
    ok: bool = True
    data: CompletionCacheData
    meta: Meta


class CompletionFeedbackRequest(RequestBase):
    accepted: bool = True
    mode: str = Field(default="", max_length=40)
    model: str = Field(default="", max_length=200)
    root: str = Field(default="", max_length=2000)
    file_path: str = Field(default="", max_length=2000)


class CompletionStatsData(BaseModel):
    shown: int = 0
    accepted: int = 0
    keep_rate: float = 0.0
    by_mode: dict = Field(default_factory=dict)


class CompletionStatsResponse(BaseModel):
    ok: bool = True
    data: CompletionStatsData
    meta: Meta


class ReviewRequest(RequestBase):
    code: str = Field(min_length=1, max_length=20000)
    language: str = Field(default="python", max_length=20)
    xpr_path: str = Field(default="", max_length=2000)
    root: str = Field(default="", max_length=2000)
    file_path: str = Field(default="", max_length=2000)

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return normalize_language(value)


class ExplainRequest(RequestBase):
    code: str = Field(min_length=1, max_length=20000)
    language: str = Field(default="python", max_length=20)
    root: str = Field(default="", max_length=2000)
    file_path: str = Field(default="", max_length=2000)

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return normalize_language(value)


class TestsRequest(RequestBase):
    code: str = Field(min_length=1, max_length=20000)
    language: str = Field(default="python", max_length=20)
    requirement: str = Field(default="", max_length=5000)
    root: str = Field(default="", max_length=2000)
    file_path: str = Field(default="", max_length=2000)

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return normalize_language(value)


class DocsRequest(RequestBase):
    code: str = Field(min_length=1, max_length=20000)
    language: str = Field(default="python", max_length=20)
    root: str = Field(default="", max_length=2000)
    file_path: str = Field(default="", max_length=2000)

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return normalize_language(value)


class DiagnoseRequest(RequestBase):
    error: str = Field(min_length=1, max_length=10000)
    code: str = Field(default="", max_length=20000)
    language: str = Field(default="python", max_length=20)
    root: str = Field(default="", max_length=2000)
    file_path: str = Field(default="", max_length=2000)

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return normalize_language(value)


class LocateRequest(RequestBase):
    error: str = Field(min_length=1, max_length=10000)
    root: str = Field(default="", max_length=2000)


class LocateFile(BaseModel):
    path: str
    display_path: str = ""
    is_test: bool = False
    lines: list[int] = Field(default_factory=list)
    functions: list[str] = Field(default_factory=list)
    reason: str = ""
    exists: bool = True
    readable: bool = True
    code: str = ""


class LocateData(BaseModel):
    files: list[LocateFile] = Field(default_factory=list)
    combined_code: str = ""
    message: str = ""


class LocateResponse(BaseModel):
    ok: bool = True
    data: LocateData
    meta: Meta


class AskRequest(RequestBase):
    question: str = Field(min_length=1, max_length=5000)
    code: str = Field(default="", max_length=20000)
    language: str = Field(default="auto", max_length=20)
    root: str = Field(default="", max_length=2000)
    file_path: str = Field(default="", max_length=2000)

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return normalize_language(value)


class FileIdentityRequest(RequestBase):
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(default="", max_length=200000)
    language_id: str = Field(default="", max_length=40)


class FileIdentityData(BaseModel):
    path: str
    extension: str = ""
    extension_language: str | None = None
    vscode_language: str | None = None
    detected_language: str | None = None
    language_id: str = ""
    suggested_language_id: str = ""
    suggested_extension: str = ""
    confidence: float = 0.0
    mismatch: bool = False
    active_mismatch: bool = False
    language_id_matches: bool = True
    probes: dict = Field(default_factory=dict)


class FileIdentityResponse(BaseModel):
    ok: bool = True
    data: FileIdentityData
    meta: Meta


class SymbolInsightRequest(RequestBase):
    path: str = Field(min_length=1, max_length=1000)
    content: str = Field(default="", max_length=500000)
    language: str = Field(default="auto", max_length=40)
    line: int = Field(default=1, ge=1)
    column: int = Field(default=1, ge=1)
    root: str = Field(default="", max_length=2000)
    symbol: str = Field(default="", max_length=200)
    include_diagnostics: bool = True
    include_context: bool = True
    include_ai: bool = False


class SymbolInsightData(BaseModel):
    found: bool = False
    path: str = ""
    language: str = ""
    language_label: str = ""
    cursor: dict = Field(default_factory=dict)
    word: str = ""
    word_range: dict | None = None
    symbol: dict | None = None
    candidates: list[dict] = Field(default_factory=list)
    enclosing: dict | None = None
    callers: list[dict] = Field(default_factory=list)
    callees: list[dict] = Field(default_factory=list)
    callers_total: int = 0
    callees_total: int = 0
    imports: list[str] = Field(default_factory=list)
    related_files: list[str] = Field(default_factory=list)
    diagnostics: dict | None = None
    context: dict | None = None
    ai: dict | None = None
    notes: list[str] = Field(default_factory=list)


class SymbolInsightResponse(BaseModel):
    ok: bool = True
    data: SymbolInsightData
    meta: Meta


class SymbolOutlineRequest(RequestBase):
    path: str = Field(min_length=1, max_length=1000)
    content: str = Field(default="", max_length=500000)
    language: str = Field(default="auto", max_length=40)
    root: str = Field(default="", max_length=2000)
    top_level: bool = True


class SymbolOutlineData(BaseModel):
    path: str = ""
    language: str = ""
    language_label: str = ""
    items: list[dict] = Field(default_factory=list)
    parser: str = ""
    notes: list[str] = Field(default_factory=list)


class SymbolOutlineResponse(BaseModel):
    ok: bool = True
    data: SymbolOutlineData
    meta: Meta


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------


class Meta(BaseModel):
    provider: Literal["llm", "offline"]
    model: str
    elapsed_ms: int
    warnings: list[str] = Field(default_factory=list)
    fallback: bool = False
    requested_provider: str = "auto"
    attempts: list[dict] = Field(default_factory=list)
    fallback_used: bool = False
    provider_id: str = ""
    context: dict = Field(default_factory=dict)


class Step(BaseModel):
    title: str
    detail: str


class KnowledgeRef(BaseModel):
    id: str
    title: str
    content: str
    source: str


class GenerateData(BaseModel):
    title: str
    code: str
    explanation: str
    language: str
    language_label: str
    task: str
    from_template: bool = False
    steps: list[Step] = Field(default_factory=list)
    follow_ups: list[str] = Field(default_factory=list)
    retrieval: list[KnowledgeRef] = Field(default_factory=list)


class GenerateResponse(BaseModel):
    ok: bool = True
    data: GenerateData
    meta: Meta


class CompletionSuggestion(BaseModel):
    label: str
    text: str
    detail: str = ""


class CompleteData(BaseModel):
    completion: str = ""
    suggestions: list[CompletionSuggestion] = Field(default_factory=list)
    naming_tips: list[str] = Field(default_factory=list)
    language: str
    language_label: str
    from_template: bool = False


class CompleteResponse(BaseModel):
    ok: bool = True
    data: CompleteData
    meta: Meta


class ReviewIssue(BaseModel):
    severity: Literal["critical", "high", "medium", "low", "info"]
    file: str = ""
    line: int = 0
    category: str = "general"
    title: str
    message: str
    suggestion: str
    source: str = "static"


class ReviewData(BaseModel):
    score: int = Field(ge=0, le=100)
    summary: str
    file_path: str = ""
    issues: list[ReviewIssue] = Field(default_factory=list)
    optimizations: list[str] = Field(default_factory=list)
    metrics: dict = Field(default_factory=dict)
    notes: str = ""
    refactor_note: str = ""
    language: str
    language_label: str


class ReviewResponse(BaseModel):
    ok: bool = True
    data: ReviewData
    meta: Meta


class ExplainPoint(BaseModel):
    file: str = ""
    line: int = 0
    text: str


class ExplainData(BaseModel):
    summary: str
    file_path: str = ""
    points: list[ExplainPoint] = Field(default_factory=list)
    complexity: str = ""
    language: str
    language_label: str


class ExplainResponse(BaseModel):
    ok: bool = True
    data: ExplainData
    meta: Meta


class TestsData(BaseModel):
    title: str
    test_code: str
    file_path: str = ""
    framework: str
    cases: list[str] = Field(default_factory=list)
    how_to_run: str
    task: str = "generic"
    from_template: bool = False
    notes: str = ""
    language: str
    language_label: str


class TestsResponse(BaseModel):
    ok: bool = True
    data: TestsData
    meta: Meta


class DocsData(BaseModel):
    title: str
    doc_markdown: str
    file_path: str = ""
    format: str = "markdown"
    api_count: int = 0
    notes: str = ""
    language: str
    language_label: str


class DocsResponse(BaseModel):
    ok: bool = True
    data: DocsData
    meta: Meta


class DiagnoseLocation(BaseModel):
    name: str = ""
    file: str = ""
    line: int = 0
    end_line: int = 0
    kind: str = ""


class DiagnoseCause(BaseModel):
    cause: str
    confidence: float = Field(ge=0, le=1)
    explanation: str
    locations: list[DiagnoseLocation] = Field(default_factory=list)


class DiagnoseExample(BaseModel):
    before: str
    after: str


class DiagnoseExampleFile(BaseModel):
    file: str = ""
    function: str = ""
    line: int = 0
    before: str
    after: str


class DiagnosePathStep(BaseModel):
    title: str
    detail: str
    evidence: str = ""
    locations: list[DiagnoseLocation] = Field(default_factory=list)


class DiagnoseData(BaseModel):
    summary: str
    file_path: str = ""
    locations: list[DiagnoseLocation] = Field(default_factory=list)
    likely_causes: list[DiagnoseCause] = Field(default_factory=list)
    error_path: list[DiagnosePathStep] = Field(default_factory=list)
    fixes: list[str] = Field(default_factory=list)
    fix_locations: list[list[DiagnoseLocation]] = Field(default_factory=list)
    example: DiagnoseExample | None = None
    example_files: list[DiagnoseExampleFile] = Field(default_factory=list)
    beginner_tip: str = ""
    verification: list[str] = Field(default_factory=list)
    checklist: list[str] = Field(default_factory=list)
    focus_line: int | None = None
    focus_file: str = ""
    focus_function: str = ""
    focus_code: str | None = None
    language: str
    language_label: str
    rule_id: str = ""


class DiagnoseResponse(BaseModel):
    ok: bool = True
    data: DiagnoseData
    meta: Meta


class AskData(BaseModel):
    answer: str
    points: list[str] = Field(default_factory=list)
    language: str
    language_label: str


class AskResponse(BaseModel):
    ok: bool = True
    data: AskData
    meta: Meta


class HealthData(BaseModel):
    name: str
    version: str
    permissions: dict = Field(default_factory=dict)
    provider: Literal["llm", "offline"]
    requested_provider: str
    model: str
    llm_ready: bool
    note: str
    languages: list[str]
    features: list[str]
    history_limit: int = 20
    fim: dict = Field(default_factory=dict)
    static_tools: dict = Field(default_factory=dict)
    routes: list[dict] = Field(default_factory=list)
    providers: list[dict] = Field(default_factory=list)


class HealthResponse(BaseModel):
    ok: bool = True
    data: HealthData
    meta: Meta


class HistoryItem(BaseModel):
    id: int
    action: str
    language: str
    title: str
    provider: str
    status: str
    elapsed_ms: int
    created_at: str


class HistoryData(BaseModel):
    items: list[HistoryItem] = Field(default_factory=list)


class AuditItem(BaseModel):
    id: int
    event: str
    method: str = ""
    path: str = ""
    status: int = 0
    client: str = ""
    duration_ms: int = 0
    detail: str = ""
    created_at: str = ""


class AuditData(BaseModel):
    items: list[AuditItem] = Field(default_factory=list)


class AuditResponse(BaseModel):
    ok: bool = True
    data: AuditData
    meta: Meta


class LlmMetricsResponse(BaseModel):
    ok: bool = True
    data: dict = Field(default_factory=dict)
    meta: Meta


class HistoryResponse(BaseModel):
    ok: bool = True
    data: HistoryData
    meta: Meta


class ClearHistoryResponse(BaseModel):
    ok: bool = True
    data: dict
    meta: Meta


# ---------------------------------------------------------------------------
# Multi-file workspace
# ---------------------------------------------------------------------------


class WorkspaceFile(BaseModel):
    """A single file supplied by the VS Code extension or the browser.

    Paths are workspace-relative POSIX paths. Code content is deliberately
    not stripped, because indentation matters for Python and C++ includes.
    """

    model_config = ConfigDict(extra="ignore")
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(default="", max_length=200000)
    language: str = Field(default="auto", max_length=20)

    @field_validator("path")
    @classmethod
    def _path(cls, value: str) -> str:
        raw = (value or "").replace("\\", "/").strip()
        if raw.startswith("/") or re.match(r"^[A-Za-z]:/", raw):
            raise ValueError("文件路径必须是工作区相对路径，不能是绝对路径。")
        parts = []
        for part in raw.split("/"):
            if part in {"", "."}:
                continue
            if part == "..":
                raise ValueError("文件路径不能包含 ..，只允许工作区内的相对路径。")
            parts.append(part)
        if not parts:
            raise ValueError("文件路径不能为空。")
        return "/".join(parts)

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return normalize_language(value)


class WorkspaceReviewRequest(RequestBase):
    files: list[WorkspaceFile] = Field(min_length=1, max_length=80)
    workspace_name: str = Field(default="", max_length=200)
    workspace_path: str = Field(default="", max_length=2000)

    @field_validator("files")
    @classmethod
    def _files(cls, value: list[WorkspaceFile]) -> list[WorkspaceFile]:
        paths = [item.path for item in value]
        if len(set(paths)) != len(paths):
            raise ValueError("同一个路径不能重复载入。")
        total = sum(len(item.content) for item in value)
        if total > 600000:
            raise ValueError("载入文件的总字符数不能超过 600000，请减少文件或拆分检查。")
        return value


class WorkspaceFileInfo(BaseModel):
    path: str
    language: str
    language_label: str
    role: str
    lines: int = 0
    bytes: int = 0
    content: str = ""
    issue_count: int = 0


class WorkspaceIssue(BaseModel):
    severity: Literal["critical", "high", "medium", "low", "info"]
    file: str = ""
    line: int = Field(default=0, ge=0)
    column: int = Field(default=0, ge=0)
    category: str = "project"
    rule_id: str = "project.rule"
    title: str
    message: str
    suggestion: str = ""
    source: str = "static"
    scope: Literal["project", "file"] = "project"
    related_files: list[str] = Field(default_factory=list)


class WorkspaceReviewData(BaseModel):
    summary: str
    score: int = Field(ge=0, le=100)
    workspace_name: str = ""
    workspace_path: str = ""
    issues: list[WorkspaceIssue] = Field(default_factory=list)
    root_causes: list[dict] = Field(default_factory=list)
    metrics: dict = Field(default_factory=dict)
    files: list[WorkspaceFileInfo] = Field(default_factory=list)
    notes: str = ""
    languages: list[str] = Field(default_factory=list)
    session_id: str | None = None


class WorkspaceReviewResponse(BaseModel):
    ok: bool = True
    data: WorkspaceReviewData
    meta: Meta


# ---------------------------------------------------------------------------
# Vivado project diagnosis
# ---------------------------------------------------------------------------


class VivadoReviewRequest(RequestBase):
    xpr_path: str = Field(min_length=1, max_length=2000)
    log_path: str = Field(default="", max_length=2000)
    run_tool: bool = False
    run_simulation: bool = False
    run_simulation_runtime: bool = False
    run_reports: bool = False


class VivadoIssue(BaseModel):
    severity: Literal["critical", "high", "medium", "low", "info"]
    file: str = ""
    file_path: str = ""
    line: int = 0
    column: int = 0
    code: str = ""
    phase: str = ""
    signature: str = ""
    unclassified: bool = False
    blocking: bool = False
    root: bool = False
    cascade_of: str = ""
    column_source: str = ""
    next_steps: list[str] = Field(default_factory=list)
    fix: dict = Field(default_factory=dict)
    related_roots: list[dict] = Field(default_factory=list)
    raw: str = ""
    category: str = "project"
    rule_id: str = "vivado.rule"
    title: str
    message: str
    suggestion: str = ""
    source: str = "vivado"
    scope: str = "project"
    evidence: list[dict] = Field(default_factory=list)
    related_files: list[str] = Field(default_factory=list)
    confidence: str = "high"
    plain: dict = Field(default_factory=dict)


class VivadoReviewData(BaseModel):
    status: Literal["ok", "warn", "error"]
    summary: str
    xpr_path: str
    log_path: str = ""
    project: dict = Field(default_factory=dict)
    issues: list[VivadoIssue] = Field(default_factory=list)
    metrics: dict = Field(default_factory=dict)
    modules: list[dict] = Field(default_factory=list)
    module_graph: dict = Field(default_factory=dict)
    structure: dict = Field(default_factory=dict)
    vivado_version_info: dict = Field(default_factory=dict)
    project_index: dict = Field(default_factory=dict)
    top_module: str = ""
    logs: dict | None = None
    xdc: dict = Field(default_factory=dict)
    tool_run: dict = Field(default_factory=dict)
    simulation_run: dict = Field(default_factory=dict)
    report_run: dict = Field(default_factory=dict)
    artifacts: list[dict] = Field(default_factory=list)
    virtual_board: dict = Field(default_factory=dict)
    notes: str = ""
    plain: dict = Field(default_factory=dict)


class VivadoReviewResponse(BaseModel):
    ok: bool = True
    data: VivadoReviewData
    meta: Meta


class VivadoImplementationRequest(RequestBase):
    xpr_path: str = Field(min_length=1, max_length=2000)


class VivadoImplementationResponse(BaseModel):
    ok: bool = True
    data: dict
    meta: Meta


class VivadoFileRequest(RequestBase):
    file_path: str = Field(min_length=1, max_length=2000)
    xpr_path: str = Field(default="", max_length=2000)


class VivadoFileData(BaseModel):
    status: Literal["ok", "warnings", "error", "unavailable"]
    summary: str = ""
    file: str = ""
    file_path: str = ""
    xpr_path: str = ""
    xpr_error: str = ""
    project: dict = Field(default_factory=dict)
    tool_run: dict = Field(default_factory=dict)
    issues: list[VivadoIssue] = Field(default_factory=list)
    blocking_count: int = 0
    warning_count: int = 0
    include_dir_count: int = 0
    define_count: int = 0
    next_steps: list[str] = Field(default_factory=list)
    notes: str = ""


class VivadoFileResponse(BaseModel):
    ok: bool = True
    data: VivadoFileData
    meta: Meta


class VivadoSourceRequest(RequestBase):
    file: str = Field(min_length=1, max_length=2000)
    xpr_path: str = Field(default="", max_length=2000)
    line: int = Field(default=0, ge=0)
    label: str = Field(default="", max_length=500)


class VivadoSourceData(BaseModel):
    file: str = ""
    file_path: str = ""
    label: str = ""
    line: int = 0
    total_lines: int = 0
    content: str = ""
    language: str = ""
    display_root: str = ""


class VivadoSourceResponse(BaseModel):
    ok: bool = True
    data: VivadoSourceData
    meta: Meta


class VivadoContextRequest(RequestBase):
    xpr_path: str = Field(min_length=1, max_length=2000)
    query: str = Field(default="", max_length=2000)
    log_path: str = Field(default="", max_length=2000)
    max_chars: int = Field(default=6000, ge=500, le=20000)


class VivadoContextData(BaseModel):
    query: str = ""
    max_chars: int = 6000
    used_chars: int = 0
    truncated: bool = False
    top_module: str = ""
    modules: list[dict] = Field(default_factory=list)
    constraints: dict = Field(default_factory=dict)
    root_causes: list[dict] = Field(default_factory=list)
    issues: list[dict] = Field(default_factory=list)
    text: str = ""
    sources: list[dict] = Field(default_factory=list)
    project_index: dict = Field(default_factory=dict)
    retrieval: dict = Field(default_factory=dict)


class VivadoContextResponse(BaseModel):
    ok: bool = True
    data: VivadoContextData
    meta: Meta


class VivadoProjectSummary(BaseModel):
    xpr_path: str
    name: str
    part: str = ""
    top_module: str = ""
    source_count: int = 0
    missing_count: int = 0
    virtual_board: dict = Field(default_factory=dict)


class VivadoProjectsData(BaseModel):
    projects: list[VivadoProjectSummary] = Field(default_factory=list)
    roots: list[str] = Field(default_factory=list)
    vivado_home: str = ""
    run_enabled: bool = True


class VivadoBundleRequest(RequestBase):
    xpr_path: str = Field(min_length=1, max_length=2000)
    bit_path: str = Field(min_length=1, max_length=2000)
    hex_path: str = Field(min_length=1, max_length=2000)
    hwh_path: str = Field(default="", max_length=2000)
    xsa_path: str = Field(default="", max_length=2000)
    confirm: bool = False
    note: str = Field(default="", max_length=500)


class VivadoBundleData(BaseModel):
    status: Literal["ok", "warn", "error"]
    bundle_id: str
    filename: str
    download_url: str
    file_path: str
    size: int
    sha256: str
    mode: Literal["standard", "configured"]
    manifest: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    summary: str = ""


class VivadoBundleResponse(BaseModel):
    ok: bool = True
    data: VivadoBundleData
    meta: Meta


class VivadoProjectsResponse(BaseModel):
    ok: bool = True
    data: VivadoProjectsData
    meta: Meta


class ProviderSettingsRequest(RequestBase):
    """Write-only provider key plus the selected provider profile."""

    api_key: str = Field(
        default="",
        max_length=4096,
        json_schema_extra={"writeOnly": True, "format": "password"},
    )
    model: str = Field(default="", max_length=200)
    base_url: str = Field(default="", max_length=2000)
    api_style: str = Field(default="", max_length=20)


class ProviderTestRequest(RequestBase):
    provider_id: str = Field(min_length=1, max_length=64)
    api_key: str = Field(
        default="",
        max_length=4096,
        json_schema_extra={"writeOnly": True, "format": "password"},
    )
    model: str = Field(default="", max_length=200)
    base_url: str = Field(default="", max_length=2000)
    api_style: str = Field(default="", max_length=20)


class ProviderSettingsResponse(BaseModel):
    ok: bool = True
    data: dict
    meta: Meta


class ProviderTestResponse(BaseModel):
    ok: bool = True
    data: dict
    meta: Meta


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    ok: bool = False
    error: ErrorDetail
