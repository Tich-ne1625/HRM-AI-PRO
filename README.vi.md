# InsightHR

Hệ thống quản lý hiệu suất liên tục và đánh giá nhân sự 360° có Cố vấn AI: **Thống nhất kế hoạch KPI → Thực thi & nộp bằng chứng → Xác minh sổ đo → Check-in 1-1 & Phản hồi 360° → Cố vấn AI có trích dẫn → Đối soát & chốt kết quả cuối kỳ**. ([English](README.md))

---

## 1. Khởi chạy & Nạp dữ liệu mẫu

1. Mở **Docker Desktop**.
2. Tại thư mục gốc `hrm-ai`, tạo file `.env` nếu chưa có và khởi chạy các container:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose --env-file .env up -d --build --wait
```

3. Nạp bộ dữ liệu mẫu **Showcase** (12 tài khoản, 3 phòng ban, 3 chu kỳ Q3 đã đóng / Q4 đang chạy / Q1 chuẩn bị, bảng tin nội bộ và phiên Cố vấn AI mẫu):

```powershell
docker compose --env-file .env exec api python -m app.cli.seed_showcase --reset
```

4. Mở trình duyệt vào **http://localhost:3000** (hoặc **http://localhost:3000/login**).

> [!TIP]
> - Cờ `--reset` sẽ xóa sạch dữ liệu dev cũ và dựng lại toàn bộ bộ Showcase chuẩn (chỉ dùng trong môi trường `development`, bị chặn ở `production`).
> - Nếu chạy với database mới hoàn toàn và muốn giữ nguyên dữ liệu đã có (chỉ nạp khi DB trống), bạn có thể bỏ cờ `--reset`.
> - Sau khi đã có dữ liệu Showcase, bạn cũng có thể đặt lại (reset) dữ liệu ngay trên giao diện từ thanh công cụ khi `DEMO_MODE=true`.

---

## 2. Tài khoản Demo & Chuyển vai trò 1 chạm

Mật khẩu dùng chung trong bộ Showcase mặc định là **`demo1234`** (cấu hình qua `DEMO_PASSWORD`). Khi `DEMO_MODE=true`, bạn có thể dùng nút **Vào nhanh** tại màn hình đăng nhập và nút **Đổi vai trò** trên thanh công cụ để chuyển ngay giữa các vai trò mà không cần đăng xuất.

| Vai trò | Email | Điểm nhấn để trình diễn |
| --- | --- | --- |
| **HR** | `hr.demo@example.com` | Xem lộ trình 5 bước, theo dõi kế hoạch, phân công 360°, chốt hồ sơ cuối kỳ |
| **Quản lý Kỹ thuật** | `manager.demo@example.com` | Nghiệm thu việc của An, xác minh số đo KPI, duyệt gia hạn cho Bình |
| **Nhân viên (Bình)** | `binh.demo@example.com` | Công việc bị vướng quyền hạ tầng + **Cố vấn AI** + xin gia hạn + tự đánh giá |
| **Nhân viên (An)** | `an.demo@example.com` | Việc chờ duyệt, số đo chờ xác minh, check-in 1-1, kết quả Q3 đã chốt |
| **Nhân viên (Chi)** | `chi.demo@example.com` | Đề nghị điều chỉnh mục tiêu KPI chờ đồng thuận |
| **Nhân viên (Dũng)** | `dung.demo@example.com` | Đã đủ 100% số liệu & phản hồi → sẵn sàng demo **Đối soát & Công bố cuối kỳ** |
| **Quản trị (ADMIN)** | `admin.demo@example.com` | Quản lý tài khoản, phân quyền và cấu hình trọng số chấm điểm |

---

## 3. Kịch bản Demo 5 phút (Có sẵn ngay trên giao diện)

Sau khi đăng nhập, bấm nút **"Kịch bản Demo (0/5)"** ở góc dưới trái màn hình để theo từng bước và nhảy tự động tới đúng vai trò:

1. **HR (`hr.demo@example.com`)**: Mở **Tổng quan** xem lộ trình 5 bước, mở **Phân công phản hồi** để giao phiếu 360° hàng loạt.
2. **Nhân viên (`binh.demo@example.com`)**: Mở **Công việc của tôi** → chọn việc đang vướng → bấm **Trao đổi với cố vấn AI** → hỏi giải pháp & chuyển gợi ý thành hành động.
3. **Quản lý (`manager.demo@example.com`)**: Mở **Công việc & mục tiêu → Số đo KPI** → xác minh số đo của An để thấy tiến độ KPI cập nhật kèm lịch sử snapshot; duyệt gia hạn cho Bình.
4. **Nhân viên (`chi.demo@example.com`)**: Mở **Kế hoạch & mục tiêu** → xem trước tác động điểm số và chấp nhận **Điều chỉnh mục tiêu KPI**.
5. **Quản lý & HR (`dung.demo@example.com`)**: Mở **Chu kỳ đánh giá → Đánh giá Q4 → Dũng → Kết quả & giải trình** → dùng nút *Demo: Mở khóa công bố ngay* để công bố, qua hạn 72h và chốt kết quả; sau đó mở **Trung tâm AI & Cố vấn** (`/ai-reports`).

---

## 4. Cấu hình AI (`AI_MODE`)

- **`AI_MODE=demo_mock`** (mặc định khi demo): Dùng bộ tổng hợp AI có căn cứ, đọc dữ kiện thật từ database và trích dẫn đúng `source_ids` mà không cần mạng hay tốn quota. Gắn nhãn minh bạch là chế độ mô phỏng Demo.
- **`AI_MODE=gemini`** (hoặc `auto` khi `GEMINI_ENABLED=true`): Gọi Google Gemini thật theo cấu hình trong `.env`:

```dotenv
AI_MODE=gemini
GEMINI_ENABLED=true
GEMINI_API_KEY=<key của bạn>
GEMINI_MODEL=gemini-2.5-flash
```

---

## 5. Tài liệu kỹ thuật & Kiểm thử

- [Kiến trúc hệ thống](docs/architecture.md) · [Database](docs/database.md) · [API](docs/api.md)
- [Vai trò và quy trình nghiệp vụ](docs/vai-tro-va-quy-trinh.vi.md) · [Triển khai & Kubernetes](docs/kubernetes.vi.md)
- Tài liệu và compose lịch sử theo từng phase được lưu trữ gọn tại `docs/archive/` và `infrastructure/docker/archive/`.

Chạy kiểm thử nhanh:

```powershell
# Backend unit tests
cd apps/api; .venv/Scripts/pytest.exe tests/unit -q

# Frontend typecheck, lint & unit tests
cd apps/web; npm.cmd run typecheck; npm.cmd run lint; npm.cmd test -- --run
```
