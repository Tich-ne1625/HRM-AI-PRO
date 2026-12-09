# Database design status

Phase 15C migration `20261209_0017` follows 0016. It adds immutable `manager_handovers`, unique HR/client UUID replay protection, and nullable handover references on notifications and pending goal/deadline requests. `SUPERSEDED` is a distinct terminal outcome linked to the exact HR handover; it never applies proposed terms. Support ownership may change only against the matching immutable handover manifest, preserving body/status/deadline and requiring the next version. Old authors, measurements, private content and finalized records are not rewritten. No business rows are backfilled. A populated handover history blocks downgrade. [Contract](phase-15c-handover-contract.vi.md) · [Actual rollout status](phase-15c-report.vi.md).

## Current head: evidence-based settlement — `20261206_0014`

Parent `20261201_0013`. Adds eight tables: `settlement_reviews`, `settlement_publications`, `settlement_sources`, `settlement_discussions`, `settlement_dispositions`, `settlement_commands`, `reconciliation_cases`, `reconciliation_scopes`. Two parent identity constraints permit composite foreign keys; existing business rows and values are not backfilled or recalculated. Upgrade/downgrade/upgrade preservation is tested with a populated Phase 13 fixture.

Publications, typed sources, discussions, dispositions and command receipts are append-only. Sources reference a real measurement revision and verification event. Review/plan/participant identities and correction-case deadlines are immutable; finalized reviews reject further updates. Partial indexes permit one open correction case per plan and one read acknowledgement per publication/author. A SCORED publication requires score strings with two decimals; INSUFFICIENT_DATA requires SQL NULL result. This is separate from LEGACY performance revisions and never writes `EmployeeKPI.actual`.

The publication stores the exact source manifest, policy, algorithm and hash. Measurement, feedback and reconciliation source counters detect changes; commands recheck the full hash under shared domain locks. Late correction windows refer only to streams submitted before cutoff. Publication, receipt, audit and notification commit together. See the [business contract](phase-14-contract.vi.md) and [validation decisions](phase-14-validation.vi.md).

## Previous head: contextual coaching — `20261201_0013`

Parent `20261125_0012`. Adds five tables: `coaching_threads`, `coaching_turns`, `coaching_contexts`, `coaching_handoffs`, `coaching_usage_buckets`. Existing tables and rows are not rewritten. Threads fix owner, audience and anchor; composite keys and scope triggers bind work/check-in/plan/cycle. Contexts are immutable, turns have immutable input and terminal results, and confirmed handoffs retain immutable previews/receipts with typed business links checked against the same plan/owner. A partial unique index permits only one RUNNING turn per actor; persisted usage buckets complement rolling counts and leases. Only expired usage buckets are cleaned up, with a bounded batch.

No coaching advice is copied into performance scores or verified measurements. Domain handoffs share a transaction with their receipt, audit and notification. Historical contexts are reauthorized before reads; changing/withdrawing a shared preparation restricts advice that used that exact version. See the [contract](phase-13-contract.vi.md) and [walkthrough](phase-13-huong-dan.vi.md).

## Previous head: verified measurements and check-ins — `20261125_0012`

Parent `20261125_0011`. Adds nine tables: `metric_rules`, `measurements`, `measurement_revisions`, `progress_snapshots`, `checkins`, `checkin_preparations`, `checkin_publications`, `checkin_actions`, `progress_events`. Plans gain `measurement_version`; notifications gain nullable measurement/check-in/action links. Existing business rows are not backfilled, converted or recalculated.

Rules, revisions, snapshots, publications and events are append-only. Measurement identity and action ownership/body/deadline are immutable; state/version projections may change through guarded commands. Composite foreign keys bind plan, goal, rule and work evidence. A canonical source key is unique per rule permanently. Partial unique indexes reserve LAST timestamps and milestone slots only for non-retired sources; VOID permits a correctly identified replacement without permitting double reactivation.

