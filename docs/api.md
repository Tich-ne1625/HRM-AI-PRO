# API contract

## Manager handover — Phase 15C

HR uses `GET /api/v1/employees/{employee_id}/manager-handover-options?page=1&q=...`, `POST /api/v1/employees/{employee_id}/manager-handovers/preview`, then `POST /api/v1/employees/{employee_id}/manager-handovers`. Both writes require current HR authorization, same origin and CSRF; input contains receiver employee UUID, expected employee timestamp and reason. Confirm additionally binds the preview hash and client UUID. A changed scope/version returns 409; identical retries return the original receipt. Options/history are paginated at 20 rows.

`GET /api/v1/employees/{employee_id}/manager-handovers` allows HR, the employee and current direct manager. `GET /api/v1/employees/manager-handovers/{handover_id}` also allows the recorded outgoing/incoming actors; it returns public receipt metadata, never the internal manifest or private bodies. A receipt does not grant access to work records. Notification links open `/manager-handovers/{id}` in the existing detail dialog. See the [contract](phase-15c-handover-contract.vi.md) and [verification status](phase-15c-report.vi.md).

## Automatic reminders — Phase 15A

No new HTTP endpoint. A separate Compose worker writes scoped inbox notifications using existing `GET /api/v1/notifications`, read/read-all commands and SSE events. The CLI `python -m app.cli.send_reminders --once|--loop|--healthcheck` exposes no clock override or AI operation. Reads and deep links still enforce current permissions; reading a reminder does not complete a task or acknowledge a settlement publication. See the [reminder contract](phase-15-reminders-contract.vi.md).

## Evidence-based CONTINUOUS settlement — Phase 14

Prefix `/api/v1/settlements`. All operations recheck current account/session and scope; ADMIN has no access. EMPLOYEE reads their own evidence and responds; the direct MANAGER reconciles, publishes and replies, without self-review. HR receives published results and coordination metadata, manages correction windows and finalizes; HR does not receive measurement payloads, private preparation, coaching conversations or per-goal numerical evidence.

| Method and route | Purpose |
| --- | --- |
| GET `/participants/{id}` | Current preview/publication, issues, capabilities and paged history |
| GET `/employees/{id}?cycle_id=…` | Same scoped report from the existing employee result entry |
| GET `/cycles/{id}/queue` | HR queue; `q`, `department`, `manager`, `state`, `page` filters |
| POST `/participants/{id}/publish` | Manager publishes an exact source hash and SCORED/INSUFFICIENT_DATA outcome |
| POST `/participants/{id}/discuss` | Employee ACKNOWLEDGE/QUESTION/DISSENT or manager REPLY linked to a question |
| POST `/participants/{id}/dispositions` | Manager records why a pending/suspended source is not counted |
| POST `/participants/{id}/cases` | Manager requests a scoped late-correction window |
| POST `/participants/{id}/cases/{case_id}` | HR approve/reject/close with expected case version |
| POST `/participants/{id}/finalize` | HR locks the current publication after the response period |
| GET `/cycles/{id}` | HR closure readiness and scored/no-score counts |
| POST `/cycles/{id}/close` | HR closes the entire eligible CONTINUOUS cycle atomically |

Commands require same Origin, CSRF, `client_request_id` UUID, `expected_version` and a reason/body. Publication also requires `expected_hash` and `outcome`; finalization requires `publication_id`, `expected_hash` and the acknowledged open optional-feedback count. Same command UUID/body retries reuse the recorded receipt after current authorization; UUID reuse for different input conflicts. Source/version changes require a fresh preview and confirmation. New commands against finalized participants are rejected across work/progress/check-in writers.

Read endpoints do not create reviews or numerical history. Publication/replies preserve at least 72 hours for employee response. Read acknowledgement is not agreement and does not resolve a question. Unanswered questions block finalization; an answered dissent remains in the record. INSUFFICIENT_DATA has `result=null`, and dashboards exclude it from numeric means. No Gemini request is involved. Limits: 20 history rows/page, 5,000 measurement streams, 1,000 outstanding items, 2 MiB source bundle; overflow fails explicitly. See the [contract](phase-14-contract.vi.md), [walkthrough](phase-14-huong-dan.vi.md) and [validation decisions](phase-14-validation.vi.md).

## Contextual coaching — Phase 13

All routes below start with `/api/v1/coaching`. Threads are private to their creator and fixed PLAN/WORK/CHECKIN anchor; HR uses a CYCLE anchor with coordination counts only. ADMIN has no coaching access. Current account/session, role and owner/direct-manager scope are checked again on reads, writes, completion and handoff. POST requires same Origin, CSRF and a request UUID; versioned commands reject stale input. No GET generates advice or writes history.

| Route | Purpose |
| --- | --- |
| `GET /availability?anchor_kind=&anchor_id=` | Current permitted anchor version and provider availability, no provider call |
| `GET/POST /threads?anchor_kind=&anchor_id=&page=` | Paged private threads / explicit creation with body anchor and version |
| `GET /threads/{id}?page=` | Paged turns and current deterministic context |
| `POST /threads/{id}/turns` | Reserve, bounded provider call outside DB transaction, reauthorize and complete; explicit `retry_of` for failed attempts |
| `GET /turns/{id}` / `GET /turns/{id}/sources?page=` | Exact saved source manifest under current permissions; restricted output is omitted |
| `GET /threads/{id}/destinations?kind=&page=` | Scoped business form data and destination versions; no provider call |
| `POST /turns/{id}/handoffs/preview` | Select answer blocks, same-plan destination and form values; immutable preview expires after 5 minutes |
| `POST /handoffs/{id}/confirm` | Confirm exact preview hash; atomic domain action and idempotent receipt |

