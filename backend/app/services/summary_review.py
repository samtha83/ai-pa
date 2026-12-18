from sqlalchemy.orm import Session

from app.models import Summary
from app.repositories import (
    ClientRepository,
    SessionInputRepository,
    SummaryInvalidTransition,
    SummaryRepository,
    SummaryVersionConflict,
)
from app.schemas.summary import (
    SUMMARY_TEMPLATE_SECTIONS,
    SummaryDraftRead,
    SummaryReviewRead,
    SummaryReviewUpdate,
    SummaryVersionRead,
)
from app.services.summary_generation import (
    SummaryDraftGenerator,
    SummaryGenerationFailed,
    SummaryGenerationNotConfigured,
    SummarySourceTooLarge,
    SummarySourceUnavailable,
    _read_input_content,
    generate_summary_draft,
)


class SummaryReviewInputInvalid(Exception):
    pass


def _validate_content(
    session: Session,
    provider_id: str,
    content: SummaryDraftRead,
    expected_input_id: str | None = None,
) -> SummaryDraftRead | None:
    if expected_input_id is not None and content.session_input_id != expected_input_id:
        raise SummaryReviewInputInvalid(
            "Summary content must refer to the original session input."
        )
    section_titles = [section.title for section in content.sections]
    if section_titles != SUMMARY_TEMPLATE_SECTIONS[content.template]:
        raise SummaryReviewInputInvalid(
            "Summary sections must match the selected template."
        )

    session_input = SessionInputRepository(session).get(
        provider_id, content.session_input_id
    )
    if session_input is None:
        return None

    source_lines = {
        line_number: line
        for line_number, line in enumerate(
            _read_input_content(session_input).splitlines(), start=1
        )
        if line.strip()
    }
    all_notes = [
        statement
        for section in content.sections
        for statement in section.statements
    ] + content.uncertainties + content.missing_information
    for note in all_notes:
        for source in note.sources:
            if source.session_input_id != session_input.id:
                raise SummaryReviewInputInvalid(
                    "Summary sources must refer to the original session input."
                )
            if source_lines.get(source.line_number) != source.excerpt:
                raise SummaryReviewInputInvalid(
                    "A summary source citation does not match the saved input."
                )
    return content


def _review_read(
    session: Session, provider_id: str, summary: Summary
) -> SummaryReviewRead:
    repository = SummaryRepository(session)
    current_version = repository.get_version(
        provider_id, summary, summary.current_version
    )
    if current_version is None:
        raise SummaryGenerationFailed("The current summary version is unavailable.")

    approval_event = repository.get_approval(provider_id, summary.id)
    approved_version = (
        repository.get_version_by_id(
            provider_id, summary.id, approval_event.version_id
        )
        if approval_event is not None
        else None
    )
    return SummaryReviewRead(
        id=summary.id,
        client_id=summary.client_id,
        session_input_id=summary.session_input_id,
        status=summary.status,
        current_version=summary.current_version,
        content=SummaryDraftRead.model_validate(current_version.content),
        approved_version=(
            SummaryVersionRead.model_validate(approved_version)
            if approved_version is not None
            else None
        ),
        approved_at=(
            approval_event.created_at if approval_event is not None else None
        ),
        approved_by=(
            approval_event.provider_id if approval_event is not None else None
        ),
        created_at=summary.created_at,
        updated_at=summary.updated_at,
    )


def create_summary_review(
    session: Session,
    provider_id: str,
    content: SummaryDraftRead,
) -> SummaryReviewRead | None:
    validated = _validate_content(session, provider_id, content)
    if validated is None:
        return None
    summary = SummaryRepository(session).create(
        provider_id, validated.model_dump(mode="json")
    )
    return (
        _review_read(session, provider_id, summary)
        if summary is not None
        else None
    )


def get_summary_review(
    session: Session, provider_id: str, summary_id: str
) -> SummaryReviewRead | None:
    summary = SummaryRepository(session).get(provider_id, summary_id)
    return _review_read(session, provider_id, summary) if summary else None


def list_client_summaries(
    session: Session, provider_id: str, client_id: str
) -> list[SummaryReviewRead] | None:
    if ClientRepository(session).get(provider_id, client_id) is None:
        return None
    return [
        _review_read(session, provider_id, summary)
        for summary in SummaryRepository(session).list_for_client(
            provider_id, client_id
        )
    ]


def list_summary_versions(
    session: Session, provider_id: str, summary_id: str
) -> list[SummaryVersionRead] | None:
    repository = SummaryRepository(session)
    if repository.get(provider_id, summary_id) is None:
        return None
    return [
        SummaryVersionRead.model_validate(version)
        for version in repository.list_versions(provider_id, summary_id)
    ]


def update_summary_draft(
    session: Session,
    provider_id: str,
    summary_id: str,
    payload: SummaryReviewUpdate,
) -> SummaryReviewRead | None:
    repository = SummaryRepository(session)
    summary = repository.get(provider_id, summary_id)
    if summary is None:
        return None
    validated = _validate_content(
        session, provider_id, payload.content, summary.session_input_id
    )
    if validated is None:
        return None
    updated = repository.append_version(
        provider_id,
        summary_id,
        payload.expected_version,
        validated.model_dump(mode="json"),
    )
    return _review_read(session, provider_id, updated) if updated else None


def regenerate_summary_draft(
    session: Session,
    provider_id: str,
    summary_id: str,
    expected_version: int,
    generator: SummaryDraftGenerator | None = None,
) -> SummaryReviewRead | None:
    repository = SummaryRepository(session)
    summary = repository.get(provider_id, summary_id)
    if summary is None:
        return None
    repository.validate_version(
        summary, expected_version, allow_rejected=True
    )
    generated = generate_summary_draft(
        session,
        provider_id,
        summary.session_input_id,
        generator,
    )
    if generated is None:
        return None
    validated = _validate_content(
        session, provider_id, generated, summary.session_input_id
    )
    if validated is None:
        return None
    updated = repository.append_version(
        provider_id,
        summary_id,
        expected_version,
        validated.model_dump(mode="json"),
        allow_rejected=True,
    )
    return _review_read(session, provider_id, updated) if updated else None


def reject_summary(
    session: Session,
    provider_id: str,
    summary_id: str,
    expected_version: int,
) -> SummaryReviewRead | None:
    summary = SummaryRepository(session).reject(
        provider_id, summary_id, expected_version
    )
    return _review_read(session, provider_id, summary) if summary else None


def approve_summary(
    session: Session,
    provider_id: str,
    summary_id: str,
    expected_version: int,
) -> SummaryReviewRead | None:
    summary = SummaryRepository(session).approve(
        provider_id, summary_id, expected_version
    )
    return _review_read(session, provider_id, summary) if summary else None


__all__ = [
    "SummaryDraftGenerator",
    "SummaryGenerationFailed",
    "SummaryGenerationNotConfigured",
    "SummaryInvalidTransition",
    "SummaryReviewInputInvalid",
    "SummarySourceTooLarge",
    "SummarySourceUnavailable",
    "SummaryVersionConflict",
    "approve_summary",
    "create_summary_review",
    "get_summary_review",
    "list_client_summaries",
    "list_summary_versions",
    "regenerate_summary_draft",
    "reject_summary",
    "update_summary_draft",
]
