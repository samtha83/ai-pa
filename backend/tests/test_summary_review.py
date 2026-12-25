from collections.abc import Generator

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.v1.summaries import get_summary_generator
from app.auth.dependencies import get_current_provider
from app.db.base import Base
from app.db.session import get_db_session
from app.main import app
from app.models import (
    Client,
    Provider,
    SummaryApprovalEvent,
    Summary,
    SummaryVersion,
)
from app.repositories import SessionInputRepository, SummaryRepository
from app.schemas.summary import (
    GeneratedSummaryDraft,
    GeneratedSummarySection,
    GeneratedSummaryStatement,
    SummaryDraftRead,
    SummaryDraftNote,
    SummaryDraftSection,
    SummaryDraftStatement,
    SummarySourceMarker,
    SUMMARY_TEMPLATE_SECTIONS,
    SummaryTemplate,
)
from app.services.summary_generation import SummaryDraftGenerator
from app.services.summary_review import (
    SummaryInvalidTransition,
    SummaryReviewInputInvalid,
    SummaryVersionConflict,
    approve_summary,
    create_summary_review,
    get_summary_review,
    list_summary_versions,
    regenerate_summary_draft,
    reject_summary,
    update_summary_draft,
)
from app.schemas.summary import SummaryReviewUpdate


@pytest.fixture
def review_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[Session, str, str], None, None]:
    import app.services.summary_generation as summary_generation

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add_all(
        [
            Provider(id="review-provider-a", name="Provider A"),
            Provider(id="review-provider-b", name="Provider B"),
        ]
    )
    session.flush()
    session.add_all(
        [
            Client(
                id="review-client-a",
                provider_id="review-provider-a",
                name="Client A",
            ),
            Client(
                id="review-client-b",
                provider_id="review-provider-b",
                name="Client B",
            ),
        ]
    )
    session.commit()
    source = SessionInputRepository(session).create(
        "review-provider-a",
        "review-client-a",
        input_type="raw_text",
        raw_text="Client reports improved sleep.\nSleep duration not stated.",
    )
    assert source is not None
    monkeypatch.setattr(
        summary_generation,
        "get_settings",
        lambda: type(
            "Settings",
            (),
            {
                "TRANSCRIPT_UPLOAD_DIR": "/tmp",
                "MAX_SUMMARY_SOURCE_CHARACTERS": 100_000,
            },
        )(),
    )
    try:
        yield session, source.id, "review-provider-a"
    finally:
        session.close()
        engine.dispose()


def _draft(
    session_input_id: str,
    *,
    statement_text: str = "Client reports improved sleep.",
) -> SummaryDraftRead:
    source = SummarySourceMarker(
        session_input_id=session_input_id,
        line_number=1,
        excerpt="Client reports improved sleep.",
    )
    return SummaryDraftRead(
        session_input_id=session_input_id,
        template="standard",
        sections=[
            SummaryDraftSection(
                title=title,
                statements=(
                    [
                        SummaryDraftStatement(
                            text=statement_text,
                            classification="source_supported",
                            sources=[source],
                        )
                    ]
                    if index == 0
                    else []
                ),
            )
            for index, title in enumerate(SUMMARY_TEMPLATE_SECTIONS["standard"])
        ],
        uncertainties=[],
        missing_information=[],
    )


class StubGenerator(SummaryDraftGenerator):
    def generate(
        self, numbered_source: str, template: SummaryTemplate
    ) -> GeneratedSummaryDraft:
        assert "[1] Client reports improved sleep." in numbered_source
        return GeneratedSummaryDraft(
            sections=[
                GeneratedSummarySection(
                    title=title,
                    statements=(
                        [
                            GeneratedSummaryStatement(
                                text="Regenerated sleep summary.",
                                classification="source_supported",
                                source_lines=[1],
                            )
                        ]
                        if index == 0
                        else []
                    ),
                )
                for index, title in enumerate(SUMMARY_TEMPLATE_SECTIONS[template])
            ],
            uncertainties=[],
            missing_information=[],
        )


