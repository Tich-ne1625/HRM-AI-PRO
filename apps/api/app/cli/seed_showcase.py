"""Unified Showcase dataset for InsightHR (development & demo).

Builds one coherent organization on the main database with 12 accounts,
3 departments, 3 CONTINUOUS cycles (CLOSED Q3, ACTIVE Q4, DRAFT Q1),
live pending approvals/extensions/amendments/measurements/check-ins,
internal news & chat, and an example coaching thread.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Engine, func, select, text, update
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import Base, get_engine
from app.core.errors import ApiError
from app.core.policies import AuthContext
from app.core.security import PasswordService, hash_opaque_token, new_opaque_token
from app.models import (
    AuditLog,
    AuthSession,
    CycleParticipant,
    Department,
    Employee,
    KPIDefinition,
    KPIDirection,
    Position,
    ReviewCycle,
    SettlementReview,
    User,
    UserRole,
)
from app.modules.audit.service import AuditWriter
from app.modules.coaching.demo_provider import DemoCoachingProvider
from app.modules.coaching.schemas import ThreadCreate, TurnCreate
from app.modules.coaching.service import CoachingService
from app.modules.collaboration.schemas import ContentInput, PostInput
from app.modules.collaboration.service import CollaborationService
from app.modules.feedback.models import Relationship
from app.modules.feedback.schemas import AssignmentCreate, FeedbackCreate
from app.modules.feedback.service import FeedbackService
from app.modules.intelligence.schemas import RagReindexRequest
from app.modules.intelligence.use_cases import IntelligenceService
from app.modules.organization.repository import OrganizationRepository
from app.modules.progress.checkins import CheckinService
from app.modules.progress.schemas import (
    CheckinCommand,
    CheckinCreate,
    FollowupCreate,
    MeasurementCommand,
    MeasurementDraft,
    PreparationDraft,
)
from app.modules.progress.service import ProgressService
from app.modules.review_cycles.activation import CycleActivation
from app.modules.review_cycles.schemas import CycleCreate, Enrollment
from app.modules.review_cycles.service import CycleService
from app.modules.review_settlement.schemas import Command as SettlementCommandInput
from app.modules.review_settlement.schemas import Discuss, Finalize, Publish
from app.modules.review_settlement.service import SettlementService
from app.modules.work_management.deadlines import DeadlineService
from app.modules.work_management.goal_amendments import GoalAmendmentService
from app.modules.work_management.goal_schemas import (
    GoalPreviewInput,
    GoalRequestInput,
    GoalTermsInput,
)
from app.modules.work_management.schemas import (
    DeadlineRequestInput,
    PlanAction,
    PlanDraft,
    WorkAction,
    WorkCreate,
    WorkflowSchedule,
)
from app.modules.work_management.service import WorkService

DATASET = "showcase-v1"
MARKER = "user.showcase_seed_completed"

ACCOUNTS: list[tuple[str, str, UserRole, str | None, str | None]] = [
    ("admin", "Quản trị hệ thống", UserRole.ADMIN, None, None),
    ("hr", "Minh Anh · Nhân sự điều phối", UserRole.HR, None, None),
    ("manager", "Nguyễn Lan · Quản lý Kỹ thuật", UserRole.MANAGER, "TECH", None),
    ("sales.manager", "Trần Huy · Quản lý Kinh doanh", UserRole.MANAGER, "SALES", None),
    ("care.manager", "Hoàng Mai Anh · Quản lý CSKH", UserRole.MANAGER, "CARE", None),
    ("an", "Lê Minh An", UserRole.EMPLOYEE, "TECH", "manager"),
    ("binh", "Phạm Thanh Bình", UserRole.EMPLOYEE, "TECH", "manager"),
    ("dung", "Vũ Anh Dũng", UserRole.EMPLOYEE, "TECH", "manager"),
    ("ha", "Đỗ Thu Hà", UserRole.EMPLOYEE, "SALES", "sales.manager"),
    ("linh", "Bùi Ngọc Linh", UserRole.EMPLOYEE, "SALES", "sales.manager"),
    ("chi", "Hoàng Mai Chi", UserRole.EMPLOYEE, "CARE", "care.manager"),
    ("nam", "Đặng Quang Nam", UserRole.EMPLOYEE, "CARE", "care.manager"),
]


class ShowcaseConflict(ValueError):
    pass


def _cmd(version: int | None = None, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"client_request_id": str(uuid4()), **extra}
    if version is not None:
        payload["expected_version"] = version
    return payload


class ShowcaseBuilder:
    def __init__(self, session: Session, password_hash: str) -> None:
        self.session = session
        self.password_hash = password_hash
        self.users: dict[str, User] = {}
        self.employees: dict[str, Employee] = {}
        self.contexts: dict[str, AuthContext] = {}
        self.departments: dict[str, UUID] = {}
        self.definitions: dict[str, UUID] = {}

    @staticmethod
    def csrf(_: AuthSession) -> None:
        pass

    def manager_key(self, person: str) -> str:
        for key, _, _, _, manager in ACCOUNTS:
            if key == person and manager:
                return manager
        return "manager"

    def foundation(self) -> None:
        with self.session.begin():
            for code, name in (
                ("TECH", "Kỹ thuật"),
                ("SALES", "Kinh doanh"),
                ("CARE", "Chăm sóc khách hàng"),
            ):
                dept = Department(code=code, name=name)
                self.session.add(dept)
                self.session.flush()
                self.departments[code] = dept.id

            lead = Position(code="LEAD", title="Trưởng nhóm")
            staff = Position(code="STAFF", title="Chuyên viên")
            self.session.add_all([lead, staff])
            self.session.flush()

            for key, display_name, role, dept_code, manager_key in ACCOUNTS:
                user = User(
                    email=f"{key}.demo@example.com",
                    role=role,
                    password_hash=self.password_hash,
                    is_active=True,
                )
                self.session.add(user)
                self.session.flush()
                self.users[key] = user
                auth = AuthSession(
                    user_id=user.id,
                    family_id=uuid4(),
                    token_hash=hash_opaque_token(new_opaque_token()),
                    csrf_hash=hash_opaque_token(new_opaque_token()),
                    expires_at=datetime.now(UTC) + timedelta(hours=4),
                )
                self.session.add(auth)
                self.session.flush()
                self.contexts[key] = AuthContext(user=user, session=auth, family_id=auth.family_id)

                if dept_code is not None:
                    emp = Employee(
                        employee_code=f"NV-{key.replace('.', '-').upper()}",
                        display_name=display_name,
                        department_id=self.departments[dept_code],
                        position_id=lead.id if role == UserRole.MANAGER else staff.id,
                        user_id=user.id,
                        manager_id=self.employees[manager_key].id if manager_key else None,
                    )
                    self.session.add(emp)
                    self.session.flush()
                    self.employees[key] = emp

            kpi_specs = [
                ("SUM", "KPI-DELIVERY", "Hạng mục hoàn thành đạt QA", "hạng mục"),
                ("RATIO", "KPI-SLA", "Tỷ lệ xử lý công việc đúng hạn", "%"),
                ("LAST", "KPI-COVERAGE", "Tiến độ đối soát tài liệu lũy kế", "%"),
                ("MILESTONE", "KPI-LAUNCH", "Bàn giao quy trình và kiểm thử", "%"),
            ]
            for method, code, title, unit in kpi_specs:
                definition = KPIDefinition(
                    code=code,
                    name=title,
                    unit=unit,
                    description="KPI chuẩn đo theo nguồn đã xác minh.",
                    direction=KPIDirection.HIGHER_IS_BETTER,
                )
                self.session.add(definition)
                self.session.flush()
                self.definitions[method] = definition.id
        # Detach identity-holder snapshots so service calls using expire_all()
        # (e.g. CoachingService) cannot expire self.users/self.contexts and trigger autobegin.
        self.session.expunge_all()

    def participant(self, cycle_id: UUID, person: str) -> CycleParticipant:
        with self.session.begin():
            row = self.session.scalars(
                select(CycleParticipant).where(
                    CycleParticipant.cycle_id == cycle_id,
                    CycleParticipant.employee_id == self.employees[person].id,
                )
            ).one()
        self.session.expunge_all()
        return row

    def create_continuous_cycle(
        self,
        name: str,
        start: date,
        end: date,
        ack_due: datetime,
        input_cutoff: datetime,
        verify_due: datetime,
        response_due: datetime,
        people: list[str],
    ) -> tuple[UUID, int, dict[str, UUID]]:
        cycles = CycleService(self.session)
        hr = self.contexts["hr"]
        row = cycles.write(
            CycleCreate(
                name=name,
                start_date=start,
                end_date=end,
                workflow_mode="CONTINUOUS",
                workflow_schedule=WorkflowSchedule(
                    timezone="Asia/Ho_Chi_Minh",
                    acknowledgement_due_at=ack_due,
                    input_cutoff_at=input_cutoff,
                    verification_due_at=verify_due,
                    response_due_at=response_due,
                ),
            ),
            hr,
            csrf=self.csrf,
            request_id=DATASET,
        )
        enrolled = cycles.enroll(
            row.id,
            Enrollment(
                expected_version=row.version,
                employee_ids=[self.employees[p].id for p in people],
            ),
            hr,
            csrf=self.csrf,
            request_id=DATASET,
        )
        part_map = {p: self.participant(row.id, p).id for p in people}
        return row.id, enrolled.version, part_map

    def create_standard_plan(
        self,
        participant_id: UUID,
        person: str,
        *,
        submit: bool = True,
        approve: bool = True,
        acknowledge: bool = True,
    ) -> dict[str, Any]:
        manager = self.contexts[self.manager_key(person)]
        emp_ctx = self.contexts[person]
        goals = [
            {
                "definition_id": str(self.definitions["SUM"]),
                "baseline": "0",
                "target": "15",
                "weight": "30",
                "method": "SUM",
                "source": "Mỗi nguồn là một hạng mục công việc đã nghiệm thu hoặc hồ sơ độc lập.",
                "acceptance": "Có bằng chứng nghiệm thu và xác nhận của quản lý trực tiếp.",
                "numerator": None,
                "denominator": None,
                "milestones": [],
            },
            {
                "definition_id": str(self.definitions["RATIO"]),
                "baseline": "0",
                "target": "90",
                "weight": "25",
                "method": "RATIO",
                "source": "Tổng hợp tỷ lệ đúng hạn trên từng lô công việc độc lập.",
                "acceptance": "Ghi rõ số đầu việc đúng hạn (tử) trên tổng đầu việc (mẫu).",
                "numerator": "Số hạng mục đúng hạn",
                "denominator": "Tổng số hạng mục xử lý",
                "milestones": [],
            },
            {
                "definition_id": str(self.definitions["LAST"]),
                "baseline": "0",
                "target": "100",
                "weight": "20",
                "method": "LAST",
                "source": "Ảnh chụp tiến độ đối soát lũy kế mới nhất tại thời điểm chốt.",
                "acceptance": "Lấy giá trị bản xác minh gần nhất, không cộng dồn.",
                "numerator": None,
                "denominator": None,
                "milestones": [],
            },
            {
                "definition_id": str(self.definitions["MILESTONE"]),
                "baseline": "0",
                "target": "100",
                "weight": "25",
                "method": "MILESTONE",
                "source": "Hai mốc bàn giao chuẩn đã thống nhất đầu kỳ.",
                "acceptance": "Hoàn thành checklist và nghiệm thu bàn giao thực tế.",
                "numerator": None,
                "denominator": None,
                "milestones": [
                    {"title": "Thống nhất đặc tả và checklist", "weight": "40"},
                    {"title": "Kiểm thử và bàn giao vận hành", "weight": "60"},
                ],
            },
        ]
        service = WorkService(self.session)
        objective = (
            "Hoàn thành mục tiêu trọng tâm và đảm bảo bằng chứng đo lường cho "
            f"{self.employees[person].display_name}."
        )
        plan = service.save_plan(
            manager,
            self.csrf,
            participant_id,
            PlanDraft.model_validate(_cmd(1, objective=objective, goals=goals)),
            DATASET,
        )
        steps: list[tuple[str, AuthContext]] = []
        if submit:
            steps.append(("submit", manager))
        if approve:
            steps.append(("approve", manager))
        if acknowledge:
            steps.append(("acknowledge", emp_ctx))
        for action, actor in steps:
            plan = service.plan_action(
                actor,
                self.csrf,
                UUID(str(plan["id"])),
                PlanAction.model_validate(
                    _cmd(
                        plan["version"],
                        action=action,
                        revision=plan["revision"],
                        body="Thống nhất mục tiêu và cách đo đầu kỳ.",
                    )
                ),
                DATASET,
            )
        return plan

    def add_work(
        self,
        plan: dict[str, Any],
        person: str,
        key: str,
        title: str,
        goal_method: str | None,
        due_at: datetime,
        actions: list[tuple[str, str, str]],
        priority: str = "NORMAL",
    ) -> dict[str, Any]:
        service = WorkService(self.session)
        manager = self.contexts[self.manager_key(person)]
        current = service.detail(manager.user, UUID(str(plan["id"])))
        goal_id = (
            next(g["id"] for g in current["goals"] if g["method"] == goal_method)
            if goal_method
            else None
        )
        row = service.create_work(
            manager,
            self.csrf,
            UUID(str(plan["id"])),
            WorkCreate.model_validate(
                _cmd(
                    current["version"],
                    title=title,
                    source_key=key,
                    goal_id=goal_id,
                    priority=priority,
                    acceptance="Có tài liệu bàn giao, liên kết đối chiếu và xác nhận nghiệm thu.",
                    due_at=due_at,
                )
            ),
            DATASET,
        )
        for act, who, body in actions:
            ctx = self.contexts[self.manager_key(person) if who == "manager" else person]
            row = service.action(
                ctx,
                self.csrf,
                UUID(str(row["id"])),
                WorkAction.model_validate(
                    _cmd(
                        row["version"],
                        action=act,
                        body=body,
                        url="https://docs.example.com/evidence/" + key if act == "submit" else None,
                    )
                ),
                DATASET,
            )
        return row

    def add_measurement(
        self,
        plan: dict[str, Any],
        person: str,
        goal_method: str,
        key: str,
        *,
        occurred_at: datetime,
        verify: bool = True,
        submit: bool = True,
        work: dict[str, Any] | None = None,
        **values: Any,
    ) -> dict[str, Any]:
        service = ProgressService(self.session)
        emp = self.contexts[person]
        mgr = self.contexts[self.manager_key(person)]
        current_plan = WorkService(self.session).detail(mgr.user, UUID(str(plan["id"])))
        goal_id = next(
            UUID(str(g["id"])) for g in current_plan["goals"] if g["method"] == goal_method
        )
        row = service.save(
            emp,
            self.csrf,
            goal_id,
            MeasurementDraft.model_validate(
                _cmd(
                    current_plan["version"],
                    source_key=key,
                    source_kind="WORK" if work else "EXTERNAL_REFERENCE",
                    work_item_id=work["id"] if work else None,
                    occurred_at=occurred_at,
                    body="Số liệu đối chiếu từ hồ sơ thực tế đã lưu.",
                    url="https://docs.example.com/metrics/" + key,
                    **values,
                )
            ),
            DATASET,
        )
        if submit:
            row = service.command(
                emp,
                self.csrf,
                UUID(str(row["id"])),
                MeasurementCommand.model_validate(
                    _cmd(row["version"], action="submit", body="Nộp số đo để quản lý xác minh.")
                ),
                DATASET,
            )
        if submit and verify:
            row = service.command(
                mgr,
                self.csrf,
                UUID(str(row["id"])),
                MeasurementCommand.model_validate(
                    _cmd(
                        row["version"],
                        action="verify",
                        body="Đã kiểm tra bằng chứng và xác nhận hợp lệ.",
                    )
                ),
                DATASET,
            )
        return row

    def add_feedback_pair(
        self,
        cycle_id: UUID,
        participant_id: UUID,
        person: str,
        *,
        submit_self: bool = True,
        submit_manager: bool = True,
        due_at: datetime,
    ) -> None:
        fb = FeedbackService(self.session)
        hr = self.contexts["hr"]
        mgr_key = self.manager_key(person)
        for rel, reviewer_key, should_submit in (
            (Relationship.SELF, person, submit_self),
            (Relationship.MANAGER, mgr_key, submit_manager),
        ):
            part = self.participant(cycle_id, person)
            assignment = fb.create(
                AssignmentCreate(
                    participant_id=participant_id,
                    reviewer_id=self.users[reviewer_key].id,
                    relationship=rel,
                    required=True,
                    expected_evidence_version=part.evidence_version,
                    due_at=due_at,
                ),
                hr,
                csrf=self.csrf,
                request_id=DATASET,
            )
            if should_submit:
                part = self.participant(cycle_id, person)
                fb.submit(
                    FeedbackCreate(
                        assignment_id=assignment.id,
                        expected_assignment_version=assignment.version,
                        expected_evidence_version=part.evidence_version,
                        rating=4 if rel == Relationship.SELF else 5,
                        comment=(
                            f"Phản hồi {rel.value}: {self.employees[person].display_name} "
                            "chủ động phối hợp tốt, cần tiếp tục chuẩn hóa tài liệu bàn giao."
                        ),
                    ),
                    self.contexts[reviewer_key],
                    csrf=self.csrf,
                    request_id=DATASET,
                )

    def add_peer_feedback(
        self,
        cycle_id: UUID,
        participant_id: UUID,
        reviewer_key: str,
        rel: Relationship,
        *,
        submit: bool = True,
        due_at: datetime,
    ) -> None:
        fb = FeedbackService(self.session)
        part = self.participant(cycle_id, self.person_key_by_participant(cycle_id, participant_id))
        assignment = fb.create(
            AssignmentCreate(
                participant_id=participant_id,
                reviewer_id=self.users[reviewer_key].id,
                relationship=rel,
                required=False,
                expected_evidence_version=part.evidence_version,
                due_at=due_at,
            ),
            self.contexts["hr"],
            csrf=self.csrf,
            request_id=DATASET,
        )
        if submit:
            part = self.participant(
                cycle_id, self.person_key_by_participant(cycle_id, participant_id)
            )
            fb.submit(
                FeedbackCreate(
                    assignment_id=assignment.id,
                    expected_assignment_version=assignment.version,
                    expected_evidence_version=part.evidence_version,
                    rating=4,
                    comment=(
                        "Phối hợp chéo nhịp nhàng, phản hồi thông tin kịp thời "
                        "trong các đầu việc chung."
                    ),
                ),
                self.contexts[reviewer_key],
                csrf=self.csrf,
                request_id=DATASET,
            )

    def person_key_by_participant(self, cycle_id: UUID, participant_id: UUID) -> str:
        with self.session.begin():
            row = self.session.get(CycleParticipant, participant_id)
            assert row is not None
            for key, emp in self.employees.items():
                if emp.id == row.employee_id:
                    return key
        raise ValueError("Participant not found")

    def build_closed_q3(self) -> None:
        now = datetime.now(UTC)
        q3_start = (now - timedelta(days=90)).date()
        q3_end = (now + timedelta(days=2)).date()
        # Start with an open window so work, measurement, and feedback creation pass real guards.
        cycle_id, cycle_version, part_map = self.create_continuous_cycle(
            "[Q3-2026] Đánh giá hiệu suất Quý 3 (Đã đóng)",
            q3_start,
            q3_end,
            now - timedelta(days=92),
            now + timedelta(days=4),
            now + timedelta(days=6),
            now + timedelta(days=10),
            ["ha", "an"],
        )
        plans = {p: self.create_standard_plan(part_map[p], p) for p in ("ha", "an")}
        CycleActivation(self.session).activate(
            cycle_id, cycle_version, self.contexts["hr"], csrf=self.csrf, request_id=DATASET
        )
        for p in ("ha", "an"):
            work = self.add_work(
                plans[p],
                p,
                f"Q3-{p.upper()}-01",
                "Hoàn tất gói đầu ra trọng tâm Quý 3",
                "SUM",
                now + timedelta(days=1),
                [
                    ("start", "emp", "Bắt đầu triển khai gói công việc Q3."),
                    ("submit", "emp", "Đã hoàn tất đầy đủ tài liệu và kiểm thử Q3."),
                    ("accept", "manager", "Nghiệm thu đạt chuẩn đầu ra Quý 3."),
                ],
            )
            self.add_measurement(
                plans[p],
                p,
                "SUM",
                f"Q3-{p.upper()}-01",
                occurred_at=now - timedelta(days=34),
                work=work,
                value="14" if p == "ha" else "12",
            )
            self.add_measurement(
                plans[p],
                p,
                "RATIO",
                f"Q3-{p.upper()}-SLA",
                occurred_at=now - timedelta(days=33),
                numerator="18" if p == "ha" else "16",
                denominator="20",
            )
            self.add_measurement(
                plans[p],
                p,
                "LAST",
                f"Q3-{p.upper()}-LAST",
                occurred_at=now - timedelta(days=32),
                value="92" if p == "ha" else "85",
            )
            self.add_measurement(
                plans[p],
                p,
                "MILESTONE",
                f"Q3-{p.upper()}-M0",
                occurred_at=now - timedelta(days=50),
                milestone=0,
            )
            self.add_measurement(
                plans[p],
                p,
                "MILESTONE",
                f"Q3-{p.upper()}-M1",
                occurred_at=now - timedelta(days=31),
                milestone=1,
            )
            self.add_feedback_pair(
                cycle_id,
                part_map[p],
                p,
                due_at=now + timedelta(days=2),
            )

        # Advance verification_due_at into the past so SettlementService.publish succeeds cleanly.
        with self.session.begin():
            q3_cycle = self.session.get(ReviewCycle, cycle_id)
            assert q3_cycle is not None and q3_cycle.workflow_schedule is not None
            schedule = dict(q3_cycle.workflow_schedule)
            schedule["input_cutoff_at"] = (now - timedelta(hours=4)).isoformat()
            schedule["verification_due_at"] = (now - timedelta(hours=2)).isoformat()
            q3_cycle.workflow_schedule = schedule

        settlement = SettlementService(self.session)
        for p in ("ha", "an"):
            mgr = self.contexts[self.manager_key(p)]
            view = settlement.read(part_map[p], mgr.user)
            pub_view = settlement.publish(
                part_map[p],
                Publish.model_validate(
                    _cmd(
                        view["version"],
                        expected_hash=view["preview"]["hash"],
                        outcome="SCORED",
                        body="Kết quả Quý 3 được tổng hợp từ đầy đủ bằng chứng đã xác minh.",
                    )
                ),
                mgr,
                csrf=self.csrf,
                request_id=DATASET,
            )
            emp = self.contexts[p]
            settlement.discuss(
                part_map[p],
                Discuss.model_validate(
                    _cmd(
                        pub_view["version"],
                        publication_id=pub_view["publication"]["id"],
                        kind="ACKNOWLEDGE",
                        body="Đã xem kết quả công bố và các nguồn đối chiếu Quý 3.",
                    )
                ),
                emp,
                csrf=self.csrf,
                request_id=DATASET,
            )
            # Advance Q3 response deadline into the past so HR can finalize & close authentically.
            # Note: settlement_publications is append-only;
            # SettlementService.finalize() checks SettlementReview.response_due_at.
            with self.session.begin():
                sr = self.session.scalar(
                    select(SettlementReview).where(SettlementReview.participant_id == part_map[p])
                )
                assert sr is not None
                sr.response_due_at = now - timedelta(hours=2)
            hr_view = settlement.read(part_map[p], self.contexts["hr"].user)
            settlement.finalize(
                part_map[p],
                Finalize.model_validate(
                    _cmd(
                        hr_view["version"],
                        publication_id=hr_view["publication"]["id"],
                        expected_hash=hr_view["publication"]["content_hash"],
                        acknowledge_open_optional_count=0,
                        body="Đã kiểm tra đủ quy trình, nguồn đo và phản hồi bắt buộc.",
                    )
                ),
                self.contexts["hr"],
                csrf=self.csrf,
                request_id=DATASET,
            )
        close_ctx = settlement.close_context(cycle_id, self.contexts["hr"].user)
        settlement.close(
            cycle_id,
            SettlementCommandInput.model_validate(
                _cmd(close_ctx["version"], body="Đóng chu kỳ Quý 3 sau khi chốt toàn bộ hồ sơ.")
            ),
            self.contexts["hr"],
            csrf=self.csrf,
            request_id=DATASET,
        )

    def build_active_q4(self) -> None:
        now = datetime.now(UTC)
        q4_start = (now - timedelta(days=25)).date()
        q4_end = (now + timedelta(days=45)).date()
        cycle_id, cycle_version, part_map = self.create_continuous_cycle(
            "[Q4-2026] Quản lý hiệu suất Quý 4 (Đang hoạt động)",
            q4_start,
            q4_end,
            now - timedelta(days=27),
            now + timedelta(days=47),
            now + timedelta(days=50),
            now + timedelta(days=55),
            ["an", "binh", "dung", "ha", "linh", "chi", "nam"],
        )
        plans = {
            p: self.create_standard_plan(part_map[p], p)
            for p in ("an", "binh", "dung", "ha", "linh", "chi", "nam")
        }
        CycleActivation(self.session).activate(
            cycle_id, cycle_version, self.contexts["hr"], csrf=self.csrf, request_id=DATASET
        )

        # 1. Lê Minh An (TECH): ready to demo acceptance + verification + peer feedback
        an_accepted = self.add_work(
            plans["an"],
            "an",
            "TECH-AN-01",
            "Tối ưu truy vấn báo cáo hiệu suất",
            "SUM",
            now + timedelta(days=5),
            [
                ("start", "emp", "Đang đo lại chỉ số truy vấn."),
                ("submit", "emp", "Đã giảm độ trễ từ 420ms xuống 65ms."),
                ("accept", "manager", "Đạt tiêu chuẩn nghiệm thu kỹ thuật."),
            ],
            priority="HIGH",
        )
        self.add_work(
            plans["an"],
            "an",
            "TECH-AN-02",
            "Chuẩn hóa bộ test tích hợp API thông báo",
            "SUM",
            now + timedelta(days=7),
            [
                ("start", "emp", "Đang bổ sung test SSE realtime."),
                ("submit", "emp", "Đã hoàn tất 12 test case, chờ quản lý nghiệm thu."),
            ],
            priority="HIGH",
        )
        self.add_measurement(
            plans["an"],
            "an",
            "SUM",
            "TECH-AN-01",
            occurred_at=now - timedelta(days=4),
            work=an_accepted,
            value="6",
        )
        self.add_measurement(
            plans["an"],
            "an",
            "SUM",
            "TECH-AN-BATCH-02",
            occurred_at=now - timedelta(days=1),
            verify=False,
            value="3",
        )
        self.add_measurement(
            plans["an"],
            "an",
            "RATIO",
            "TECH-AN-SLA-01",
            occurred_at=now - timedelta(days=3),
            numerator="9",
            denominator="10",
        )
        self.add_measurement(
            plans["an"],
            "an",
            "LAST",
            "TECH-AN-COV-01",
            occurred_at=now - timedelta(days=2),
            value="65",
        )
        self.add_feedback_pair(cycle_id, part_map["an"], "an", due_at=now + timedelta(days=14))
        for reviewer, submitted in (("binh", True), ("dung", True), ("ha", True), ("linh", False)):
            self.add_peer_feedback(
                cycle_id,
                part_map["an"],
                reviewer,
                Relationship.PEER,
                submit=submitted,
                due_at=now + timedelta(days=14),
            )
        # Check-in for An with private preparation
        ck = CheckinService(self.session)
        an_plan = WorkService(self.session).detail(
            self.users["manager"], UUID(str(plans["an"]["id"]))
        )
        meeting = ck.create(
            self.contexts["manager"],
            self.csrf,
            UUID(str(an_plan["id"])),
            CheckinCreate.model_validate(
                _cmd(
                    an_plan["version"],
                    title="Check-in 1-1 tuần này — rà soát tiến độ Q4",
                    scheduled_at=now + timedelta(days=1),
                    period_start=q4_start,
                    period_end=now.date(),
                )
            ),
            DATASET,
        )
        ck.prepare(
            self.contexts["an"],
            self.csrf,
            UUID(str(meeting["id"])),
            PreparationDraft.model_validate(
                _cmd(
                    1,
                    body="Cần trao đổi thêm về ưu tiên cho bộ test SSE và mốc bàn giao 2.",
                    shared=False,
                )
            ),
            DATASET,
        )

        # 2. Phạm Thanh Bình: blocked work, deadline request, coaching, open SELF feedback
        blocked_work = self.add_work(
            plans["binh"],
            "binh",
            "TECH-BINH-01",
            "Tích hợp thu thập log cảnh báo tập trung",
            "SUM",
            now + timedelta(days=3),
            [
                ("start", "emp", "Đã dựng xong collector thử nghiệm."),
                ("block", "emp", "Đang vướng: chờ đội Hạ tầng cấp quyền đọc cụm log production."),
            ],
            priority="HIGH",
        )
        ext_work = self.add_work(
            plans["binh"],
            "binh",
            "TECH-BINH-02",
            "Viết tài liệu vận hành cảnh báo cho CSKH",
            "LAST",
            now + timedelta(days=2),
            [("start", "emp", "Đang hoàn thiện quy trình xử lý sự cố.")],
        )
        DeadlineService(self.session).request(
            self.contexts["binh"],
            self.csrf,
            UUID(str(ext_work["id"])),
            DeadlineRequestInput.model_validate(
                _cmd(
                    ext_work["version"],
                    proposed_due_at=now + timedelta(days=6),
                    reason="Cần chờ hoàn tất phần tích hợp log mới có ảnh chụp vận hành thực tế.",
                )
            ),
            DATASET,
        )
        self.add_measurement(
            plans["binh"],
            "binh",
            "SUM",
            "TECH-BINH-M_EARLY",
            occurred_at=now - timedelta(days=12),
            value="2",
        )
        self.add_measurement(
            plans["binh"],
            "binh",
            "SUM",
            "TECH-BINH-M0",
            occurred_at=now - timedelta(days=5),
            value="4",
        )
        self.add_feedback_pair(
            cycle_id,
            part_map["binh"],
            "binh",
            submit_self=False,
            submit_manager=True,
            due_at=now + timedelta(days=10),
        )
        # Seed one grounded AI coaching turn on Binh's blocked work item!
        coaching_settings = get_settings().model_copy(
            update={"demo_mode": True, "ai_mode": "demo_mock"}
        )
        coaching = CoachingService(self.session, coaching_settings)
        thread = coaching.create(
            self.contexts["binh"],
            self.csrf,
            ThreadCreate.model_validate(
                _cmd(
                    blocked_work["version"],
                    anchor_kind="WORK",
                    anchor_id=blocked_work["id"],
                )
            ),
            DATASET,
        )
        coaching.ask(
            self.contexts["binh"],
            self.csrf,
            UUID(str(thread["id"])),
            TurnCreate.model_validate(
                _cmd(
                    thread["version"],
                    question=(
                        "Công việc tích hợp log đang bị vướng quyền hạ tầng, "
                        "tôi nên chuẩn bị gì để không trễ KPI?"
                    ),
                )
            ),
            DATASET,
            DemoCoachingProvider(),
        )

        # 3. Vũ Anh Dũng (TECH): all evidence verified -> ready for settlement demo
        dung_work = self.add_work(
            plans["dung"],
            "dung",
            "TECH-DUNG-01",
            "Hoàn thiện bộ kiểm thử hồi quy phân quyền",
            "SUM",
            now + timedelta(days=10),
            [
                ("start", "emp", "Đang viết test RBAC."),
                ("submit", "emp", "Đã phủ 100% endpoint nhạy cảm."),
                ("accept", "manager", "Nghiệm thu hoàn chỉnh."),
            ],
        )
        self.add_measurement(
            plans["dung"],
            "dung",
            "SUM",
            "TECH-DUNG-01",
            occurred_at=now - timedelta(days=3),
            work=dung_work,
            value="15",
        )
        self.add_measurement(
            plans["dung"],
            "dung",
            "RATIO",
            "TECH-DUNG-SLA",
            occurred_at=now - timedelta(days=2),
            numerator="19",
            denominator="20",
        )
        self.add_measurement(
            plans["dung"],
            "dung",
            "LAST",
            "TECH-DUNG-LAST",
            occurred_at=now - timedelta(days=1),
            value="95",
        )
        self.add_measurement(
            plans["dung"],
            "dung",
            "MILESTONE",
            "TECH-DUNG-M0",
            occurred_at=now - timedelta(days=6),
            milestone=0,
        )
        self.add_measurement(
            plans["dung"],
            "dung",
            "MILESTONE",
            "TECH-DUNG-M1",
            occurred_at=now - timedelta(days=1),
            milestone=1,
        )
        self.add_feedback_pair(cycle_id, part_map["dung"], "dung", due_at=now + timedelta(days=14))

        # 4. Hoàng Mai Chi (CARE): pending Goal Amendment waiting employee consent
        self.add_work(
            plans["chi"],
            "chi",
            "CARE-CHI-01",
            "Chuẩn hóa kịch bản phản hồi khiếu nại VIP",
            "SUM",
            now + timedelta(days=8),
            [("start", "emp", "Đang biên soạn mẫu phản hồi.")],
        )
        self.add_measurement(
            plans["chi"],
            "chi",
            "SUM",
            "CARE-CHI-M0",
            occurred_at=now - timedelta(days=4),
            value="5",
        )
        self.add_measurement(
            plans["chi"],
            "chi",
            "LAST",
            "CARE-CHI-LAST",
            occurred_at=now - timedelta(days=2),
            value="72",
        )
        self.add_feedback_pair(cycle_id, part_map["chi"], "chi", due_at=now + timedelta(days=14))
        chi_plan = WorkService(self.session).detail(
            self.users["care.manager"], UUID(str(plans["chi"]["id"]))
        )
        updated_terms = [
            GoalTermsInput(
                goal_id=UUID(str(g["id"])),
                target="18" if g["method"] == "SUM" else g["target"],
                weight=g["weight"],
            )
            for g in chi_plan["goals"]
        ]
        amend_reason = "Tăng chỉ tiêu đầu ra đạt QA từ 15 lên 18 do bổ sung thêm luồng VIP."
        amend_svc = GoalAmendmentService(self.session)
        preview = amend_svc.preview(
            self.contexts["care.manager"],
            self.csrf,
            UUID(str(chi_plan["id"])),
            GoalPreviewInput(
                expected_version=chi_plan["version"],
                expected_measurement_version=chi_plan["measurement_version"],
                goals=updated_terms,
                reason=amend_reason,
            ),
        )
        amend_svc.request(
            self.contexts["care.manager"],
            self.csrf,
            UUID(str(chi_plan["id"])),
            GoalRequestInput.model_validate(
                _cmd(
                    chi_plan["version"],
                    expected_measurement_version=chi_plan["measurement_version"],
                    goals=[t.model_dump(mode="json") for t in updated_terms],
                    reason=amend_reason,
                    preview_hash=preview["preview_hash"],
                )
            ),
            DATASET,
        )

        # 5. Đặng Quang Nam (CARE): published check-in + 2 open follow-up support actions
        nam_plan = WorkService(self.session).detail(
            self.users["care.manager"], UUID(str(plans["nam"]["id"]))
        )
        shared = ck.create(
            self.contexts["care.manager"],
            self.csrf,
            UUID(str(nam_plan["id"])),
            CheckinCreate.model_validate(
                _cmd(
                    nam_plan["version"],
                    title="Biên bản hỗ trợ rà soát chất lượng CSKH",
                    scheduled_at=now + timedelta(hours=3),
                    period_start=q4_start,
                    period_end=now.date(),
                )
            ),
            DATASET,
        )
        for act in ("open", "publish"):
            shared = ck.command(
                self.contexts["care.manager"],
                self.csrf,
                UUID(str(shared["id"])),
                CheckinCommand.model_validate(
                    _cmd(
                        shared["version"],
                        action=act,
                        body="Thống nhất hỗ trợ tài liệu mẫu và phân bổ lịch rà soát chéo.",
                    )
                ),
                DATASET,
            )
        for owner_key, msg in (
            ("nam", "Cập nhật thêm 3 hồ sơ khách hàng mẫu kèm ảnh đối chiếu."),
            ("care.manager", "Bổ sung quyền xem thư mục mẫu đối chiếu cho Nam."),
        ):
            ck.followup(
                self.contexts["care.manager"],
                self.csrf,
                UUID(str(shared["id"])),
                FollowupCreate.model_validate(
                    _cmd(
                        shared["version"],
                        owner_id=self.users[owner_key].id,
                        body=msg,
                        due_at=now + timedelta(days=3),
                    )
                ),
                DATASET,
            )
            shared = ck.detail(self.users["care.manager"], UUID(str(shared["id"])), 1)
        self.add_measurement(
            plans["nam"],
            "nam",
            "SUM",
            "CARE-NAM-M0",
            occurred_at=now - timedelta(days=8),
            value="3",
        )
        self.add_measurement(
            plans["nam"],
            "nam",
            "LAST",
            "CARE-NAM-LAST",
            occurred_at=now - timedelta(days=2),
            value="65",
        )
        self.add_feedback_pair(cycle_id, part_map["nam"], "nam", due_at=now + timedelta(days=14))

        # 6. Sales: Hà & Linh
        for person, val, last_val in (("ha", "8", "80"), ("linh", "6", "68")):
            self.add_work(
                plans[person],
                person,
                f"SALES-{person.upper()}-01",
                "Hoàn tất hồ sơ khách hàng doanh nghiệp",
                "SUM",
                now + timedelta(days=6),
                [("start", "emp", "Đang triển khai kiểm tra hợp đồng.")],
            )
            self.add_measurement(
                plans[person],
                person,
                "SUM",
                f"SALES-{person.upper()}-M0",
                occurred_at=now - timedelta(days=5),
                value=val,
            )
            self.add_measurement(
                plans[person],
                person,
                "LAST",
                f"SALES-{person.upper()}-LAST",
                occurred_at=now - timedelta(days=2),
                value=last_val,
            )
            self.add_feedback_pair(
                cycle_id, part_map[person], person, due_at=now + timedelta(days=14)
            )

    def build_draft_q1(self) -> None:
        now = datetime.now(UTC)
        q1_start = (now + timedelta(days=60)).date()
        q1_end = (now + timedelta(days=150)).date()
        _, _, part_map = self.create_continuous_cycle(
            "[Q1-2027] Chuẩn bị kế hoạch Quý 1 (Bản nháp)",
            q1_start,
            q1_end,
            now + timedelta(days=58),
            now + timedelta(days=152),
            now + timedelta(days=156),
            now + timedelta(days=160),
            ["an", "binh", "chi"],
        )
        # An: approved + acknowledged; Binh: submitted; Chi: no plan yet
        self.create_standard_plan(part_map["an"], "an", submit=True, approve=True, acknowledge=True)
        self.create_standard_plan(
            part_map["binh"], "binh", submit=True, approve=False, acknowledge=False
        )

    def build_collaboration(self) -> None:
        collab = CollaborationService(self.session)
        collab.publish(
            self.contexts["hr"],
            self.csrf,
            PostInput.model_validate(
                {
                    "id": str(uuid4()),
                    "title": "Khởi động chu kỳ Quý 4 · Minh bạch nguồn đo và hỗ trợ kịp thời",
                    "body": (
                        "Chào cả nhà, chu kỳ Quý 4 đang bước vào giai đoạn cao điểm. "
                        "Các bạn nhớ cập nhật bằng chứng công việc và gửi số đo KPI kèm "
                        "nguồn đối chiếu để quản lý xác minh sớm. Nếu có điểm nghẽn, hãy "
                        "gắn trạng thái Vướng mắc hoặc hỏi Cố vấn AI để chuẩn bị Check-in."
                    ),
                    "department_id": None,
                    "mentions": [
                        str(self.users["manager"].id),
                        str(self.users["care.manager"].id),
                    ],
                }
            ),
            DATASET,
        )
        collab.publish(
            self.contexts["manager"],
            self.csrf,
            PostInput.model_validate(
                {
                    "id": str(uuid4()),
                    "title": "Nhóm Kỹ thuật: Lịch rà soát tiến độ và gỡ vướng tuần này",
                    "body": (
                        "Nhóm Kỹ thuật rà soát các đầu việc còn mở trước chiều thứ 6. "
                        "Bạn nào cần gia hạn hoặc hỗ trợ quyền hạ tầng hãy gửi đề nghị "
                        "trực tiếp trên thẻ công việc."
                    ),
                    "department_id": str(self.departments["TECH"]),
                    "mentions": [str(self.users["an"].id), str(self.users["binh"].id)],
                }
            ),
            DATASET,
        )
        collab.send(
            self.contexts["manager"],
            self.csrf,
            self.users["binh"].id,
            ContentInput.model_validate(
                {
                    "id": str(uuid4()),
                    "body": (
                        "Bình ơi, chị thấy em báo vướng quyền log hạ tầng. Em chuẩn bị "
                        "trước thông tin cần cấp để chiều nay check-in xử lý luôn nhé."
                    ),
                }
            ),
            DATASET,
        )

    def build_digital_intelligence(self) -> None:
        base_settings = get_settings()
        intel_settings = base_settings.model_copy(
            update={"demo_mode": True, "ai_mode": "demo_mock"}
        )
        service = IntelligenceService(self.session, intel_settings)
        try:
            service.reindex_rag(
                context=self.contexts["hr"],
                body=RagReindexRequest(),
                csrf=self.csrf,
                request_id=DATASET,
            )
        except ApiError as error:
            if error.code != "embedding_provider_unavailable":
                raise
            fallback_settings = intel_settings.model_copy(update={"embedding_mode": "test_hash"})
            service = IntelligenceService(self.session, fallback_settings)
            service.reindex_rag(
                context=self.contexts["hr"],
                body=RagReindexRequest(),
                csrf=self.csrf,
                request_id=DATASET,
            )
        service.get_risk_overview(
            context=self.contexts["hr"],
            cycle_id=None,
            request_id=DATASET,
        )

    def build(self) -> None:
        self.foundation()
        self.build_closed_q3()
        self.build_active_q4()
        self.build_draft_q1()
        self.build_collaboration()
        self.build_digital_intelligence()
        with self.session.begin():
            session_ids = [context.session.id for context in self.contexts.values()]
            if session_ids:
                self.session.execute(
                    update(AuthSession)
                    .where(AuthSession.id.in_(session_ids))
                    .values(revoked_at=datetime.now(UTC))
                )
            AuditWriter().record(
                self.session,
                self.users["admin"].id,
                MARKER,
                "demo_dataset",
                DATASET,
                DATASET,
                {},
            )


SHOWCASE_ADVISORY_LOCK = 730099


def reset_showcase_tables(session: Session) -> None:
    tables = [
        table.name
        for table in reversed(Base.metadata.sorted_tables)
        if table.name not in {"alembic_version", "system_config"}
    ]
    if tables:
        joined = ", ".join(f'"{name}"' for name in tables)
        session.execute(text("SET LOCAL lock_timeout = '3s'"))
        session.execute(text(f"TRUNCATE TABLE {joined} RESTART IDENTITY CASCADE"))


def _reset_with_retry(engine: Engine) -> None:
    for attempt in range(5):
        try:
            with (
                Session(bind=engine, expire_on_commit=False, autoflush=False) as s,
                s.begin(),
            ):
                reset_showcase_tables(s)
            return
        except DBAPIError:
            if attempt == 4:
                raise
            time.sleep(0.5 * (attempt + 1))


def seed_showcase(engine: Engine, password: str, *, reset: bool = False) -> bool:
    with engine.connect() as lock_conn:
        lock_conn.execute(select(func.pg_advisory_lock(SHOWCASE_ADVISORY_LOCK)))
        lock_conn.commit()
        try:
            if reset:
                _reset_with_retry(engine)
            with Session(bind=engine, expire_on_commit=False, autoflush=False) as session:
                with session.begin():
                    OrganizationRepository(session).lock_guard()
                    if not reset:
                        if session.scalar(
                            select(AuditLog.id).where(
                                AuditLog.action == MARKER,
                                AuditLog.entity_id == DATASET,
                            )
                        ):
                            return False
                        if session.scalar(select(User.id).limit(1)):
                            raise ShowcaseConflict(
                                "Existing data detected; pass --reset in development to replace."
                            )
                try:
                    ShowcaseBuilder(session, PasswordService().hash(password)).build()
                except Exception:
                    session.rollback()
                    _reset_with_retry(engine)
                    raise
            return True
        finally:
            lock_conn.rollback()
            lock_conn.execute(select(func.pg_advisory_unlock(SHOWCASE_ADVISORY_LOCK)))
            lock_conn.commit()


def ensure_showcase_on_empty_dev_db(engine: Engine, password: str) -> bool:
    """Auto-seeds only when the database has zero users and no showcase marker."""
    with engine.connect() as conn:
        has_user = conn.execute(select(User.id).limit(1)).scalar_one_or_none()
        if has_user is not None:
            return False
    return seed_showcase(engine, password, reset=False)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed unified InsightHR Showcase dataset.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Wipe existing dev data and rebuild the full Showcase dataset cleanly.",
    )
    args = parser.parse_args(argv)
    try:
        settings = get_settings()
        if settings.app_env == "production":
            raise ShowcaseConflict("Showcase dataset is never allowed in production.")
        engine = get_engine(settings)
        try:
            created = seed_showcase(engine, settings.demo_password, reset=args.reset)
        finally:
            engine.dispose()
    except ShowcaseConflict as error:
        print(str(error), file=sys.stderr)
        return 1
    except (SQLAlchemyError, ApiError, ValueError) as error:
        detail = f"{error.code}: {error.message}" if isinstance(error, ApiError) else str(error)
        print(f"Showcase seed failed: {detail}", file=sys.stderr)
        return 1
    if not created:
        print("Showcase dataset already active. Pass --reset to rebuild cleanly.")
        return 0
    print(f"Showcase dataset '{DATASET}' created successfully.")
    print(f"Shared password: {settings.demo_password}")
    for key, label, role, _, _ in ACCOUNTS:
        print(f"{role.value:8} {key}.demo@example.com  ({label})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
