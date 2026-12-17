from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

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

    text: str
    classification: SummaryStatementClassification
    sources: list[SummarySourceMarker] = Field(min_length=1)


class SummaryDraftSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    statements: list[SummaryDraftStatement]


class SummaryDraftNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    sources: list[SummarySourceMarker]


class SummaryDraftRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_input_id: str
    template: SummaryTemplate
    sections: list[SummaryDraftSection]
    uncertainties: list[SummaryDraftNote]
    missing_information: list[SummaryDraftNote]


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
