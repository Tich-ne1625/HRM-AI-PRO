"""Atomic fictional office-process fixture; only an empty isolated _test database."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.cli.legacy.seed_demo import DemoConflict
from app.cli.legacy.seed_progress_demo import ProgressDemo
from app.core.config import get_settings
from app.core.database import Base, get_engine
from app.core.policies import AuthContext
from app.core.security import hash_opaque_token, new_opaque_token
from app.models import (
    AuditLog,
    AuthSession,
    CycleParticipant,
    Department,
    Employee,
    KPIDefinition,
    KPIDirection,
    Position,
    User,
    UserRole,
)
from app.modules.audit.service import AuditWriter
from app.modules.feedback.models import Relationship
from app.modules.feedback.schemas import AssignmentCreate
from app.modules.feedback.service import FeedbackService
from app.modules.organization.repository import OrganizationRepository
from app.modules.progress.checkins import CheckinService
from app.modules.progress.schemas import (
    CheckinCommand,
    CheckinCreate,
    FollowupCreate,
    PreparationDraft,
)
from app.modules.review_cycles.activation import CycleActivation
from app.modules.review_cycles.schemas import Enrollment
from app.modules.review_cycles.service import CycleService
from app.modules.work_management.schemas import PlanDraft, WorkAction, WorkCreate
from app.modules.work_management.service import WorkService

DATASET = "office-process-pilot-v1"
# Includes each department's manager; total 60 profiles, 52 eligible staff.
TEAMS = (
    ("CARE", "Chăm sóc khách hàng", 6, "yêu cầu", "Yêu cầu hỗ trợ đạt QA"),
    ("TECH", "Kỹ thuật", 12, "hạng mục", "Hạng mục tính năng đạt kiểm thử"),
    ("SALES", "Kinh doanh", 10, "hồ sơ", "Hồ sơ khách hàng đủ điều kiện"),
    ("PRODUCT", "Sản phẩm", 7, "đặc tả", "Đặc tả sản phẩm được thống nhất"),
    ("DESIGN", "Thiết kế", 6, "thiết kế", "Thiết kế được nghiệm thu"),
    ("MARKETING", "Marketing", 7, "nội dung", "Nội dung chiến dịch được duyệt"),
    ("FINANCE", "Tài chính - Kế toán", 6, "bộ chứng từ", "Bộ chứng từ đối chiếu đạt chuẩn"),
    ("OPS", "Vận hành", 6, "hồ sơ", "Hồ sơ vận hành hoàn tất kiểm tra"),
)


def staff_name(number: int) -> str:
    surnames = ("Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Vũ", "Đặng", "Bùi")
    middles = ("Minh", "Thanh", "Ngọc", "Quang", "Thu", "Gia", "Hải")
    names = (
        "Anh",
        "Bình",
        "Chi",
        "Dũng",
        "Hà",
        "Linh",
        "Nam",
        "Phương",
        "Trang",
        "Khánh",
        "Huy",
        "Vy",
    )
    return f"{surnames[number % 8]} {middles[(number // 8) % 7]} {names[(number * 5) % 12]}"


class PilotDemo(ProgressDemo):
    def foundation(self) -> None:
        super().foundation()
        self.staff: list[tuple[str, str, UUID]] = []
        self.team_definitions: dict[str, dict[str, UUID]] = {}
        with self.session.begin():
            hr = self.contexts["hr"].user
            lead = Position(code="PILOT-LEAD", title="Trưởng nhóm")
            self.session.add(lead)
            self.session.flush()
            for context in self.contexts.values():
                context.user.email = context.user.email.replace(".demo@", ".pilot@")
            number = 0
            for team, title, size, unit, output in TEAMS:
                key = team.lower()
                if team == "CARE":
                    employee = self.session.get(Employee, self.employee_id)
                    assert employee and employee.manager_id
                    manager = self.session.get(Employee, employee.manager_id)
                    assert manager
                    department = self.session.get(Department, employee.department_id)
                    assert department
                    position_id = employee.position_id
                    employee.employee_code, manager.employee_code = (
                        "PILOT-CARE01",
                        "PILOT-CARE-MANAGER",
                    )
                    department.code = "PILOT-CARE"
                    manager.position_id = lead.id
                    self.staff.append((team, "care01", employee.id))
                    definitions = dict(self.definitions)
                else:
                    department = Department(code=f"PILOT-{team}", name=title)
                    position = Position(code=f"PILOT-{team}", title=f"Chuyên viên {title.lower()}")
                    self.session.add_all([department, position])
                    self.session.flush()
                    position_id = position.id
                    manager = self.person(
                        f"{key}.manager",
                        UserRole.MANAGER,
                        staff_name(number),
                        department.id,
                        lead.id,
                    )
                    number += 1
                    definitions = {}
                for method in ("SUM", "RATIO", "LAST", "MILESTONE"):
                    definition = (
                        self.session.get(KPIDefinition, definitions[method])
                        if method in definitions
                        else KPIDefinition()
                    )
                    assert definition
                    definition.code = f"PILOT-{team}-{method}"
                    definition.name = {
                        "SUM": output,
                        "RATIO": "Tỷ lệ đầu ra xử lý đúng hạn",
                        "LAST": "Tiến độ đối soát danh mục lũy kế",
                        "MILESTONE": "Bàn giao quy trình có kiểm thử",
                    }[method]
                    definition.unit = unit if method == "SUM" else "%"
                    definition.direction = KPIDirection.HIGHER_IS_BETTER
                    definition.description = (
                        f"{title}: nguồn hư cấu, có đối chiếu; không phải điểm đánh giá sẵn."
                    )
                    self.session.add(definition)
                    self.session.flush()
                    definitions[method] = definition.id
                self.team_definitions[team] = definitions
                for index in range(2 if team == "CARE" else 1, size):
                    name = f"{key}{index:02}"
                    employee = self.person(
                        name,
                        UserRole.EMPLOYEE,
                        staff_name(number),
                        department.id,
                        position_id,
                        manager.id,
                    )
                    number += 1
                    self.staff.append((team, name, employee.id))
            self.actors = dict(self.contexts)
            assert len(self.staff) == 52 and len(self.actors) == 62
            assert hr.role == UserRole.HR

    def person(
        self,
        name: str,
        role: UserRole,
        display: str,
        department: UUID,
        position: UUID,
        manager: UUID | None = None,
    ) -> Employee:
        user = User(
            email=f"{name}.pilot@example.com",
            role=role,
            password_hash=self.contexts["hr"].user.password_hash,
            is_active=True,
        )
        self.session.add(user)
        self.session.flush()
        employee = Employee(
            employee_code="PILOT-" + name.replace(".", "-").upper(),
            display_name=display,
            user_id=user.id,
            department_id=department,
            position_id=position,
            manager_id=manager,
        )
        auth = AuthSession(
            user_id=user.id,
            family_id=uuid4(),
            token_hash=hash_opaque_token(new_opaque_token()),
            csrf_hash=hash_opaque_token(new_opaque_token()),
            expires_at=datetime.now(UTC) + timedelta(hours=2),
        )
        self.session.add_all([employee, auth])
        self.session.flush()
        self.contexts[name] = AuthContext(user, auth.family_id, auth)
        return employee

    def choose(self, team: str, name: str) -> None:
        self.contexts["care01"] = self.actors[name]
        self.contexts["care.manager"] = self.actors[f"{team.lower()}.manager"]
        self.definitions = self.team_definitions[team]
        self.team = team

    def plan(self, participant: UUID) -> dict[str, Any]:
        goals = []
        for method in ("SUM", "RATIO", "LAST", "MILESTONE"):
            goals.append(
                dict(
                    definition_id=self.definitions[method],
                    baseline="0",
                    target="20" if method == "SUM" else "95" if method == "RATIO" else "100",
                    weight="25",
                    method=method,
                    source={
                        "SUM": (
                            "Mỗi nguồn là một lô đầu ra không trùng; "
                            "không cộng lại báo cáo tuần/tháng."
                        ),
                        "RATIO": "Tử là số đầu ra đúng hạn; mẫu là tổng đầu ra của lô duy nhất.",
                        "LAST": (
                            "Ảnh chụp tiến độ đối soát lũy kế; "
                            "lấy bản mới nhất, không cộng các lần chụp."
                        ),
                        "MILESTONE": "Hai mốc đã thống nhất; mỗi mốc tính một lần.",
                    }[method],
                    acceptance=(
                        "Đầu ra có mã nguồn riêng, bằng chứng đối chiếu và quyết định của quản lý."
                    ),
                    numerator="Đầu ra đúng hạn" if method == "RATIO" else None,
                    denominator="Tổng đầu ra" if method == "RATIO" else None,
                    milestones=[
                        {"title": "Thống nhất checklist và kiểm tra thử", "weight": "30"},
                        {"title": "Bàn giao, đào tạo và nghiệm thu", "weight": "70"},
                    ]
                    if method == "MILESTONE"
                    else [],
                )
            )
        return WorkService(self.session).save_plan(
            self.contexts["care.manager"],
            self.csrf,
            participant,
            PlanDraft.model_validate(
                self.command(
                    objective=(
                        f"Thực hiện và theo dõi đầu ra {self.team}, "
                        "có nguồn kiểm tra và hỗ trợ định kỳ."
                    ),
                    goals=goals,
                )
            ),
            DATASET,
        )

    def work(self, plan: dict[str, Any], number: int, actions: list[str]) -> dict[str, Any]:
        service = WorkService(self.session)
        titles = (
            "Chuẩn bị đầu ra mới",
            "Đối chiếu đầu ra đang thực hiện",
            "Đầu ra chờ nghiệm thu",
            "Lô đầu ra đã nghiệm thu",
        )
        plan = service.detail(self.contexts["care.manager"].user, UUID(str(plan["id"])))
        row = service.create_work(
            self.contexts["care.manager"],
            self.csrf,
            UUID(str(plan["id"])),
            WorkCreate.model_validate(
                self.command(
                    plan["version"],
                    title=f"{self.team} — {titles[number - 1]}",
                    source_key=f"PILOT-{number:03}",
                    goal_id=next(goal["id"] for goal in plan["goals"] if goal["method"] == "SUM"),
                    acceptance=(
                        "Có đầu ra lưu trữ, mã hồ sơ duy nhất và bằng chứng kiểm tra chất lượng."
                    ),
                    due_at=datetime.now(UTC) + timedelta(days=3),
                )
            ),
            DATASET,
        )
        for action in actions:
            row = service.action(
                self.contexts["care.manager" if action == "accept" else "care01"],
                self.csrf,
                UUID(str(row["id"])),
                WorkAction.model_validate(
                    self.command(
                        row["version"],
                        action=action,
                        body="Có bằng chứng đối chiếu theo checklist; cần phối hợp nếu còn vướng.",
                    )
                ),
                DATASET,
            )
        return row

    def checkins(self, plan: dict[str, Any], *, representative: bool) -> None:
        service = CheckinService(self.session)
        now = datetime.now(UTC)
        meeting = service.create(
            self.contexts["care.manager"],
            self.csrf,
            UUID(str(plan["id"])),
            CheckinCreate.model_validate(
                self.command(
                    plan["version"],
                    title="Rà soát tiến độ và hỗ trợ",
                    scheduled_at=now + timedelta(days=2),
                    period_start=now.date(),
                    period_end=now.date(),
                )
            ),
            DATASET,
        )
        service.prepare(
            self.contexts["care01"],
            self.csrf,
            UUID(str(meeting["id"])),
            PreparationDraft.model_validate(
                self.command(
                    body="Ghi chú riêng: cần đối chiếu thêm bằng chứng, chưa chia sẻ.", shared=False
                )
            ),
            DATASET,
        )
        if not representative:
            return
        shared = service.create(
            self.contexts["care.manager"],
            self.csrf,
            UUID(str(plan["id"])),
            CheckinCreate.model_validate(
                self.command(
                    plan["version"],
                    title="Biên bản phối hợp kiểm tra chất lượng",
                    scheduled_at=now + timedelta(hours=2),
                    period_start=now.date(),
                    period_end=now.date(),
                )
            ),
            DATASET,
        )
        for action in ("open", "publish"):
            shared = service.command(
                self.contexts["care.manager"],
                self.csrf,
                UUID(str(shared["id"])),
                CheckinCommand.model_validate(
                    self.command(
                        shared["version"],
                        action=action,
                        body=(
                            "Nguồn chờ xác minh chưa tính KPI; quản lý hỗ trợ tài liệu, "
                            "nhân viên bổ sung bằng chứng."
                        ),
                    )
                ),
                DATASET,
            )
        for actor in ("care01", "care.manager"):
            service.followup(
                self.contexts["care.manager"],
                self.csrf,
                UUID(str(shared["id"])),
                FollowupCreate.model_validate(
                    self.command(
                        shared["version"],
                        owner_id=self.contexts[actor].user.id,
                        body="Bổ sung hoặc hỗ trợ đối chiếu hồ sơ theo biên bản.",
                        due_at=now + timedelta(days=2),
                    )
                ),
                DATASET,
            )
            shared = service.detail(self.contexts["care.manager"].user, UUID(str(shared["id"])), 1)

    def seed_staff(
        self, team: str, name: str, participant: UUID, plan: dict[str, Any], index: int
    ) -> None:
        self.choose(team, name)
        self.work(plan, 1, [])
        self.work(plan, 2, ["start", "block"] if index % 3 == 0 else ["start"])
        self.work(plan, 3, ["start", "submit"])
        accepted = self.work(plan, 4, ["start", "submit", "accept"])
        plan = WorkService(self.session).detail(
            self.contexts["care.manager"].user, UUID(str(plan["id"]))
        )
        goals = {g["method"]: g for g in plan["goals"]}
        self.measurement(plan, goals["SUM"], "PILOT-004", work=accepted, value="3")
        self.measurement(plan, goals["SUM"], "PILOT-PENDING", verify=False, value="2")
        self.measurement(plan, goals["RATIO"], "PILOT-TIMELINESS", numerator="8", denominator="10")
        self.measurement(plan, goals["LAST"], "PILOT-RECONCILIATION", value="50")
        self.measurement(plan, goals["MILESTONE"], "PILOT-CHECKLIST", milestone=0)
        self.checkins(plan, representative=name.endswith("01"))
        for relationship, actor in (("SELF", "care01"), ("MANAGER", "care.manager")):
            with self.session.begin():
                row = self.session.get(CycleParticipant, participant, populate_existing=True)
                assert row
                version = row.evidence_version
            FeedbackService(self.session).create(
                AssignmentCreate(
                    participant_id=participant,
                    reviewer_id=self.contexts[actor].user.id,
                    relationship=Relationship(relationship),
                    required=True,
                    expected_evidence_version=version,
                    due_at=datetime.now(UTC) + timedelta(days=7),
                ),
                self.contexts["hr"],
                csrf=self.csrf,
                request_id=DATASET,
            )

    def story(self) -> None:
        cycle_id, _ = self.cycle("[PILOT] Văn phòng 60 người — hiệu suất theo tiến trình")
        CycleService(self.session).enroll(
            cycle_id,
            Enrollment(
                expected_version=2,
                employee_ids=[
                    identifier for _, _, identifier in self.staff if identifier != self.employee_id
                ],
            ),
            self.contexts["hr"],
            csrf=self.csrf,
            request_id=DATASET,
        )
        with self.session.begin():
            participants = {
                p.employee_id: p.id for p in self.session.scalars(select(CycleParticipant))
            }
        plans = {}
        for team, name, employee in self.staff:
            self.choose(team, name)
            plan = self.plan(participants[employee])
            for action, actor in (
                ("submit", "care.manager"),
                ("approve", "care.manager"),
                ("acknowledge", "care01"),
            ):
                plan = self.advance_plan(plan, action, actor)
            plans[employee] = plan
        CycleActivation(self.session).activate(
            cycle_id, 3, self.contexts["hr"], csrf=self.csrf, request_id=DATASET
        )
        for index, (team, name, employee) in enumerate(self.staff):
            self.seed_staff(team, name, participants[employee], plans[employee], index)
        with self.session.begin():
            for context in self.actors.values():
                context.session.revoked_at = datetime.now(UTC)
            AuditWriter().record(
                self.session,
                self.contexts["hr"].user.id,
                "user.demo_seed_completed",
                "demo_dataset",
                DATASET,
                DATASET,
                {},
            )


def seed_pilot_demo(engine: Engine) -> bool:
    if not (engine.url.database or "").endswith("_test"):
        raise DemoConflict("Pilot requires an empty isolated _test database")
    with (
        engine.begin() as connection,
        Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as session,
    ):
        with session.begin():
            OrganizationRepository(session).lock_guard()
            if session.scalar(
                select(AuditLog.id).where(
                    AuditLog.action == "user.demo_seed_completed", AuditLog.entity_id == DATASET
                )
            ):
                return False
            for table in Base.metadata.sorted_tables:
                if table.name != "system_config" and session.scalar(
                    select(func.count()).select_from(table)
                ):
                    raise DemoConflict("Keep existing data unchanged; use an empty pilot database")
        builder = PilotDemo(session)
        builder.foundation()
        builder.story()
    return True


def main() -> int:
    settings = get_settings()
    if settings.app_env not in {"development", "test"}:
        print("Pilot fixture is development/test only", file=sys.stderr)
        return 1
    engine = get_engine(settings)
    try:
        print(
            "Pilot fixture created" if seed_pilot_demo(engine) else "Existing pilot kept unchanged"
        )
        return 0
    except DemoConflict:
        print("Use a separate empty _test database; existing data was kept.", file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