Generation state RUNNING/SUCCEEDED/FAILED is separate from source freshness CURRENT/STALE/RESTRICTED. Same UUID and intent replay without a new provider call. Bounds: question 4,000 characters, 40 sources, 6 successful permitted history turns, 48,000 bytes including prompt. Default limits: one running turn/actor, four globally, 10-second cooldown, five requests/rolling 10 minutes and 50/UTC day. Provider errors use safe codes, never raw SDK bodies or secrets. Source aliases, not internal IDs/routes, enter the provider payload. See [validation decisions](phase-13-validation.vi.md).

## Verified progress and check-ins — Phase 12

All routes below are under `/api/v1`. Reads require current session and owner/direct-manager scope. HR has coordination metadata only; ADMIN cannot read private progress/check-ins. Writes require same Origin, CSRF, `expected_version` and `client_request_id` UUID. Replaying an identical command does not duplicate effects; UUID reuse with another payload and stale versions return conflicts. Role denial occurs before resolving write targets. Services re-authorize the account/session under the shared domain locks.

| Route | Purpose |
| --- | --- |
| `GET /progress/plans/{id}/goals?from_date=&to_date=` | Exact verified aggregates, missing-data state, rule and pending counts; dates use the cycle timezone |
| `GET/POST /progress/goals/{id}/measurements` | Paged source streams / save a new draft |
| `GET /progress/measurements/{id}?page=&revision_number=` | Current detail or an exact immutable historical revision |
| `POST /progress/measurements/{id}/draft` | Append a correction/draft revision without overwriting earlier evidence |
| `POST /progress/measurements/{id}/actions` | Submit, verify, return or reject with scoped state/deadline validation; VOID is a draft revision kind submitted and verified through the same flow |
| `GET /progress/plans/{id}/snapshots?page=` | Existing aggregate history; no write on read |
| `GET /progress/snapshots/{id}?page=&goal_id=` | Frozen values and paged exact source revisions |
| `GET /checkins?plan_id=&page=` | Scoped check-in list |
| `POST /progress/plans/{id}/checkins` | Manager schedules a check-in |
| `GET /checkins/{id}?page=` | Preparation visibility, publications, actions and history |
| `POST /checkins/{id}/preparation` | Save own private preparation; share only by explicit choice |
| `POST /checkins/{id}/actions` | Open, reschedule, cancel, publish, acknowledge, clarify or append a supplement |
| `POST /checkins/{id}/follow-ups` | Create one owned support action with deadline and the other participant as reviewer |
| `POST /checkin-actions/{id}/actions` | Start, submit, confirm, request changes, cancel or replace an action |
| `GET /progress/plans/{id}/coordination` | HR-only counts, overdue metadata and coordination status; no private text or values |

Collection scope is applied before pagination. A missing verified value is null, not zero. SUM uses deltas, LAST uses occurrence time, RATIO uses total numerator/denominator, MILESTONE uses frozen weights. Corrections leave the prior verified value effective until verified; VOID removes the stream without falling back to older revisions. Published check-ins pin an existing immutable snapshot; acknowledgement means read, not agreement. See [the complete business rules](phase-12-contract.vi.md).

## Continuous work management — Phase 11

Cycle creation accepts `workflow_mode: LEGACY | CONTINUOUS` (default LEGACY). CONTINUOUS requires `workflow_schedule`: IANA `timezone` and aware timestamps `acknowledgement_due_at`, `input_cutoff_at`, `verification_due_at`, `response_due_at`. APIs normalize timestamps to UTC and validate the local date window/order. Mode is fixed at creation; the schedule is fixed once personal plans exist. Cycle responses expose `workflow_mode`, `workflow_schedule`, `workflow_schedule_frozen`.

All endpoints below require authentication. Writes additionally require exact same Origin, CSRF, current role/session, version and scoped ownership/direct management. ADMIN has no work access. HR may read plans and aggregate progress, not individual work evidence.

| Endpoint under `/api/v1/work-management` | Purpose |
| --- | --- |
| `GET /participants?page=&cycle_id=` | SQL-scoped paged participants and current-plan readiness, including CONTINUOUS drafts |
| `GET /definitions?page=&q=` | Active KPI options for managers preparing a plan |
| `POST /participants/{id}/plan` | Manager creates a plan or appends a draft revision |
| `GET /plans/{id}` | Current revision, frozen goal definitions, acknowledgement, available actions |
| `POST /plans/{id}/actions` | `submit`, `approve`, `clarify`, `acknowledge`, `comment`; revision and expected version required |
| `GET /plans/{id}/revisions?page=` | Paged immutable goal/baseline revisions |
| `GET /plans/{id}/history?page=&work_id=` | Paged scoped events/comments; work evidence remains owner/manager only |
| `POST /plans/{id}/items` | Manager assigns work; employee proposes work for self |
| `GET /items?page=&plan_id=&status=&blocked=` | SQL-scoped, stable paged work board |
| `GET /items/{id}?page=` | Work detail and immutable evidence submissions (20 per page) |
| `POST /items/{id}/actions` | Start/update/block/unblock/submit, manager publish/return/accept/cancel/reopen, scoped comment/change request |
| `POST /items/{id}/draft` | Employee edits only their unpublished PROPOSED item; formal commitments remain fixed after manager publication |

Commands carry `client_request_id` UUID and `expected_version`. Same actor/UUID/content retries return the current scoped resource without duplicating events; reusing a UUID for other content returns `request_id_conflict`. Stale versions return `stale_version`. Plan commands also carry the exact revision being read/acknowledged. Text is bounded; evidence URLs are HTTP(S) only and are not fetched by the server. Goal weights total exactly 100; ratios require numerator/denominator definitions; milestone weights total 100.

