from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth.dependencies import get_current_provider
from app.db.base import Base
from app.db.session import get_db_session
from app.main import app
from app.models import Client, Provider


@pytest.fixture
def session_inputs_client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            Provider(id="input-provider-a", name="Provider A"),
            Provider(id="input-provider-b", name="Provider B"),
        ])
        session.flush()
        session.add_all([
            Client(id="input-client-a", provider_id="input-provider-a", name="Client A"),
            Client(id="input-client-b", provider_id="input-provider-b", name="Client B"),
        ])
        session.commit()

    def override_db_session() -> Generator[Session, None, None]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db_session
    app.dependency_overrides[get_current_provider] = lambda: {
        "provider_id": "input-provider-a"
    }
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_session_input_api_saves_and_lists_text_notes(session_inputs_client: TestClient):
    response = session_inputs_client.post(
        "/api/v1/clients/input-client-a/session-inputs/text",
        json={"raw_text": "Session notes"},
    )

    assert response.status_code == 201
    saved = response.json()
    assert saved["client_id"] == "input-client-a"
    assert saved["input_type"] == "raw_text"
    assert saved["processing_status"] == "pending"

    listed = session_inputs_client.get(
        "/api/v1/clients/input-client-a/session-inputs"
    )
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == saved["id"]


def test_session_input_api_saves_supported_transcript(session_inputs_client: TestClient):
    response = session_inputs_client.post(
        "/api/v1/clients/input-client-a/session-inputs/file",
        files={"transcript": ("session.txt", b"Provider: Hello\nClient: Hi", "text/plain")},
    )

    assert response.status_code == 201
    saved = response.json()
    assert saved["input_type"] == "file_reference"
    assert saved["processing_status"] == "pending"


def test_session_input_api_rejects_invalid_capture(session_inputs_client: TestClient):
    blank = session_inputs_client.post(
        "/api/v1/clients/input-client-a/session-inputs/text",
        json={"raw_text": "   "},
    )
    assert blank.status_code == 422

    unsupported = session_inputs_client.post(
        "/api/v1/clients/input-client-a/session-inputs/file",
        files={"transcript": ("session.mp4", b"audio", "video/mp4")},
    )
    assert unsupported.status_code == 422

    empty = session_inputs_client.post(
        "/api/v1/clients/input-client-a/session-inputs/file",
        files={"transcript": ("session.txt", b"", "text/plain")},
    )
    assert empty.status_code == 422