def test_summary_review_edits_approve_and_retain_version_audit(
    review_environment: tuple[Session, str, str],
):
    session, source_id, provider_id = review_environment
    created = create_summary_review(session, provider_id, _draft(source_id))
    assert created is not None
    assert created.status == "draft"
    assert created.current_version == 1

    updated = update_summary_draft(
        session,
        provider_id,
        created.id,
        SummaryReviewUpdate(
            expected_version=1,
            content=_draft(source_id, statement_text="Provider-edited summary."),
        ),
    )
    assert updated is not None
    assert updated.current_version == 2
    assert updated.content.sections[0].statements[0].text == "Provider-edited summary."

    approved = approve_summary(session, provider_id, created.id, 2)
    assert approved is not None
    assert approved.status == "approved"
    assert approved.approved_by == provider_id
    assert approved.approved_version is not None
    assert approved.approved_version.version_number == 2
    approved_version = SummaryRepository(session).get_approved_version(
        provider_id, created.id
    )
    assert approved_version is not None
    assert approved_version.version_number == 2
    assert SummaryRepository(session).get_approved_version(
        "review-provider-b", created.id
    ) is None
    assert (
        approved.approved_version.content.sections[0].statements[0].text
        == "Provider-edited summary."
    )

    versions = list_summary_versions(session, provider_id, created.id)
    assert versions is not None
    assert [version.version_number for version in versions] == [1, 2]
    audit_events = list(
        session.scalars(
            select(SummaryApprovalEvent).where(
                SummaryApprovalEvent.summary_id == created.id
            )
        )
    )
    assert len(audit_events) == 1
    assert audit_events[0].provider_id == provider_id
    assert audit_events[0].version_id == approved.approved_version.id


def test_summary_workflow_pauses_and_resumes_with_approval(
    review_environment: tuple[Session, str, str],
):
    from app.services.summary_orchestration import (
        reset_summary_workflow_checkpoints,
        resume_summary_workflow,
        start_summary_workflow,
    )

    reset_summary_workflow_checkpoints()
    session, source_id, provider_id = review_environment
    draft, workflow_id = start_summary_workflow(
        session,
        provider_id,
        source_id,
        StubGenerator(),
    )

    assert draft is not None
    assert draft.status == "draft"
    assert draft.current_version == 1
    assert workflow_id

    approved = resume_summary_workflow(
        session,
        provider_id,
        draft.id,
        1,
        "approve",
    )
    assert approved is not None
    assert approved.status == "approved"
    assert approved.approved_by == provider_id


def test_summary_workflow_rejection_and_provider_isolation(
    review_environment: tuple[Session, str, str],
):
    from app.services.summary_orchestration import (
        SummaryWorkflowProviderMismatch,
        reset_summary_workflow_checkpoints,
        resume_summary_workflow,
        start_summary_workflow,
    )

    reset_summary_workflow_checkpoints()
    session, source_id, provider_id = review_environment
    draft, _workflow_id = start_summary_workflow(
        session,
        provider_id,
        source_id,
        StubGenerator(),
    )
    assert draft is not None

    with pytest.raises(SummaryWorkflowProviderMismatch):
        resume_summary_workflow(
            session,
            "review-provider-b",
            draft.id,
            1,
            "approve",
        )

    rejected = resume_summary_workflow(
        session,
        provider_id,
        draft.id,
        1,
        "reject",
    )
    assert rejected is not None
    assert rejected.status == "rejected"


def test_summary_workflow_rejects_invalid_decision(
    review_environment: tuple[Session, str, str],
):
    from app.services.summary_orchestration import (
        SummaryWorkflowDecisionInvalid,
        reset_summary_workflow_checkpoints,
        resume_summary_workflow,
        start_summary_workflow,
    )

    reset_summary_workflow_checkpoints()
    session, source_id, provider_id = review_environment
    draft, _workflow_id = start_summary_workflow(
        session,
        provider_id,
        source_id,
        StubGenerator(),
    )
    assert draft is not None

    with pytest.raises(SummaryWorkflowDecisionInvalid):
        resume_summary_workflow(
            session,
            provider_id,
            draft.id,
            1,
            "invalid",  # type: ignore[arg-type]
        )


def test_summary_workflow_rejects_invalid_and_repeated_decisions(
    review_environment: tuple[Session, str, str],
):
    from app.services.summary_orchestration import (
        SummaryWorkflowDecisionInvalid,
        reset_summary_workflow_checkpoints,
        resume_summary_workflow,
        start_summary_workflow,
    )

    reset_summary_workflow_checkpoints()
    session, source_id, provider_id = review_environment
    draft, _workflow_id = start_summary_workflow(
        session,
        provider_id,
        source_id,
        StubGenerator(),
    )
    assert draft is not None

    rejected = resume_summary_workflow(
        session,
        provider_id,
        draft.id,
        1,
        "reject",
    )
    assert rejected is not None
    assert rejected.status == "rejected"

    with pytest.raises(SummaryWorkflowDecisionInvalid):
        resume_summary_workflow(
            session,
            provider_id,
            draft.id,
            1,
            "approve",
        )