CONTINUOUS activation additionally requires every plan APPROVED and acknowledged at its current revision with valid accounts and current manager approval. Legacy allocation/actual/calculate/finalize/close write paths return `managed_by_workflow` for the new mode. Read-only target/weight allocation adapters expose approved goals with `actual: null`; they never create EmployeeKPI evidence. Dashboard `continuous` contains process counts and suppresses score charts. Existing LEGACY contracts remain unchanged.

Work notifications have typed plan/item targets under `/work-management?plan=...` or `?item=...`. The existing SSE connection invalidates work/notification/dashboard domains; SSE carries no descriptions or evidence. Reading a notice does not complete a workflow action. See [business contract](phase-11-contract.vi.md) and [Vietnamese walkthrough](phase-11-huong-dan.vi.md).

## HR bulk feedback assignment (2026-11-14)

`POST /api/v1/feedback-assignments/bulk` is HR-only, exact-Origin/CSRF protected and no-store. Body: `{participant_id,reviewer_ids,relationship,required,due_at,expected_evidence_version}`. `reviewer_ids` contains 1–100 distinct UUIDs; only PEER/SUBORDINATE are allowed. SELF/MANAGER retain their existing single-recipient workflow. Success 201: `{assignment_ids,created_count,evidence_version}`.

The server follows existing guard/admin/user UUID/cycle/participant/assignment lock order, revalidates current accounts and historical relationship rules, deadline, ACTIVE/unfinalized state, expected version, duplicate assignments (including cancelled history), and total active assignment capacity 100. All rows commit together, evidence_version advances once, and each new assignment has its own audit event/recipient notification. Failure rolls back assignments/audits/notices/signals. No skip-on-conflict, implicit reopening or version refresh/retry; a replay with the old version returns 409. Recipient conflict details contain only selected reviewer IDs for HR to identify affected names.

`GET /feedback-reviewer-options` accepts optional `department_id` (current reviewer department) and `available_only=true` (active accounts with no prior assignment for this participant). Both apply before count/offset/limit. Page size remains bounded at 100; select-all reads the full bounded filtered result and sends explicit reviewer IDs for confirmation. Existing default behavior preserves assignment status for single-recipient editors. `GET /feedback-context` adds `active_assignment_count` so the UI shows remaining capacity. No migration/environment/AI changes. See [HR instructions](phan-cong-phan-hoi.vi.md).

## Notifications and responsibility split (2026-11-14)

HR organizes, assigns feedback, monitors and finalizes/closes. Only the eligible current direct manager writes individual KPI allocations/actuals and calculates/recalculates; HR receives 403 for these writes and no edit controls. HR still manages KPI definitions and reads scoped evidence.

All routes below require authentication and return no-store. Inbox ownership, current role and employee scope apply before count/page/read updates. An assigned reviewer may receive their own assignment notice without report access. Read mutations require exact Origin and family-bound CSRF.

| Route under `/api/v1/notifications` | Behavior |
| --- | --- |
| GET `?page=1&page_size=20&unread=false` | `{items,total,unread_count,page,page_size}`; page size 1–50; newest first; item `{id,title,message,href,created_at,read_at}` |
| GET `/tasks` | `{items,truncated}` from current evidence/own open assignments; actionable versus waiting work, no scoring/AI writes |
| POST `/{id}/read` | 204, idempotent read timestamp; missing/outside scope 404 |
| POST `/read-all` | 204; only currently visible recipient rows |
| GET `/events` | Authenticated same-origin SSE; `change` asks client to refetch scoped data; heartbeat every 10s; expired/revoked/changed role emits `session` and closes |

Notifications and transaction-bound PostgreSQL NOTIFY commit with business changes; rollback publishes neither. One reconnecting LISTEN connection per API process, bounded queues and at most five SSE connections per account per process. SSE sends no business payload. Browser reconnects with session refresh, catches up from durable inbox and falls back to 15s reads while disconnected. No new secrets, service or environment variables. See [audiences and workflow](notifications-contract.vi.md).

## Security boundaries and audit reads (Phase 9)

All `/api/v1/` responses, including errors, use no-store. The API reads and bounds actual body bytes before domain processing (default 131072); excess returns 413 `request_too_large`, including chunked/forged-length ASGI requests. Same-origin/CSRF and SQL role/resource checks remain authoritative.

Login reserves a shared PostgreSQL HMAC-email bucket before password verification. Defaults: 10 attempts per 300 seconds, counting success/failure; expired windows reset atomically. Exhaustion returns 429 `login_rate_limited` plus `Retry-After`; storage failure returns 503 `login_temporarily_unavailable`. Responses do not disclose whether the email exists. See [operations/configuration](phase-9-operations.vi.md).

`GET /api/v1/audit-logs?page=1&page_size=20&action=<optional>` permits ADMIN/HR only; anonymous 401, other roles 403. Page >=1, page_size 1–100, action length 1–100. Response is `{items,total,page,page_size}`; each item has only `{id,action,entity_type,entity_id,created_at}`. The exact role-specific [action/entity allowlist](phase-9-security-matrix.md) is applied before count, with REPEATABLE READ and created_at/UUID descending. Unknown/out-of-scope action returns an empty page; no auth/password/AI events, actor, request ID or raw metadata. No audit mutation/export endpoints are introduced.

## Dashboard and saved advice (Phase 8)

`GET /api/v1/ai-reports?audience=PUBLIC&cycle_id=<optional>&page=1&page_size=20` lists SUCCEEDED generations only. It returns scoped metadata, not analysis output. HR_PRIVATE is HR-only and rejected before count; ADMIN is forbidden. Employee scope is applied in SQL before count/offset/limit, DRAFT is excluded, and count/items use REPEATABLE READ. Sort is generated_at/UUID descending. The `matches_current_calculation` flag compares calculation/hash plus current/finalized validity; it does not mean latest generation. Use existing `/reviews/{review_id}/ai-analyses/{id}` for explicit content access.

