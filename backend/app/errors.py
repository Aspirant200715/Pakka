import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("pakka.errors")

_HTTP_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "INVALID_DATA",
    429: "RATE_LIMITED",
    502: "UPSTREAM_ERROR",
    503: "UNAVAILABLE",
}


class ApiError(Exception):
    """Error rendered as the {code, message, request_id, retryable} envelope."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        headers: dict[str, str] | None = None,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retryable = retryable
        self.headers = headers
        self.details = details


def envelope(request: Request, status: int, code: str, message: str, retryable: bool, **extra) -> dict:
    return {
        "code": code,
        "message": message,
        "request_id": getattr(request.state, "request_id", None),
        "retryable": retryable,
        **extra,
    }


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        extra = {"details": exc.details} if exc.details else {}
        return JSONResponse(
            envelope(request, exc.status, exc.code, exc.message, exc.retryable, **extra),
            status_code=exc.status,
            headers=exc.headers,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(exc.status_code, "ERROR")
        message = exc.detail if isinstance(exc.detail, str) else code.replace("_", " ").capitalize()
        return JSONResponse(
            envelope(request, exc.status_code, code, message, exc.status_code in (429, 502, 503)),
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Field locations and messages only; never echo the submitted input back.
        fields = [{"loc": list(e.get("loc", ())), "msg": e.get("msg", "")} for e in exc.errors()]
        return JSONResponse(
            envelope(request, 422, "INVALID_DATA", "Request data is invalid.", False, fields=fields),
            status_code=422,
        )

    app.add_exception_handler(Exception, _unhandled)


async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled_error", exc_info=exc, extra={"error_type": type(exc).__name__})
    return JSONResponse(
        envelope(request, 500, "INTERNAL_ERROR", "Something went wrong on our side.", True),
        status_code=500,
    )


class UnhandledErrorMiddleware:
    """Turns unhandled errors into the 500 envelope inside the CORS layer.

    Starlette's own catch-all runs outside every middleware, so its 500 has no CORS headers and the
    browser reports it as a network failure ("you are offline") instead of a server error.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            if started:
                raise
            response = await _unhandled(Request(scope), exc)
            await response(scope, receive, send)
