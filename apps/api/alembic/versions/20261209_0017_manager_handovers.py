"""Documented manager handover; preserve private sources and historical authors."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261209_0017"
down_revision = "20261209_0016"
branch_labels = None
depends_on = None

HANDOVER_DDL = r"""
CREATE TABLE manager_handovers (
        id UUID NOT NULL,
        employee_id UUID NOT NULL,
        employee_user_id UUID NOT NULL,
        old_manager_id UUID NOT NULL,
        new_manager_id UUID NOT NULL,
        old_manager_user_id UUID NOT NULL,
        new_manager_user_id UUID NOT NULL,
        requested_by UUID NOT NULL,
        client_request_id UUID NOT NULL,
        request_hash VARCHAR(64) NOT NULL,
        reason TEXT NOT NULL,
        effective_at TIMESTAMP WITH TIME ZONE NOT NULL,
        manifest JSONB NOT NULL,
        summary JSONB NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT uq_manager_handover_client UNIQUE (requested_by, client_request_id),
        CONSTRAINT ck_handover_managers CHECK (old_manager_id <> new_manager_id AND employee_id <>
new_manager_id),
        CONSTRAINT ck_handover_reason CHECK (length(btrim(reason)) > 0),
        CONSTRAINT ck_handover_manifest CHECK (jsonb_typeof(manifest) = 'object' AND
jsonb_typeof(summary) = 'object'),
        FOREIGN KEY(employee_id) REFERENCES employees (id),
        FOREIGN KEY(employee_user_id) REFERENCES users (id),
        FOREIGN KEY(old_manager_id) REFERENCES employees (id),
        FOREIGN KEY(new_manager_id) REFERENCES employees (id),
        FOREIGN KEY(old_manager_user_id) REFERENCES users (id),
        FOREIGN KEY(new_manager_user_id) REFERENCES users (id),
        FOREIGN KEY(requested_by) REFERENCES users (id)
)

;
CREATE INDEX ix_manager_handovers_employee ON manager_handovers (employee_id, effective_at, id);
"""

OLD_DEADLINE = r"""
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
"""

OLD_GOAL = r"""
CREATE OR REPLACE FUNCTION protect_goal_amendment() RETURNS trigger LANGUAGE
plpgsql AS $$
BEGIN
 IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'keep goal amendment history' USING ERRCODE =
'23514'; END IF;
 IF TG_OP = 'INSERT' THEN
  IF NEW.status <> 'PENDING' THEN RAISE EXCEPTION 'request starts pending' USING ERRCODE =
'23514'; END IF;
  RETURN NEW;
 END IF;
 IF OLD.status <> 'PENDING' OR NEW.status NOT IN ('ACCEPTED','REJECTED','WITHDRAWN')
 OR ROW(NEW.id,NEW.plan_id,NEW.client_request_id,NEW.base_version,NEW.base_measurement_version,
NEW.requested_by,
NEW.recipient_id,
NEW.before_terms,
NEW.after_terms,
NEW.proposed_impact,
NEW.reason,
NEW.created_at)
 IS DISTINCT FROM
ROW(OLD.id,OLD.plan_id,OLD.client_request_id,OLD.base_version,OLD.base_measurement_version,
OLD.requested_by,
OLD.recipient_id,
OLD.before_terms,
OLD.after_terms,
OLD.proposed_impact,
OLD.reason,
OLD.created_at)
 OR (NEW.status = 'WITHDRAWN' AND NEW.resolved_by <> OLD.requested_by)
 OR (NEW.status IN ('ACCEPTED','REJECTED') AND NEW.resolved_by <> OLD.recipient_id)
 THEN RAISE EXCEPTION 'goal amendment history is immutable except one decision' USING ERRCODE
= '23514'; END IF;
 RETURN NEW;
END $$;
"""

NEW_DEADLINE = r"""
CREATE OR REPLACE FUNCTION protect_deadline_request() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'deadline history cannot be deleted' USING ERRCODE = '23514'; END IF;
      IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'PENDING' THEN
          RAISE EXCEPTION 'request starts pending' USING ERRCODE = '23514'; END IF;
        RETURN NEW;
      END IF;
      IF OLD.status <> 'PENDING' OR NEW.status NOT IN
('APPROVED','REJECTED','WITHDRAWN','SUPERSEDED')
         OR ROW(NEW.id,NEW.work_item_id,NEW.client_request_id,NEW.base_version,
                NEW.requested_by,NEW.reviewer_id,NEW.from_due_at,NEW.to_due_at,
                NEW.reason,NEW.requested_at)
            IS DISTINCT FROM
            ROW(OLD.id,OLD.work_item_id,OLD.client_request_id,OLD.base_version,
                OLD.requested_by,OLD.reviewer_id,OLD.from_due_at,OLD.to_due_at,
                OLD.reason,OLD.requested_at)
         OR (NEW.status = 'WITHDRAWN' AND NEW.resolved_by <> OLD.requested_by)
         OR (NEW.status IN ('APPROVED','REJECTED') AND NEW.resolved_by <> OLD.reviewer_id)
       OR (NEW.status = 'SUPERSEDED' AND NOT EXISTS (
 SELECT 1 FROM manager_handovers h JOIN work_items w ON w.id = NEW.work_item_id JOIN work_plans p
ON p.id = w.plan_id
 JOIN cycle_participants cp ON cp.id = p.participant_id
 WHERE h.id = NEW.handover_id AND h.requested_by = NEW.resolved_by
 AND cp.employee_id = h.employee_id AND h.old_manager_user_id = NEW.reviewer_id AND
h.employee_user_id = NEW.requested_by))
 OR (NEW.status <> 'SUPERSEDED' AND NEW.handover_id IS DISTINCT FROM OLD.handover_id)