Dashboard now includes `recent_activities` (maximum six), using explicit action/type allowlists. ADMIN gets user created/role/status events with no subject identity. Other roles get scoped performance calculated/finalized events for the selected cycle, with snapshot name and report context. Neither DTO exposes actor, metadata, request ID, login or AI events. See the [complete contract](phase-8-contract.md).

`GET /api/v1/dashboard?cycle_id=<optional UUID>` is authenticated, read-only and `no-store`. ADMIN receives only account totals by active status/role and own pending feedback count; an explicit cycle returns 404. HR/MANAGER/EMPLOYEE use existing SQL employee/cycle scope and receive cycle choices, selected-cycle participant states, valid-score average/sample/distribution, KPI actual-entry coverage and department snapshots. The own pending-feedback count spans active cycles and never exposes other reviewers.

Default cycle order is ACTIVE, CLOSED, DRAFT (HR only), then newest start date and UUID. Choices and department groups are bounded to 100 with truncation flags; an explicitly selected older authorized cycle is appended. Unauthorized and missing cycles both return 404. All aggregates share one REPEATABLE READ snapshot. Empty averages/coverage are null; decimals are JSON strings rounded HALF_UP to two places. No domain writes, provider initialization or generation occur. See [the exact definitions](phase-8-contract.md).

Gemini generation HTTP 404 is returned as sanitized `provider_model_unavailable` (503); HTTP 400/401/403 map to `provider_configuration`. No provider response body, key or prompt is logged. Replaying a previously failed request reads its stored result; retrying after configuration changes requires a fresh confirmed intent.

## Authentication and accounts (Phase 2)

All responses use `Cache-Control: no-store` for successful personalized endpoints. Public user JSON contains only `id`, normalized `email`, `role`, `is_active`, `employee_id` (linked employee UUID, otherwise null). No response returns a password/hash or access/refresh token in JSON.

## Organization and employees (Phase 3)

| Method/path under `/api/v1` | Contract |
| --- | --- |
| GET `/departments`, `/positions` | Scoped `{items,total,page,page_size}`; `page>=1`, `page_size=1..100`, optional `q` (literal code/label search, max 100), `is_active`, allowlisted ascending `sort` |
| POST `/departments` | HR only, `{"code":"ENG","name":"Engineering"}`; optional is_active default true; 201 |
| POST `/positions` | HR only, `{"code":"DEV","title":"Developer"}`; optional is_active default true; 201 |
| PATCH `/departments/{id}`, `/positions/{id}` | HR, at least one code/name-or-title/is_active change; 200; required fields cannot be null |
| GET `/employees` | Scoped page; `page`, `page_size`, `q` (literal code/name), `department_id`, `position_id`, `employment_status`, `sort` |
| GET `/employees/{id}` | Scoped detail; nonexistent and inaccessible UUIDs both return 404 employee_not_found |
| POST `/employees` | HR; employee payload below; 201 |
| PATCH `/employees/{id}` | HR; supported employee fields, at least one; manager_id/user_id allow null to clear; 200 |
| GET `/employees/linkable-users?email=...` | HR-only exact normalized email lookup; returns `{items:[{id,email,is_active,employee_id}]}` or empty items; does not allow user creation/role changes |

All mutations require Origin + family-bound CSRF and recheck current HR authorization under locks. ADMIN has no implicit domain permission. HR sees all; MANAGER sees self + current direct reports only; EMPLOYEE sees self. Unlinked users see empty lists. Reference data is restricted to records referenced by visible employees for non-HR readers. Filtered count and items apply the same SQL scope.

Employee create example (UUID placeholders must be replaced):

```json
{"employee_code":"EMP-01","display_name":"Nguyễn An","department_id":"<department UUID>","position_id":"<position UUID>","manager_id":null,"user_id":null,"employment_status":"ACTIVE"}
```

Codes trim/uppercase to ASCII pattern `[A-Z0-9][A-Z0-9_-]{1,31}`; names trim to 1–200 characters and reject control characters with 422. Employee output contains id/code/display_name, department_id/name, position_id/title, manager_id/name, user_id, employment_status, created_at/updated_at. It never contains account secrets. Status is ACTIVE/INACTIVE, independent of user activation. New department/position/manager assignments must be active; unchanged retired references may be retained. No hard delete exists.

Reference sorts: code, name (department)/title (position), created_at, is_active. Employee sorts: employee_code, display_name, created_at, employment_status. UUID breaks ties. PATCH rejects unknown fields, empty bodies and null required fields. New errors: 409 duplicate_code, employee_code_already_exists, user_already_linked, reference_inactive, manager_inactive, reporting_cycle; 404 reference_not_found, employee_not_found, user_not_found. Other auth/validation errors retain the common envelope.

## Authentication endpoint reference

| Method/path under `/api/v1` | Input | Success | Authorization |
| --- | --- | --- | --- |
| `POST /auth/login` | `{"email":"admin@example.com","password":"<password>"}` | `200` user + cookies | Exact Origin |
| `GET /auth/me` | None | `200` user | Valid access + current user/family |
| `POST /auth/refresh` | No body | Empty `204` + rotated cookies | Refresh cookie, Origin, CSRF |
| `POST /auth/logout` | No body | Empty `204`, clears cookies | Access, active family, Origin, CSRF |
| `POST /auth/change-password` | `{"old_password":"<old>","new_password":"<new>"}` | Empty `204` | Access, active family, Origin, CSRF |
| `GET /users` | Query parameters below | `200` page | Current ADMIN |
| `POST /users` | `{"email":"hr@example.com","password":"<initial>","role":"HR"}` | `201` user | Current ADMIN, Origin, CSRF |
| `PATCH /users/{uuid}` | `{"role":"MANAGER","is_active":false}`; one or both fields | `200` user | Current ADMIN, Origin, CSRF |

