"""Pure ML risk prediction and RAG embedding/synthesis engine.

Strictly free of SQLAlchemy and HTTP/FastAPI dependencies.
"""

from __future__ import annotations

import hashlib
import math
import re
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, cast

import numpy as np
from sklearn.linear_model import LogisticRegression  # type: ignore[import-untyped]
from sklearn.metrics import (  # type: ignore[import-untyped]
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split  # type: ignore[import-untyped]
from sklearn.pipeline import Pipeline  # type: ignore[import-untyped]
from sklearn.preprocessing import StandardScaler  # type: ignore[import-untyped]

EMBEDDING_DIM = 384
FASTEMBED_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_VERSION = "logreg-continuous-v1"

FEATURE_NAMES: tuple[str, ...] = (
    "progress_ratio",
    "time_elapsed_ratio",
    "pace_gap",
    "velocity_slope",
    "overdue_actions_count",
    "deadline_extension_count",
)

FEATURE_LABELS_VI: dict[str, str] = {
    "progress_ratio": "Tỷ lệ hoàn thành KPI",
    "time_elapsed_ratio": "Tỷ lệ thời gian chu kỳ đã trôi qua",
    "pace_gap": "Độ trễ tiến độ so với kế hoạch",
    "velocity_slope": "Tốc độ tăng trưởng tiến độ",
    "overdue_actions_count": "Số công việc/hành động quá hạn",
    "deadline_extension_count": "Số lần xin gia hạn thời hạn",
}

_FASTEMBED_LOCK = threading.Lock()
_FASTEMBED_MODEL: Any = None
_TOKEN_RE = re.compile(r"[0-9a-zA-ZÀ-ỹ_]+", re.UNICODE)


class EmbeddingProviderError(RuntimeError):
    """Raised when an external embedding provider cannot produce a 384-dim vector."""


@dataclass(frozen=True)
class PlanRiskInput:
    work_plan_id: str
    cycle_id: str
    employee_id: str
    employee_code: str
    employee_name: str
    department_name: str | None
    progress_ratio: float
    time_elapsed_ratio: float
    pace_gap: float
    velocity_slope: float
    overdue_actions_count: int
    deadline_extension_count: int
    snapshot_count: int = 0
    is_at_risk_label: int | None = None

    def feature_vector(self) -> list[float]:
        return [
            float(self.progress_ratio),
            float(self.time_elapsed_ratio),
            float(self.pace_gap),
            float(self.velocity_slope),
            float(self.overdue_actions_count),
            float(self.deadline_extension_count),
        ]


@dataclass(frozen=True)
class ScoredPlanRisk:
    risk_score: float
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    top_factors: list[dict[str, object]]
    top_reasons_vi: list[str]
    features: dict[str, float | int]


@dataclass(frozen=True)
class MlEvaluationMetrics:
    tp: int
    tn: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1_score: float
    accuracy: float
    model_version: str
    sample_count: int
    live_sample_count: int
    synthetic_sample_count: int


def compute_snapshot_progress_ratio(snapshot_data: dict[str, Any]) -> float:
    """Compute normalized [0.0, 1.5] completion ratio across goals in a ProgressSnapshot."""
    goals = snapshot_data.get("goals")
    if not isinstance(goals, list) or not goals:
        return 0.0
    ratios: list[float] = []
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        actual_raw = goal.get("actual")
        target_raw = goal.get("target")
        if actual_raw is None or target_raw is None:
            ratios.append(0.0)
            continue
        try:
            actual = float(actual_raw)
            target = float(target_raw)
        except (TypeError, ValueError):
            ratios.append(0.0)
            continue
        if target <= 0:
            ratios.append(1.0 if actual > 0 else 0.0)
        else:
            ratios.append(max(0.0, min(1.5, actual / target)))
    if not ratios:
        return 0.0
    return round(sum(ratios) / len(ratios), 4)


def compute_velocity_slope(points: Sequence[tuple[float, float]]) -> float:
    """Compute linear slope of progress_ratio per 30-day unit from (day_offset, ratio) points."""
    if len(points) < 2:
        return 0.0
    xs = np.array([p[0] for p in points], dtype=np.float64)
    ys = np.array([p[1] for p in points], dtype=np.float64)
    x_mean = float(np.mean(xs))
    dx = xs - x_mean
    denom = float(np.dot(dx, dx))
    if denom <= 1e-9:
        delta = float(ys[-1] - ys[0])
        return round(delta, 4)
    slope_per_day = float(np.dot(dx, ys - float(np.mean(ys))) / denom)
    return round(max(-2.0, min(2.0, slope_per_day * 30.0)), 4)


def derive_risk_label(sample: PlanRiskInput) -> int:
    if sample.is_at_risk_label is not None:
        return 1 if sample.is_at_risk_label else 0
    if sample.pace_gap >= 0.15:
        return 1
    if sample.overdue_actions_count >= 2:
        return 1
    if sample.deadline_extension_count >= 2 and sample.progress_ratio < 0.7:
        return 1
    if sample.time_elapsed_ratio >= 0.65 and sample.progress_ratio < 0.55:
        return 1
    return 0


def generate_synthetic_baseline(
    n_samples: int = 80, seed: int = 42
) -> tuple[np.ndarray, np.ndarray]:
    """Generate deterministic, realistic continuous-workflow samples with boundary noise."""
    rng = np.random.default_rng(seed)
    half = max(10, n_samples // 2)
    rows: list[list[float]] = []
    labels: list[int] = []

    # Low-risk cohort (label 0)
    for idx in range(half):
        elapsed = float(rng.uniform(0.25, 0.95))
        # Include a few borderline examples so metrics are realistic rather than brittle 1.000
        if idx % 10 == 0:
            progress = float(np.clip(elapsed - rng.uniform(0.05, 0.18), 0.1, 1.05))
            overdue = int(rng.choice([0, 1], p=[0.7, 0.3]))
            extensions = int(rng.choice([0, 1], p=[0.8, 0.2]))
            velocity = float(rng.uniform(-0.02, 0.22))
        else:
            progress = float(np.clip(elapsed + rng.uniform(-0.04, 0.22), 0.15, 1.15))
            overdue = int(rng.choice([0, 1], p=[0.88, 0.12]))
            extensions = int(rng.choice([0, 1], p=[0.9, 0.1]))
            velocity = float(rng.uniform(0.05, 0.45))
        pace_gap = round(elapsed - progress, 4)
        rows.append([progress, elapsed, pace_gap, velocity, float(overdue), float(extensions)])
        labels.append(0)

    # At-risk cohort (label 1)
    for idx in range(n_samples - half):
        elapsed = float(rng.uniform(0.35, 0.98))
        if idx % 10 == 0:
            progress = float(np.clip(elapsed - rng.uniform(0.02, 0.14), 0.05, 0.95))
            overdue = int(rng.choice([1, 2], p=[0.6, 0.4]))
            extensions = int(rng.choice([0, 1, 2], p=[0.4, 0.4, 0.2]))
            velocity = float(rng.uniform(-0.10, 0.15))
        else:
            progress = float(np.clip(elapsed - rng.uniform(0.16, 0.55), 0.0, 0.85))
            overdue = int(rng.integers(1, 5))
            extensions = int(rng.integers(1, 4))
            velocity = float(rng.uniform(-0.25, 0.12))
        pace_gap = round(elapsed - progress, 4)
        rows.append([progress, elapsed, pace_gap, velocity, float(overdue), float(extensions)])
        labels.append(1)

    return np.array(rows, dtype=np.float64), np.array(labels, dtype=np.int64)


def train_and_evaluate(
    live_samples: Sequence[PlanRiskInput],
) -> tuple[Pipeline, MlEvaluationMetrics]:
    """Train StandardScaler + balanced LogisticRegression with stratified 80/20 evaluation."""
    live_x_list = [s.feature_vector() for s in live_samples]
    live_y_list = [derive_risk_label(s) for s in live_samples]
    live_count = len(live_x_list)

    pos_live = sum(live_y_list)
    neg_live = live_count - pos_live
    needs_augmentation = live_count < 40 or pos_live < 8 or neg_live < 8

    synthetic_count = 0
    if needs_augmentation:
        target_synthetic = max(60, 80 - live_count)
        syn_x, syn_y = generate_synthetic_baseline(n_samples=target_synthetic, seed=42)
        synthetic_count = len(syn_y)
        if live_count > 0:
            x_all = np.vstack([np.array(live_x_list, dtype=np.float64), syn_x])
            y_all = np.concatenate([np.array(live_y_list, dtype=np.int64), syn_y])
        else:
            x_all = syn_x
            y_all = syn_y
    else:
        x_all = np.array(live_x_list, dtype=np.float64)
        y_all = np.array(live_y_list, dtype=np.int64)

    x_train, x_test, y_train, y_test = train_test_split(
        x_all,
        y_all,
        test_size=0.2,
        stratify=y_all,
        random_state=42,
    )

    eval_pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(class_weight="balanced", random_state=42, max_iter=500)),
        ]
    )
    eval_pipeline.fit(x_train, y_train)
    y_pred = eval_pipeline.predict(x_test)

    cm = confusion_matrix(y_test, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
    precision = round(float(precision_score(y_test, y_pred, zero_division=0)), 4)
    recall = round(float(recall_score(y_test, y_pred, zero_division=0)), 4)
    f1 = round(float(f1_score(y_test, y_pred, zero_division=0)), 4)
    accuracy = round(float(accuracy_score(y_test, y_pred)), 4)

    metrics = MlEvaluationMetrics(
        tp=tp,
        tn=tn,
        fp=fp,
        fn=fn,
        precision=precision,
        recall=recall,
        f1_score=f1,
        accuracy=accuracy,
        model_version=MODEL_VERSION,
        sample_count=len(y_all),
        live_sample_count=live_count,
        synthetic_sample_count=synthetic_count,
    )
    return eval_pipeline, metrics


def _format_reason_vi(
    feature: str, value: float, contribution: float, sample: PlanRiskInput
) -> str:
    if feature == "progress_ratio":
        pct = round(value * 100, 1)
        if contribution >= 0:
            return f"Tỷ lệ hoàn thành KPI mới đạt {pct}%, thấp hơn ngưỡng an toàn của mô hình."
        return f"Tỷ lệ hoàn thành KPI đạt {pct}%, đang đóng góp tích cực giảm rủi ro trễ hạn."
    if feature == "time_elapsed_ratio":
        pct = round(value * 100, 1)
        pressure_msg = (
            "tạo áp lực lớn lên tiến độ còn lại."
            if contribution >= 0
            else "vẫn còn dư địa điều chỉnh."
        )
        return f"Chu kỳ đã trôi qua {pct}% quỹ thời gian, {pressure_msg}"
    if feature == "pace_gap":
        gap_pct = round(abs(value) * 100, 1)
        prog_pct = round(sample.progress_ratio * 100, 1)
        time_pct = round(sample.time_elapsed_ratio * 100, 1)
        if value > 0:
            return (
                f"Chậm tiến độ {gap_pct} điểm % so với thời gian đã qua "
                f"({prog_pct}% / {time_pct}%)."
            )
        return f"Tiến độ vượt nhịp thời gian {gap_pct} điểm % ({prog_pct}% / {time_pct}%)."
    if feature == "velocity_slope":
        if value < 0.05:
            return f"Tốc độ tăng trưởng tiến độ chậm ({value:+.2f}/tháng), thiếu động lực bứt phá."
        return f"Tốc độ cải thiện tiến độ tích cực ({value:+.2f}/tháng)."
    if feature == "overdue_actions_count":
        count = round(value)
        if count > 0:
            return f"Có {count} công việc hoặc hành động check-in đang quá hạn xử lý."
        return "Không có công việc hoặc hành động check-in nào bị quá hạn."
    ext_count = round(value)
    if ext_count > 0:
        return f"Kế hoạch phát sinh {ext_count} lần yêu cầu gia hạn thời hạn."
    return "Chưa phát sinh yêu cầu gia hạn thời hạn trong chu kỳ."


def score_plan(pipeline: Pipeline, sample: PlanRiskInput) -> ScoredPlanRisk:
    """Score a single WorkPlan and extract Top 3 Vietnamese explanations from w_i * z_i."""
    vec = np.array([sample.feature_vector()], dtype=np.float64)
    prob = float(pipeline.predict_proba(vec)[0, 1])
    risk_score = round(max(0.0, min(1.0, prob)), 4)
    if risk_score >= 0.65:
        risk_level: Literal["LOW", "MEDIUM", "HIGH"] = "HIGH"
    elif risk_score >= 0.35:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    scaler = cast(StandardScaler, pipeline.named_steps["scaler"])
    clf = cast(LogisticRegression, pipeline.named_steps["clf"])
    raw_vals = vec[0]
    scales = np.where(scaler.scale_ == 0, 1.0, scaler.scale_)
    z_vals = (raw_vals - scaler.mean_) / scales
    weights = clf.coef_[0]

    factors: list[dict[str, object]] = []
    for idx, name in enumerate(FEATURE_NAMES):
        val = float(raw_vals[idx])
        contrib = float(weights[idx] * z_vals[idx])
        direction: Literal["INCREASES_RISK", "DECREASES_RISK"] = (
            "INCREASES_RISK" if contrib >= 0 else "DECREASES_RISK"
        )
        factors.append(
            {
                "feature": name,
                "label_vi": FEATURE_LABELS_VI[name],
                "value": round(val, 4),
                "contribution": round(contrib, 4),
                "direction": direction,
                "reason_vi": _format_reason_vi(name, val, contrib, sample),
            }
        )

    if risk_level in {"HIGH", "MEDIUM"}:
        ranked = sorted(
            factors,
            key=lambda item: (
                1 if float(cast(float, item["contribution"])) > 0 else 0,
                abs(float(cast(float, item["contribution"]))),
            ),
            reverse=True,
        )
    else:
        ranked = sorted(
            factors,
            key=lambda item: (
                1 if float(cast(float, item["contribution"])) < 0 else 0,
                abs(float(cast(float, item["contribution"]))),
            ),
            reverse=True,
        )

    top_3 = ranked[:3]
    top_reasons = [str(item["reason_vi"]) for item in top_3]
    features_dict: dict[str, float | int] = {
        "progress_ratio": round(sample.progress_ratio, 4),
        "time_elapsed_ratio": round(sample.time_elapsed_ratio, 4),
        "pace_gap": round(sample.pace_gap, 4),
        "velocity_slope": round(sample.velocity_slope, 4),
        "overdue_actions_count": int(sample.overdue_actions_count),
        "deadline_extension_count": int(sample.deadline_extension_count),
    }
    return ScoredPlanRisk(
        risk_score=risk_score,
        risk_level=risk_level,
        top_factors=top_3,
        top_reasons_vi=top_reasons,
        features=features_dict,
    )


def _l2_normalize(vec: np.ndarray) -> list[float]:
    norm = float(np.linalg.norm(vec))
    if norm <= 1e-12 or not math.isfinite(norm):
        fallback = np.zeros(EMBEDDING_DIM, dtype=np.float64)
        fallback[0] = 1.0
        return [float(x) for x in fallback]
    normalized = vec / norm
    return [round(float(x), 8) for x in normalized]


def embed_text_hash(text: str) -> list[float]:
    """Deterministic SHA-256 token+text projection into an L2-normalized 384-dim vector."""
    clean = " ".join(text.strip().casefold().split())
    vec = np.zeros(EMBEDDING_DIM, dtype=np.float64)

    tokens = _TOKEN_RE.findall(clean)
    features: list[str] = list(tokens)
    for token in tokens:
        if len(token) >= 3:
            for idx in range(len(token) - 2):
                features.append(token[idx : idx + 3])

    for feat in features:
        digest = hashlib.sha256(feat.encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:4], "big") % EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        weight = 1.0 + (digest[5] / 255.0) * 0.25
        vec[bucket] += sign * weight

    # Always fold full-text digest so even short/symbol-only inputs stay unique and non-zero.
    seed_digest = hashlib.sha256((clean or "empty").encode("utf-8")).digest()
    for offset in range(0, EMBEDDING_DIM, 32):
        block = hashlib.sha256(seed_digest + offset.to_bytes(2, "big")).digest()
        for idx, byte in enumerate(block):
            pos = offset + idx
            if pos < EMBEDDING_DIM:
                vec[pos] += ((byte / 127.5) - 1.0) * 0.25

    return _l2_normalize(vec)