Aggregates retain exact rational values, rule version, effective revision IDs, observation window, known-at timestamp and provenance hash. Reads never create history. Verify, VOID and work reopening update projections, snapshots, events, audit and notifications in one transaction. Reopening suspends linked effective sources; reacceptance requires new verification. This release never writes `EmployeeKPI.actual` or final CONTINUOUS scores. See the [business contract](phase-12-contract.vi.md) and [walkthrough](phase-12-huong-dan.vi.md).

## Previous head: work management — `20261125_0011`

Parent `20261114_0010`. Adds `review_cycles.workflow_mode` (existing rows default LEGACY) and nullable `workflow_schedule`, plus `work_plans`, `work_plan_revisions`, `work_goals`, `work_items`, `work_submissions`, `work_events`. Notifications gain nullable typed `work_plan_id`/`work_item_id` links. No historical business row is backfilled or recalculated.

Plans are unique per participant; revisions/goals and evidence/events are append-only, with PostgreSQL triggers rejecting UPDATE/DELETE. Composite foreign keys keep work goals in the same plan/revision and work events in their plan. Work source keys are unique per plan; `(actor_id, client_request_id)` prevents duplicate commands. Positive versions, state/priority checks, bounded paged queries and participant/status/deadline indexes enforce the workflow. Acknowledgement references the current revision; revisions are never overwritten. Work acceptance does not write EmployeeKPI.actual.

Writes reuse organization guard → sorted active ADMIN/users → auth family → cycle → participant → plan/work. Audit, append-only event, notification and state commit atomically. SQL scope is applied before pagination; ADMIN cannot read work, HR reads plan coordination and aggregate work counts without individual evidence. See [the contract](phase-11-contract.vi.md).

## Earlier notifications migration

Notification milestone head was `20261114_0009`, parent `20261024_0008`. The new `notifications` table stores an audit event, recipient/current-at-delivery role, event kind, optional employee/cycle/assignment links, created_at and nullable read_at. Unique `(event_id,recipient_id)` prevents duplicate delivery; `(recipient_id,created_at,id)` indexes inbox ordering. No raw comments, AI outputs or credentials are copied. Existing accounts, password hashes, evidence and histories are untouched. Read state survives reload/restart. Downgrading to 0008 deletes the notification table/history only; back up before rollback. No historical business events are backfilled.

## Phase 9 login reservations

Revision `20261024_0008` (parent `20261022_0007`) adds only `auth_login_limits`: `bucket_key VARCHAR(64)` primary key constrained to lowercase hex, positive integer `attempts`, non-null timezone-aware `expires_at` with an expiry index. The key is a domain-separated HMAC of normalized email, never a raw email. Reservations use atomic PostgreSQL upsert and database statement time, committed before password work. Counts saturate at configured cap+1; an expired window resets on the next attempt.

The bounded TTL cleanup CLI deletes only expired rows with SKIP LOCKED. There is no background cleanup or foreign-key coupling to users/sessions. Downgrade drops only the new limiter table. [Phase 9 acceptance](phase-9-report.vi.md) verifies all old tables/columns across 0007/0008 roundtrip and PostgreSQL restart, including existing AI/revisions; no domain evidence or password backfill.

## Phase 6 performance schema

Revision `20261022_0006` introduces `performance_reviews` and `performance_review_revisions`, with no score backfill. The header has a UNIQUE participant FK; history has UNIQUE(review_id,calculation_version). FKs use RESTRICT. Both store calculation/evidence versions, numeric engine version, a 64-character canonical SHA-256 evidence hash, exact NUMERIC(20,2) nonnegative finite scores, object JSONB evidence/policy snapshots and a UTC calculation timestamp. The header also has created/updated/finalized timestamps. Each calculation inserts an immutable revision, including version 1; no revision mutation endpoint exists.

Private evidence contains frozen subject/KPI labels, input numbers, submitted assignment membership and ratings, but no comments, emails or organization graph. Public DTOs project only permitted score breakdowns and confidentiality-filtered feedback. Comments are retrieved only for the authenticated author whose submitted assignment belonged to that revision.