def test_rejected_draft_can_be_regenerated_as_a_new_version(
    review_environment: tuple[Session, str, str],
):
    session, source_id, provider_id = review_environment
    created = create_summary_review(session, provider_id, _draft(source_id))
    assert created is not None

    rejected = reject_summary(session, provider_id, created.id, 1)
    assert rejected is not None
    assert rejected.status == "rejected"
    assert session.scalar(
        select(SummaryApprovalEvent).where(
            SummaryApprovalEvent.summary_id == created.id
        )
    ) is None

    regenerated = regenerate_summary_draft(
        session,
        provider_id,
        created.id,
        1,
        StubGenerator(),
    )

    assert regenerated is not None
    assert regenerated.status == "draft"
    assert regenerated.current_version == 2
    assert (
        regenerated.content.sections[0].statements[0].text
        == "Regenerated sleep summary."
    )
    assert len(list_summary_versions(session, provider_id, created.id) or []) == 2


def test_regeneration_rejects_stale_or_approved_versions_before_generation(
    review_environment: tuple[Session, str, str],
):
    session, source_id, provider_id = review_environment
    created = create_summary_review(session, provider_id, _draft(source_id))
    assert created is not None

    class GeneratorMustNotRun(SummaryDraftGenerator):
        def generate(
            self, numbered_source: str, template: SummaryTemplate
        ) -> GeneratedSummaryDraft:
            raise AssertionError(
                f"Unexpected generation for {template}: {numbered_source}"
            )

    with pytest.raises(SummaryVersionConflict):
        regenerate_summary_draft(
            session, provider_id, created.id, 2, GeneratorMustNotRun()
        )

    approved = approve_summary(session, provider_id, created.id, 1)
    assert approved is not None
    with pytest.raises(SummaryInvalidTransition):
        regenerate_summary_draft(
            session, provider_id, created.id, 1, GeneratorMustNotRun()
        )


def test_summary_review_rejects_blank_oversized_and_empty_drafts(
    review_environment: tuple[Session, str, str],
):
    _, source_id, _ = review_environment

    with pytest.raises(ValidationError):
        _draft(source_id, statement_text="  ")
    with pytest.raises(ValidationError):
        _draft(source_id, statement_text="x" * 2_001)
    with pytest.raises(ValidationError):
        SummaryDraftNote(text="  ", sources=[])
    with pytest.raises(ValidationError):
        SummaryDraftNote(text="x" * 1_001, sources=[])

    empty_statement_draft = _draft(source_id)
    empty_statement_draft.sections[0].statements.clear()
    with pytest.raises(ValidationError):
        SummaryDraftRead.model_validate(empty_statement_draft.model_dump())

    invalid_source_supported_statement = _draft(source_id)
    invalid_source_supported_statement.sections[0].statements[0].sources.clear()
    with pytest.raises(ValidationError):
        SummaryDraftRead.model_validate(
            invalid_source_supported_statement.model_dump()
        )


def test_summary_review_rejects_bad_citations_and_cross_provider_inputs(
    review_environment: tuple[Session, str, str],
):
    session, source_id, provider_id = review_environment
    invalid = _draft(source_id)
    invalid.sections[0].statements[0].sources[0].excerpt = "Forged citation"
    with pytest.raises(SummaryReviewInputInvalid):
        create_summary_review(session, provider_id, invalid)

    other_source = SessionInputRepository(session).create(
        "review-provider-b",
        "review-client-b",
        input_type="raw_text",
        raw_text="Private notes.",
    )
    assert other_source is not None
    assert create_summary_review(
        session, provider_id, _draft(other_source.id)
    ) is None
    assert session.scalar(select(Summary).where(Summary.provider_id == provider_id)) is None


