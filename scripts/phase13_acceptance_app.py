"""Fake provider only for the isolated Phase 13 acceptance stack, never production."""

from typing import Any

from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.main import create_app
from app.modules.coaching.provider import CoachingResult
from app.modules.coaching.schemas import CoachingOutput

settings = get_settings()
if (
    settings.app_env != "test"
    or make_url(settings.database_url.get_secret_value()).database != "coaching_demo_test"
):
    raise RuntimeError("Offline acceptance requires the isolated coaching_demo_test database")


class OfflineProvider:
    def generate(self, payload: dict[str, Any]) -> CoachingResult:
        # Deterministic contract fixture, explicitly labeled; not evidence of Gemini quality.
        source = payload["context"]["sources"][0]["id"]
        hr = payload["audience"] == "HR_COORDINATION_PRIVATE"
        return CoachingResult(
            CoachingOutput.model_validate(
                {
                    "answer": "[KIỂM THỬ OFFLINE] Rà soát khâu đang chờ để nhắc đúng người."
                    if hr
                    else (
                        "[KIỂM THỬ OFFLINE] Đối chiếu tiêu chuẩn nghiệm thu "
                        "và thống nhất hỗ trợ với quản lý."
                    ),
                    "observations": [
                        {
                            "text": "Nguồn được chọn chỉ phản ánh phạm vi dữ liệu lúc hỏi.",
                            "source_ids": [source],
                        }
                    ],
                    "hypotheses": [],
                    "clarifying_questions": ["Cần làm rõ vướng mắc nào trước buổi rà soát?"],
                    "suggestions": []
                    if hr
                    else [{"kind": "CREATE_WORK", "text": "Chuẩn bị checklist đối chiếu QA"}],
                    "limitations": [
                        "Đáp án fixture offline, không phải phản hồi Gemini thật.",
                        "Không dùng để chấm điểm hoặc kết luận nhân sự.",
                    ],
                }
            ),
            "offline-coaching-fixture",
        )


app = create_app(settings)
app.state.coaching_provider = OfflineProvider()