Passwords contain 12–128 Unicode characters and are not trimmed. Replacement must differ from current. Login accepts shorter existing password input for verification; account creation enforces policy. No self-registration or email reset is provided. Roles: `ADMIN`, `HR`, `MANAGER`, `EMPLOYEE`; ADMIN has no implicit HR privileges.

`GET /users?page=1&page_size=20&sort=email&role=HR&is_active=true` returns `{"items":[],"total":0,"page":1,"page_size":20}`. Page starts at 1; page size is 1–100; ascending sort permits only `email`, `created_at`, `role`, `is_active`, with UUID tie-breaking. Role/status filters are optional. PATCH rejects empty, unknown-only, or explicitly null updates.

### Cookies and mutation headers

| Cookie | Path | HttpOnly | Lifetime |
| --- | --- | --- | --- |
| `insighthr_access` | `/` | Yes | 15 minutes by default |
| `insighthr_refresh` | `/api/v1/auth/refresh` | Yes | Remaining absolute family lifetime |
| `insighthr_csrf` | `/` | No | Same absolute family lifetime |

All use SameSite=Lax and Secure according to validated configuration. HTTPS production requires Secure. Login/refresh set cookies; logout deletes each with its original attributes/path. Use the same browser origin for web and `/api/v1/*`; Next.js proxies API calls. Origin must match `WEB_ORIGIN` byte-for-byte, including scheme/host/port, with exactly one header and no trailing slash. Missing/null/comma-separated/duplicate origins are rejected.

For mutations, send `Origin: <WEB_ORIGIN>` and `X-CSRF-Token: <insighthr_csrf cookie value>`. Header/cookie must match and their SHA-256 must match the session family. Login requires Origin but no CSRF. Reads need neither Origin nor CSRF. Refresh preserves family CSRF and absolute expiry; a consumed token presented with valid family CSRF revokes its whole family. Authorization always checks the current DB user and an active family, so replay/logout/deactivation immediately invalidate existing signed access tokens.

### Stable errors

| Status/code | Meaning |
| --- | --- |
| `401 invalid_credentials` | Wrong, unknown, or inactive login; also wrong old password |
| `401 authentication_required` | Missing/invalid access or inactive/missing user/family on protected reads |
| `401 invalid_session` | Missing/random/expired/revoked refresh; invalid access session for auth mutations |
| `401 refresh_reuse_detected` | Consumed refresh replay; family revocation committed |
| `403 origin_not_allowed` | Exact Origin check failed |
| `403 csrf_failed` | Missing/mismatched/cross-family CSRF |
| `403 forbidden` | Current DB role lacks permission |
| `404 user_not_found` | Target user does not exist |
| `409 email_already_exists` | Normalized duplicate email |
| `409 last_active_admin` | Would remove the final active ADMIN |
| `422 validation_error` / `invalid_password` | Invalid input or replacement policy |
| `500 internal_server_error` | Sanitized internal failure; transaction rolled back |

Errors follow the envelope below. Audit/database failures do not commit partial changes. Client code retries an authenticated request only once after one shared refresh; login and refresh never recursively refresh themselves.

## Base paths

Operational health endpoints are intentionally unversioned:

- `GET /health/live`
- `GET /health/ready`

Implemented authentication and account-management endpoints use `/api/v1`. OpenAPI is available at `/docs`. Health routes remain public.

## Liveness

Successful response (`200`):

```json
{
  "status": "ok",
  "service": "api"
}
```

This endpoint does not contact PostgreSQL or future external providers.

## Readiness

Successful response (`200`):

```json
{
  "status": "ready",
  "checks": {
    "database": "ok",
    "migrations": "current"
  }
}
```

Readiness returns `503` when PostgreSQL is unavailable, the Alembic marker is missing, or the revision is not the single current head.

## Error envelope

Every handled HTTP, validation, dependency, and unexpected error uses this shape:

```json
{
  "error": {
    "code": "service_not_ready",
    "message": "Service dependencies are not ready",
    "details": [
      { "check": "database", "status": "unavailable" },
      { "check": "migrations", "status": "unavailable" }
    ]
  },
  "request_id": "4f4f9bdc9b244467a5299a823448004d"
}
```

The same request ID is returned in the `X-Request-ID` response header. A caller-provided ID is accepted only when it is 8–128 characters and contains alphanumeric characters, hyphens, underscores, or periods. Unexpected exceptions return a generic message and never serialize exception text.

## Phase 6 performance reports and lifecycle

Implemented under `/api/v1`, all no-store. Read scope is HR/self/current direct manager, with ADMIN excluded. Missing/outside resources share 404. Every mutation requires exact Origin, family-bound CSRF and locked account/role/family revalidation. No automatic retry with refreshed versions after 409.

| Method/path | Payload and behavior |
| --- | --- |
| GET `/performance/{employee_id}?cycle_id=...` | Scoped report: NOT_CALCULATED/CURRENT/STALE/FINALIZED, readiness, frozen labels, capability flags; current_result=null when stale/not calculated; last_calculation explicitly historical |
| GET `/performance/{employee_id}/readiness?cycle_id=...` | Public actionable issue codes/KPI IDs; HR additionally receives pending/blocked required assignment IDs |
| POST `/performance/{employee_id}/calculate` | Current eligible direct manager only, ACTIVE/unfinalized; `{cycle_id,expected_evidence_version}`. First 201, later 200. Same hash returns reused=true without a revision/audit |
| GET `/reviews/{id}/revisions` | Scoped history, page >=1, page_size 1–100; newest calculation_version first |
| GET `/reviews/{id}/revisions/{calculation_version}` | Scoped immutable calculation detail with allowed feedback aggregates and at most caller's own submission in that revision |
| GET `/reviews/{id}/finalization-context` | HR-only current evidence/calculation versions, readiness, open_optional_count |
| POST `/reviews/{id}/finalize` | HR-only `{expected_evidence_version,expected_calculation_version,acknowledge_open_optional_count}`; acknowledgement is mandatory even when zero; locks evidence and returns FINALIZED report |
| POST `/review-cycles/{id}/close` | HR-only `{expected_version}`; ACTIVE, nonempty, every review finalized/consistent; returns `{id,status:"CLOSED",version}` |

