# Tổng quan Kiến trúc, Công nghệ số & Kiểm thử 5 tầng — InsightHR

> Tài liệu tóm tắt kỹ thuật phục vụ bảo vệ đồ án **InsightHR (`hrm-ai`)**: hệ thống quản lý hiệu suất liên tục và đánh giá nhân sự 360° tích hợp đồng bộ dữ liệu đa nguồn, học máy dự báo rủi ro KPI và hỏi đáp RAG phân quyền theo vai trò.

---

## 1. Kiến trúc Modular Monolith (4 miền logic — 22 module)

Backend (`apps/api`, **FastAPI + Python 3.12 + SQLAlchemy 2 + Alembic** với head migration `20261229_0018`) được tổ chức theo mô hình **Feature-Oriented Modular Monolith**: giữ nguyên 22 thư mục module độc lập trong `apps/api/app/modules/` và gom thành **4 miền logic** rõ ràng, dùng chung một cơ sở dữ liệu **PostgreSQL 16 + `pgvector`**.

```mermaid
flowchart LR
    Browser["Trình duyệt (Next.js 16 + React 19)"] --> Proxy["Same-origin /api/v1/* Proxy"]
    Proxy --> API["FastAPI Gateway & Policies (RBAC, CSRF, Origin)"]

    subgraph Monolith["Modular Monolith (apps/api/app/modules)"]
        direction TB
        ID["Identity & Org: auth, users, organization, employees, settings, audit"]
        CW["Continuous Work: review_cycles, kpis, work_management, progress, feedback, performance, review_settlement"]
        DT["Digital Tech: ai, coaching, ingestion, intelligence"]
        PL["Platform: dashboard, notifications, collaboration, health, demo"]
    end

    API --> ID
    API --> CW
    API --> DT
    API --> PL

    DT --> PG["PostgreSQL 16 + pgvector (Vector 384 HNSW)"]
    CW --> PG
    ID --> PG
    PL --> PG
```

### Phân bổ 4 miền logic

| Miền logic | Các module (`apps/api/app/modules/`) | Trách nhiệm chính |
| --- | --- | --- |
| **1. Identity & Org** | `auth`, `users`, `organization`, `employees`, `settings`, `audit` | Xác thực cookie HttpOnly + CSRF + same-origin, quản lý cây tổ chức, hồ sơ nhân sự, cấu hình hệ thống và nhật ký kiểm toán. |
| **2. Continuous Work (Trọng tâm)** | `review_cycles`, `kpis`, `work_management`, `progress`, `feedback`, `performance`, `review_settlement` | Chu kỳ `CONTINUOUS`, kế hoạch KPI bất biến theo revision, giao/nghiệm thu việc, số đo KPI & `ProgressSnapshot`, check-in 1-1, phản hồi 360° ẩn danh và đối soát chốt kết quả cuối kỳ. |
| **3. Digital Tech (Công nghệ số)** | `ai`, `coaching`, `ingestion`, `intelligence` | Cố vấn AI có trích dẫn, huấn luyện theo ngữ cảnh, đồng bộ dữ liệu đa nguồn (`ingestion`) và dự báo rủi ro ML + RBAC-Filtered RAG (`intelligence`). |
| **4. Platform** | `dashboard`, `notifications`, `collaboration`, `health`, `demo` | Tổng hợp dashboard theo vai trò, thông báo SSE (`LISTEN/NOTIFY`), bảng tin & chat nội bộ, probe `/health/live` & `/health/ready`, và công cụ Showcase Demo (`DEMO_MODE=true`). |

### Chuẩn kiến trúc 4 lớp cho module mới (`ingestion`, `intelligence`)

Mọi module công nghệ số mới tuân thủ tách lớp nghiêm ngặt:

```mermaid
flowchart LR
    R["router.py (HTTP, Pydantic, Auth, CSRF)"] --> U["use_cases.py (Nghiệp vụ, RBAC, Transaction)"]
    U --> E["engine.py (Logic thuần Python/NumPy/Sklearn, không import SQLAlchemy)"]
    U --> Repo["repository.py (SQLAlchemy 2 & pgvector)"]
```

