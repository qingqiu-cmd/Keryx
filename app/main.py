"""FastAPI application entry point for Keryx."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
import threading
import time
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import PROJECT_ROOT, settings
from .ui_language import current_ui_language, ui_language
from .db import HistoryStore
from .security import SlidingWindowRateLimiter
from .vivado.context import should_attach_vivado_context
from .schemas import (
    AskRequest,
    AuditResponse,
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
    ProviderSettingsRequest,
    ProviderSettingsResponse,
    ProviderTestRequest,
    ProviderTestResponse,
    LlmMetricsResponse,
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
    VivadoFileRequest,
    VivadoFileResponse,
    VivadoImplementationRequest,
    VivadoImplementationResponse,
    VivadoProjectsResponse,
    VivadoReviewRequest,
    VivadoReviewResponse,
    VivadoSourceRequest,
    VivadoSourceResponse,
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
from .llm import LLMClient, LLMError
from .utils import redact_secrets
from .provider_settings import (
    ProviderSettingsError,
    ProviderVaultError,
    SecureStorageUnavailable,
    apply_saved_provider_settings,
    delete_provider_settings,
    load_provider_vault,
    provider_settings_payload,
    resolve_test_provider,
    save_provider_settings,
    secure_storage_available,
)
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
    docs_url=None,
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

install_notfound_handler(app)

# The product is designed to run on localhost. Do not expose an unauthenticated
# instance to the public internet.  Authentication is optional (KERYX_API_TOKEN);
# CORS is intentionally limited to configured local workbench origins and VS Code
# webviews.  Non-browser clients such as the IDE extension are unaffected by CORS.
@app.middleware("http")
async def keryx_ui_language_middleware(request: Request, call_next):
    requested = (request.headers.get("x-keryx-ui-language") or "").strip().lower()
    token = ui_language.set("en" if requested.startswith("en") else "zh")
    try:
        return await call_next(request)
    finally:
        ui_language.reset(token)


rate_limiter = SlidingWindowRateLimiter()


def _write_audit(
    event: str,
    request: Request,
    status: int,
    started: float,
    client: str,
    detail: str = "",
) -> None:
    # Security events are always recorded; ordinary requests follow audit_enabled.
    if event == "request" and not settings.audit_enabled:
        return
    try:
        store.audit_add(
            event=event,
            method=request.method,
            path=request.url.path,
            status=status,
            client=client,
            duration_ms=max(0, int((time.perf_counter() - started) * 1000)),
            detail=detail,
        )
    except Exception:
        logger.exception("audit log write failed")


@app.middleware("http")
async def keryx_security_middleware(request: Request, call_next):
    path = request.url.path
    if (
        request.method == "OPTIONS"
        or path == "/api/health"
        or not path.startswith("/api/")
    ):
        return await call_next(request)
    client = request.client.host if request.client else "unknown"
    started = time.perf_counter()
    limit = max(0, int(settings.http_rate_limit_per_minute or 0))
    if limit > 0 and not rate_limiter.allow(client, limit):
        _write_audit("rate_limited", request, 429, started, client, f"limit={limit}/min")
        return JSONResponse(
            status_code=429,
            content={
                "ok": False,
                "error": {
                    "code": "rate_limited",
                    "message": ui_error(
                        "请求过于频繁，请稍后重试。",
                        "Too many requests; retry later.",
                    ),
                },
            },
            headers={"Retry-After": "60"},
        )
    if settings.api_token:
        authorization = request.headers.get("authorization") or ""
        supplied = (
            authorization[7:].strip()
            if authorization.lower().startswith("bearer ")
            else (request.headers.get("x-keryx-token") or "").strip()
        )
        if not supplied or not secrets.compare_digest(supplied, settings.api_token):
            detail = "missing token" if not supplied else "invalid token"
            _write_audit("auth_failure", request, 401, started, client, detail)
            return JSONResponse(
                status_code=401,
                content={
                    "ok": False,
                    "error": {
                        "code": "unauthorized",
                        "message": ui_error(
                            "需要有效的 API Token。",
                            "A valid API token is required.",
                        ),
                    },
                },
            )
    response = await call_next(request)
    if settings.audit_enabled:
        _write_audit("request", request, response.status_code, started, client)
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-Keryx-Token",
        "X-Keryx-UI-Language",
        "Accept",
    ],
)

store = HistoryStore(settings.database_path)
service = KeryxService(settings, store)
# A saved provider profile (encrypted in the local DPAPI vault) overrides the
# environment-based provider/key at startup.  Environments without DPAPI keep
# using the existing .env values.
apply_saved_provider_settings(service, settings)


@app.on_event("startup")
def _warm_fim_on_startup() -> None:
    if not (settings.fim_warm_on_start and settings.fim_enabled):
        return
    threading.Thread(
        target=service.fim.warm,
        name="keryx-fim-warm",
        daemon=True,
    ).start()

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
    "索引文件总字符数不能超过 4000000，请减少文件或分批索引。": "The total characters of index files cannot exceed 4000000; reduce files or index in batches.",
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


@app.get("/api/docs", include_in_schema=False)
def swagger_ui() -> HTMLResponse:
    """Serve Swagger UI with local assets.

    FastAPI's default points at jsDelivr. Local installs can block that CDN,
    which leaves a blank page even though the API is healthy. Keeping the
    assets under /static makes the docs usable offline and on the LAN.
    """
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{app.title} - Swagger UI",
        swagger_js_url="/static/vendor/swagger-ui/swagger-ui-bundle.js",
        swagger_css_url="/static/vendor/swagger-ui/swagger-ui.css",
        swagger_favicon_url="/static/favicon.png",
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
    if any(
        request.query_params.get(name)
        for name in ("workspace", "sidebar", "vivado")
    ):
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


_PROVIDER_ERROR_EN = {
    "未知的模型提供商。": "Unknown model provider.",
    "请填写 API Key。": "Enter an API key.",
    "请填写该提供商的 API Key。": "Enter an API key for this provider.",
    "API 协议只支持 openai 或 anthropic。": "API style must be openai or anthropic.",
    "Base URL 必须是 http 或 https 地址。": "Base URL must be an http or https address.",
    "模型名称不能为空。": "The model name is required.",
    "当前环境无法访问 Windows DPAPI。": "Windows DPAPI is unavailable in this environment.",
    "本机凭据库无法读取。": "The local credential vault could not be read.",
    "本机凭据库无法写入。": "The local credential vault could not be written.",
    "本机凭据库内容无法解密。": "The local credential vault could not be decrypted.",
    "本机凭据库内容无法解析。": "The local credential vault could not be parsed.",
    "本机凭据库格式不正确。": "The local credential vault has an invalid format.",
}


def _provider_error(exc: Exception) -> str:
    message = str(exc)
    return ui_error(message, _PROVIDER_ERROR_EN.get(message, "Unable to update provider settings."))


def _provider_meta(provider: str, model: str, elapsed_ms: int = 0) -> dict:
    return {
        "provider": provider if provider in {"llm", "offline"} else "offline",
        "model": model,
        "elapsed_ms": elapsed_ms,
    }


def _provider_storage_state() -> tuple[dict, bool, str]:
    available = secure_storage_available()
    error = ""
    try:
        vault = load_provider_vault()
    except SecureStorageUnavailable:
        vault = {"version": 1, "active": "", "providers": {}}
        error = "Windows DPAPI is unavailable in this environment."
    except ProviderVaultError as exc:
        vault = {"version": 1, "active": "", "providers": {}}
        error = str(exc)
    return vault, available, error


@app.get("/api/settings/providers", response_model=ProviderSettingsResponse, tags=["设置"])
def provider_settings(http_response: Response):
    http_response.headers["Cache-Control"] = "no-store"
    vault, available, storage_error = _provider_storage_state()
    data = provider_settings_payload(
        service.settings,
        settings,
        vault,
        secure_storage=available,
        storage_error=storage_error,
    )
    meta = _provider_meta(service.settings.active_provider, service.settings.llm_model)
    return {"ok": True, "data": data, "meta": meta}


@app.put(
    "/api/settings/providers/{provider_id}",
    response_model=ProviderSettingsResponse,
    tags=["设置"],
)
def provider_settings_save(
    provider_id: str, request: ProviderSettingsRequest, http_response: Response
):
    http_response.headers["Cache-Control"] = "no-store"
    try:
        vault = save_provider_settings(
            provider_id,
            api_key=request.api_key,
            model=request.model,
            base_url=request.base_url,
            api_style=request.api_style,
        )
    except ProviderSettingsError as exc:
        raise HTTPException(status_code=400, detail=_provider_error(exc)) from exc
    apply_saved_provider_settings(service, settings)
    data = provider_settings_payload(
        service.settings,
        settings,
        vault,
        secure_storage=True,
    )
    meta = _provider_meta(service.settings.active_provider, service.settings.llm_model)
    return {"ok": True, "data": data, "meta": meta}


@app.delete(
    "/api/settings/providers/{provider_id}",
    response_model=ProviderSettingsResponse,
    tags=["设置"],
)
def provider_settings_delete(provider_id: str, http_response: Response):
    http_response.headers["Cache-Control"] = "no-store"
    try:
        vault = delete_provider_settings(provider_id)
    except ProviderSettingsError as exc:
        raise HTTPException(status_code=400, detail=_provider_error(exc)) from exc
    apply_saved_provider_settings(service, settings)
    data = provider_settings_payload(
        service.settings,
        settings,
        vault,
        secure_storage=True,
    )
    meta = _provider_meta(service.settings.active_provider, service.settings.llm_model)
    return {"ok": True, "data": data, "meta": meta}


@app.post(
    "/api/settings/providers/test",
    response_model=ProviderTestResponse,
    tags=["设置"],
)
def provider_settings_test(request: ProviderTestRequest, http_response: Response):
    http_response.headers["Cache-Control"] = "no-store"
    try:
        resolved = resolve_test_provider(
            request.provider_id,
            api_key=request.api_key,
            model=request.model,
            base_url=request.base_url,
            api_style=request.api_style,
        )
    except ProviderSettingsError as exc:
        raise HTTPException(status_code=400, detail=_provider_error(exc)) from exc
    started = time.perf_counter()
    try:
        LLMClient(service.settings).probe(
            model=resolved["model"],
            base_url=resolved["base_url"],
            api_key=resolved["api_key"],
            api_style=resolved["api_style"],
        )
    except LLMError as exc:
        detail = redact_secrets(" ".join(str(exc).split()))
        raise HTTPException(
            status_code=400,
            detail=ui_error(
                f"连接失败：{detail}",
                f"Connection failed: {detail}",
            ),
        ) from exc
    elapsed = max(0, int((time.perf_counter() - started) * 1000))
    data = {
        "connected": True,
        "message": ui_error("连接成功。", "Connected."),
        "provider": request.provider_id,
        "model": resolved["model"],
        "elapsed_ms": elapsed,
    }
    meta = _provider_meta("llm", resolved["model"], elapsed)
    return {"ok": True, "data": data, "meta": meta}


@app.get("/api/metrics/llm", response_model=LlmMetricsResponse, tags=["系统"])
def llm_metrics(days: int = Query(7, ge=1, le=90)):
    data, meta = service.llm_metrics(days)
    return {"ok": True, "data": data, "meta": meta}


@app.get("/api/audit", response_model=AuditResponse, tags=["系统"])
def audit(limit: int = Query(100, ge=1, le=500)):
    data = {"items": store.audit_list(limit)}
    meta = service._meta("offline", "audit", time.perf_counter(), [], False)
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/generate", response_model=GenerateResponse, tags=["代码生成"])
def generate(request: GenerateRequest):
    context = request.context
    vivado_info = {"included": False, "elapsed_ms": 0, "reason": ""}
    if request.xpr_path and should_attach_vivado_context(request.language, request.prompt):
        context_started = time.perf_counter()
        project, _ = service.vivado_context(
            request.xpr_path, request.prompt, max_chars=2500
        )
        context_elapsed = max(0, int((time.perf_counter() - context_started) * 1000))
        context = (
            "<project_context>\n"
            + str(project.get("text") or "")
            + "\n</project_context>\n\n"
            + context
        ).strip()
        retrieval = project.get("retrieval") or {}
        vivado_info = {
            "included": True,
            "elapsed_ms": context_elapsed,
            "report_cache_hit": bool(retrieval.get("cache_hit")),
            "analysis_ms": int(retrieval.get("analysis_ms") or 0),
            "ranking_ms": int(retrieval.get("ranking_ms") or 0),
            "max_chars": 2500,
            "used_chars": int(project.get("used_chars") or 0),
            "truncated": bool(project.get("truncated")),
        }
    elif request.xpr_path:
        vivado_info = {
            "included": False,
            "elapsed_ms": 0,
            "reason": "language_or_prompt",
        }
    workspace_started = time.perf_counter()
    workspace = _workspace_context(request, request.prompt + "\n" + context)
    workspace_elapsed = max(0, int((time.perf_counter() - workspace_started) * 1000))
    if workspace:
        context = (context + "\n\n<workspace_context>\n" + workspace + "\n</workspace_context>").strip()
    data, meta = service.generate(request.prompt, request.language, context)
    meta["context"] = {
        "vivado": vivado_info,
        "workspace": {
            "included": bool(workspace),
            "elapsed_ms": workspace_elapsed,
            "max_chars": 4000,
        },
    }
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


@app.post("/api/completion/stream", tags=["代码补全"])
async def completion_stream(request: CompletionRequest, http_request: Request):
    queue: asyncio.Queue = asyncio.Queue()
    cancel = threading.Event()
    loop = asyncio.get_running_loop()

    def emit(event: str, payload: dict) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, (event, payload))
        except RuntimeError:
            pass

    def on_stream(event: str, text: str) -> None:
        emit(event, {"text": text})

    def run() -> None:
        try:
            data, meta = service.completion(
                request.prefix,
                request.suffix,
                request.language,
                request.file_path,
                request.root,
                request.max_tokens,
                stream_callback=on_stream,
                cancel_event=cancel,
            )
            emit("result", {"data": data, "meta": meta})
        except Exception as exc:  # keep the stream readable
            logger.exception("completion streaming failed")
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


@app.post("/api/ask/stream", tags=["快捷问答"])
async def ask_stream(request: AskRequest, http_request: Request):
    workspace = _workspace_context(request, request.question + "\n" + request.code)
    queue: asyncio.Queue = asyncio.Queue()
    cancel = threading.Event()
    loop = asyncio.get_running_loop()

    def emit(event: str, payload: dict) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, (event, payload))
        except RuntimeError:
            pass

    def run() -> None:
        try:
            for item in service.ask_stream(
                request.question,
                request.language,
                request.code,
                workspace,
                cancel_event=cancel,
            ):
                event = str(item.get("event") or "message")
                payload = {key: value for key, value in item.items() if key != "event"}
                emit(event, payload)
        except Exception as exc:  # keep the stream readable
            logger.exception("ask streaming failed")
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


@app.post("/api/review", response_model=ReviewResponse, tags=["代码审查"])
def review(request: ReviewRequest):
    project_context = ""
    vivado_info = {"included": False, "elapsed_ms": 0, "reason": ""}
    if request.xpr_path and should_attach_vivado_context(request.language, ""):
        context_started = time.perf_counter()
        project, _ = service.vivado_context(
            request.xpr_path,
            "代码审查 " + request.code[:800],
            max_chars=4000,
        )
        context_elapsed = max(0, int((time.perf_counter() - context_started) * 1000))
        project_context = str(project.get("text") or "")
        retrieval = project.get("retrieval") or {}
        vivado_info = {
            "included": True,
            "elapsed_ms": context_elapsed,
            "report_cache_hit": bool(retrieval.get("cache_hit")),
            "analysis_ms": int(retrieval.get("analysis_ms") or 0),
            "ranking_ms": int(retrieval.get("ranking_ms") or 0),
            "max_chars": 4000,
            "used_chars": int(project.get("used_chars") or 0),
            "truncated": bool(project.get("truncated")),
        }
    elif request.xpr_path:
        vivado_info = {
            "included": False,
            "elapsed_ms": 0,
            "reason": "language_or_prompt",
        }
    workspace_started = time.perf_counter()
    workspace = _workspace_context(request, request.code)
    workspace_elapsed = max(0, int((time.perf_counter() - workspace_started) * 1000))
    if workspace:
        project_context = (project_context + "\n\n" + workspace).strip()
    data, meta = service.review(
        request.code, request.language, project_context, request.file_path
    )
    meta["context"] = {
        "vivado": vivado_info,
        "workspace": {
            "included": bool(workspace),
            "elapsed_ms": workspace_elapsed,
            "max_chars": 4000,
        },
    }
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/explain", response_model=ExplainResponse, tags=["代码解释"])
def explain(request: ExplainRequest):
    data, meta = service.explain(
        request.code,
        request.language,
        _workspace_context(request, request.code),
        request.file_path,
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
        request.code,
        request.language,
        _workspace_context(request, request.code),
        request.file_path,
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
        root=request.root,
        file_path=request.file_path,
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
    data, meta = service.workspace_review(
        [file.model_dump() for file in request.files],
        workspace_name=request.workspace_name,
        workspace_path=request.workspace_path,
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/workspace/load", response_model=WorkspaceReviewResponse, tags=["项目检查"])
def workspace_load(request: WorkspaceReviewRequest):
    data, meta = service.workspace_load(
        [file.model_dump() for file in request.files],
        workspace_name=request.workspace_name,
        workspace_path=request.workspace_path,
    )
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


@app.post("/api/vivado/file", response_model=VivadoFileResponse, tags=["Vivado 工程"])
def vivado_file(request: VivadoFileRequest):
    try:
        data, meta = service.vivado_file(request.file_path, request.xpr_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/vivado/source", response_model=VivadoSourceResponse, tags=["Vivado 工程"])
def vivado_source(request: VivadoSourceRequest):
    try:
        data, meta = service.vivado_source(
            request.file,
            xpr_path=request.xpr_path,
            line=request.line,
            label=request.label,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/vivado/implementation", response_model=VivadoImplementationResponse, tags=["Vivado 工程"])
def vivado_implementation(request: VivadoImplementationRequest):
    data, meta = service.vivado_implementation(request.xpr_path)
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/vivado/review", response_model=VivadoReviewResponse, tags=["Vivado 工程"])
def vivado_review(request: VivadoReviewRequest):
    data, meta = service.vivado_review(
        request.xpr_path,
        request.log_path,
        request.run_tool,
        request.run_simulation,
        request.run_simulation_runtime,
        request.run_reports,
    )
    return {"ok": True, "data": data, "meta": meta}


@app.post("/api/vivado/review/stream", tags=["Vivado 工程"])
async def vivado_review_stream(request: VivadoReviewRequest, http_request: Request):
    queue: asyncio.Queue = asyncio.Queue()
    cancel = threading.Event()
    loop = asyncio.get_running_loop()
    language = current_ui_language()

    def emit(event: str, payload: dict) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, (event, payload))
        except RuntimeError:
            pass

    def progress(event: str, payload: dict) -> None:
        emit(event, payload)

    def run() -> None:
        token = ui_language.set(language)
        try:
            data, meta = service.vivado_review(
                request.xpr_path,
                request.log_path,
                request.run_tool,
                request.run_simulation,
                request.run_simulation_runtime,
                request.run_reports,
                progress=progress,
                cancel_event=cancel,
            )
            emit("result", {"ok": True, "data": data, "meta": meta})
        except VivadoCancelled:
            emit("cancelled", {"message": ui_error("检查已取消。", "Check canceled.")})
        except Exception as exc:  # keep the event stream readable
            logger.exception("Vivado streaming review failed")
            emit("error", {"message": str(exc)})
        finally:
            ui_language.reset(token)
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


@app.get("/api/vivado/diagrams/{diagram_id}", tags=["Vivado 工程"])
def download_vivado_diagram(diagram_id: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", diagram_id):
        raise HTTPException(status_code=404, detail="diagram not found")
    path = PROJECT_ROOT / "data" / "vivado_diagrams" / f"{diagram_id}.drawio"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="diagram not found")
    return FileResponse(
        path,
        media_type="application/xml",
        filename=f"{diagram_id}.drawio",
    )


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