def _get_fastembed_model() -> Any:
    global _FASTEMBED_MODEL
    if _FASTEMBED_MODEL is None:
        with _FASTEMBED_LOCK:
            if _FASTEMBED_MODEL is None:
                try:
                    from fastembed import TextEmbedding

                    _FASTEMBED_MODEL = TextEmbedding(model_name=FASTEMBED_MODEL_NAME)
                except Exception as exc:
                    raise EmbeddingProviderError(
                        "FastEmbed model initialization failed"
                    ) from exc
    return _FASTEMBED_MODEL


def _embed_fastembed(text: str, *, kind: Literal["query", "passage"]) -> list[float]:
    del kind
    try:
        model = _get_fastembed_model()
        clean = text.strip() or "empty"
        vectors = list(model.embed([clean]))
    except EmbeddingProviderError:
        raise
    except Exception as exc:
        raise EmbeddingProviderError("FastEmbed embedding call failed") from exc
    if not vectors:
        raise EmbeddingProviderError("FastEmbed returned no embedding vector")
    arr = np.asarray(vectors[0], dtype=np.float64)[:EMBEDDING_DIM]
    if arr.shape[0] < EMBEDDING_DIM:
        padded = np.zeros(EMBEDDING_DIM, dtype=np.float64)
        padded[: arr.shape[0]] = arr
        arr = padded
    return _l2_normalize(arr)


