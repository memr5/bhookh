"""Starlette ASGI application factory for the bhookh price comparison PWA."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sse_starlette.sse import EventSourceResponse
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from bhookh.auth.service import AuthService
from bhookh.config import BhookhSettings
from bhookh.observability.tracing import (
    TracingDisabledError,
    flush_tracing,
    record_user_feedback,
)
from bhookh.web.cache import SessionStatusCache
from bhookh.web.models import CompareRequest, FeedbackRequest, FeedbackResponse
from bhookh.web.streaming import stream_comparison

STATIC_DIR = Path(__file__).resolve().parent / "static"
ICONS_DIR = STATIC_DIR / "icons"

_STATIC_FILES: dict[str, tuple[str, str]] = {
    "index.html": ("text/html; charset=utf-8", "no-cache"),
    "styles.css": ("text/css; charset=utf-8", "public, max-age=3600"),
    "app.js": ("text/javascript; charset=utf-8", "public, max-age=3600"),
    "manifest.webmanifest": ("application/manifest+json", "public, max-age=3600"),
    "sw.js": ("text/javascript; charset=utf-8", "no-cache"),
}


class _ApiNoStoreMiddleware(BaseHTTPMiddleware):
    """Attach ``Cache-Control: no-store`` to every ``/api/*`` HTTP response."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Forward the request and disable caching on API routes.

        Args:
            request: Incoming Starlette request.
            call_next: Next ASGI handler in the middleware chain.

        Returns:
            HTTP response with ``Cache-Control: no-store`` applied for ``/api/*`` paths.
        """
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


def _serve_static_file(filename: str) -> Response:
    """Serve a known static PWA file with its contracted headers.

    Args:
        filename: File name inside ``STATIC_DIR``.

    Returns:
        ``FileResponse`` with explicit ``Content-Type`` and ``Cache-Control``,
        or a ``404`` JSON response if missing.
    """
    media_type, cache_control = _STATIC_FILES[filename]
    file_path = STATIC_DIR / filename
    if not file_path.is_file():
        return JSONResponse({"detail": f"Static asset '{filename}' not found."}, status_code=404)
    return FileResponse(
        file_path,
        media_type=media_type,
        headers={"Cache-Control": cache_control},
    )


def create_web_app(
    *,
    settings: BhookhSettings,
    model_name: str,
) -> Starlette:
    """Build the Starlette ASGI application for the price comparison PWA.

    Args:
        settings: Application settings used to construct auth services and run comparisons.
        model_name: LLM model identifier forwarded to the comparator workflow.

    Returns:
        Configured Starlette ASGI application instance.
    """
    status_cache = SessionStatusCache(auth_service=AuthService(settings=settings))

    async def health(request: Request) -> JSONResponse:
        del request
        return JSONResponse({"status": "ok"})

    async def get_status(request: Request) -> JSONResponse:
        del request
        status = await status_cache.get_status()
        return JSONResponse(status.model_dump(mode="json"))

    async def refresh_status(request: Request) -> JSONResponse:
        del request
        status = await status_cache.refresh()
        return JSONResponse(status.model_dump(mode="json"))

    async def compare(request: Request) -> Response:
        try:
            raw_body: Any = await request.json()
        except json.JSONDecodeError:
            return JSONResponse({"detail": "Invalid JSON request body."}, status_code=422)

        try:
            compare_req = CompareRequest.model_validate(raw_body)
        except ValidationError as exc:
            return JSONResponse(
                {"detail": json.loads(exc.json(include_url=False))},
                status_code=422,
            )

        async def _event_stream() -> AsyncIterator[dict[str, str]]:
            async for event in stream_comparison(
                compare_req,
                model_name=model_name,
                settings=settings,
            ):
                yield {
                    "event": event.event,
                    "data": event.model_dump_json(),
                }

        return EventSourceResponse(
            _event_stream(),
            headers={"Cache-Control": "no-store"},
        )

    async def submit_feedback(request: Request) -> JSONResponse:
        try:
            raw_body: Any = await request.json()
        except json.JSONDecodeError:
            return JSONResponse({"detail": "Invalid JSON request body."}, status_code=422)

        try:
            feedback_req = FeedbackRequest.model_validate(raw_body)
        except ValidationError as exc:
            return JSONResponse(
                {"detail": json.loads(exc.json(include_url=False))},
                status_code=422,
            )

        if not settings.langsmith_tracing:
            return JSONResponse(
                {
                    "detail": (
                        "Feedback recording is unavailable because LangSmith tracing is disabled."
                    )
                },
                status_code=503,
            )

        try:
            feedback_id = await asyncio.to_thread(
                record_user_feedback,
                settings,
                trace_id=feedback_req.trace_id,
                score=feedback_req.score,
                comment=feedback_req.comment,
            )
        except TracingDisabledError:
            return JSONResponse(
                {
                    "detail": (
                        "Feedback recording is unavailable because LangSmith tracing is disabled."
                    )
                },
                status_code=503,
            )
        except Exception:
            # HTTP boundary: convert upstream LangSmith/network failures into a strictly
            # sanitized 502 response without leaking API keys, raw headers, or stack traces.
            return JSONResponse(
                {"detail": "Could not record feedback right now. Please try again later."},
                status_code=502,
            )

        return JSONResponse(FeedbackResponse(feedback_id=feedback_id).model_dump(mode="json"))

    async def index(request: Request) -> Response:
        del request
        return _serve_static_file("index.html")

    async def styles(request: Request) -> Response:
        del request
        return _serve_static_file("styles.css")

    async def app_js(request: Request) -> Response:
        del request
        return _serve_static_file("app.js")

    async def manifest(request: Request) -> Response:
        del request
        return _serve_static_file("manifest.webmanifest")

    async def service_worker(request: Request) -> Response:
        del request
        return _serve_static_file("sw.js")

    async def icon(request: Request) -> Response:
        filename = request.path_params["filename"]
        if not filename or "/" in filename or "\\" in filename or ".." in filename:
            return JSONResponse({"detail": "Invalid icon path."}, status_code=404)
        file_path = (ICONS_DIR / filename).resolve()
        if file_path.parent != ICONS_DIR.resolve() or not file_path.is_file():
            return JSONResponse({"detail": "Icon not found."}, status_code=404)
        return FileResponse(
            file_path,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    routes = [
        Route("/api/health", health, methods=["GET"]),
        Route("/api/status", get_status, methods=["GET"]),
        Route("/api/status/refresh", refresh_status, methods=["POST"]),
        Route("/api/compare", compare, methods=["POST"]),
        Route("/api/feedback", submit_feedback, methods=["POST"]),
        Route("/", index, methods=["GET"]),
        Route("/styles.css", styles, methods=["GET"]),
        Route("/app.js", app_js, methods=["GET"]),
        Route("/manifest.webmanifest", manifest, methods=["GET"]),
        Route("/sw.js", service_worker, methods=["GET"]),
        Route("/icons/{filename:str}", icon, methods=["GET"]),
    ]

    @asynccontextmanager
    async def _lifespan(_app: Starlette) -> AsyncGenerator[None]:
        yield
        await asyncio.to_thread(flush_tracing, timeout=5.0)

    return Starlette(
        routes=routes,
        middleware=[Middleware(_ApiNoStoreMiddleware)],
        lifespan=_lifespan,
    )
