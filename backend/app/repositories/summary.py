from collections.abc import Mapping

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import (
    SessionInput,
    Summary,
    SummaryApprovalEvent,
    SummaryVersion,
    SummaryWorkflow,
)


class SummaryVersionConflict(Exception):
    pass


class SummaryInvalidTransition(Exception):
    pass


class SummaryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    @staticmethod
    def validate_version(
        summary: Summary,
        expected_version: int,
        *,
        allow_rejected: bool = False,
    ) -> None:
        allowed_statuses = {"draft", "rejected"} if allow_rejected else {"draft"}
        if summary.status not in allowed_statuses:
            raise SummaryInvalidTransition(
                f"Cannot update a summary with status '{summary.status}'."
            )
        if summary.current_version != expected_version:
            raise SummaryVersionConflict("The summary has changed; reload it and retry.")

    def create(
        self,
        provider_id: str,
        content: Mapping[str, object],
    ) -> Summary | None:
        session_input_id = str(content["session_input_id"])
        session_input = self.session.scalar(
            select(SessionInput).where(
                SessionInput.id == session_input_id,
                SessionInput.provider_id == provider_id,
            )
        )
        if session_input is None:
            return None

        summary = Summary(
            provider_id=provider_id,
            client_id=session_input.client_id,
            session_input_id=session_input.id,
            status="draft",
            current_version=1,
        )
        self.session.add(summary)
        self.session.flush()
        self.session.add(
            SummaryVersion(
                summary_id=summary.id,
                provider_id=provider_id,
                version_number=1,
                content=dict(content),
                created_by=provider_id,
            )
        )
        self.session.commit()
        self.session.refresh(summary)
        return summary

    def get(self, provider_id: str, summary_id: str) -> Summary | None:
        return self.session.scalar(
            select(Summary).where(
                Summary.id == summary_id,
                Summary.provider_id == provider_id,
            )
        )

    def create_workflow(
        self,
        provider_id: str,
        summary_id: str,
        workflow_id: str,
    ) -> SummaryWorkflow:
        workflow = SummaryWorkflow(
            provider_id=provider_id,
            summary_id=summary_id,
            workflow_id=workflow_id,
        )
        self.session.add(workflow)
        self.session.commit()
        return workflow

    def get_workflow(
        self,
        provider_id: str,
        summary_id: str,
    ) -> SummaryWorkflow | None:
        return self.session.scalar(
            select(SummaryWorkflow).where(
                SummaryWorkflow.summary_id == summary_id,
                SummaryWorkflow.provider_id == provider_id,
            )
        )

    def get_workflow_by_summary(
        self,
        summary_id: str,
    ) -> SummaryWorkflow | None:
        return self.session.scalar(
            select(SummaryWorkflow).where(SummaryWorkflow.summary_id == summary_id)
        )

    def list_for_client(self, provider_id: str, client_id: str) -> list[Summary]:
        statement = (
            select(Summary)
            .where(
                Summary.provider_id == provider_id,
                Summary.client_id == client_id,
            )
            .order_by(Summary.updated_at.desc(), Summary.id)
        )
        return list(self.session.scalars(statement))

    def get_version(
        self, provider_id: str, summary: Summary, version_number: int
    ) -> SummaryVersion | None:
        return self.session.scalar(
            select(SummaryVersion).where(
                SummaryVersion.summary_id == summary.id,
                SummaryVersion.provider_id == provider_id,
                SummaryVersion.version_number == version_number,
            )
        )

    def list_versions(
        self, provider_id: str, summary_id: str
    ) -> list[SummaryVersion]:
        statement = (
            select(SummaryVersion)
            .where(
                SummaryVersion.summary_id == summary_id,
                SummaryVersion.provider_id == provider_id,
            )
            .order_by(SummaryVersion.version_number)
        )
        return list(self.session.scalars(statement))

    def get_version_by_id(
        self, provider_id: str, summary_id: str, version_id: str
    ) -> SummaryVersion | None:
        return self.session.scalar(
            select(SummaryVersion).where(
                SummaryVersion.id == version_id,
                SummaryVersion.summary_id == summary_id,
                SummaryVersion.provider_id == provider_id,
            )
        )

    def get_approval(
        self, provider_id: str, summary_id: str
    ) -> SummaryApprovalEvent | None:
        return self.session.scalar(
            select(SummaryApprovalEvent).where(
                SummaryApprovalEvent.summary_id == summary_id,
                SummaryApprovalEvent.provider_id == provider_id,
            )
        )

    def get_approved_version(
        self, provider_id: str, summary_id: str
    ) -> SummaryVersion | None:
        approval_event = self.get_approval(provider_id, summary_id)
        if approval_event is None:
            return None
        return self.get_version_by_id(
            provider_id, summary_id, approval_event.version_id
        )

    def append_version(
        self,
        provider_id: str,
        summary_id: str,
        expected_version: int,
        content: Mapping[str, object],
        *,
        allow_rejected: bool = False,
    ) -> Summary | None:
        summary = self.get(provider_id, summary_id)
        if summary is None:
            return None
        allowed_statuses = {"draft", "rejected"} if allow_rejected else {"draft"}
        self.validate_version(
            summary, expected_version, allow_rejected=allow_rejected
        )

        next_version = expected_version + 1
        result = self.session.execute(
            update(Summary)
            .where(
                Summary.id == summary_id,
                Summary.provider_id == provider_id,
                Summary.current_version == expected_version,
                Summary.status.in_(allowed_statuses),
            )
            .values(
                current_version=next_version,
                status="draft",
                updated_at=func.now(),
            )
        )
        if result.rowcount != 1:
            self.session.rollback()
            raise SummaryVersionConflict("The summary has changed; reload it and retry.")

        self.session.add(
            SummaryVersion(
                summary_id=summary_id,
                provider_id=provider_id,
                version_number=next_version,
                content=dict(content),
                created_by=provider_id,
            )
        )
        self.session.commit()
        self.session.refresh(summary)
        return summary

    def reject(
        self, provider_id: str, summary_id: str, expected_version: int
    ) -> Summary | None:
        return self._transition(
            provider_id,
            summary_id,
            expected_version,
            target_status="rejected",
        )

    def approve(
        self, provider_id: str, summary_id: str, expected_version: int
    ) -> Summary | None:
        summary = self.get(provider_id, summary_id)
        if summary is None:
            return None
        if summary.status != "draft":
            raise SummaryInvalidTransition(
                f"Cannot approve a summary with status '{summary.status}'."
            )
        if summary.current_version != expected_version:
            raise SummaryVersionConflict("The summary has changed; reload it and retry.")

        version = self.get_version(provider_id, summary, expected_version)
        if version is None:
            raise SummaryVersionConflict("The current summary version is unavailable.")

        result = self.session.execute(
            update(Summary)
            .where(
                Summary.id == summary_id,
                Summary.provider_id == provider_id,
                Summary.status == "draft",
                Summary.current_version == expected_version,
            )
            .values(status="approved", updated_at=func.now())
        )
        if result.rowcount != 1:
            self.session.rollback()
            raise SummaryVersionConflict("The summary has changed; reload it and retry.")

        self.session.add(
            SummaryApprovalEvent(
                summary_id=summary_id,
                provider_id=provider_id,
                version_id=version.id,
            )
        )
        self.session.commit()
        self.session.refresh(summary)
        return summary

    def _transition(
        self,
        provider_id: str,
        summary_id: str,
        expected_version: int,
        *,
        target_status: str,
    ) -> Summary | None:
        summary = self.get(provider_id, summary_id)
        if summary is None:
            return None
        if summary.status != "draft":
            raise SummaryInvalidTransition(
                f"Cannot {target_status} a summary with status '{summary.status}'."
            )
        if summary.current_version != expected_version:
            raise SummaryVersionConflict("The summary has changed; reload it and retry.")

        result = self.session.execute(
            update(Summary)
            .where(
                Summary.id == summary_id,
                Summary.provider_id == provider_id,
                Summary.status == "draft",
                Summary.current_version == expected_version,
            )
            .values(status=target_status, updated_at=func.now())
        )
        if result.rowcount != 1:
            self.session.rollback()
            raise SummaryVersionConflict("The summary has changed; reload it and retry.")

        self.session.commit()
        self.session.refresh(summary)
        return summary