Versions and acknowledgement counts are strict integers; extra fields/forged scores are forbidden. Score outputs are two-decimal strings. Calculation reads raw integer ratings, not the display mean. Optional OPEN does not block calculation, optional SUBMITTED contributes equally. Finalization rechecks the exact evidence hash, both versions and optional count. Submitted/cancelled/open historical records remain; all later evidence writes fail. Closure never finalizes automatically and has no reopen API. Errors include stale_evidence_version/stale_calculation_version/stale_version, evidence_incomplete/evidence_inconsistent, review_stale/review_already_finalized, participant_finalized, cycle_not_active/cycle_already_closed, optional_feedback_acknowledgement_required and cycle_reviews_incomplete. The latter returns bounded participant issues and total issue count only to HR.

The reviewed endpoint map, pagination contract, role scopes, error meanings, and evidence-version concurrency rules are defined in [architecture.md](architecture.md). Documentation will add concrete request/response schemas as each phase implements them.


## Phase 4 cycles, KPI evidence and scoring defaults

All endpoints below are implemented under `/api/v1`, use the existing error envelope and no-store responses. POST resource creation is 201; other successes are 200. Mutations require exact Origin, family-bound CSRF, current role/status/family revalidation and atomic audit. No endpoint computes a score.

| Method/path | Contract |
| --- | --- |
| GET/PATCH `/settings/scoring` | ADMIN only; `{version,policy}`. PATCH `{expected_version,policy}`; weights total 100.00, cap positive or null; affects future activations only |
| GET/POST `/review-cycles` | HR sees all; other domain roles see ACTIVE/CLOSED with self/current direct report participation. POST HR `{name,start_date,end_date}` creates DRAFT |
| GET/PATCH `/review-cycles/{id}` | Scoped detail includes policy preview/snapshot, source version, scoped participant_count and can_edit/can_activate. PATCH HR metadata + expected_version, DRAFT only |
| GET/POST `/review-cycles/{id}/participants` | GET paginated scoped DTO; POST HR `{expected_version,employee_ids}` adds 1?100 distinct active employees atomically in DRAFT |
| DELETE `/review-cycles/{id}/participants/{participant_id}` | HR, DRAFT with no evidence; JSON `{expected_version}`; returns `{version,count:1}` |
| POST `/review-cycles/{id}/activate` | HR `{expected_version}`; validates eligibility, freezes policy/organization/relationships, increments versions and activates atomically |
| GET/POST `/kpis`; PATCH `/kpis/{id}` | HR manages definitions; GET other domain roles only definitions assigned within live scope. PATCH expected_version + supported changes; retirement via is_active |
| GET `/employees/{id}/kpi-options?cycle_id=...` | Eligible current direct manager only, ACTIVE/unfinalized participant; paginated active definitions available to assign |
| GET/PUT `/employees/{id}/kpis?cycle_id=...` | GET scoped aggregate; PUT current eligible direct manager only `{expected_evidence_version,items:[{definition_id,target,weight}]}` atomically replaces complete allocation |
| PATCH `/employee-kpis/{id}` | Current eligible direct manager only `{expected_evidence_version,actual}`; actual null clears; target/weight/snapshot are forbidden |

Allocation response is `{participant,cycle_status,items}`. The participant DTO exposes id/cycle_id/employee_id, employee_code/display_name, department_id/name, position_title, evidence_version, is_snapshot and can_manage_kpis. It never exposes the private user/manager/direct-report snapshot. Items expose id/definition_id, a definition snapshot (schema_version/version/code/name/description/unit/direction), target/actual/weight. No score fields are fabricated. Nonexistent and out-of-scope detail requests use the same 404 code for that resource type.

Lists return `{items,total,page,page_size}` with page >=1, page_size 1?100 and UUID tie-breakers. Cycles: status/q (max 100), ascending sort start_date/name/created_at. Participants: q and department_id refer to snapshots after activation and live employee fields in DRAFT; sort employee_code. Definitions/options: q/is_active/direction, sort code/name/created_at; options only allow is_active=true. Search is literal. Definition/code uniqueness and retired-definition conflicts return 409. All count queries have the same SQL scope as item queries; cycle participant_count for a manager is not an organization total.

Quantity/percentage inputs and outputs are decimal strings. Target >0; actual >=0 or null; each allocation weight in (0,100], total exactly 100.00. Quantity NUMERIC(14,4), weight NUMERIC(5,2), policy cap NUMERIC(7,2). Booleans, numeric JSON values, exponents, NaN/Infinity, negative or excessive precision are rejected with 422 rather than rounded. Body extra fields and empty PATCH changes are rejected. A no-op still checks identity, state and version, without incrementing versions/audit.

PUT preserves each retained definition's assignment UUID and snapshot. Same target retains actual; target change clears it; weight changes retain it. Removed then re-added definitions get a new snapshot. Retired definitions can remain and receive actuals, but cannot be newly assigned. A new LOWER_IS_BETTER requires a finite cycle cap. Evidence writes serialize on the participant and increment one shared evidence_version. Do not retry automatically with a fresh version after 409.