def test_transcript_middleware_rejects_oversized_content_length_before_app():
    called = False

    async def downstream_app(scope, receive, send):
        nonlocal called
        called = True
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    import re

    from app.main import TranscriptUploadLimitMiddleware

    route_pattern = re.compile(r"^/api/v1/clients/[^/]+/session-inputs/file$")
    client = TestClient(
        TranscriptUploadLimitMiddleware(
            downstream_app,
            max_file_bytes=4,
            multipart_envelope_bytes=2,
            route_pattern=route_pattern,
        )
    )
    response = client.post(
        "/api/v1/clients/client-a/session-inputs/file",
        content=b"1234567",
        headers={"content-length": "7"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["message"] == "Transcript file is too large."
    assert not called


def test_transcript_middleware_allows_multipart_envelope_near_file_limit():
    called = False

    async def downstream_app(scope, receive, send):
        nonlocal called
        called = True
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    import re

    from app.main import TranscriptUploadLimitMiddleware

    route_pattern = re.compile(r"^/api/v1/clients/[^/]+/session-inputs/file$")
    client = TestClient(
        TranscriptUploadLimitMiddleware(
            downstream_app,
            max_file_bytes=4,
            multipart_envelope_bytes=2,
            route_pattern=route_pattern,
        )
    )
    response = client.post(
        "/api/v1/clients/client-a/session-inputs/file",
        content=b"123456",
        headers={"content-length": "6"},
    )

    assert response.status_code == 200
    assert called


def test_create_app_builds_upload_limit_route_from_custom_api_prefix(monkeypatch):
    from types import SimpleNamespace

    import app.main as main_module

    settings = SimpleNamespace(
        APP_VERSION="test",
        CORS_ORIGINS=["http://localhost:3000"],
        API_PREFIX="/custom",
        MAX_TRANSCRIPT_UPLOAD_BYTES=4,
        MAX_MULTIPART_ENVELOPE_BYTES=2,
    )
    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(main_module, "ensure_demo_provider", lambda: None)

    test_app = main_module.create_app()
    upload_middleware = next(
        middleware
        for middleware in test_app.user_middleware
        if middleware.cls is main_module.TranscriptUploadLimitMiddleware
    )

    route_pattern = upload_middleware.kwargs["route_pattern"]
    assert route_pattern.match("/custom/clients/client-a/session-inputs/file")
    assert not route_pattern.match("/api/v1/clients/client-a/session-inputs/file")


def test_transcript_middleware_supports_custom_api_prefix():
    called = False

    async def downstream_app(scope, receive, send):
        nonlocal called
        called = True
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    import re

    from app.main import TranscriptUploadLimitMiddleware

    route_pattern = re.compile(r"^/custom/clients/[^/]+/session-inputs/file$")
    client = TestClient(
        TranscriptUploadLimitMiddleware(
            downstream_app,
            max_file_bytes=4,
            multipart_envelope_bytes=2,
            route_pattern=route_pattern,
        )
    )
    response = client.post(
        "/custom/clients/client-a/session-inputs/file",
        content=b"1234567",
        headers={"content-length": "7"},
    )

    assert response.status_code == 413
    assert not called


def test_session_input_api_rejects_cross_provider_client(session_inputs_client: TestClient):
    text = session_inputs_client.post(
        "/api/v1/clients/input-client-b/session-inputs/text",
        json={"raw_text": "Unauthorized"},
    )
    assert text.status_code == 404

    upload = session_inputs_client.post(
        "/api/v1/clients/input-client-b/session-inputs/file",
        files={"transcript": ("session.txt", b"Unauthorized", "text/plain")},
    )
    assert upload.status_code == 404

    listing = session_inputs_client.get(
        "/api/v1/clients/input-client-b/session-inputs"
    )
    assert listing.status_code == 404


def test_session_input_api_rejects_oversized_transcript(session_inputs_client: TestClient, monkeypatch):
    from types import SimpleNamespace
    import app.api.v1.session_inputs as session_inputs_api

    monkeypatch.setattr(
        session_inputs_api,
        "get_settings",
        lambda: SimpleNamespace(
            MAX_TRANSCRIPT_UPLOAD_BYTES=4,
            ALLOWED_TRANSCRIPT_EXTENSIONS=["txt", "md", "vtt"],
        ),
    )

    response = session_inputs_client.post(
        "/api/v1/clients/input-client-a/session-inputs/file",
        files={"transcript": ("session.txt", b"12345", "text/plain")},
    )

    assert response.status_code == 413
    assert response.json()["error"]["message"] == "Transcript file is too large."


def test_session_input_api_returns_safe_error_and_no_record_on_save_failure(
    session_inputs_client: TestClient,
    monkeypatch,
):
    import app.api.v1.session_inputs as session_inputs_api

    def fail_save(*args, **kwargs):
        raise RuntimeError("sensitive internal details")

    monkeypatch.setattr(session_inputs_api, "create_file_session_input", fail_save)

    response = session_inputs_client.post(
        "/api/v1/clients/input-client-a/session-inputs/file",
        files={"transcript": ("session.txt", b"Session transcript", "text/plain")},
    )

    assert response.status_code == 500
    assert response.json()["error"]["message"] == "Unable to save transcript file."
    assert "sensitive" not in response.text


def test_session_input_api_requires_authentication():
    response = TestClient(app).get(
        "/api/v1/clients/input-client-a/session-inputs"
    )
    assert response.status_code == 401