def _embed_gemini(text: str, *, api_key: str) -> list[float]:
    if not api_key.strip():
        raise EmbeddingProviderError("Gemini API key is not configured for embeddings")
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key, vertexai=False)
        try:
            response = client.models.embed_content(
                model="text-embedding-004",
                contents=text,
                config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIM),
            )
        finally:
            client.close()
        embeddings = getattr(response, "embeddings", None) or []
        if not embeddings or not getattr(embeddings[0], "values", None):
            raise EmbeddingProviderError("Gemini returned an empty embedding")
        arr = np.asarray(embeddings[0].values, dtype=np.float64)[:EMBEDDING_DIM]
        if arr.shape[0] < EMBEDDING_DIM:
            padded = np.zeros(EMBEDDING_DIM, dtype=np.float64)
            padded[: arr.shape[0]] = arr
            arr = padded
        return _l2_normalize(arr)
    except EmbeddingProviderError:
        raise
    except Exception as exc:
        raise EmbeddingProviderError("Gemini embedding call failed") from exc


def embed_text(
    text: str,
    *,
    mode: str,
    kind: Literal["query", "passage"] = "passage",
    gemini_api_key: str = "",
) -> list[float]:
    """Generate a 384-dim L2-normalized embedding under test_hash, local_fastembed, or gemini."""
    if mode == "test_hash":
        return embed_text_hash(text)
    if mode == "local_fastembed":
        return _embed_fastembed(text, kind=kind)
    if mode == "gemini":
        return _embed_gemini(text, api_key=gemini_api_key)
    raise EmbeddingProviderError(f"Unsupported embedding mode: {mode}")


