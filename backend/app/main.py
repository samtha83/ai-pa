import re
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.auth import router as auth_router
from app.api.v1.clients import router as clients_router
from app.api.v1.health import router as health_router
from app.api.v1.preferences import router as preferences_router
from app.api.v1.providers import router as providers_router
from app.api.v1.session_inputs import router as session_inputs_router
from app.api.v1.summaries import router as summaries_router
from app.core.config import get_settings
from app.db.seed import ensure_demo_provider


class TranscriptUploadLimitMiddleware:
    def __init__(
        self,
        app,
        max_file_bytes: int,
        multipart_envelope_bytes: int,
        route_pattern: re.Pattern[str],
    ) -> None:
        self.app = app
        self.max_file_bytes = max_file_bytes
        self.max_body_bytes = max_file_bytes + multipart_envelope_bytes
        self.route_pattern = route_pattern

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if not self.route_pattern.match(path):
            await self.app(scope, receive, send)
            return

        content_length = 0
        for header_name, header_value in scope.get("headers", []):
            if header_name.lower() == b"content-length":
                try:
                    content_length = int(header_value)
                except ValueError:
                    content_length = 0

        if content_length > self.max_body_bytes:
            response = JSONResponse(
                status_code=413,
                content={
                    "error": {
                        "code": "payload_too_large",
                        "message": "Transcript file is too large.",
                    }
                },
            )
            await response(scope, receive, send)
            return

        messages = []
        body_size = 0
        while True:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break
            body_size += len(message.get("body", b""))
            if body_size > self.max_body_bytes:
                response = JSONResponse(
                    status_code=413,
                    content={
                        "error": {
                            "code": "payload_too_large",
                            "message": "Transcript file is too large.",
                        }
                    },
                )
                await response(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        index = 0

        async def replay_receive():
            nonlocal index
            if index >= len(messages):
                return {"type": "http.disconnect"}
            message = messages[index]
            index += 1
            return message

        await self.app(scope, replay_receive, send)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="AI PA Backend",
        version=settings.APP_VERSION,
        description="Local backend API for the AI Personal Assistant MVP",
    )

    transcript_route = re.compile(
        rf"^{re.escape(settings.API_PREFIX.rstrip('/'))}"
        r"/clients/[^/]+/session-inputs/file$"
    )
    app.add_middleware(
        TranscriptUploadLimitMiddleware,
        max_file_bytes=settings.MAX_TRANSCRIPT_UPLOAD_BYTES,
        multipart_envelope_bytes=settings.MAX_MULTIPART_ENVELOPE_BYTES,
        route_pattern=transcript_route,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_correlation_id(request: Request, call_next):
        correlation_id = request.headers.get("x-correlation-id") or str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers["x-correlation-id"] = correlation_id
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        code = "http_error"
        if exc.status_code == 404:
            code = "not_found"
        elif exc.status_code == 401:
            code = "unauthorized"
        elif exc.status_code == 403:
            code = "forbidden"

        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": code,
                    "message": exc.detail,
                    "correlation_id": getattr(request.state, "correlation_id", str(uuid.uuid4())),
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "Request validation failed.",
                    "details": [
                        {key: value for key, value in error.items() if key != "ctx"}
                        for error in exc.errors()
                    ],
                    "correlation_id": getattr(request.state, "correlation_id", str(uuid.uuid4())),
                }
            },
        )

    ensure_demo_provider()
    app.include_router(health_router, prefix=settings.API_PREFIX)
    app.include_router(auth_router, prefix=settings.API_PREFIX)
    app.include_router(clients_router, prefix=settings.API_PREFIX)
    app.include_router(preferences_router, prefix=settings.API_PREFIX)
    app.include_router(providers_router, prefix=settings.API_PREFIX)
    app.include_router(session_inputs_router, prefix=settings.API_PREFIX)
    app.include_router(summaries_router, prefix=settings.API_PREFIX)
    return app


app = create_app()
