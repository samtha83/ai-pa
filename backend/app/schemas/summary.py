from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.preferences import SummaryTemplate


SummaryStatementClassification = Literal["source_supported", "inference"]


class GeneratedSummaryStatement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=2_000)
    classification: SummaryStatementClassification
    source_lines: list[int] = Field(min_length=1, max_length=10)


class GeneratedSummarySection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=100)
    statements: list[GeneratedSummaryStatement]


class GeneratedSummaryNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=1_000)
    source_lines: list[int]


class GeneratedSummaryDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sections: list[GeneratedSummarySection] = Field(min_length=1)
    uncertainties: list[GeneratedSummaryNote]
    missing_information: list[GeneratedSummaryNote]

    @model_validator(mode="after")
    def require_summary_statements(self) -> "GeneratedSummaryDraft":
        if not any(section.statements for section in self.sections):
            raise ValueError("A summary draft must contain at least one statement.")
        return self


class SummarySourceMarker(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_input_id: str
    line_number: int = Field(ge=1)
    excerpt: str = Field(min_length=1)


class SummaryDraftStatement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=2_000)
    classification: SummaryStatementClassification
    sources: list[SummarySourceMarker]

    @field_validator("text")
    @classmethod
    def require_nonblank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Summary statement text must not be blank.")
        return value

    @model_validator(mode="after")
    def require_sources_for_source_supported(self) -> "SummaryDraftStatement":
        if self.classification == "source_supported" and not self.sources:
            raise ValueError(
                "Source-supported statements must include at least one source."
            )
        return self


class SummaryDraftSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    statements: list[SummaryDraftStatement]


class SummaryDraftNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=1_000)
    sources: list[SummarySourceMarker]

    @field_validator("text")
    @classmethod
    def require_nonblank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Summary note text must not be blank.")
        return value


class SummaryDraftRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_input_id: str
    template: SummaryTemplate
    sections: list[SummaryDraftSection]
    uncertainties: list[SummaryDraftNote]
    missing_information: list[SummaryDraftNote]

    @model_validator(mode="after")
    def require_summary_statements(self) -> "SummaryDraftRead":
        if not any(section.statements for section in self.sections):
            raise ValueError("A summary draft must contain at least one statement.")
        return self


SummaryReviewStatus = Literal["draft", "rejected", "approved"]


class SummaryReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: SummaryDraftRead


class SummaryReviewUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    content: SummaryDraftRead


class SummaryVersionExpectation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)


class SummaryVersionRead(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: str
    version_number: int
    content: SummaryDraftRead
    created_by: str
    created_at: datetime


class SummaryReviewRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    client_id: str
    session_input_id: str
    status: SummaryReviewStatus
    current_version: int
    content: SummaryDraftRead
    approved_version: SummaryVersionRead | None
    approved_at: datetime | None
    approved_by: str | None
    created_at: datetime
    updated_at: datetime


SUMMARY_TEMPLATE_SECTIONS: dict[SummaryTemplate, list[str]] = {
    "standard": ["Summary", "Key points", "Open questions"],
    "concise": ["Brief summary", "Key point"],
    "detailed": [
        "Session overview",
        "Topics discussed",
        "Source-supported details",
        "Open questions",
    ],
    "soap": ["Subjective", "Objective", "Assessment", "Plan"],
    "dap": ["Data", "Assessment", "Plan"],
    "coaching_recap": [
        "Session overview",
        "Progress and strengths",
        "Challenges",
        "Goals and next steps",
    ],
}
