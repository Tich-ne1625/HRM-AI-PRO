from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints

from app.modules.organization.schemas import Input

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]
Hash = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class Command(Input):
    expected_version: int = Field(ge=0)
    client_request_id: UUID
    body: Text


class Publish(Command):
    expected_hash: Hash
    outcome: Literal["SCORED", "INSUFFICIENT_DATA"]


class Discuss(Command):
    publication_id: UUID
    kind: Literal["ACKNOWLEDGE", "QUESTION", "DISSENT", "REPLY"]
    reply_to_id: UUID | None = None


class Finalize(Command):
    publication_id: UUID
    expected_hash: Hash
    acknowledge_open_optional_count: int = Field(default=0, ge=0)


class CaseCreate(Command):
    measurement_ids: list[UUID] = Field(min_length=1, max_length=100)
    input_due_at: AwareDatetime
    verification_due_at: AwareDatetime


class CaseAction(Command):
    action: Literal["approve", "reject", "close"]
    expected_case_version: int = Field(ge=1)


class Disposition(Command):
    measurement_id: UUID
    revision_id: UUID