THEN RAISE EXCEPTION 'deadline history is immutable except one decision'
        USING ERRCODE = '23514'; END IF;
      RETURN NEW;
    END $$;
"""

NEW_GOAL = r"""
CREATE OR REPLACE FUNCTION protect_goal_amendment() RETURNS trigger LANGUAGE
plpgsql AS $$
BEGIN
 IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'keep goal amendment history' USING ERRCODE =
'23514'; END IF;
 IF TG_OP = 'INSERT' THEN
  IF NEW.status <> 'PENDING' THEN RAISE EXCEPTION 'request starts pending' USING ERRCODE =
'23514'; END IF;
  RETURN NEW;
 END IF;
 IF OLD.status <> 'PENDING' OR NEW.status NOT IN ('ACCEPTED','REJECTED','WITHDRAWN','SUPERSEDED')
 OR ROW(NEW.id,NEW.plan_id,NEW.client_request_id,NEW.base_version,NEW.base_measurement_version,
NEW.requested_by,
NEW.recipient_id,
NEW.before_terms,
NEW.after_terms,
NEW.proposed_impact,
NEW.reason,
NEW.created_at)
 IS DISTINCT FROM
ROW(OLD.id,OLD.plan_id,OLD.client_request_id,OLD.base_version,OLD.base_measurement_version,
OLD.requested_by,
OLD.recipient_id,
OLD.before_terms,
OLD.after_terms,
OLD.proposed_impact,
OLD.reason,
OLD.created_at)
 OR (NEW.status = 'WITHDRAWN' AND NEW.resolved_by <> OLD.requested_by)
 OR (NEW.status IN ('ACCEPTED','REJECTED') AND NEW.resolved_by <> OLD.recipient_id)
  OR (NEW.status = 'SUPERSEDED' AND NOT EXISTS (
 SELECT 1 FROM manager_handovers h JOIN work_plans p ON p.id = NEW.plan_id
 JOIN cycle_participants cp ON cp.id = p.participant_id
 WHERE h.id = NEW.handover_id AND h.requested_by = NEW.resolved_by
 AND cp.employee_id = h.employee_id AND h.old_manager_user_id = NEW.requested_by AND
h.employee_user_id = NEW.recipient_id))
 OR (NEW.status <> 'SUPERSEDED' AND NEW.handover_id IS DISTINCT FROM OLD.handover_id)
THEN RAISE EXCEPTION 'goal amendment history is immutable except one decision' USING ERRCODE
= '23514'; END IF;
 RETURN NEW;
END $$;
"""


OLD_PROGRESS = r"""
CREATE OR REPLACE FUNCTION preserve_progress_identity() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN
        IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'progress history cannot be deleted' USING ERRCODE = '23514';
        END IF;
        IF (TG_TABLE_NAME = 'measurements' AND
            (to_jsonb(OLD) - ARRAY[
                'version','number','status','effective_number','suspended','retired']) <>
            (to_jsonb(NEW) - ARRAY[
                'version','number','status','effective_number','suspended','retired']))
           OR (TG_TABLE_NAME = 'checkin_actions' AND
            (to_jsonb(OLD) - ARRAY['version','status']) <>
            (to_jsonb(NEW) - ARRAY['version','status'])) THEN
            RAISE EXCEPTION 'progress identity cannot be changed' USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
        END $$
"""

NEW_PROGRESS = r"""
CREATE OR REPLACE FUNCTION preserve_progress_identity() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN
        IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'progress history cannot be deleted' USING ERRCODE = '23514';
        END IF;

        IF TG_TABLE_NAME = 'checkin_actions' THEN
          IF (to_jsonb(OLD) - ARRAY['version','owner_id','reviewer_id']) =
             (to_jsonb(NEW) - ARRAY['version','owner_id','reviewer_id'])
             AND NEW.version = OLD.version + 1
             AND OLD.status NOT IN ('DONE','CANCELLED')
             AND EXISTS (
               SELECT 1 FROM manager_handovers h
               WHERE h.manifest->'support' @> jsonb_build_array(jsonb_build_array(
                 OLD.id::text, OLD.version, OLD.status, OLD.owner_id::text, OLD.reviewer_id::text))
               AND h.employee_user_id IN (OLD.owner_id, OLD.reviewer_id)
               AND NEW.owner_id = CASE WHEN OLD.owner_id = h.old_manager_user_id
                   THEN h.new_manager_user_id ELSE OLD.owner_id END
               AND NEW.reviewer_id = CASE WHEN OLD.reviewer_id = h.old_manager_user_id
                   THEN h.new_manager_user_id ELSE OLD.reviewer_id END
             ) THEN RETURN NEW; END IF;
        END IF;
        IF (TG_TABLE_NAME = 'measurements' AND
            (to_jsonb(OLD) - ARRAY[
                'version','number','status','effective_number','suspended','retired']) <>
            (to_jsonb(NEW) - ARRAY[
                'version','number','status','effective_number','suspended','retired']))
           OR (TG_TABLE_NAME = 'checkin_actions' AND
            (to_jsonb(OLD) - ARRAY['version','status']) <>
            (to_jsonb(NEW) - ARRAY['version','status'])) THEN
            RAISE EXCEPTION 'progress identity cannot be changed' USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
        END $$
