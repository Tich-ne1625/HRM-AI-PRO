"""Documented work deadline extensions; preserve existing work/evidence rows."""

import sqlalchemy as sa

from alembic import op

revision = "20261206_0015"
down_revision = "20261206_0014"
branch_labels = None
depends_on = None

OLD_KINDS = (
    "'plan_saved','plan_submit','plan_approve','plan_clarify','plan_acknowledge',"
    "'plan_comment','created','publish','start','update','block','unblock','submit',"
    "'return','accept','cancel','reopen','comment','request_change'"
)


def upgrade() -> None:
    op.create_table(
        "work_deadline_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("work_item_id", sa.Uuid(), sa.ForeignKey("work_items.id"), nullable=False),
        sa.Column("client_request_id", sa.Uuid(), nullable=False),
        sa.Column("base_version", sa.Integer(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("from_due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("to_due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), server_default="PENDING", nullable=False),
        sa.Column("resolved_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("decision_reason", sa.Text()),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("requested_by", "client_request_id", name="uq_deadline_request_client"),
        sa.UniqueConstraint("work_item_id", "base_version", name="uq_deadline_request_version"),
        sa.CheckConstraint(
            "base_version >= 1 AND to_due_at > from_due_at", name="ck_deadline_bounds"
        ),
        sa.CheckConstraint(
            "requested_by <> reviewer_id AND length(btrim(reason)) > 0",
            name="ck_deadline_request_actor",
        ),
        sa.CheckConstraint(
            "(status = 'PENDING' AND resolved_by IS NULL AND resolved_at IS NULL "
            "AND decision_reason IS NULL) OR (status IN ('APPROVED','REJECTED','WITHDRAWN') "
            "AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL "
            "AND decision_reason IS NOT NULL AND length(btrim(decision_reason)) > 0)",
            name="ck_deadline_resolution",
        ),
    )
    op.create_index(
        "uq_deadline_request_pending",
        "work_deadline_requests",
        ["work_item_id"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.drop_constraint("ck_work_events_kind", "work_events", type_="check")
    op.create_check_constraint(
        "ck_work_events_kind",
        "work_events",
        f"kind IN ({OLD_KINDS},"
        "'deadline_request','deadline_approve','deadline_reject',"
        "'deadline_withdraw')",
    )
    op.execute("""
    CREATE OR REPLACE FUNCTION protect_deadline_request() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'deadline history cannot be deleted' USING ERRCODE = '23514'; END IF;
      IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'PENDING' THEN
          RAISE EXCEPTION 'request starts pending' USING ERRCODE = '23514'; END IF;
        RETURN NEW;
      END IF;
      IF OLD.status <> 'PENDING' OR NEW.status NOT IN ('APPROVED','REJECTED','WITHDRAWN')
         OR ROW(NEW.id,NEW.work_item_id,NEW.client_request_id,NEW.base_version,
                NEW.requested_by,NEW.reviewer_id,NEW.from_due_at,NEW.to_due_at,
                NEW.reason,NEW.requested_at)
            IS DISTINCT FROM
            ROW(OLD.id,OLD.work_item_id,OLD.client_request_id,OLD.base_version,
                OLD.requested_by,OLD.reviewer_id,OLD.from_due_at,OLD.to_due_at,
                OLD.reason,OLD.requested_at)
         OR (NEW.status = 'WITHDRAWN' AND NEW.resolved_by <> OLD.requested_by)
         OR (NEW.status IN ('APPROVED','REJECTED') AND NEW.resolved_by <> OLD.reviewer_id)
      THEN RAISE EXCEPTION 'deadline history is immutable except one decision'
        USING ERRCODE = '23514'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER protect_deadline_request BEFORE INSERT OR UPDATE OR DELETE
      ON work_deadline_requests FOR EACH ROW EXECUTE FUNCTION protect_deadline_request();
    """)


def downgrade() -> None:
    # Refuse destructive rollback once business requests have been written.
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM work_deadline_requests)")):
        raise RuntimeError("Keep deadline history; use a forward fix")
    op.drop_table("work_deadline_requests")
    op.execute("DROP FUNCTION protect_deadline_request()")
    op.drop_constraint("ck_work_events_kind", "work_events", type_="check")
    op.create_check_constraint("ck_work_events_kind", "work_events", f"kind IN ({OLD_KINDS})")
