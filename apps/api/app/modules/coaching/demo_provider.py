"""Deterministic, source-cited demo provider for contextual AI coaching.

Used only in non-production environments when AI_MODE resolves to `demo_mock`.
Strictly cites only aliases present in `payload["context"]["sources"]`.
"""

from __future__ import annotations

from typing import Any

from app.modules.coaching.provider import CoachingProvider, CoachingResult
from app.modules.coaching.schemas import CoachingOutput, Observation, Suggestion


class DemoCoachingProvider:
    """Generates Vietnamese coaching grounded in actual context sources and citations."""

    def generate(self, payload: dict[str, Any]) -> CoachingResult:
        audience = str(payload.get("audience", "EMPLOYEE_PRIVATE"))
        question = str(payload.get("question", "")).strip()
        context = payload.get("context", {})
        sources: list[dict[str, Any]] = list(context.get("sources", []))

        observations: list[Observation] = []
        hypotheses: list[str] = []
        questions: list[str] = []
        suggestions: list[Suggestion] = []

        blocked_sources = [
            s for s in sources if s.get("kind") == "work" and s.get("data", {}).get("blocked")
        ]
        work_sources = [s for s in sources if s.get("kind") == "work"]
        goal_sources = [s for s in sources if s.get("kind") == "goal"]
        measurement_sources = [s for s in sources if s.get("kind") == "measurement"]
        checkin_sources = [s for s in sources if s.get("kind") == "checkin"]
        coordination_sources = [s for s in sources if s.get("kind") == "coordination"]

        if blocked_sources:
            s = blocked_sources[0]
            title = s["data"].get("title", s["alias"])
            blocker = s.get("data", {}).get("blocker") or "đang có vướng mắc chưa tháo gỡ"
            observations.append(
                Observation(
                    text=f"Công việc '{title}' đang bị vướng: {blocker}.",
                    source_ids=[s["alias"]],
                )
            )
            suggestions.append(
                Suggestion(
                    kind="CREATE_WORK",
                    text=(
                        "Tách một đầu việc phối hợp ngắn hạn với hạn xử lý rõ "
                        "để tháo gỡ điểm nghẽn hiện tại."
                    ),
                )
            )
            suggestions.append(
                Suggestion(
                    kind="PREPARE_CHECKIN",
                    text=(
                        "Đưa vướng mắc này vào phần chuẩn bị Check-in "
                        "để thống nhất phương án hỗ trợ với quản lý."
                    ),
                )
            )

        for s in goal_sources[:2]:
            d = s.get("data", {})
            actual = d.get("actual")
            target = d.get("target", "?")
            unit = d.get("unit", "")
            status_text = (
                f"đã xác minh {actual}/{target} {unit}"
                if actual is not None
                else f"chưa có số liệu xác minh (mục tiêu {target} {unit})"
            )
            gname = d.get("name", s["alias"])
            method = d.get("method", "")
            observations.append(
                Observation(
                    text=f"Mục tiêu '{gname}' ({method}): {status_text}.",
                    source_ids=[s["alias"]],
                )
            )

        pending_measurements = [
            s
            for s in measurement_sources
            if s.get("data", {}).get("status") in {"DRAFT", "SUBMITTED", "RETURNED"}
        ]
        if pending_measurements:
            s = pending_measurements[0]
            mstatus = s["data"].get("status")
            observations.append(
                Observation(
                    text=(
                        f"Nguồn đo {s['alias']} đang ở trạng thái {mstatus}, "
                        "chưa được cộng vào tổng KPI xác minh."
                    ),
                    source_ids=[s["alias"]],
                )
            )
            suggestions.append(
                Suggestion(
                    kind="DISCUSS",
                    text=(
                        "Kiểm tra lại bằng chứng nguồn đo đang chờ "
                        "và trao đổi để quản lý sớm xác minh."
                    ),
                )
            )

        if coordination_sources:
            s = coordination_sources[0]
            counts = s.get("data", {}).get("counts", {})
            waiting = counts.get("waiting_measurements", 0)
            blocked = counts.get("blocked", 0)
            open_sup = counts.get("open_support_actions", 0)
            observations.append(
                Observation(
                    text=(
                        f"Tổng hợp điều phối trong kỳ: {waiting} số đo chờ xác minh, "
                        f"{blocked} việc đang vướng và {open_sup} hỗ trợ đang mở."
                    ),
                    source_ids=[s["alias"]],
                )
            )

        if not observations and sources:
            first = sources[0]
            kind = first.get("kind", "source")
            observations.append(
                Observation(
                    text=f"Dữ liệu ngữ cảnh đã ghi nhận nguồn {first['alias']} ({kind}).",
                    source_ids=[first["alias"]],
                )
            )

        if not suggestions:
            if audience == "HR_COORDINATION_PRIVATE":
                suggestions.append(
                    Suggestion(
                        kind="DISCUSS",
                        text=(
                            "Nhắc quản lý trực tiếp rà soát các số đo chờ xác minh "
                            "và việc quá hạn trước mốc khóa kỳ."
                        ),
                    )
                )
            else:
                suggestions.append(
                    Suggestion(
                        kind="PREPARE_CHECKIN",
                        text=(
                            "Tóm tắt các đầu việc ưu tiên và nguồn bằng chứng cần hoàn tất "
                            "cho buổi Check-in gần nhất."
                        ),
                    )
                )
                if work_sources or checkin_sources:
                    suggestions.append(
                        Suggestion(
                            kind="CREATE_WORK",
                            text=(
                                "Bổ sung đầu việc cụ thể gắn đúng mã nguồn KPI "
                                "để dễ nghiệm thu và đo lường."
                            ),
                        )
                    )

        hypotheses.append(
            "Giả thuyết (chưa xác minh): nếu các bản khai đang chờ được đối chiếu đủ bằng chứng, "
            "tiến độ KPI xác minh sẽ phản ánh sát thực tế hơn."
        )
        questions.append(
            "Rào cản lớn nhất cần người phối hợp hỗ trợ ngay trong 48 giờ tới là gì?"
        )
        if work_sources:
            questions.append(
                "Bằng chứng đầu ra nào cần chuẩn bị trước khi nộp nghiệm thu cho công việc ưu tiên?"
            )

        if audience == "HR_COORDINATION_PRIVATE":
            answer = (
                "Dựa trên số liệu điều phối hiện có, HR nên ưu tiên đôn đốc đúng khâu đang giữ "
                "bước (xác minh số đo và xử lý việc bị vướng) mà không can thiệp chấm điểm."
            )
        elif blocked_sources:
            answer = (
                "Trọng tâm hiện tại là tháo gỡ công việc đang vướng và hoàn tất bằng chứng "
                f"({len(work_sources)} việc, {len(goal_sources)} mục tiêu trong ngữ cảnh)."
            )
        else:
            short_q = question[:90] + ("…" if len(question) > 90 else "")
            answer = (
                f"Về vấn đề '{short_q}': ngữ cảnh hiện có {len(goal_sources)} mục tiêu KPI, "
                f"{len(work_sources)} công việc và {len(measurement_sources)} bản ghi số đo. "
                "Hãy bám sát tiêu chuẩn nghiệm thu của từng nguồn để cập nhật số liệu xác minh."
            )

        return CoachingResult(
            output=CoachingOutput(
                answer=answer[:1150],
                observations=observations[:5],
                hypotheses=hypotheses[:3],
                clarifying_questions=questions[:3],
                suggestions=suggestions[:4],
                limitations=[
                    "Chế độ mô phỏng Demo (không gọi Gemini API ngoài); "
                    "chỉ dựa trên nguồn được phép xem tại thời điểm hỏi.",
                    "Lời khuyên chỉ hỗ trợ chuẩn bị công việc, "
                    "không thay thế quyết định nghiệm thu hay điểm số.",
                ],
            ),
            model="insighthr-demo-grounded-v1",
        )


class DynamicCoachingProvider:
    """Selects CoachingGeminiProvider or DemoCoachingProvider per runtime settings."""

    def __init__(
        self, gemini_provider: CoachingProvider, demo_provider: CoachingProvider, settings: Any
    ) -> None:
        self.gemini_provider = gemini_provider
        self.demo_provider = demo_provider
        self.settings = settings

    def generate(self, payload: dict[str, Any]) -> CoachingResult:
        if self.settings.effective_ai_mode == "demo_mock":
            return self.demo_provider.generate(payload)
        return self.gemini_provider.generate(payload)
