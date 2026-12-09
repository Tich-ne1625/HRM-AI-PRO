from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ManagerHandover(Base):
    __tablename__ = "manager_handovers"
    __table_args__ = (
        UniqueConstraint("requested_by", "client_request_id", name="uq_manager_handover_client"),
        CheckConstraint(
            "old_manager_id <> new_manager_id AND employee_id <> new_manager_id",
            name="ck_handover_managers",
        ),
        CheckConstraint("length(btrim(reason)) > 0", name="ck_handover_reason"),
        CheckConstraint(
            "jsonb_typeof(manifest) = 'object' AND jsonb_typeof(summary) = 'object'",
            name="ck_handover_manifest",
        ),
        Index("ix_manager_handovers_employee", "employee_id", "effective_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    employee_id: Mapped[UUID] = mapped_column(ForeignKey("employees.id"))
    employee_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    old_manager_id: Mapped[UUID] = mapped_column(ForeignKey("employees.id"))
    new_manager_id: Mapped[UUID] = mapped_column(ForeignKey("employees.id"))
    old_manager_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    new_manager_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    client_request_id: Mapped[UUID]
    request_hash: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(Text)
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    manifest: Mapped[dict[str, object]] = mapped_column(JSONB)
    summary: Mapped[dict[str, object]] = mapped_column(JSONB)
