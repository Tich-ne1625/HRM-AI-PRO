"""Deterministic, evidence-grounded demo provider for AI performance advisory.

Used only in non-production environments when AI_MODE resolves to `demo_mock`.
Never invents scores, identities, or facts outside the sanitized JSON payload.
"""

from __future__ import annotations

from typing import Any

from app.modules.ai.provider import Provider, ProviderResult
from app.modules.ai.schemas import AnalysisOutput


class DemoAdvisoryProvider:
    """Builds structured Vietnamese advisory grounded strictly in the input payload."""

    def generate(self, payload: dict[str, Any]) -> ProviderResult:
        scores = payload.get("scores", {})
        kpis = payload.get("kpis", [])
        feedback = payload.get("feedback", {})
        audience = str(payload.get("audience", "PUBLIC"))

        final_score = scores.get("final_score", "—")
        kpi_score = scores.get("kpi_score", "—")
        feedback_score = scores.get("feedback_score", "—")

        strengths: list[str] = []
        improvements: list[str] = []
        themes: list[str] = []
        actions: list[str] = []
        caveats: list[str] = [
            "Chế độ mô phỏng Demo (không gọi Gemini API ngoài); "
            "nội dung chỉ mang tính tham khảo và không thay đổi điểm số.",
        ]

        scored_kpis: list[tuple[str, float, str, str, str]] = []
        for item in kpis:
            ref = str(item.get("reference", "KPI"))
            target = str(item.get("target", "0"))
            actual = str(item.get("actual", "0"))
            weight = str(item.get("weight", "0"))
            direction = str(item.get("direction", "HIGHER_IS_BETTER"))
            try:
                t_val = float(target)
                a_val = float(actual)
                ratio = (
                    (t_val / a_val if a_val > 0 else 1.0)
                    if direction == "LOWER_IS_BETTER"
                    else (a_val / t_val if t_val > 0 else 0.0)
                )
            except ValueError:
                ratio = 0.0
            scored_kpis.append((ref, ratio, actual, target, weight))

        scored_kpis.sort(key=lambda row: row[1], reverse=True)
        for ref, ratio, actual, target, weight in scored_kpis:
            pct = round(ratio * 100, 1)
            if ratio >= 0.9:
                strengths.append(
                    f"{ref} (trọng số {weight}%) đạt mức tốt: "
                    f"thực tế {actual} so với mục tiêu {target} (~{pct}%)."
                )
            elif ratio > 0:
                improvements.append(
                    f"{ref} (trọng số {weight}%) mới đạt {actual}/{target} (~{pct}%), "
                    "cần tập trung cải thiện trong kỳ tiếp theo."
                )

        if not strengths and scored_kpis:
            top = scored_kpis[0]
            strengths.append(
                f"{top[0]} là hạng mục có mức hoàn thành cao nhất "
                f"trong nhóm KPI hiện tại ({top[2]}/{top[3]})."
            )
        if not improvements:
            improvements.append(
                "Duy trì tính ổn định và rà soát sớm các rủi ro chất lượng "
                "để nâng biên độ hoàn thành."
            )

        fb_count = int(feedback.get("count", 0) or 0)
        fb_mean = feedback.get("mean")
        if fb_count > 0 and fb_mean is not None:
            themes.append(
                f"Tổng hợp từ {fb_count} phiếu phản hồi hợp lệ đạt trung bình {fb_mean}/5."
            )
        for group in feedback.get("groups", []):
            rel = group.get("relationship", "")
            if group.get("suppressed"):
                themes.append(
                    f"Nhóm {rel} có dưới 3 người gửi nên thống kê chi tiết "
                    "được ẩn để bảo mật danh tính."
                )
            elif group.get("mean") is not None:
                themes.append(
                    f"Nhóm {rel} ({group.get('count', 0)} phiếu) "
                    f"ghi nhận mức trung bình {group['mean']}/5."
                )

        if audience == "HR_PRIVATE":
            comments = payload.get("comments", [])
            themes.append(
                f"Phạm vi Nội bộ HR đã tổng hợp {len(comments)} nhận xét "
                "được che thông tin định danh."
            )
            if payload.get("comments_sampled"):
                caveats.append(
                    "Danh sách nhận xét đã được chọn mẫu/rút gọn theo giới hạn ngữ cảnh."
                )
        else:
            caveats.append(
                "Phạm vi Tư vấn chung không sử dụng nội dung nhận xét gốc "
                "nhằm bảo vệ quyền riêng tư."
            )

        actions.append(
            "Tổ chức buổi trao đổi 1-1 dựa trên KPI có tỷ trọng cao và mức chênh lệch lớn nhất."
        )
        if improvements:
            actions.append(
                "Thiết lập các mốc kiểm tra tiến độ ngắn hạn kèm nguồn đối chiếu rõ ràng "
                "ngay từ đầu kỳ tới."
            )

        summary = (
            f"Điểm tổng hợp của EMPLOYEE là {final_score} "
            f"(KPI: {kpi_score}, Phản hồi 360: {feedback_score}). "
            f"Kết quả phản ánh {len(kpis)} KPI được phân bổ và {fb_count} phản hồi đã gửi."
        )

        return ProviderResult(
            output=AnalysisOutput(
                summary=summary,
                strengths=strengths[:5],
                improvement_areas=improvements[:5],
                feedback_themes=themes[:5],
                recommended_actions=actions[:5],
                caveats=caveats[:5],
            ),
            model="insighthr-demo-grounded-v1",
        )


class DynamicAdvisoryProvider:
    """Selects GeminiProvider or DemoAdvisoryProvider per runtime settings."""

    def __init__(self, gemini_provider: Provider, demo_provider: Provider, settings: Any) -> None:
        self.gemini_provider = gemini_provider
        self.demo_provider = demo_provider
        self.settings = settings

    def generate(self, payload: dict[str, Any]) -> ProviderResult:
        if self.settings.effective_ai_mode == "demo_mock":
            return self.demo_provider.generate(payload)
        return self.gemini_provider.generate(payload)
