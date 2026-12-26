"""Browser-facing 404 fallback for Keryx.

The API keeps its JSON 404 contract.  Browser navigations (and browser-style
``Accept: text/html`` requests, including API URLs opened by hand) get the
branded 404 page instead, with a real HTTP 404 status.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import settings


def install_notfound_handler(app: FastAPI) -> None:
    """Register the 404 HTML fallback on a FastAPI application."""

    @app.exception_handler(StarletteHTTPException)
    async def _keryx_http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ):
        # Keep every non-404 status (401, 405, ...) on FastAPI's default JSON
        # contract; only 404 has a browser page.
        if exc.status_code != 404:
            return await http_exception_handler(request, exc)

        path = request.url.path
        accept = (request.headers.get("accept") or "").lower()
        is_api = path == "/api" or path.startswith("/api/")
        is_get = request.method in {"GET", "HEAD"}
        page = settings.static_dir / "404.html"

        # API clients get the existing JSON {"detail": ...} response.  A browser
        # that navigated to an /api/ URL can still get the human 404 page.
        wants_html = is_get and (not is_api or "text/html" in accept)
        if wants_html and page.is_file():
            return FileResponse(
                page,
                status_code=404,
                media_type="text/html; charset=utf-8",
                headers={
                    "Cache-Control": "no-store",
                    "Vary": "Accept",
                    "X-Robots-Tag": "noindex",
                },
            )

        return await http_exception_handler(request, exc)
