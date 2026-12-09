from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import EmailStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db_session
from app.core.policies import AuthContext, require_roles
from app.modules.auth.router import require_csrf, require_same_origin
from app.modules.employees.handover_schemas import HandoverConfirm, HandoverPreview
from app.modules.employees.handovers import HandoverService
from app.modules.employees.models import Employee, EmploymentStatus
from app.modules.employees.schemas import (
    AccountMatches,
    EmployeeCreate,
    EmployeeUpdate,
    EmployeeView,
)
from app.modules.employees.service import EmployeeService
from app.modules.organization.schemas import Page
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/api/v1/employees", tags=["employees"])
HR = Annotated[AuthContext, Depends(require_roles(UserRole.HR))]
Reader = Annotated[
    AuthContext, Depends(require_roles(UserRole.HR, UserRole.MANAGER, UserRole.EMPLOYEE))
]
Database = Annotated[Session, Depends(get_db_session)]


@router.get("", response_model=Page[EmployeeView])
def employees(
    context: Reader,
    session: Database,
    response: Response,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    sort: Literal[
        "employee_code", "display_name", "created_at", "employment_status"
    ] = "employee_code",
    department_id: UUID | None = None,
    position_id: UUID | None = None,
    employment_status: EmploymentStatus | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[EmployeeView]:
    response.headers["Cache-Control"] = "no-store"
    return EmployeeService(session).list(
        context.user,
        page=page,
        page_size=page_size,
        sort=sort,
        department_id=department_id,
        position_id=position_id,
        employment_status=employment_status,
        q=q,
    )


@router.get("/linkable-users", response_model=AccountMatches)
def linkable_users(
    context: HR,
    session: Database,
    response: Response,
    email: Annotated[EmailStr, Query(max_length=254)],
) -> AccountMatches:
    response.headers["Cache-Control"] = "no-store"
    return EmployeeService(session).lookup(str(email))


@router.get("/{employee_id}", response_model=EmployeeView)
def employee_detail(
    employee_id: UUID, context: Reader, session: Database, response: Response
) -> EmployeeView:
    response.headers["Cache-Control"] = "no-store"
    return EmployeeService(session).detail(employee_id, context.user)


@router.post(
    "", response_model=EmployeeView, status_code=201, dependencies=[Depends(require_same_origin)]
)
def create_employee(
    body: EmployeeCreate, context: HR, session: Database, request: Request, response: Response
) -> EmployeeView:
    result = EmployeeService(session).write(
        body,
        context,
        csrf=lambda row: require_csrf(request, row),
        request_id=request.state.request_id,
    )
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{employee_id}/manager-handover-options")
def handover_options(
    employee_id: UUID,
    context: HR,
    session: Database,
    response: Response,
    page: Annotated[int, Query(ge=1)] = 1,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    with session.begin():
        current = session.get(Employee, employee_id)
        if current is None:
            from app.core.errors import ApiError

            raise ApiError(404, "employee_not_found", "Employee not found")
        descendants = select(Employee.id).where(Employee.id == employee_id).cte(recursive=True)
        descendants = descendants.union_all(
            select(Employee.id).join(descendants, Employee.manager_id == descendants.c.id)
        )
        query = (
            select(Employee)
            .join(User, Employee.user_id == User.id)
            .where(
                Employee.employment_status == "ACTIVE",
                User.is_active,
                User.role == UserRole.MANAGER,
                Employee.id.not_in(select(descendants.c.id)),
                Employee.id != current.manager_id,
            )
        )
        if q:
            query = query.where(
                Employee.display_name.icontains(q, autoescape=True)
                | Employee.employee_code.icontains(q, autoescape=True)
            )
        total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = session.scalars(
            query.order_by(Employee.employee_code, Employee.id).offset((page - 1) * 20).limit(20)
        )
        return {
            "items": [
                {"id": row.id, "display_name": row.display_name, "employee_code": row.employee_code}
                for row in rows
            ],
            "page": page,
            "page_size": 20,
            "total": total,
        }


@router.post(
    "/{employee_id}/manager-handovers/preview", dependencies=[Depends(require_same_origin)]
)
def preview_handover(
    employee_id: UUID,
    body: HandoverPreview,
    context: HR,
    session: Database,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return HandoverService(session).preview(
        employee_id, body, context, lambda row: require_csrf(request, row)
    )


@router.post("/{employee_id}/manager-handovers", dependencies=[Depends(require_same_origin)])
def confirm_handover(
    employee_id: UUID,
    body: HandoverConfirm,
    context: HR,
    session: Database,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return HandoverService(session).confirm(
        employee_id, body, context, lambda row: require_csrf(request, row), request.state.request_id
    )


@router.get("/{employee_id}/manager-handovers")
def handover_history(
    employee_id: UUID,
    context: Reader,
    session: Database,
    response: Response,
    page: Annotated[int, Query(ge=1)] = 1,
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return HandoverService(session).history(employee_id, context.user, page)


@router.get("/manager-handovers/{handover_id}")
def handover_receipt(
    handover_id: UUID, context: Reader, session: Database, response: Response
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return HandoverService(session).detail(handover_id, context.user)


@router.patch(
    "/{employee_id}", response_model=EmployeeView, dependencies=[Depends(require_same_origin)]
)
def update_employee(
    employee_id: UUID,
    body: EmployeeUpdate,
    context: HR,
    session: Database,
    request: Request,
    response: Response,
) -> EmployeeView:
    result = EmployeeService(session).write(
        body,
        context,
        employee_id=employee_id,
        csrf=lambda row: require_csrf(request, row),
        request_id=request.state.request_id,
    )
    response.headers["Cache-Control"] = "no-store"
    return result
