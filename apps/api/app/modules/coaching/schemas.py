import json
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.modules.organization.schemas import Input
from app.modules.work_management.schemas import Command, WorkCreate


def plain(value: str) -> str:
    if any(ord(c) < 32 and c not in "\n\t" for c in value) or "\x7f" in value:
        raise ValueError("Control characters are not allowed")
    return value


Text = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=1200),
    AfterValidator(plain),
]


class ThreadCreate(Command):
    anchor_kind: Literal["PLAN", "WORK", "CHECKIN", "CYCLE"]
    anchor_id: UUID


class TurnCreate(Command):
    question: Annotated[
        str,
        StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=4000),
        AfterValidator(plain),
    ]
    retry_of: UUID | None = None


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: Text
    source_ids: list[Annotated[str, StringConstraints(pattern=r"^S[1-9][0-9]?$", strict=True)]] = (
        Field(min_length=1, max_length=5)
    )


class Suggestion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["CREATE_WORK", "PREPARE_CHECKIN", "DISCUSS"]
    text: Text


class CoachingOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    answer: Text
    observations: list[Observation] = Field(max_length=4)
    hypotheses: list[Text] = Field(max_length=2)
    clarifying_questions: list[Text] = Field(max_length=3)
    suggestions: list[Suggestion] = Field(max_length=3)
    limitations: list[Text] = Field(min_length=1, max_length=3)


def parse_output(raw: str) -> CoachingOutput:
    if len(raw.encode()) > 24000:
        raise ValueError("Output too large")

    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate key")
            result[key] = value
        return result

    def invalid(value: str) -> None:
        raise ValueError("Invalid number")

    return CoachingOutput.model_validate(
        json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    )


class HandoffPreview(Command):
    kind: Literal["CREATE_WORK", "PREPARE_CHECKIN", "SHARE_EXCERPT"]
    block_ids: list[str] = Field(min_length=1, max_length=4)
    target_id: UUID | None = None
    target_version: int = Field(ge=1)
    work: WorkCreate | None = None
    note: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def fields(self) -> "HandoffPreview":
        if len(self.block_ids) != len(set(self.block_ids)):
            raise ValueError("Duplicate block")
        if (self.kind == "CREATE_WORK") != (self.work is not None):
            raise ValueError("Work data is required only for creating work")
        if self.kind != "CREATE_WORK" and self.target_id is None:
            raise ValueError("Choose a destination")
        return self


class HandoffConfirm(Input):
    client_request_id: UUID
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