Errors: 409 stale_version/stale_evidence_version, duplicate_code, participant_already_enrolled, cycle_not_draft/cycle_not_active, active_cycle_exists, activation_requirements_not_met, kpi_definition_inactive/kpi_policy_incompatible, participant_finalized; 404 cycle_not_found/participant_not_found/kpi_not_found/employee_kpi_not_found/employee_not_found; 422 validation_error. Activation details list at most 100 `{employee_id,code}` issues plus total issue_count, only for HR. Missing system singleton returns 503 configuration_unavailable. The Phase 6 `/close` endpoint below now implements the finalization prerequisite.

Policy defaults are `{schema_version:1,kpi_weight:"70.00",feedback_weight:"30.00",kpi_cap:"100.00"}`. Review history, role rules and allowed state transitions are documented in the [Phase 4 contract](phase-4-contract.md).

## Phase 5 assignments and feedback

Implemented and CI-accepted endpoints use `/api/v1`, no-store responses and the existing error envelope. Mutations require exact Origin, session-bound CSRF and authorization revalidation under locks. The [feedback contract](phase-5-contract.md) records all eligibility and recovery decisions.

| Method/path | Scope and payload |
| --- | --- |
| GET `/feedback-assignments` | Default `view=mine`, all roles, SQL owner scope. `view=administration` is HR-only with a separate raw DTO. Filters: cycle_id, participant_id, status, relationship; page >=1, page_size 1–100, sort due_at/created_at with UUID ties |
| GET `/feedback-assignments/{id}` | Exact reviewer or HR; outside and missing return the same 404. HR receives administrative fields; own mode never exposes another reviewer |
| GET `/feedback-context?participant_id=...` | HR-only participant labels, cycle status, evidence version and required coverage, even before any assignment exists |
| GET `/feedback-coverage?participant_id=...` | HR-only readiness, missing submitted SELF/MANAGER, pending/blocked required counts and corresponding assignment IDs; public summaries expose only readiness |
| GET `/feedback-reviewer-options?participant_id=...&relationship=...` | HR-only historical/current eligibility, pagination, literal code/name q <=100; no email. Includes disabled historical accounts and cancelled assignments to guide recovery |
| POST `/feedback-assignments` | HR `{participant_id,reviewer_id,relationship,required,due_at,expected_evidence_version}`; 201 |
| PATCH `/feedback-assignments/{id}` | HR versions plus required/deadline; CANCELLED requires explicit status=OPEN, preserving original identity and eligibility snapshot |
| DELETE `/feedback-assignments/{id}` | HR versions + reason_code, optional OPEN only; soft cancellation |
| POST `/feedback-assignments/{id}/replace` | HR versions + reviewer_id/due_at/reason_code, OPEN PEER/SUBORDINATE only; atomic cancel plus create/reopen preserving relationship/required |
| POST `/feedback` | Exact reviewer `{assignment_id,expected_assignment_version,expected_evidence_version,rating,comment}`; 201 immutable submission |
| GET `/employees/{id}/feedback?cycle_id=...` | HR/self/current direct manager live SQL scope; privacy-filtered summary, no client-selectable raw mode |

Versions are strict positive integers. Ratings are strict integer 1–5, rejecting booleans/floats/strings. Comments normalize CRLF to LF and trim, allow LF/tab, reject remaining unsupported controls and are limited to 2,000 plain-text characters. Extra identity fields are forbidden. A deadline is null or an ISO datetime with an explicit timezone, normalized to UTC; numeric Unix/naive values are rejected. Assignment creation, deadline edits and reopening require a future deadline or null. Submissions check `now >= due_at` after acquiring locks, and require ACTIVE/unfinalized evidence. End_date does not close a cycle or impose an automatic deadline.

All assignment changes and submissions increment one shared participant.evidence_version, with appropriate assignment.version increments. No-op validates lifecycle/authority/versions without incrementing/auditing. Submitted assignment fields are immutable. Replay returns 409 feedback_already_submitted without a second audit/version increment. A lost response can be checked through GET; do not automatically retry with fresh versions. Errors include stale_assignment_version/stale_evidence_version, deadline_passed, assignment_not_open, reviewer_ineligible/reviewer_inactive, assignment_already_exists, required_relationship_exists, required_coverage_conflict and assignment_limit_reached.

Summary exposes count/Decimal HALF_UP mean as a two-decimal string (null if none), readiness, relationship groups and at most the caller's own authored submission. Each PEER/SUBORDINATE group with fewer than three submitted reviewers has exactly `{relationship,suppressed:true,count:null,mean:null}`. No other comments/reviewer identifiers/submission timestamps appear. HR raw access is explicit, and aggregate inference remains possible. No feedback_score/final_score or AI output is created.


## Phase 7 audience-separated AI advice

All endpoints are no-store. GETs never generate, audit, expire or recover attempts. HR/self/current direct manager reads are scoped in SQL; ADMIN has no implicit HR role. HR_PRIVATE is HR-only, including count/history/detail; a non-HR request guessing a private analysis UUID receives 404.

| Method/path | Behavior |
| --- | --- |
| GET `/performance/{review_id}/ai-analysis?audience=PUBLIC` | State/configuration/capabilities plus current, last successful and latest attempt; default PUBLIC |
| POST `/performance/{review_id}/ai-analysis` | HR, exact Origin/session-bound CSRF; explicit generation/replay |
| GET `/reviews/{review_id}/ai-analyses?audience=PUBLIC&page=1&page_size=20` | Audience-scoped history; page_size 1-100 |
| GET `/reviews/{review_id}/ai-analyses/{analysis_id}` | Saved attempt; no provider call |

