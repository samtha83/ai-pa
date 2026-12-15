from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


SessionInputType = Literal["raw_text", "file_reference"]
SessionInputStatus = Literal["pending", "processing", "completed", "failed"]


class SessionInputTextCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    raw_text: str = Field(min_length=1, max_length=100_000)

    @field_validator("raw_text")
    @classmethod
    def raw_text_must_not_be_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("Session notes cannot be blank.")
        return value


class SessionInputRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    client_id: str
    input_type: SessionInputType
    processing_status: SessionInputStatus
    created_at: datetime