- **Bất biến schema cũ:** Toàn bộ migration `0001`–`0017` và trigger bảo toàn dữ liệu được giữ nguyên; schema công nghệ số được bổ sung sạch tại [20261229_0018_digital_intelligence_and_ingestion.py](../apps/api/alembic/versions/20261229_0018_digital_intelligence_and_ingestion.py).

---

## 2. Ba mũi nhọn Công nghệ số

### 2.1. Thu thập & Đồng bộ dữ liệu tự động (`ingestion`)

Triển khai tại [apps/api/app/modules/ingestion/](../apps/api/app/modules/ingestion/router.py) theo đúng chuẩn 4 lớp và ghi vết vào bảng `ingestion_events` (cùng bảng `measurements` + `ProgressEvent(kind="measurement.verify")` để liên thông trực tiếp với `review_settlement`):

- **GitHub Webhook (`POST /api/v1/ingestion/webhooks/github`):**
  - Xác thực chữ ký `X-Hub-Signature-256` bằng HMAC-SHA256 (`hmac.compare_digest` trong [engine.py](../apps/api/app/modules/ingestion/engine.py)).
  - Chống xử lý trùng lặp (idempotency) qua header `X-GitHub-Delivery` và ràng buộc `UNIQUE(idempotency_key)` trên `ingestion_events`.
  - Hỗ trợ sự kiện `pull_request` / `issues` / `push`, tự ánh xạ tác giả & mã nhân viên (`NV-*`) sang `work_submissions` và số đo KPI.
- **Batch Upload CSV/XLSX (`POST /api/v1/ingestion/batch-upload`):**
  - Kiểm tra schema cột bắt buộc (`employee_code`, `kpi_code`, `period_date`, `value`), khử trùng theo bộ khóa `(employee_code, kpi_code, period_date)`.
  - Phát hiện dữ liệu bất thường bằng **Z-score** với ngưỡng $|z| > 2.5$ (`detect_zscore_anomalies`), cô lập các bản ghi ngoại lai để cảnh báo cho HR/Quản lý thay vì nạp mù vào sổ đo.
- **1-Click Simulate Sync (`POST /api/v1/ingestion/simulate-sync`) & Lịch sử (`GET /api/v1/ingestion/events`):**
  - Cho phép HR/Quản lý giả lập luồng telemetry Q4 (kèm mẫu ngoại lai Z-score tùy chọn) và theo dõi lịch sử đồng bộ trên tab **Đồng bộ dữ liệu KPI** tại `/ai-reports?tab=ingestion`.

### 2.2. Học máy Dự báo rủi ro KPI (`intelligence` — ML Risk)

Triển khai tại [apps/api/app/modules/intelligence/engine.py](../apps/api/app/modules/intelligence/engine.py) và [use_cases.py](../apps/api/app/modules/intelligence/use_cases.py):

- **Mô hình (`logreg-continuous-v1`):** `scikit-learn` `Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(class_weight="balanced", random_state=42, max_iter=500))])`.
- **6 đặc trưng đầu vào từ luồng `CONTINUOUS`:**
  1. `progress_ratio` — Tỷ lệ hoàn thành KPI từ `ProgressSnapshot`
  2. `time_elapsed_ratio` — Tỷ lệ thời gian chu kỳ đã trôi qua
  3. `pace_gap` — Độ trễ tiến độ so với kế hoạch (`time_elapsed_ratio - progress_ratio`)
  4. `velocity_slope` — Tốc độ tăng trưởng tiến độ theo chuỗi thời gian (quy đổi theo đơn vị 30 ngày)
  5. `overdue_actions_count` — Số công việc hoặc hành động check-in quá hạn
  6. `deadline_extension_count` — Số lần xin gia hạn thời hạn