Evidence/calculation hashes include sorted UUIDs, fixed-scale quantities, frozen policy, policy source/evidence versions and engine version. Times and current account/manager state are excluded. Reports derive STALE from evidence/engine version without mutating storage on GET. Recalculation atomically updates the stable header, inserts one revision and audits, without changing evidence/cycle versions. Identical hashes reuse the header without audit/history duplication.

Writes retain guard → sorted ADMIN/users → session family → cycle → participant → evidence/review/revision order. Aggregate report/history reads use REPEATABLE READ and do not acquire the write guard. HR finalization sets participant/header finalized_at to exactly the same UTC timestamp, increments cycle.version once and audits atomically. Closure validates all participants under the cycle lock. Restart verification fingerprints complete persisted snapshots, scores, hashes, versions and timestamps before migrations rerun.

## Phase 3 organization schema

At Phase 6 the sole head was `20261022_0006` (performance results/history), following feedback `20261020_0005`, following cycle/KPI `20261020_0004`, organization `20261019_0003`, authentication `20261003_0002` and baseline `20261003_0001`. Upgrade/downgrade and metadata parity are tested against PostgreSQL.

| Table | Contract |
| --- | --- |
| `departments` | UUID, unique normalized `code VARCHAR(32)`, nonblank `name VARCHAR(200)`, active boolean, UTC-aware created/updated timestamps |
| `positions` | UUID, unique normalized code, nonblank title, active boolean, UTC timestamps |
| `employees` | UUID, unique normalized employee_code, nonblank display_name, required department/position FK, nullable manager self-FK, nullable UNIQUE user FK, constrained ACTIVE/INACTIVE employment status, UTC timestamps |

Codes have a database ASCII-uppercase regex check. Employee self-management is blocked by CHECK; indexes support department/position/manager lookups, and the unique user constraint enforces one employee per account while permitting multiple unlinked employees. Foreign keys use RESTRICT; no history-deleting cascades or DELETE APIs are added.

All organization writers acquire advisory transaction lock `730031`, then ordered active-admin locks, ordered participating user locks, then organization rows. This matches user-management/auth lock order and prevents reporting-tree write skew, duplicate link races and cross-module deadlocks. The service rereads graph/reference/user state under the guard. A single shared guard intentionally serializes the modest capstone write workload; scoped reads do not acquire it.

Retiring references/managers preserves existing links. Newly changed links must target active references; unchanged inactive links can be retained. Employment status does not activate/deactivate login accounts. SQL list/detail/count scopes derive employee identity from the current user link, not JWT fields. Account presentation batches employee links for user lists.

Organization audits are department.created/updated, position.created/updated and employee.created/updated. Their separate metadata allowlist stores changed field names, codes, status, relevant UUIDs and previous user/manager IDs, without free-text names or lookup emails. Audit failure rolls back every mutation.

## Phase 2 authentication schema

Authentication revision: `20261003_0002`, following baseline `20261003_0001`. The migration creates:

| Table | Fields/constraints |
| --- | --- |
| `users` | UUID PK; normalized email `VARCHAR(254)` UNIQUE with lowercase check; Argon2id `password_hash VARCHAR(255)`; constrained `ADMIN/HR/MANAGER/EMPLOYEE` role; active boolean; UTC-aware created/updated timestamps |
| `auth_sessions` | UUID PK/family/user FK; unique SHA-256 `token_hash VARCHAR(64)`; family-bound `csrf_hash VARCHAR(64)`; absolute UTC expiry; nullable consumed/revoked timestamps and successor FK; active-family partial index, expiry index |
| `audit_logs` | UUID PK; nullable actor user FK; action/entity/request identifiers; UTC timestamp; allowlisted JSONB metadata; actor/timestamp indexes |

User/refresh/audit foreign keys use RESTRICT; no delete cascade removes security history. `app.models` imports all models for Alembic metadata. Application services append audits and never expose general edit/delete routes for audit rows. This is an application convention, not a database-enforced immutable ledger.

