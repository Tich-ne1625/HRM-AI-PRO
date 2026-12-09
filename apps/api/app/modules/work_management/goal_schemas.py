from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BeforeValidator, Field, PlainSerializer, StrictInt, model_validator

from app.core.decimal_types import PositiveWeight, Version, decimal_string, four_places
from app.modules.organization.schemas import Input
from app.modules.work_management.schemas import Command, Text

Target = Annotated[
    Decimal,
    BeforeValidator(lambda value: decimal_string(value, 4)),
    Field(gt=0, le=Decimal("1000000000000"), max_digits=18, decimal_places=4),
    PlainSerializer(four_places, return_type=str, when_used="json"),
]
MeasurementVersion = Annotated[StrictInt, Field(ge=0)]
Fingerprint = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoalTermsInput(Input):
    goal_id: UUID
    target: Target
    weight: PositiveWeight


class GoalPreviewInput(Input):
    expected_version: Version
    expected_measurement_version: MeasurementVersion
    goals: list[GoalTermsInput] | None = Field(default=None, min_length=1, max_length=30)
    reason: Text | None = None
    request_id: UUID | None = None

    @model_validator(mode="after")
    def intent(self) -> Self:
        if self.request_id is not None:
            if self.goals is not None or self.reason is not None:
                raise ValueError("Review an existing request without replacing its contents")
        elif self.goals is None or self.reason is None:
            raise ValueError("A proposal requires all goals and a reason")
        return self


class GoalRequestInput(Command):
    expected_measurement_version: MeasurementVersion
    goals: list[GoalTermsInput] = Field(min_length=1, max_length=30)
    reason: Text
    preview_hash: Fingerprint


class GoalDecisionInput(Command):
    expected_measurement_version: MeasurementVersion
    request_id: UUID
    action: Literal["accept", "reject", "withdraw"]
    reason: Text
    preview_hash: Fingerprint | None = None

    @model_validator(mode="after")
    def consent(self) -> Self:
        if self.action == "accept" and self.preview_hash is None:
            raise ValueError("Acceptance requires a current impact preview")
        return self
