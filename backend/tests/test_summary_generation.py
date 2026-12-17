from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1.summaries import get_summary_generator
from app.auth.dependencies import get_current_provider
from app.db.base import Base
from app.db.session import get_db_session
from app.main import app
from app.models import Client, Provider
from app.repositories import (
    ProviderPreferencesRepository,
    SessionInputRepository,
)
from app.schemas.summary import (
    GeneratedSummaryDraft,
    GeneratedSummaryNote,
    GeneratedSummarySection,
    GeneratedSummaryStatement,
    SUMMARY_TEMPLATE_SECTIONS,
)
from app.schemas.preferences import SummaryTemplate
from app.services.summary_generation import (
    SummaryGenerationFailed,
    SummaryGenerationNotConfigured,
    SummarySourceUnavailable,
    generate_summary_draft,
)


class StubSummaryGenerator:
    def __init__(
        self,
        generated: GeneratedSummaryDraft | None = None,
        error: Exception | None = None,
    ) -> None:
        self.generated = generated
        self.error = error
        self.calls: list[tuple[str, SummaryTemplate]] = []

    def generate(
        self, numbered_source: str, template: SummaryTemplate
    ) -> GeneratedSummaryDraft:
        self.calls.append((numbered_source, template))
        if self.error is not None:
            raise self.error
        return self.generated or _generated_draft(template=template)


def _generated_draft(
    *,
    template: SummaryTemplate = "concise",
    source_lines: list[int] | None = None,
) -> GeneratedSummaryDraft:
    cited_lines = source_lines or [1]
    titles = SUMMARY_TEMPLATE_SECTIONS[template]
    return GeneratedSummaryDraft(
        sections=[
            GeneratedSummarySection(
                title=title,
                statements=(
                    [
                        GeneratedSummaryStatement(
                            text="Client reports improved sleep.",
                            classification="source_supported",
                            source_lines=cited_lines,
                        ),
                        GeneratedSummaryStatement(
                            text="This may indicate a positive change.",
                            classification="inference",
                            source_lines=cited_lines,
                        ),
                    ]
                    if index == 0
                    else []
                ),
            )
            for index, title in enumerate(titles)
        ],
        uncertainties=[
            GeneratedSummaryNote(
                text="The duration of the change is unclear.",
                source_lines=[2],
            )
        ],
        missing_information=[
            GeneratedSummaryNote(
                text="The source does not state how long the sleep change lasted.",
                source_lines=[],
            )
        ],
    )


@pytest.fixture
def summary_environment(
    tmp_path, monkeypatch
) -> Generator[tuple[Session, str, str], None, None]:
    import app.services.summary_generation as summary_service

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add_all(
        [
            Provider(id="summary-provider-a", name="Provider A"),
            Provider(id="summary-provider-b", name="Provider B"),
        ]
    )
    session.flush()
    session.add_all(
        [
            Client(
                id="summary-client-a",
                provider_id="summary-provider-a",
                name="Client A",
            ),
            Client(
                id="summary-client-b",
                provider_id="summary-provider-b",
                name="Client B",
            ),
        ]
    )
    session.commit()
    session_input = SessionInputRepository(session).create(
        "summary-provider-a",
        "summary-client-a",
        input_type="raw_text",
        raw_text="Client reports improved sleep.\nSleep duration was not stated.",
    )
    assert session_input is not None
    ProviderPreferencesRepository(session).update(
        "summary-provider-a", {"summary_template": "concise"}
    )
    monkeypatch.setattr(
        summary_service,
        "get_settings",
        lambda: type(
            "Settings",
            (),
            {
                "TRANSCRIPT_UPLOAD_DIR": str(tmp_path / "transcripts"),
                "MAX_SUMMARY_SOURCE_CHARACTERS": 100_000,
            },
        )(),
    )
    try:
        yield session, session_input.id, str(tmp_path / "transcripts")
    finally:
        session.close()
        engine.dispose()


def test_summary_generation_uses_selected_template_and_source_citations(
    summary_environment: tuple[Session, str, str],
):
    session, input_id, _ = summary_environment
    generator = StubSummaryGenerator()

    draft = generate_summary_draft(
        session,
        "summary-provider-a",
        input_id,
        generator,
    )

    assert draft is not None
    assert draft.session_input_id == input_id
    assert draft.template == "concise"
    assert [section.title for section in draft.sections] == ["Brief summary", "Key point"]
    assert draft.sections[0].statements[0].classification == "source_supported"
    assert draft.sections[0].statements[0].sources[0].model_dump() == {
        "session_input_id": input_id,
        "line_number": 1,
        "excerpt": "Client reports improved sleep.",
    }
    assert draft.sections[0].statements[1].classification == "inference"
    assert draft.uncertainties[0].sources[0].line_number == 2
    assert draft.missing_information[0].sources == []
    assert generator.calls == [
        (
            "[1] Client reports improved sleep.\n[2] Sleep duration was not stated.",
            "concise",
        )
    ]