def synthesize_rag_answer(
    *,
    query: str,
    citations: Sequence[dict[str, Any]],
    ai_mode: str,
    gemini_api_key: str = "",
    gemini_model: str = "",
) -> str:
    """Synthesize a grounded Vietnamese response strictly from retrieved RBAC citations."""
    if not citations:
        return (
            "Không tìm thấy dữ liệu phù hợp với câu hỏi trong phạm vi quyền truy cập "
            "hiện tại của bạn."
        )

    if ai_mode == "gemini" and gemini_api_key.strip() and gemini_model.strip():
        try:
            from google import genai
            from google.genai import types

            context_lines = [
                f"[{idx}] ({item['source_type']} | score={item['score']:.2f}): {item['snippet']}"
                for idx, item in enumerate(citations, start=1)
            ]
            prompt = (
                "Bạn là trợ lý phân tích nhân sự InsightHR. Chỉ trả lời bằng tiếng Việt, "
                "dựa HOÀN TOÀN vào các đoạn trích dẫn hợp lệ bên dưới. "
                "Không suy đoán ngoài dữ liệu đã cung cấp và gắn mã trích dẫn [1], [2]... "
                "tương ứng.\n\n"
                f"Câu hỏi: {query}\n\n"
                "Ngữ cảnh được phép truy cập:\n" + "\n".join(context_lines)
            )
            client = genai.Client(api_key=gemini_api_key, vertexai=False)
            try:
                resp = client.models.generate_content(
                    model=gemini_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        max_output_tokens=512,
                        tools=[],
                    ),
                )
            finally:
                client.close()
            if resp.text and resp.text.strip():
                return resp.text.strip()
        except Exception:
            # Fall back to deterministic grounded synthesis if live LLM call fails
            pass

    source_labels = {
        "work_plan": "Kế hoạch công việc",
        "work_submission": "Minh chứng công việc",
        "checkin": "Check-in tiến độ",
        "feedback_summary": "Tổng hợp phản hồi ẩn danh",
    }
    bullets = []
    for idx, item in enumerate(citations, start=1):
        label = source_labels.get(str(item["source_type"]), str(item["source_type"]))
        snippet = str(item["snippet"]).strip()
        bullets.append(f"[{idx}] ({label}): {snippet}")
    header = (
        f'Tổng hợp thông tin liên quan đến "{query.strip()}" '
        f"từ {len(citations)} nguồn hợp lệ trong phạm vi quyền của bạn:"
    )
    return header + "\n" + "\n".join(bullets)
