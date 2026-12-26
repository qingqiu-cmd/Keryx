"""FastAPI application entry point for Keryx."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import PROJECT_ROOT, settings
from .ui_language import current_ui_language, ui_language
from .db import HistoryStore
from .schemas import (
    AskRequest,
    LocateRequest,
    AskResponse,
    LocateResponse,
    ClearHistoryResponse,
    CompleteRequest,
    CompleteResponse,
    CompletionCacheResponse,
    CompletionFeedbackRequest,
    CompletionRequest,
    CompletionResponse,
    CompletionStatsResponse,
    DiagnoseRequest,
    DiagnoseResponse,
    DocsRequest,
    DocsResponse,
    ExplainRequest,
    ExplainResponse,
    GenerateRequest,
    GenerateResponse,
    HealthResponse,
    HistoryResponse,
    IndexRequest,
    IndexResponse,
    ReviewRequest,
    ReviewResponse,
    TestsRequest,
    TestsResponse,
    VivadoBundleRequest,
    VivadoBundleResponse,
    VivadoContextRequest,
    VivadoContextResponse,
    VivadoProjectsResponse,
    VivadoReviewRequest,
    VivadoReviewResponse,
    FileIdentityRequest,
    FileIdentityResponse,
    SymbolInsightRequest,
    SymbolInsightResponse,
    SymbolOutlineRequest,
    SymbolOutlineResponse,
    WorkspaceReviewRequest,
    WorkspaceReviewResponse,
)
from .service import KeryxService
from .notfound import install_notfound_handler
from .vivado.bundle import VivadoBundleError
from .vivado.common import VivadoPathError
from .vivado.report import VivadoCancelled

logger = logging.getLogger("keryx")

app = FastAPI(
    title="Keryx API",
    version=settings.version,
    description=(
        "Keryx — The herald of executable thought. "
        "支持自然语言生成、补全、审查、解释、单元测试、API 文档、错误诊断、"
        "多文件项目检查、Vivado 工程诊断/方法学时序/EGO1 打包和 keryx CLI。"
    ),
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

install_notfound_handler(app)

# The product is designed to run on localhost. Do not expose an unauthenticated
# instance to the public internet. CORS is intentionally limited to local
# development origins; non-browser clients (IDE extensions) are unaffected.
@app.middleware("http")
async def keryx_ui_language_middleware(request: Request, call_next):
    requested = (request.headers.get("x-keryx-ui-language") or "").strip().lower()
    token = ui_language.set("en" if requested.startswith("en") else "zh")
    try:
        return await call_next(request)
    finally:
        ui_language.reset(token)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"https?://(?:localhost|127\.0\.0\.1)(?::\d+)?$|vscode-webview://.*",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = HistoryStore(settings.database_path)
service = KeryxService(settings, store)

app.mount(
    "/static",
    StaticFiles(directory=settings.static_dir),
    name="static",
)


VALIDATION_MESSAGE_EN = {
    "文件路径必须是工作区相对路径，不能是绝对路径。": "File paths must be workspace-relative, not absolute.",
    "文件路径不能包含 ..，只允许工作区内的相对路径。": "File paths cannot contain ..; only workspace-relative paths are allowed.",
    "文件路径不能为空。": "A file path cannot be empty.",
    "同一个路径不能重复载入。": "The same path cannot be loaded twice.",
    "载入文件的总字符数不能超过 600000，请减少文件或拆分检查。": "The total characters of loaded files cannot exceed 600000; reduce files or split the check.",
}


def ui_error(zh: str, en: str) -> str:
    return en if current_ui_language() == "en" else zh


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = exc.errors()
    first = errors[0] if errors else {}
    location = ".".join(
        str(part) for part in first.get("loc", []) if part not in {"body", "query", "path"}
    )
    message = str(first.get("msg") or "")
    for zh, en in VALIDATION_MESSAGE_EN.items():
        if zh in message:
            message = message.replace(zh, en)
            break
    if not message:
        message = ui_error("请求参数不合法", "Invalid request parameters.")
    if location:
        message = f"{location}: {message}"
    return JSONResponse(
        status_code=422,
        content={
            "ok": False,
            "error": {"code": "validation_error", "message": message},
        },
    )


@app.exception_handler(VivadoPathError)
async def vivado_path_exception_handler(
    request: Request, exc: VivadoPathError
) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content={
            "ok": False,
            "error": {"code": "vivado_path_error", "message": str(exc)},
        },
    )


@app.exception_handler(VivadoBundleError)
async def vivado_bundle_exception_handler(
    request: Request, exc: VivadoBundleError
) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content={
            "ok": False,
            "error": {"code": "vivado_bundle_error", "message": str(exc)},
        },
    )


@app.exception_handler(Exception)
async def internal_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled API error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "ok": False,
            "error": {
                "code": "internal_error",
                "message": ui_error(
                    "服务内部错误。请查看后端日志；如果是模型调用问题，可先切换到离线演示模式。",
                    "Internal server error. Check the backend logs; if it is a model-call problem, try the offline demo mode.",
                ),
            },
        },
    )


@app.get("/workspace", include_in_schema=False)
def workspace() -> FileResponse:
    """The Keryx tool workbench (hash routes such as #generate)."""
    return FileResponse(
        settings.static_dir / "index.html",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/", include_in_schema=False)
def index(request: Request) -> FileResponse:
    """Public cover at the root; preserve IDE deep links to the workbench."""
    if request.query_params.get("workspace"):
        return FileResponse(
            settings.static_dir / "index.html",
            headers={"Cache-Control": "no-cache"},
        )
    return FileResponse(
        settings.static_dir / "cover.html",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/robots.txt", include_in_schema=False)
def robots(request: Request) -> PlainTextResponse:
    base = str(request.base_url).rstrip("/")
    return PlainTextResponse(
        "User-agent: *\n"
        "Allow: /\n"
        "Allow: /api/docs\n"
        "Disallow: /workspace\n"
        "Disallow: /api/\n"
        f"Sitemap: {base}/sitemap.xml\n",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap(request: Request) -> Response:
    base = str(request.base_url).rstrip("/")
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{base}/</loc><changefreq>weekly</changefreq><priority>1.0</priority></url>\n"
        f"  <url><loc>{base}/api/docs</loc><changefreq>monthly</changefreq><priority>0.4</priority></url>\n"
        "</urlset>\n"
    )
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "no-cache"})


@app.get("/favicon.svg", include_in_schema=False)
def favicon() -> FileResponse:
    # Compatibility alias: older pages and bookmarks may still request .svg.
    return FileResponse(settings.static_dir / "favicon.png", media_type="image/png")


@app.get("/favicon.png", include_in_schema=False)
def favicon_png() -> FileResponse:
    return FileResponse(settings.static_dir / "favicon.png", media_type="image/png")


def _workspace_context(request, query: str) -> str:
    root = getattr(request, "root", "")
    file_path = getattr(request, "file_path", "")
    if not root:
        return ""
    return service.workspace_context(
        root,
        file_path,
        query,
        max_chars=4000,
    )


@app.get("/api/health", response_model=HealthResponse, tags=["系统"])
def health():
    data, meta = service.health()
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/generate", response_model=GenerateResponse, tags=["代码生成"])
def generate(request: GenerateRequest):
    context = request.context
    if request.xpr_path:
        project, _ = service.vivado_context(request.xpr_path, request.prompt, max_chars=6000)
        context = (
            "<project_context>\n"
            + str(project.get("text") or "")
            + "\n</project_context>\n\n"
            + context
        ).strip()
    workspace = _workspace_context(request, request.prompt + "\n" + context)
    if workspace:
        context = (context + "\n\n<workspace_context>\n" + workspace + "\n</workspace_context>").strip()
    data, meta = service.generate(request.prompt, request.language, context)
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/complete", response_model=CompleteResponse, tags=["代码补全"])
def complete(request: CompleteRequest):
    data, meta = service.complete(request.code, request.language)
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/index", response_model=IndexResponse, tags=["代码补全"])
def index_workspace(request: IndexRequest):
    data, meta = service.index_workspace(
        request.root,
        [file.model_dump() for file in request.files],
        replace=request.replace,
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/completion", response_model=CompletionResponse, tags=["代码补全"])
def completion(request: CompletionRequest):
    data, meta = service.completion(
        request.prefix,
        request.suffix,
        request.language,
        request.file_path,
        request.root,
        request.max_tokens,
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/completion/feedback", response_model=CompletionStatsResponse, tags=["代码补全"])
def completion_feedback(request: CompletionFeedbackRequest):
    data, meta = service.completion_feedback(
        request.accepted, request.mode, request.model
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/completion/cache/clear", response_model=CompletionCacheResponse, tags=["代码补全"])
def completion_cache_clear():
    data, meta = service.completion_cache_info(clear=True)
    return {"ok": True, "data": data, "meta": meta}


@app.get("/api/completion/stats", response_model=CompletionStatsResponse, tags=["代码补全"])
def completion_stats():
    data = service.completion_stats.snapshot()
    meta = service._meta("offline", "keep-rate", __import__("time").perf_counter(), [], False)
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/ask", response_model=AskResponse, tags=["快捷问答"])
def ask(request: AskRequest):
    workspace = _workspace_context(request, request.question + "\n" + request.code)
    data, meta = service.ask(
        request.question, request.language, request.code, workspace
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/review", response_model=ReviewResponse, tags=["代码审查"])
def review(request: ReviewRequest):
    project_context = ""
    if request.xpr_path:
        project, _ = service.vivado_context(
            request.xpr_path,
            "代码审查 " + request.code[:800],
            max_chars=6000,
        )
        project_context = str(project.get("text") or "")
    workspace = _workspace_context(request, request.code)
    if workspace:
        project_context = (project_context + "\n\n" + workspace).strip()
    data, meta = service.review(request.code, request.language, project_context)
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/explain", response_model=ExplainResponse, tags=["代码解释"])
def explain(request: ExplainRequest):
    data, meta = service.explain(
        request.code, request.language, _workspace_context(request, request.code)
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/tests", response_model=TestsResponse, tags=["单元测试"])
def tests(request: TestsRequest):
    data, meta = service.tests(
        request.code,
        request.language,
        request.requirement,
        _workspace_context(request, request.code + "\n" + request.requirement),
        request.file_path,
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/docs", response_model=DocsResponse, tags=["API 文档"])
def docs(request: DocsRequest):
    data, meta = service.docs(
        request.code, request.language, _workspace_context(request, request.code)
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/diagnose/locate", response_model=LocateResponse, tags=["错误诊断"])
def locate_diagnose(request: LocateRequest):
    data, meta = service.locate_error(request.error, request.root)
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/diagnose", response_model=DiagnoseResponse, tags=["错误诊断"])
def diagnose(request: DiagnoseRequest):
    data, meta = service.diagnose(
        request.error,
        request.code,
        request.language,
        _workspace_context(request, request.error + "\n" + request.code),
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/file/identity", response_model=FileIdentityResponse, tags=["项目检查"])
def file_identity(request: FileIdentityRequest):
    data, meta = service.file_identity(request.path, request.content, request.language_id)
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/symbol/outline", response_model=SymbolOutlineResponse, tags=["光标上下文"])
def symbol_outline(request: SymbolOutlineRequest):
    data, meta = service.symbol_outline(
        path=request.path,
        content=request.content,
        language=request.language,
        root=request.root,
        top_level=request.top_level,
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/symbol/insight", response_model=SymbolInsightResponse, tags=["光标上下文"])
def symbol_insight(request: SymbolInsightRequest):
    data, meta = service.symbol_insight(
        path=request.path,
        content=request.content,
        language=request.language,
        line=request.line,
        column=request.column,
        root=request.root,
        symbol=request.symbol,
        include_diagnostics=request.include_diagnostics,
        include_context=request.include_context,
        include_ai=request.include_ai,
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/workspace/review", response_model=WorkspaceReviewResponse, tags=["项目检查"])
def workspace_review(request: WorkspaceReviewRequest):
    data, meta = service.workspace_review([file.model_dump() for file in request.files])
    return {"ok": True, "data": data, "meta": meta}


@app.get(
    "/api/workspace/sessions/{session_id}",
    response_model=WorkspaceReviewResponse,
    tags=["项目检查"],
)
def workspace_session(session_id: str):
    result = service.workspace_session(session_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=ui_error(
                "项目会话不存在或已过期。请在 VS Code 中重新运行项目检查。",
                "The project session does not exist or has expired. Re-run the project check in VS Code.",
            ),
        )
    data, meta = result
    return {"ok": True, "data": data, "meta": meta}


@app.get("/api/vivado/projects", response_model=VivadoProjectsResponse, tags=["Vivado 工程"])
def vivado_projects():
    data, meta = service.vivado_projects()
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/vivado/review", response_model=VivadoReviewResponse, tags=["Vivado 工程"])
def vivado_review(request: VivadoReviewRequest):
    data, meta = service.vivado_review(
        request.xpr_path, request.log_path, request.run_tool, request.run_reports
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/vivado/review/stream", tags=["Vivado 工程"])
async def vivado_review_stream(request: VivadoReviewRequest, http_request: Request):
    queue: asyncio.Queue = asyncio.Queue()
    cancel = threading.Event()
    loop = asyncio.get_running_loop()

    def emit(event: str, payload: dict) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, (event, payload))
        except RuntimeError:
            pass

    def progress(event: str, payload: dict) -> None:
        emit(event, payload)

    def run() -> None:
        try:
            data, meta = service.vivado_review(
                request.xpr_path,
                request.log_path,
                request.run_tool,
                request.run_reports,
                progress=progress,
                cancel_event=cancel,
            )
            emit("result", {"ok": True, "data": data, "meta": meta})
        except VivadoCancelled:
            emit("cancelled", {"message": "检查已取消。"})
        except Exception as exc:  # keep the event stream readable
            logger.exception("Vivado streaming review failed")
            emit("error", {"message": str(exc)})
        finally:
            emit("done", {})

    threading.Thread(target=run, daemon=True).start()

    async def events():
        try:
            while True:
                if await http_request.is_disconnected():
                    cancel.set()
                    break
                try:
                    event, payload = await asyncio.wait_for(queue.get(), timeout=10.0)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                if event == "done":
                    break
                yield f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        finally:
            cancel.set()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/vivado/context", response_model=VivadoContextResponse, tags=["Vivado 工程"])
def vivado_context(request: VivadoContextRequest):
    data, meta = service.vivado_context(
        request.xpr_path,
        request.query,
        request.log_path,
        request.max_chars,
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/vivado/bundle", response_model=VivadoBundleResponse, tags=["Vivado 工程"])
def vivado_bundle(request: VivadoBundleRequest):
    data, meta = service.vivado_bundle(
        request.xpr_path,
        request.bit_path,
        request.hex_path,
        hwh_path=request.hwh_path,
        xsa_path=request.xsa_path,
        confirm=request.confirm,
        note=request.note,
    )
    return {"ok": True, "data": data, "meta": meta}


@app.get("/api/vivado/bundles/{bundle_id}", tags=["Vivado 工程"])
def download_vivado_bundle(bundle_id: str):
    if not re.fullmatch(r"[a-f0-9]{16}", bundle_id):
        raise HTTPException(status_code=404, detail="bundle not found")
    path = PROJECT_ROOT / "data" / "vivado_bundles" / f"{bundle_id}.zip"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="bundle not found")
    return FileResponse(
        path,
        media_type="application/zip",
        filename=f"keryx-ego1-{bundle_id}.zip",
    )


@app.get("/api/history", response_model=HistoryResponse, tags=["历史记录"])
def history(limit: int = 20):
    data, meta = service.history(limit)
    return {"ok": True, "data": data, "meta": meta}


@app.delete("/api/history", response_model=ClearHistoryResponse, tags=["历史记录"])
def clear_history():
    data, meta = service.clear_history()
    return {"ok": True, "data": data, "meta": meta}

