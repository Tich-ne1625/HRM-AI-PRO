from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, Field

from app.modules.organization.schemas import Input
from app.modules.work_management.schemas import Text


class HandoverPreview(Input):
    new_manager_id: UUID
    expected_updated_at: AwareDatetime
    reason: Text


class HandoverConfirm(HandoverPreview):
    client_request_id: UUID
    preview_hash: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