- **Giải thích mô hình (Explainability):** Tính đóng góp từng đặc trưng $w_i \cdot z_i$ để sinh **Top 3 lý do tiếng Việt** gắn trực tiếp với từng thẻ rủi ro (`LOW` / `MEDIUM` / `HIGH`, lưu cache vào bảng `kpi_risk_predictions`).
- **Đánh giá hiệu năng mô hình (`GET /api/v1/intelligence/ml/metrics`):** Tách tập **Stratified 80/20** (`train_test_split(..., test_size=0.2, stratify=y_all)`), trả về **Confusion Matrix** (`TP`, `TN`, `FP`, `FN`) cùng `Precision`, `Recall`, `F1-Score` và `Accuracy`.
- **Tối ưu độ trễ đọc (`GET /api/v1/intelligence/risk`):** Phục vụ kết quả đã lưu khi dữ liệu kế hoạch/snapshot còn mới trong cửa sổ TTL `60s` (không train lại và không ghi DB trên mỗi lần đọc), hỗ trợ `?refresh=true` khi cần tính toán lại ngay.

### 2.3. Hỏi đáp Ngữ nghĩa Phân quyền RBAC (`intelligence` — RBAC-Filtered RAG)

Triển khai trên `pgvector` (`Vector(384)`) với HNSW cosine index `ix_knowledge_chunks_embedding_hnsw` (`vector_cosine_ops`) trên bảng `knowledge_chunks`:

