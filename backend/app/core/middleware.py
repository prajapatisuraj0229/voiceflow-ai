"""HTTP middleware for correlation IDs, security headers, and safe request logging."""

from __future__ import annotations

import re
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import correlation_id_ctx, get_logger
from app.utils.redaction import redact_text

logger = get_logger("app.http")

REQUEST_ID_HEADER = "X-Request-ID"
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach correlation IDs, emit redacted access logs, and add basic security headers."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        incoming_id = request.headers.get(REQUEST_ID_HEADER, "").strip()
        request_id = (
            incoming_id
            if incoming_id and _SAFE_REQUEST_ID_RE.match(incoming_id)
            else str(uuid.uuid4())
        )
        token = correlation_id_ctx.set(request_id)
        start = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.error(
                "HTTP request failed",
                extra={
                    "method": request.method,
                    "path": redact_text(request.url.path),
                    "has_query": bool(request.url.query),
                    "duration_ms": duration_ms,
                },
            )
            correlation_id_ctx.reset(token)
            raise

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers[REQUEST_ID_HEADER] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")

        logger.info(
            "HTTP request completed",
            extra={
                "method": request.method,
                "path": redact_text(request.url.path),
                "has_query": bool(request.url.query),
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        correlation_id_ctx.reset(token)
        return response
