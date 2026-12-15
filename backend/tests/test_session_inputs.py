from collections.abc import Generator
import hashlib

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import _create_database_engine
from app.models import Client, Provider, SessionInput
from app.repositories import SessionInputRepository
from app.services.session_input import create_file_session_input


@pytest.fixture
def session_input_repository_session() -> Generator[Session, None, None]:
    engine = _create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                Provider(id="provider-a", name="Provider A", timezone="UTC"),
                Provider(id="provider-b", name="Provider B", timezone="UTC"),
            ]
        )
        session.flush()
        session.add_all(
            [
                Client(provider_id="provider-a", name="Client A"),
                Client(provider_id="provider-b", name="Client B"),
            ]
        )
        session.commit()
        yield session
    engine.dispose()


def test_session_input_repository_persists_raw_text_and_scopes_access(
    session_input_repository_session: Session,
):
    session = session_input_repository_session
    client = session.scalar(
        select(Client).where(Client.provider_id == "provider-a")
    )
    assert client is not None
    repository = SessionInputRepository(session)

    saved = repository.create(
        "provider-a",
        client.id,
        input_type="raw_text",
        raw_text="Session notes",
    )

    assert saved is not None
    assert saved.client_id == client.id
    assert saved.provider_id == "provider-a"
    assert saved.raw_text == "Session notes"
    assert saved.file_reference is None
    assert saved.checksum == hashlib.sha256(b"Session notes").hexdigest()
    assert saved.processing_status == "pending"
    assert saved.created_at is not None
    assert repository.get("provider-a", saved.id) == saved
    assert repository.get("provider-b", saved.id) is None
    assert repository.list_for_client("provider-a", client.id) == [saved]
    assert repository.list_for_client("provider-b", client.id) == []


def test_session_input_repository_persists_file_reference_and_updates_status(
    session_input_repository_session: Session,
):
    session = session_input_repository_session
    client = session.scalar(
        select(Client).where(Client.provider_id == "provider-a")
    )
    assert client is not None
    repository = SessionInputRepository(session)

    saved = repository.create(
        "provider-a",
        client.id,
        input_type="file_reference",
        file_reference="transcripts/session-1.txt",
        checksum="a" * 64,
        reference_metadata={"original_name": "session-1.txt"},
    )

    assert saved is not None
    assert saved.raw_text is None
    assert saved.file_reference == "transcripts/session-1.txt"
    assert saved.checksum == "a" * 64
    assert saved.reference_metadata == {"original_name": "session-1.txt"}

    updated = repository.update_processing_status(
        "provider-a", saved.id, "completed"
    )
    assert updated is not None
    assert updated.processing_status == "completed"
    assert repository.update_processing_status(
        "provider-b", saved.id, "failed"
    ) is None
    assert repository.get("provider-a", saved.id).processing_status == "completed"


def test_session_input_repository_rejects_mismatched_client_provider(
    session_input_repository_session: Session,
):
    client = session_input_repository_session.scalar(
        select(Client).where(Client.provider_id == "provider-b")
    )
    assert client is not None
    repository = SessionInputRepository(session_input_repository_session)

    assert repository.create(
        "provider-a",
        client.id,
        input_type="raw_text",
        raw_text="Should not be stored",
    ) is None
    assert repository.get("provider-a", "missing-input") is None
    assert repository.list_for_client("provider-a", client.id) == []