@pytest.mark.parametrize(
    ("template", "expected_titles"),
    [
        ("soap", ["Subjective", "Objective", "Assessment", "Plan"]),
        ("dap", ["Data", "Assessment", "Plan"]),
        (
            "coaching_recap",
            [
                "Session overview",
                "Progress and strengths",
                "Challenges",
                "Goals and next steps",
            ],
        ),
    ],
)
def test_summary_generation_formats_standardized_templates(
    summary_environment: tuple[Session, str, str],
    template: SummaryTemplate,
    expected_titles: list[str],
):
    session, input_id, _ = summary_environment
    ProviderPreferencesRepository(session).update(
        "summary-provider-a", {"summary_template": template}
    )

    draft = generate_summary_draft(
        session,
        "summary-provider-a",
        input_id,
        StubSummaryGenerator(),
    )

    assert draft is not None
    assert draft.template == template
    assert [section.title for section in draft.sections] == expected_titles


def test_summary_generation_denies_another_providers_input(
    summary_environment: tuple[Session, str, str],
):
    session, _, _ = summary_environment
    other_input = SessionInputRepository(session).create(
        "summary-provider-b",
        "summary-client-b",
        input_type="raw_text",
        raw_text="Private information.",
    )
    assert other_input is not None
    generator = StubSummaryGenerator()

    result = generate_summary_draft(
        session,
        "summary-provider-a",
        other_input.id,
        generator,
    )

    assert result is None
    assert generator.calls == []


def test_summary_generation_rejects_invalid_source_citations(
    summary_environment: tuple[Session, str, str],
):
    session, input_id, _ = summary_environment
    generator = StubSummaryGenerator(
        generated=_generated_draft(source_lines=[99])
    )

    with pytest.raises(SummaryGenerationFailed, match="source line that does not exist"):
        generate_summary_draft(
            session,
            "summary-provider-a",
            input_id,
            generator,
        )


def test_summary_generation_propagates_generator_errors(
    summary_environment: tuple[Session, str, str],
):
    session, input_id, _ = summary_environment
    generator = StubSummaryGenerator(
        error=SummaryGenerationFailed("OpenAI summary generation failed.")
    )

    with pytest.raises(SummaryGenerationFailed, match="OpenAI"):
        generate_summary_draft(
            session,
            "summary-provider-a",
            input_id,
            generator,
        )


def test_summary_generation_reads_saved_transcript_file(
    summary_environment: tuple[Session, str, str],
):
    session, _, transcript_root = summary_environment
    relative_reference = Path(
        "summary-provider-a/summary-client-a/transcript.txt"
    )
    transcript_path = Path(transcript_root) / relative_reference
    transcript_path.parent.mkdir(parents=True)
    transcript_path.write_text(
        "Client reports improved sleep.\nSleep duration was not stated.",
        encoding="utf-8",
    )
    saved = SessionInputRepository(session).create(
        "summary-provider-a",
        "summary-client-a",
        input_type="file_reference",
        file_reference=str(relative_reference),
    )
    assert saved is not None
    generator = StubSummaryGenerator()

    draft = generate_summary_draft(
        session,
        "summary-provider-a",
        saved.id,
        generator,
    )

    assert draft is not None
    assert draft.sections[0].statements[0].sources[0].excerpt == (
        "Client reports improved sleep."
    )
    assert generator.calls[0][0] == (
        "[1] Client reports improved sleep.\n[2] Sleep duration was not stated."
    )


def test_summary_generation_rejects_unsafe_transcript_reference(
    summary_environment: tuple[Session, str, str],
):
    session, _, _ = summary_environment
    saved = SessionInputRepository(session).create(
        "summary-provider-a",
        "summary-client-a",
        input_type="file_reference",
        file_reference="../outside.txt",
    )
    assert saved is not None
    generator = StubSummaryGenerator()

    with pytest.raises(SummarySourceUnavailable, match="reference is invalid"):
        generate_summary_draft(
            session,
            "summary-provider-a",
            saved.id,
            generator,
        )
    assert generator.calls == []


def test_summary_generation_rejects_source_over_configured_limit(
    summary_environment: tuple[Session, str, str],
    monkeypatch,
):
    import app.services.summary_generation as summary_service

    session, input_id, _ = summary_environment
    monkeypatch.setattr(
        summary_service,
        "get_settings",
        lambda: SimpleNamespace(
            TRANSCRIPT_UPLOAD_DIR="unused",
            MAX_SUMMARY_SOURCE_CHARACTERS=10,
        ),
    )

    with pytest.raises(summary_service.SummarySourceTooLarge):
        generate_summary_draft(
            session,
            "summary-provider-a",
            input_id,
            StubSummaryGenerator(),
        )


