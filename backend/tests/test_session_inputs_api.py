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


def test_session_input_api_requires_authentication():
    response = TestClient(app).get(
        "/api/v1/clients/input-client-a/session-inputs"
    )
    assert response.status_code == 401
