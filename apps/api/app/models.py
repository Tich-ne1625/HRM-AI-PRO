"""Import every mapped model to populate the shared Alembic metadata."""

from app.modules.ai.models import AIAnalysis, AnalysisStatus
from app.modules.audit.models import AuditLog
from app.modules.auth.limiter import LoginLimit
from app.modules.auth.models import AuthSession
from app.modules.coaching.models import (
    CoachingContext,
    CoachingHandoff,
    CoachingThread,
    CoachingTurn,
    CoachingUsageBucket,
)
from app.modules.collaboration.models import ChatMessage, InternalPost, PostComment
from app.modules.employees.handover_models import ManagerHandover
from app.modules.employees.models import Employee, EmploymentStatus
from app.modules.feedback.models import AssignmentStatus, Feedback, FeedbackAssignment, Relationship
from app.modules.ingestion.models import IngestionEvent
from app.modules.intelligence.models import KnowledgeChunk, KpiRiskPrediction
from app.modules.kpis.models import EmployeeKPI, KPIDefinition, KPIDirection
from app.modules.notifications.models import Notification
from app.modules.organization.models import Department, Position
from app.modules.performance.models import PerformanceReview, PerformanceReviewRevision
from app.modules.progress.models import (
    Checkin,
    CheckinAction,
    CheckinPreparation,
    CheckinPublication,
    Measurement,
    MeasurementRevision,
    MetricRule,
    ProgressEvent,
    ProgressSnapshot,
)
from app.modules.review_cycles.models import CycleParticipant, CycleStatus, ReviewCycle
from app.modules.review_settlement.models import (
    ReconciliationCase,
    ReconciliationScope,
    SettlementCommand,
    SettlementDiscussion,
    SettlementDisposition,
    SettlementPublication,
    SettlementReview,
    SettlementSource,
)
from app.modules.settings.models import SystemConfig
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import (
    EvidenceSubmission,
    GoalAmendment,
    PlanRevision,
    WorkDeadlineRequest,
    WorkEvent,
    WorkGoal,
    WorkItem,
    WorkPlan,
)

__all__ = [
    "AIAnalysis",
    "AnalysisStatus",
    "AssignmentStatus",
    "AuditLog",
    "AuthSession",
    "ChatMessage",
    "Checkin",
    "CheckinAction",
    "CheckinPreparation",
    "CheckinPublication",
    "CoachingContext",
    "CoachingHandoff",
    "CoachingThread",
    "CoachingTurn",
    "CoachingUsageBucket",
    "CycleParticipant",
    "CycleStatus",
    "Department",
    "Employee",
    "EmployeeKPI",
    "EmploymentStatus",
    "EvidenceSubmission",
    "Feedback",
    "FeedbackAssignment",
    "GoalAmendment",
    "IngestionEvent",
    "InternalPost",
    "KPIDefinition",
    "KPIDirection",
    "KnowledgeChunk",
    "KpiRiskPrediction",
    "LoginLimit",
    "ManagerHandover",
    "Measurement",
    "MeasurementRevision",
    "MetricRule",
    "Notification",
    "PerformanceReview",
    "PerformanceReviewRevision",
    "PlanRevision",
    "Position",
    "PostComment",
    "ProgressEvent",
    "ProgressSnapshot",
    "ReconciliationCase",
    "ReconciliationScope",
    "Relationship",
    "ReviewCycle",
    "SettlementCommand",
    "SettlementDiscussion",
    "SettlementDisposition",
    "SettlementPublication",
    "SettlementReview",
    "SettlementSource",
    "SystemConfig",
    "User",
    "UserRole",
    "WorkDeadlineRequest",
    "WorkEvent",
    "WorkGoal",
    "WorkItem",
    "WorkPlan",
]