"""


def upgrade():
    op.execute(HANDOVER_DDL)
    op.execute("""CREATE OR REPLACE FUNCTION protect_manager_handover() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'keep manager handover history' USING ERRCODE = '23514'; END $$;
    CREATE TRIGGER protect_manager_handover BEFORE UPDATE OR DELETE ON manager_handovers
    FOR EACH ROW EXECUTE FUNCTION protect_manager_handover();""")
    for table in ("work_deadline_requests", "work_goal_amendments", "notifications"):
        op.add_column(table, sa.Column("handover_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.create_foreign_key(None, table, "manager_handovers", ["handover_id"], ["id"])
    op.drop_constraint("ck_deadline_resolution", "work_deadline_requests", type_="check")
    op.create_check_constraint(
        "ck_deadline_resolution",
        "work_deadline_requests",
        "(status = 'PENDING' AND resolved_by IS NULL AND resolved_at IS NULL AND "
        "decision_reason IS NULL) OR (status IN "
        "('APPROVED','REJECTED','WITHDRAWN','SUPERSEDED') AND resolved_by IS NOT NULL "
        "AND resolved_at IS NOT NULL AND decision_reason IS NOT NULL AND "
        "length(btrim(decision_reason)) > 0)",
    )
    op.create_check_constraint(
        "ck_deadline_handover",
        "work_deadline_requests",
        "(status = 'SUPERSEDED') = (handover_id IS NOT NULL)",
    )
    op.drop_constraint("ck_goal_amendment_resolution", "work_goal_amendments", type_="check")
    op.create_check_constraint(
        "ck_goal_amendment_resolution",
        "work_goal_amendments",
        "(status = 'PENDING' AND resolved_by IS NULL AND resolved_at IS NULL AND "
        "decision_reason IS NULL) OR (status IN "
        "('ACCEPTED','REJECTED','WITHDRAWN','SUPERSEDED') AND resolved_by IS NOT NULL "
        "AND resolved_at IS NOT NULL AND decision_reason IS NOT NULL AND "
        "length(btrim(decision_reason)) > 0)",
    )
    op.create_check_constraint(
        "ck_goal_handover",
        "work_goal_amendments",
        "(status = 'SUPERSEDED') = (handover_id IS NOT NULL)",
    )
    op.execute(NEW_DEADLINE)
    op.execute(NEW_GOAL)
    op.execute(NEW_PROGRESS)


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM manager_handovers)")):
        raise RuntimeError("Keep manager handover history; use a forward fix")
    op.execute(OLD_DEADLINE)
    op.execute(OLD_GOAL)
    op.execute(OLD_PROGRESS)
    op.drop_constraint("ck_deadline_resolution", "work_deadline_requests", type_="check")
    op.drop_constraint("ck_deadline_handover", "work_deadline_requests", type_="check")
    op.create_check_constraint(
        "ck_deadline_resolution",
        "work_deadline_requests",
        "(status = 'PENDING' AND resolved_by IS NULL AND resolved_at IS NULL AND "
        "decision_reason IS NULL) OR (status IN ('APPROVED','REJECTED','WITHDRAWN') AND "
        "resolved_by IS NOT NULL AND resolved_at IS NOT NULL AND decision_reason IS NOT "
        "NULL AND length(btrim(decision_reason)) > 0)",
    )
    op.drop_constraint("ck_goal_amendment_resolution", "work_goal_amendments", type_="check")
    op.drop_constraint("ck_goal_handover", "work_goal_amendments", type_="check")
    op.create_check_constraint(
        "ck_goal_amendment_resolution",
        "work_goal_amendments",
        "(status = 'PENDING' AND resolved_by IS NULL AND resolved_at IS NULL AND "
        "decision_reason IS NULL) OR (status IN ('ACCEPTED','REJECTED','WITHDRAWN') AND "
        "resolved_by IS NOT NULL AND resolved_at IS NOT NULL AND decision_reason IS NOT "
        "NULL AND length(btrim(decision_reason)) > 0)",
    )
    for table in ("notifications", "work_goal_amendments", "work_deadline_requests"):
        op.drop_column(table, "handover_id")
    op.drop_table("manager_handovers")
    op.execute("DROP FUNCTION protect_manager_handover()")