Emails use email-validator normalization with `check_deliverability=False`, then Unicode casefold; creation/login do not depend on DNS availability. Raw refresh or CSRF credentials are never stored in PostgreSQL. Access tokens reference user/family, without authoritative role/status claims.

Refresh rows form a chain with one `replacement_id` per consumed predecessor. Rotation locks owner then token row, checks persisted state after locking, keeps absolute expiry and family CSRF, inserts one successor, and commits with audit. Consumed rows stay available for replay detection at least through expiry; automated pruning is not implemented. Replay revokes every family row, including the current successor. Logout revokes one family; password change revokes all other families; deactivation revokes all user families.

Login, rotation, logout and password changes lock the user first, preventing a concurrent old-password login from creating a surviving family after password change. User management locks active ADMINs in UUID order before actor/target locks and rechecks authorization/count under those locks. Services own transactions; repositories flush without committing. Audit failure rolls back the entire mutation.

Implemented audit actions: `user.bootstrap_created`, `user.created`, `user.role_changed`, `user.status_changed`, `user.password_changed`, `auth.login_succeeded`, `auth.login_failed`, `auth.refresh_succeeded`, `auth.refresh_reuse_detected`, `auth.logout`. Metadata permits only role/previous-role and active/previous-active fields; no passwords, cookies, tokens, hashes or request bodies.

Phase 3 now supplies organization/employee tables and the nullable unique `employees.user_id` foreign key. Review-cycle, KPI, feedback, scoring and AI tables remain planned. API employee references reflect current links and remain null only for unlinked accounts.

## Phase 1 baseline

PostgreSQL 16 is the only supported database. SQLAlchemy uses the synchronous psycopg 3 driver, and Alembic exclusively owns schema migrations. Phase 1 deliberately creates no domain tables; revision `20261003_0001` establishes the migration baseline and creates Alembic's version marker.

The API creates its SQLAlchemy engine lazily with connection pre-ping. Application startup does not require an immediate database connection, so liveness can report process health during an outage. Readiness executes `SELECT 1`, verifies `alembic_version` exists, requires one row, and compares that revision with Alembic's sole application head.

## Migration workflow

Run migration commands from `apps/api` so `.env`, `alembic.ini`, and the application package resolve consistently:

```bash
alembic current
alembic upgrade head
alembic history
```

Future SQLAlchemy models must register their metadata through `app.core.database.metadata`. Every generated migration must be reviewed for constraints, indexes, nullability, data conversion, and downgrade behavior before it is applied.

Do not edit a migration that has already been used by another environment. Add a new revision instead.

## Test isolation

Integration tests require `TEST_DATABASE_URL` pointing to a disposable PostgreSQL database whose name ends with `_test`. Fixtures drop only known application tables in FK-safe order (KPI evidence/definitions, participants/cycles/config, organization, audit/sessions/users) and `alembic_version`, then migrate to the sole head. Never point them at data that must be kept. Concurrency tests use independent SQLAlchemy sessions and barriers; all database connections set UTC session time zone.

## Planned domain model

The remaining tables, constraints, snapshots, concurrency rules and ERD are in [architecture.md](architecture.md). Only the phase that owns a feature introduces its tables.


## Phase 4 cycle and KPI schema

Revision `20261020_0004` adds `system_config`, `review_cycles`, `cycle_participants`, `kpi_definitions` and `employee_kpis`. The migration inserts only singleton scoring defaults (70/30, cap 100.00); it creates no accounts or demo records. Partial unique indexing permits at most one ACTIVE cycle, dates and numeric evidence have CHECK constraints, and history references use RESTRICT. Quantities are NUMERIC(14,4), allocation weights NUMERIC(5,2). Nullable JSON snapshots use SQL NULL in DRAFT. Participant evidence versions coordinate later evidence writers. Snapshot DTO and lifecycle behavior follow the [Phase 4 contract](phase-4-contract.md); cycle/KPI workflows are implemented, while scoring/finalization remain Phase 6. PostgreSQL tests cover metadata parity, a clean install, constraints, and downgrade/upgrade preserving Phase 3 records.