def test_openai_generator_requires_api_key(monkeypatch):
    import app.services.summary_generation as summary_service

    monkeypatch.setattr(
        summary_service,
        "get_settings",
        lambda: type(
            "Settings",
            (),
            {
                "OPENAI_API_KEY": None,
                "OPENAI_MODEL": "gpt-4o",
            },
        )(),
    )
    generator = summary_service.OpenAISummaryGenerator()

    with pytest.raises(SummaryGenerationNotConfigured):
        generator.generate("[1] Source", "standard")


def test_openai_generator_uses_configured_model_and_structured_output(
    monkeypatch,
):
    import app.services.summary_generation as summary_service

    calls = {}
    generated = _generated_draft(template="standard")

    class FakeCompletions:
        def parse(self, **kwargs):
            calls.update(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(refusal=None, parsed=generated)
                    )
                ]
            )

    class FakeOpenAIClient:
        def __init__(self, **kwargs):
            calls["client_options"] = kwargs
            self.chat = SimpleNamespace(completions=FakeCompletions())

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(summary_service, "OpenAI", FakeOpenAIClient)
    monkeypatch.setattr(
        summary_service,
        "get_settings",
        lambda: SimpleNamespace(
            OPENAI_API_KEY="test-key",
            OPENAI_MODEL="gpt-4o",
        ),
    )

    response = summary_service.OpenAISummaryGenerator().generate(
        "[1] Example source.",
        "standard",
    )

    assert response == generated
    assert calls["model"] == "gpt-4o"
    assert calls["response_format"] is GeneratedSummaryDraft
    assert calls["client_options"]["api_key"] == "test-key"
    assert calls["temperature"] == 0
    assert "Example source." in calls["messages"][1]["content"]


@pytest.fixture
def summary_api_client() -> Generator[tuple[TestClient, Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                Provider(id="summary-api-provider-a", name="Provider A"),
                Provider(id="summary-api-provider-b", name="Provider B"),
            ]
        )
        session.flush()
        session.add_all(
            [
                Client(
                    id="summary-api-client-a",
                    provider_id="summary-api-provider-a",
                    name="Client A",
                ),
                Client(
                    id="summary-api-client-b",
                    provider_id="summary-api-provider-b",
                    name="Client B",
                ),
            ]
        )
        session.commit()

    def override_db_session() -> Generator[Session, None, None]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db_session
    app.dependency_overrides[get_current_provider] = lambda: {
        "provider_id": "summary-api-provider-a"
    }
    api_session = Session(engine)
    try:
        with TestClient(app) as client:
            yield client, api_session
    finally:
        app.dependency_overrides.clear()
        api_session.close()
        engine.dispose()


def test_summary_generation_api_returns_draft_and_rejects_cross_provider_input(
    summary_api_client: tuple[TestClient, Session],
):
    client, session = summary_api_client
    generator = StubSummaryGenerator()
    app.dependency_overrides[get_summary_generator] = lambda: generator
    saved = client.post(
        "/api/v1/clients/summary-api-client-a/session-inputs/text",
        json={"raw_text": "Client reports improved sleep.\nSleep duration was not stated."},
    )
    assert saved.status_code == 201

    response = client.post(
        f"/api/v1/session-inputs/{saved.json()['id']}/summary-draft"
    )

    assert response.status_code == 200
    assert response.json()["session_input_id"] == saved.json()["id"]
    assert response.json()["template"] == "standard"
    assert response.json()["sections"][0]["statements"][0]["sources"][0][
        "excerpt"
    ] == "Client reports improved sleep."

    other_input = SessionInputRepository(session).create(
        "summary-api-provider-b",
        "summary-api-client-b",
        input_type="raw_text",
        raw_text="Provider B private source.",
    )
    assert other_input is not None
    denied = client.post(
        f"/api/v1/session-inputs/{other_input.id}/summary-draft"
    )
    assert denied.status_code == 404


def test_summary_generation_api_returns_explicit_error(
    summary_api_client: tuple[TestClient, Session],
):
    client, _ = summary_api_client
    generator = StubSummaryGenerator(
        error=SummaryGenerationNotConfigured(
            "OpenAI summary generation is not configured."
        )
    )
    app.dependency_overrides[get_summary_generator] = lambda: generator
    saved = client.post(
        "/api/v1/clients/summary-api-client-a/session-inputs/text",
        json={"raw_text": "Session notes."},
    )
    assert saved.status_code == 201

    response = client.post(
        f"/api/v1/session-inputs/{saved.json()['id']}/summary-draft"
    )

    assert response.status_code == 503
    assert response.json()["error"]["message"] == (
        "OpenAI summary generation is not configured."
    )