def test_invalid_transitions_and_stale_edits_do_not_change_summary(
    review_environment: tuple[Session, str, str],
):
    session, source_id, provider_id = review_environment
    created = create_summary_review(session, provider_id, _draft(source_id))
    assert created is not None

    with pytest.raises(SummaryVersionConflict):
        update_summary_draft(
            session,
            provider_id,
            created.id,
            SummaryReviewUpdate(expected_version=2, content=_draft(source_id)),
        )
    with pytest.raises(SummaryVersionConflict):
        approve_summary(session, provider_id, created.id, 2)
    unchanged = get_summary_review(session, provider_id, created.id)
    assert unchanged is not None
    assert unchanged.current_version == 1
    assert len(list_summary_versions(session, provider_id, created.id) or []) == 1
    assert session.scalar(
        select(SummaryApprovalEvent).where(
            SummaryApprovalEvent.summary_id == created.id
        )
    ) is None

    approved = approve_summary(session, provider_id, created.id, 1)
    assert approved is not None
    with pytest.raises(SummaryInvalidTransition):
        reject_summary(session, provider_id, created.id, 1)
    with pytest.raises(SummaryInvalidTransition):
        update_summary_draft(
            session,
            provider_id,
            created.id,
            SummaryReviewUpdate(expected_version=1, content=_draft(source_id)),
        )
    persisted = session.scalar(select(Summary).where(Summary.id == created.id))
    assert persisted is not None
    assert persisted.status == "approved"
    persisted_version = session.scalar(
        select(SummaryVersion).where(SummaryVersion.summary_id == created.id)
    )
    assert persisted_version is not None
    assert persisted_version.version_number == 1


@pytest.fixture
def review_api_client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                Provider(id="review-api-provider-a", name="Provider A"),
                Provider(id="review-api-provider-b", name="Provider B"),
            ]
        )
        session.flush()
        session.add_all(
            [
                Client(
                    id="review-api-client-a",
                    provider_id="review-api-provider-a",
                    name="Client A",
                ),
                Client(
                    id="review-api-client-b",
                    provider_id="review-api-provider-b",
                    name="Client B",
                ),
            ]
        )
        session.commit()

    def override_session() -> Generator[Session, None, None]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_current_provider] = lambda: {
        "provider_id": "review-api-provider-a"
    }
    app.dependency_overrides[get_summary_generator] = lambda: StubGenerator()
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_summary_review_api_persists_and_scopes_approval(
    review_api_client: TestClient,
):
    client = review_api_client
    saved_input = client.post(
        "/api/v1/clients/review-api-client-a/session-inputs/text",
        json={"raw_text": "Client reports improved sleep.\nSleep duration not stated."},
    )
    assert saved_input.status_code == 201
    generated = client.post(
        f"/api/v1/session-inputs/{saved_input.json()['id']}/summary-draft"
    )
    assert generated.status_code == 200
    saved = client.post(
        f"/api/v1/session-inputs/{saved_input.json()['id']}/summaries",
        json={"content": generated.json()},
    )
    assert saved.status_code == 201
    summary_id = saved.json()["id"]
    content = saved.json()["content"]
    content["sections"][0]["statements"][0]["text"] = "Provider reviewed the note."
    updated = client.put(
        f"/api/v1/summaries/{summary_id}",
        json={"expected_version": 1, "content": content},
    )
    assert updated.status_code == 200
    assert updated.json()["current_version"] == 2
    approved = client.post(
        f"/api/v1/summaries/{summary_id}/approve",
        json={"expected_version": 2},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["approved_by"] == "review-api-provider-a"
    assert (
        approved.json()["approved_version"]["content"]["sections"][0]["statements"][0][
            "text"
        ]
        == "Provider reviewed the note."
    )

    listed = client.get("/api/v1/clients/review-api-client-a/summaries")
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == summary_id
    versions = client.get(f"/api/v1/summaries/{summary_id}/versions")
    assert versions.status_code == 200
    assert [version["version_number"] for version in versions.json()] == [1, 2]

    denied = client.get("/api/v1/summaries/not-owned")
    assert denied.status_code == 404
    repeated_approval = client.post(
        f"/api/v1/summaries/{summary_id}/approve",
        json={"expected_version": 2},
    )
    assert repeated_approval.status_code == 409


def test_summary_review_api_rejects_forged_source_citation(
    review_api_client: TestClient,
):
    client = review_api_client
    saved_input = client.post(
        "/api/v1/clients/review-api-client-a/session-inputs/text",
        json={"raw_text": "Client reports improved sleep."},
    )
    assert saved_input.status_code == 201
    generated = client.post(
        f"/api/v1/session-inputs/{saved_input.json()['id']}/summary-draft"
    )
    assert generated.status_code == 200
    content = generated.json()
    content["sections"][0]["statements"][0]["sources"][0]["excerpt"] = (
        "Forged source excerpt"
    )

    response = client.post(
        f"/api/v1/session-inputs/{saved_input.json()['id']}/summaries",
        json={"content": content},
    )

    assert response.status_code == 422