POST body: `{client_request_id:UUID,expected_calculation_version:int,expected_evidence_version:int,audience?:PUBLIC|HR_PRIVATE,regenerate?:bool,expected_latest_generation?:int}`. Versions are strict positive integers, booleans are strict, extras forbidden. Regeneration requires expected_latest_generation equal to the current successful generation for this calculation/audience, or 0 when absent. That field is forbidden for ordinary generation. Capture versions before confirming; never silently replace them after 409.

201 means a new successful generation, 200 a reused success or terminal replay, 202 an unexpired RUNNING replay. A matching request key never causes a second provider call. Different intent with the same key returns 409 idempotency_conflict. One RUNNING attempt per review across audiences, a 60-second lease and 30-second cooldown limit duplication. Expired status is derived on GET; an authorized fresh POST performs recovery. Failed regeneration preserves the last success. Changed evidence/calculation or revoked authority discards pending output. Finalized reviews in CLOSED cycles remain eligible for advice without reopening evidence.

Responses expose only attempt UUID/audience/generation and calculation/evidence versions/status/model/prompt version/times/sampled flag/advisory/output/error code. No requester, hashes, fence, prompt or raw source comments. Output has exactly summary, strengths, improvement_areas, feedback_themes, recommended_actions and caveats. PUBLIC never uses private comments as input; HR_PRIVATE is a separate generation and cannot be reused publicly.

Errors include ai_not_configured (503), provider_timeout (504), provider_invalid_output/provider_blocked (502), provider_quota/provider_configuration/provider_unavailable (503), generation_cooldown (429), generation_in_progress/generation_expired/analysis_stale/stale_analysis_version/stale_calculation_version/stale_evidence_version/review_stale/idempotency_conflict (409), and normal authorization/validation errors. Provider exception bodies and credentials are never returned. See [the full contract](phase-7-contract.md).
# Internal collaboration

Authenticated `/api/v1/collaboration` endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/people?search=&page=&post_id=&department_id=` | Public contact directory; optional audience filter, 30/page |
| GET | `/posts?page=&audience=all/company/department` | Current audience-scoped feed, 20/page; publishing permissions and department options |
| POST | `/posts` | `{id,title,body,department_id,mentions}`; HR/ADMIN company/active department, others own active department |
| GET | `/posts/{id}?page=` | Scoped post and comments, 20/page |
| POST | `/posts/{id}/comments` | `{id,body,mentions}`; mentions limited to post audience |
| GET | `/conversations?page=` | Own recent conversations, 20/page and unread message count |
| GET | `/chat/{peer_id}?before=` | Own pair only, latest 30 or older cursor page |
| POST | `/chat/{peer_id}` | `{id,body,mentions}`; active recipient, mention only that recipient |
| POST | `/chat/{peer_id}/read` | `{through_id}`; mark incoming messages through visible cursor and corresponding notices read |
| GET | `/messages/{id}` | Resolve notification deep link, sender/recipient only |

All writes require same-origin and family-bound CSRF; all content is plain text. Client UUID replay returns existing matching content without duplicate notices; changed content under that UUID is a 409. Feed, comments and chat send share commit-only notification signaling. The SSE endpoint remains `/api/v1/notifications/events`; no second subscription is created for chat. HR/ADMIN have no bypass for other people's private messages. See [Vietnamese usage and permissions](bang-tin-va-chat.vi.md).

## Phase 15B1 — work deadline extensions

The following milestone is retained for deadline requests. Current goal-amendment endpoints are described below.

Authenticated `/api/v1/work-management/items/{id}` endpoints reuse the work owner/current direct manager scope; HR/ADMIN and unrelated staff receive 404.

| Method/suffix | Behavior |
| --- | --- |
| GET `/deadline-requests?page=1` | 20/page history, original/effective deadlines, work version, request capability and per-request actions |
| POST `/deadline-requests` | Owner submits `{client_request_id,expected_version,proposed_due_at,reason}`; no immediate deadline change |
| POST `/deadline-decisions` | `{client_request_id,expected_version,request_id,action,reason}`; action approve/reject by assigned current manager, withdraw by requester |

Writes require exact Origin/session-bound CSRF and strict version/replay checks. Matching replay creates no duplicate event or notification; changed payload under an existing request key returns 409. Only active CONTINUOUS, approved/acknowledged plans, operational owner/reviewer pairs and unfinished work before input cutoff are eligible. Extensions must remain future when approved, follow the effective deadline and fall within the cycle's local calendar dates. Pending requests do not suspend work. Approval updates only work due_at/version; request, decision, event, audit and notification commit together. See [full rules](phase-15b-deadline-contract.vi.md) and [usage](phase-15b-huong-dan.vi.md).

## Phase 15B2 ? consented whole-cycle goal amendments

`GET /api/v1/work-management/plans/{id}/goal-amendments?page=1` returns bounded history (20/page), current plan/measurement versions and server-authorized actions. Manager and employee are scoped to their current direct relationship; HR/Admin cannot read this private history.

`POST .../goal-amendments/preview` requires expected_version and expected_measurement_version plus either all current goal_id/target/weight strings with a reason, or request_id for reviewing an existing proposal. It creates no domain event. The response contains verified actuals, before/after terms, exact-arithmetic KPI impact and a preview_hash; incomplete goals keep the total null.

`POST .../goal-amendments` requires manager authority, a client_request_id and the matching preview_hash. `POST .../goal-decisions` accepts request_id, action (accept/reject/withdraw), reason, expected versions and client_request_id; accept additionally requires a fresh matching preview_hash. Same-origin CSRF applies to all POSTs, including preview. Replays are safe; conflicting payloads, stale sources and closed windows are rejected. Only acceptance updates effective whole-cycle targets/weights and creates a new progress snapshot. Original WorkGoal/MetricRule rows and historical snapshots are unchanged. See the [contract](phase-15b2-goal-amendments-contract.vi.md) and [guide](phase-15b2-huong-dan.vi.md).