| Table | Fields and consistency rules |
| --- | --- |
| `system_config` | Integer singleton id=1, version >=1, object JSONB scoring_policy and UTC timestamps; initial policy schema_version=1, 70.00/30.00/cap 100.00 |
| `review_cycles` | UUID, name VARCHAR(200), date period, constrained DRAFT/ACTIVE/CLOSED, version >=1; frozen policy JSONB + policy_source_version + activated_at required outside DRAFT, all SQL NULL in DRAFT; partial UNIQUE status where ACTIVE |
| `cycle_participants` | UUID, cycle/employee FK RESTRICT, UNIQUE(cycle_id,employee_id), evidence_version >=1, private snapshot JSONB nullable in DRAFT, finalized_at nullable; employee index for scoped lookup |
| `kpi_definitions` | UUID, unique normalized code VARCHAR(32), nonblank name VARCHAR(200)/unit VARCHAR(50), description VARCHAR(2000), constrained direction, is_active, version >=1, UTC timestamps |
| `employee_kpis` | UUID, participant/definition FK RESTRICT, UNIQUE(participant_id,definition_id), object definition_snapshot, positive target NUMERIC(14,4), nullable nonnegative actual NUMERIC(14,4), weight NUMERIC(5,2) in (0,100], UTC timestamps; NaN rejected by numeric checks |

Participant snapshots have a schema version, employee and department/position identity/labels, employee/user IDs for SELF and manager, and the direct-report relationships at activation (including people outside participation). Private snapshots are parsed into public allowlisted DTOs, never serialized wholesale. Organization/default changes do not mutate activated snapshots. Live access still follows current account linkage and manager relations.

Aggregate allocation weight is a service invariant, not a per-row CHECK: lock the participant, require expected_evidence_version, validate full unique allocation with exactly 100.00, reconcile and audit in one transaction. All evidence writers in future phases must reuse this lock/version. Assignment snapshots only refresh after removal/reassignment; changing a target clears actual, weight changes retain it. No PerformanceReview, FeedbackAssignment or AI tables are introduced here.

Every Phase 4 writer follows guard 730031 → sorted active ADMIN/user locks → active family → config if needed → cycle → participants → definitions/assignments. Activation locks SELF/manager accounts against deactivation and reads graph/defaults consistently. User administration retains its established admin-first order and does not wait on this guard. Phase 4 audit allowlist permits only field names, codes, states, UUIDs, counts and versions. Audit failure rolls back evidence, removed rows and version changes.

## Phase 5 feedback schema

Revision `20261020_0005` adds exactly `feedback_assignments` and `feedback`, without backfilling historical assignments. Assignment identity is UNIQUE(participant_id,reviewer_id), including cancelled rows. A partial unique index prevents multiple non-cancelled SELF/MANAGER assignments; CHECK constraints enforce mandatory required flags, positive versions, object eligibility snapshots and allowed statuses/relationships. Inbox indexing covers reviewer/status/deadline. `feedback.assignment_id` is UNIQUE with rating 1–5 and a 2,000-character comment. History FKs use RESTRICT.

Assignment mutations and submissions lock guard → active ADMIN → sorted actor/reviewer users → session family → cycle → participant → assignment UUIDs. They increment the shared participant evidence version once, alongside assignment versions, within the audit transaction. Feedback and KPI writes therefore compete on the same version. Cancellation retains history; reopening retains identity/snapshot; replacement cancels and creates/reopens atomically. Submitted data has no mutation API. Phase 6 must use original rating sum/count, not the rounded display mean.