- **3 chế độ Embedding 384 chiều (`EMBEDDING_MODE`):**
  - `test_hash`: Băm deterministic 384 chiều (< 1 ms, không cần tải model ngoài) dùng cho CI và kiểm thử tự động.
  - `local_fastembed`: Chạy local bằng `fastembed` với model `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (hỗ trợ ngữ nghĩa tiếng Việt).
  - `gemini`: Dùng `text-embedding-004` (`output_dimensionality=384`) khi bật `GEMINI_ENABLED=true`.
- **Bảo mật RBAC tầng SQL (bắt buộc lọc trước `<=>`):** Trong [repository.py](../apps/api/app/modules/intelligence/repository.py), truy vấn `search_knowledge_chunks` áp điều kiện `WHERE` theo vai trò **trước** khi xếp hạng khoảng cách cosine `<=>`:
  - `EMPLOYEE` (`SELF`): chỉ truy xuất chunk có `owner_employee_id == current_employee.id`.
  - `MANAGER` (`TEAM`): chỉ truy xuất chunk của nhân viên thuộc quyền quản lý hoặc bản thân.
  - `HR` / `ADMIN` (`ALL`): toàn chu kỳ, nhưng **phản hồi 360° (`feedback_summary`) chỉ được index khi có `>= 3` phiếu hợp lệ** và ẩn chi tiết từng nhóm `PEER` / `SUBORDINATE` có `< 3` phiếu; tuyệt đối không index bình luận thô riêng tư.
- **API & Giao diện:** `POST /api/v1/intelligence/rag/reindex` (lập chỉ mục chu kỳ) và `POST /api/v1/intelligence/rag/query` trả câu trả lời kèm danh sách `citations` có điểm tương đồng và liên kết tới bản ghi gốc tại `/ai-reports?tab=rag`.

---

## 3. Ma trận Kiểm thử 5 tầng & Số đo thực tế

Toàn bộ các tầng kiểm thử dưới đây đã được chạy và xác minh thực tế trên nhánh `feat/digital-tech-and-5-layer-testing` (commit `2a1227c`), đồng thời xuất báo cáo vào `test-reports/`:

| Tầng kiểm thử | Công cụ & Phạm vi | Kết quả thực tế | Báo cáo / Đường dẫn |
| --- | --- | --- | --- |
| **Tầng 1 — Unit & Component** | **Backend:** `pytest` (`app/modules tests/unit -m "not integration"`) và `tests/unit tests/smoke/test_container_contract.py`<br>**Frontend:** `vitest` (`jsdom`, `threads`) trên 75 file test trong `apps/web/src/features/*/__tests__/` | **Backend:** `455 passed` (suite `app/modules` + `tests/unit`), `444 passed` (`tests/unit` + `smoke` sau bản vá cuối)<br>**Frontend:** `367/367 passed` (`75/75` files), **Statements `90.13%`** (`3315/3678`), **Lines `95.30%`** (`2275/2387`) | [tests/unit](../apps/api/tests/unit)<br>`test-reports/unit/backend-unit.xml`<br>`test-reports/coverage/frontend/` |
| **Tầng 2 — Integration (`pgvector:pg16`)** | `pytest` (`app/modules tests/integration -m "integration"`) kết hợp `--cov-append` với Tầng 1 | **`811/811 passed`**, tổng coverage backend gộp đạt **`93.17%`** (`10988/11793` statements, vượt ngưỡng `--cov-fail-under=90`); riêng **`ingestion` `96.98%`** (`803/828`) và **`intelligence` `97.65%`** (`914/936`; `97.54%` ở suite riêng module) | [tests/integration](../apps/api/tests/integration)<br>`test-reports/integration/backend-integration.xml`<br>`test-reports/coverage/backend-html/index.html` |
| **Tầng 3 — API Contract** | `pytest` trên `tests/api/`: OpenAPI schema, `ApiError` envelope (`401/403/404/422/409`), ma trận RBAC 4 vai trò (`ADMIN`, `HR`, `MANAGER`, `EMPLOYEE`), CSRF/same-origin & HMAC-SHA256 webhook | **`33/33 passed`** | [tests/api](../tests/api)<br>`test-reports/api/api-contract.xml` |
| **Tầng 4 — E2E Automation UI** | Playwright Chromium (`tests/e2e/specs/01`..`05`): Auth 4 vai trò, Continuous Work, Ingestion Z-score, ML Risk + Confusion Matrix + RAG RBAC, Settlement Publish & Finalize | **`5/5 specs passed`**, **0 lỗi console / pageerror / HTTP 5xx** | [tests/e2e/specs](../tests/e2e/specs)<br>`test-reports/e2e/html/index.html`<br>`test-reports/e2e/junit.xml` |
| **Tầng 5 — Performance (k6)** | `k6` trên Compose stack (`EMBEDDING_MODE=test_hash`, `http://127.0.0.1:8000`):<br>- `smoke-load.js`: `10–30 VUs` trong `60s`<br>- `stress-continuous.js`: `20–60 VUs` trong `60s` | **`smoke-load.js` PASS:** `p(95) = 246.62ms` (`< 500ms`), `http_req_failed = 0.00%` (`0/284`), checks `100.00%` (`361/361`)<br>**`stress-continuous.js`:** `0.00%` error rate (`0/1233`), checks `100.00%` (`1173/1173`), `p(95) = 1.78s` | [smoke-load.js](../tests/performance/smoke-load.js)<br>[stress-continuous.js](../tests/performance/stress-continuous.js)<br>`test-reports/performance/k6-summary.json` |

**Kiểm tra tĩnh (Static Gates):** `ruff check` (`0` lỗi), `mypy app` (`200` file nguồn, `0` lỗi), `alembic check` (`0` diff), `tsc --noEmit` (`0` lỗi), `eslint .` (`0` lỗi).

---

## 4. Lệnh chạy Local 2 bước

Mở **Docker Desktop**, tại thư mục gốc `hrm-ai` chạy:

```powershell
# Bước 1: Tạo .env (nếu chưa có) và dựng toàn bộ stack (PostgreSQL pgvector + API + Reminders + Web)
if (-not (Test-Path .env)) { Copy-Item .env.example .env }; docker compose --env-file .env up -d --build --wait

# Bước 2: Nạp dữ liệu Showcase chuẩn (12 tài khoản, 3 chu kỳ, snapshot ML & chỉ mục RAG)
docker compose --env-file .env exec api python -m app.cli.seed_showcase --reset
```

Truy cập giao diện tại **http://localhost:3000** (mật khẩu demo mặc định: `demo1234`, bật sẵn nút **Vào nhanh** và **Đổi vai trò** khi `DEMO_MODE=true`).

---

## 5. Kịch bản Demo Bảo vệ Đồ án (7 phút)

1. **Phút 0:00 – 1:30 | Đồng bộ dữ liệu tự động & Bắt ngoại lai Z-score (`hr.demo@example.com`):**
   - Đăng nhập nhanh vai trò **HR** → mở `/ai-reports?tab=ingestion` (tab **Đồng bộ dữ liệu KPI**).
   - Bấm **Simulate Sync** (giữ tùy chọn kèm mẫu bất thường) để sinh `ingestion_events` và cảnh báo ngoại lai Z-score ($|z| > 2.5$).
   - Tải lên file CSV mẫu (cùng `idempotency_key` để chứng minh chống trùng) → chỉ ra bảng lịch sử `ingestion_events` và liên thông dữ liệu số đo KPI đã xác minh (`measurement.verify`).
2. **Phút 1:30 – 3:30 | ML Dự báo rủi ro KPI & Giải thích mô hình (`manager.demo@example.com`):**
   - Chuyển nhanh sang **Quản lý (`manager.demo@example.com`)** bằng **Đổi vai trò** trên thanh công cụ.
   - Mở `/dashboard` xem widget **Cảnh báo rủi ro KPI (ML)** → bấm **Xem chi tiết rủi ro & ML** (`/ai-reports?tab=risk`).
   - Trình bày xác suất rủi ro %, mức cảnh báo (`HIGH`/`MEDIUM`/`LOW`), **Top 3 yếu tố giải thích tiếng Việt** từ 6 đặc trưng `CONTINUOUS` và bảng **Confusion Matrix (`TP/TN/FP/FN`) + Precision / Recall / F1-Score**.
3. **Phút 3:30 – 5:15 | RBAC-Filtered RAG & Cô lập quyền (`manager.demo@example.com` → `an.demo@example.com`):**
   - Trên `/ai-reports?tab=rag`, với vai trò **Quản lý** (scope `TEAM`), bấm lập chỉ mục lại (reindex) và đặt câu hỏi: *"Những công việc nào đang bị vướng hoặc có nguy cơ chậm tiến độ?"*.
   - Chỉ ra câu trả lời có trích dẫn (`citations`) bấm nhảy về nguồn gốc.
   - Chuyển sang **Nhân viên (`an.demo@example.com`)** → mở `/ai-reports?tab=rag`: chứng minh scope tự thu hẹp về `SELF`, nút reindex bị ẩn, và truy vấn chỉ đọc được dữ liệu của chính An (SQL `WHERE` lọc trước toán tử vector `<=>`).
4. **Phút 5:15 – 7:00 | Đối soát, Công bố & Chốt cuối kỳ + Kết luận 5 tầng Test (`manager.demo@example.com` → `hr.demo@example.com`):**
   - Vào `/review-cycles` → mở **Q4-2026** → chọn **Vũ Anh Dũng** → **Kết quả & giải trình**.
   - Với **Quản lý**: bấm *Demo: Mở khóa công bố ngay* → nhập lý do → **Xem trước công bố** → **Xác nhận công bố**.
   - Chuyển sang **HR (`hr.demo@example.com`)**: bấm *Demo: Qua hạn 72h để chốt ngay* → chốt hồ sơ cuối kỳ (*HR đã chốt · Hồ sơ đã khóa; chỉ đọc*).
   - Kết bài bằng bảng **Ma trận 5 tầng kiểm thử** (`444`/`455` unit+smoke, `811` integration `93.17%`, `367` frontend `90.13%` Stmts / `95.30%` Lines, `33` API contract, `5/5` Playwright E2E, k6 `p(95)=246.62ms` @ `0.00%` lỗi).
