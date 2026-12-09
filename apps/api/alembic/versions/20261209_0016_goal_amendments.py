"""Consented whole-cycle target/weight amendments; old goals and sources stay immutable."""

import sqlalchemy as sa

from alembic import op

revision = "20261209_0016"
down_revision = "20261206_0015"
branch_labels = None
depends_on = None
OLD_KINDS = (
    "'plan_saved','plan_submit','plan_approve','plan_clarify','plan_acknowledge',"
    "'plan_comment','created','publish','start','update','block','unblock','submit',"
    "'return','accept','cancel','reopen','comment','request_change',"
    "'deadline_request','deadline_approve','deadline_reject','deadline_withdraw'"
)


def upgrade() -> None:
    op.execute("""
CREATE TABLE work_goal_amendments (
	id UUID NOT NULL,
	plan_id UUID NOT NULL,
	client_request_id UUID NOT NULL,
	base_version INTEGER NOT NULL,
	base_measurement_version INTEGER NOT NULL,
	requested_by UUID NOT NULL,
	recipient_id UUID NOT NULL,
	before_terms JSONB NOT NULL,
	after_terms JSONB NOT NULL,
	proposed_impact JSONB NOT NULL,
	accepted_impact JSONB,
	reason TEXT NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	status VARCHAR(16) DEFAULT 'PENDING' NOT NULL,
	resolved_by UUID,
	decision_reason TEXT,
	resolved_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (id),
	CONSTRAINT uq_goal_amendment_client UNIQUE (requested_by, client_request_id),
	CONSTRAINT uq_goal_amendment_version UNIQUE (plan_id, base_version),
        CONSTRAINT ck_goal_amendment_versions CHECK (base_version >= 1 AND
base_measurement_version >= 0),
        CONSTRAINT ck_goal_amendment_actors CHECK (requested_by <> recipient_id AND
length(btrim(reason)) > 0),
        CONSTRAINT ck_goal_amendment_payload CHECK (jsonb_typeof(before_terms) = 'array' AND
jsonb_typeof(after_terms) = 'array' AND jsonb_array_length(before_terms) BETWEEN 1 AND 30 AND
jsonb_array_length(before_terms) = jsonb_array_length(after_terms) AND
jsonb_typeof(proposed_impact) = 'object'),
        CONSTRAINT ck_goal_amendment_resolution CHECK ((status = 'PENDING' AND resolved_by IS
NULL AND resolved_at IS NULL AND decision_reason IS NULL) OR (status IN
('ACCEPTED','REJECTED','WITHDRAWN') AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL
AND decision_reason IS NOT NULL AND length(btrim(decision_reason)) > 0)),
        CONSTRAINT ck_goal_amendment_impact CHECK ((status = 'ACCEPTED' AND accepted_impact IS
NOT NULL AND jsonb_typeof(accepted_impact) = 'object') OR (status <> 'ACCEPTED' AND
accepted_impact IS NULL)),
	FOREIGN KEY(plan_id) REFERENCES work_plans (id),
	FOREIGN KEY(requested_by) REFERENCES users (id),
	FOREIGN KEY(recipient_id) REFERENCES users (id),
	FOREIGN KEY(resolved_by) REFERENCES users (id)
)

;
CREATE UNIQUE INDEX uq_goal_amendment_pending ON work_goal_amendments (plan_id)
WHERE status = 'PENDING';
""")
    op.execute("""CREATE OR REPLACE FUNCTION protect_goal_amendment() RETURNS trigger LANGUAGE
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
NEW.requested_by,NEW.recipient_id,NEW.before_terms,NEW.after_terms,NEW.proposed_impact,NEW.reason,NEW.created_at)
 IS DISTINCT FROM
ROW(OLD.id,OLD.plan_id,OLD.client_request_id,OLD.base_version,OLD.base_measurement_version,
OLD.requested_by,OLD.recipient_id,OLD.before_terms,OLD.after_terms,OLD.proposed_impact,OLD.reason,OLD.created_at)
 OR (NEW.status = 'WITHDRAWN' AND NEW.resolved_by <> OLD.requested_by)
 OR (NEW.status IN ('ACCEPTED','REJECTED') AND NEW.resolved_by <> OLD.recipient_id)
 THEN RAISE EXCEPTION 'goal amendment history is immutable except one decision' USING ERRCODE
= '23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER protect_goal_amendment BEFORE INSERT OR UPDATE OR DELETE ON work_goal_amendments
FOR EACH ROW EXECUTE FUNCTION protect_goal_amendment();""")
    op.drop_constraint("ck_work_events_kind", "work_events", type_="check")
    op.create_check_constraint(
        "ck_work_events_kind",
        "work_events",
        f"kind IN ({OLD_KINDS},'goal_change_request','goal_change_accept',"
        "'goal_change_reject','goal_change_withdraw')",
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM work_goal_amendments)")):
        raise RuntimeError("Keep goal amendment history; use a forward fix")
    op.drop_table("work_goal_amendments")
    op.execute("DROP FUNCTION protect_goal_amendment()")
    op.drop_constraint("ck_work_events_kind", "work_events", type_="check")
    op.create_check_constraint("ck_work_events_kind", "work_events", f"kind IN ({OLD_KINDS})")