SQL owner scope is independent of current organization/report access. HR raw presenters are distinct from public summaries; small-group suppression applies separately to PEER/SUBORDINATE. List presentation joins context in a bounded query count, with a regression test against N+1 reads. The [contract](phase-5-contract.md) specifies historical eligibility and account recovery limits. Phase 5 acceptance evidence is recorded in its plan.


## Phase 7 AI history schema

The Phase 7 head `20261022_0007` adds only `ai_analyses`, with no synthetic backfill. Existing numeric reviews, immutable revisions, feedback and finalized timestamps remain intact. FK review/requester and composite FK(review_id,calculation_version) use RESTRICT. UNIQUE(review_id,audience,generation_version), UNIQUE(requested_by,client_request_id) and a partial UNIQUE(review_id) WHERE status=RUNNING enforce audience history/idempotency/global concurrency.

Each attempt stores audience, RUNNING/SUCCEEDED/FAILED, generation/calculation/evidence/engine versions, evidence/input/request SHA-256 hashes, prompt/redaction/schema versions, configured/actual model, requester/request UUID, reservation/lease/fence, completion/generation times, allowlisted error, sampled flag and validated output JSONB. It never stores raw comments, prompts, credentials or provider response bodies. Status CHECKs require null output/times/error for RUNNING, object output and non-null equal completion/generation times for SUCCEEDED, and null output/generation with error/completion for FAILED. Versions/hashes/lease/time ordering/audience/status are constrained in PostgreSQL.

GETs never write derived expiration; a later authorized POST may mark an expired RUNNING failed before reserving a new attempt. Late completions cannot overwrite failed or replaced attempts. Numeric calculation/evidence versions are not incremented by AI. Public and private histories are separate SQL predicates, including counts and guessed UUID details. Migration parity and an 0007 -> 0006 -> 0007 round trip preserve the numeric evidence and start with empty AI history after re-upgrade.
# Internal collaboration extension

Head `20261114_0010` follows `20261114_0009` and adds `internal_posts`, `post_comments`, `chat_messages`, plus nullable notification links `post_id` and `message_id`. No existing evidence is updated or backfilled. Posts have optional department audience, author, title, body, explicit mention UUIDs and creation time. Comments reference their post. Direct messages have distinct sender/recipient, body, creation/read times and indexes for both inbox and sent history. All references use RESTRICT. Application writes follow the existing organization guard → sorted active ADMIN/user locks → session family order. Content, audit and notices commit atomically; direct-message reads and cursors always constrain both participants. Client UUID primary keys provide replay protection.

## Phase 15B1 — immutable deadline requests

Migration `20261206_0015` adds `work_deadline_requests` and four work-event kinds. Unique requester/client UUID and work/base-version keys support replay and history ordering; a partial unique index allows one PENDING request per work item. A PostgreSQL trigger rejects deletion, changes to original request fields, terminal-to-terminal decisions and decisions by a different recorded actor. Status/resolution consistency and future extension relative to the original due date have CHECK constraints; live workflow/time/current-manager rules remain service invariants under the existing write locks. No old work rows are backfilled. Original due date derives from the earliest request's base version, or current due date if no request exists. Downgrade refuses when history exists; retain the backup and use a forward fix. [Contract](phase-15b-deadline-contract.vi.md).

## Phase 15B2 ? immutable goal amendments

Head `20261209_0016` follows `20261206_0015` and adds `work_goal_amendments`: immutable before/after target and weight terms, proposal impact, recorded manager/employee and base versions; one terminal decision with its reason/time and acceptance impact. Unique requester/client UUID, plan/base-version and partial unique PENDING/plan enforce replay and single pending state. PostgreSQL trigger and CHECK constraints reject deletion, rewriting proposal history, repeat decisions, self-acceptance and inconsistent resolution fields. Effective terms overlay the latest accepted proposal; WorkGoal and MetricRule remain original. Acceptance increments plan/measurement versions and creates a new immutable ProgressSnapshot with amendment provenance. No business rows are backfilled; downgrade refuses when any amendment history exists. [Contract](phase-15b2-goal-amendments-contract.vi.md).