def test_sqlite_constraint_rejects_mismatched_client_provider(
    session_input_repository_session: Session,
):
    session = session_input_repository_session
    client = session.scalar(
        select(Client).where(Client.provider_id == "provider-a")
    )
    assert client is not None
    assert session.connection().exec_driver_sql("PRAGMA foreign_keys").scalar() == 1

    session.add(
        SessionInput(
            provider_id="provider-b",
            client_id=client.id,
            input_type="raw_text",
            raw_text="Bypass repository",
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()

    session.rollback()
    assert session.scalar(select(SessionInput)) is None


@pytest.mark.parametrize(
    ("input_type", "raw_text", "file_reference", "message"),
    [
        ("invalid", "notes", None, "Unsupported session input type"),
        ("raw_text", " ", None, "non-empty text"),
        ("raw_text", "notes", "transcript.txt", "non-empty text"),
        ("file_reference", "notes", "transcript.txt", "reference only"),
        ("file_reference", None, " ", "reference only"),
    ],
)
def test_session_input_repository_rejects_invalid_source_combinations(
    session_input_repository_session: Session,
    input_type: str,
    raw_text: str | None,
    file_reference: str | None,
    message: str,
):
    client = session_input_repository_session.scalar(
        select(Client).where(Client.provider_id == "provider-a")
    )
    assert client is not None
    repository = SessionInputRepository(session_input_repository_session)

    with pytest.raises(ValueError, match=message):
        repository.create(
            "provider-a",
            client.id,
            input_type=input_type,
            raw_text=raw_text,
            file_reference=file_reference,
        )

    assert repository.list_for_client("provider-a", client.id) == []


def test_session_input_repository_rejects_invalid_checksum_and_status(
    session_input_repository_session: Session,
):
    client = session_input_repository_session.scalar(
        select(Client).where(Client.provider_id == "provider-a")
    )
    assert client is not None
    repository = SessionInputRepository(session_input_repository_session)

    with pytest.raises(ValueError, match="checksum does not match"):
        repository.create(
            "provider-a",
            client.id,
            input_type="raw_text",
            raw_text="notes",
            checksum="0" * 64,
        )

    saved = repository.create(
        "provider-a",
        client.id,
        input_type="raw_text",
        raw_text="notes",
    )
    assert saved is not None

    with pytest.raises(ValueError, match="Unsupported session input processing status"):
        repository.update_processing_status("provider-a", saved.id, "unknown")

    assert repository.get("provider-a", saved.id).processing_status == "pending"


def test_file_service_uses_configured_storage_and_persisted_storage_key(
    session_input_repository_session: Session,
    tmp_path,
    monkeypatch,
):
    from types import SimpleNamespace

    client = session_input_repository_session.scalar(
        select(Client).where(Client.provider_id == "provider-a")
    )
    assert client is not None

    monkeypatch.setattr(
        "app.services.session_input.get_settings",
        lambda: SimpleNamespace(TRANSCRIPT_UPLOAD_DIR=str(tmp_path)),
    )

    saved = create_file_session_input(
        session_input_repository_session,
        "provider-a",
        client.id,
        original_name="session.txt",
        content_type="text/plain",
        content=b"session transcript",
    )

    assert saved is not None
    assert saved.file_reference is not None
    assert saved.file_reference.startswith("provider-a/")
    assert saved.file_reference.endswith(".txt")
    stored_file = tmp_path / saved.file_reference
    assert stored_file.is_file()
    assert saved.reference_metadata["storage_key"] == saved.file_reference


def test_file_service_removes_partial_upload_when_persistence_fails(
    session_input_repository_session: Session,
    tmp_path,
    monkeypatch,
):
    from types import SimpleNamespace

    client = session_input_repository_session.scalar(
        select(Client).where(Client.provider_id == "provider-a")
    )
    assert client is not None

    monkeypatch.setattr(
        "app.services.session_input.get_settings",
        lambda: SimpleNamespace(TRANSCRIPT_UPLOAD_DIR=str(tmp_path)),
    )

    def fail_persistence(*args, **kwargs):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(SessionInputRepository, "create", fail_persistence)

    with pytest.raises(RuntimeError, match="database unavailable"):
        create_file_session_input(
            session_input_repository_session,
            "provider-a",
            client.id,
            original_name="session.txt",
            content_type="text/plain",
            content=b"sensitive transcript",
        )

    assert not [path for path in tmp_path.rglob("*") if path.is_file()]
    assert session_input_repository_session.scalar(select(SessionInput)) is None
