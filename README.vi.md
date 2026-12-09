# InsightHR

Hệ thống quản lý hiệu suất nhân viên: hồ sơ, KPI, phản hồi 360, tính điểm và tư vấn AI theo quyền. [English](README.md).

**Trao đổi nội bộ:** [Hướng dẫn bảng tin, chat cửa sổ nhỏ và @nhắc](docs/bang-tin-va-chat.vi.md). Vào **Tổng quan → Bảng tin nội bộ** để xem tin công ty/phòng ban; nút **Chat nội bộ** ở góc phải dưới dùng để nhắn riêng.

**Dữ liệu demo mở rộng:** [60 nhân viên, 8 phòng ban, tài khoản và cách thực hành](docs/du-lieu-mo-rong.vi.md). Nạp thêm bằng `docker compose --env-file .env exec api python -m app.cli.expand_demo`; giữ nguyên tài khoản và tiến độ cũ.

**Phase 11 — công việc từ đầu đến nghiệm thu:** [Hướng dẫn thao tác theo role và demo riêng](docs/phase-11-huong-dan.vi.md). Quản lý thống nhất kế hoạch → nhân viên xác nhận → HR kích hoạt → giao việc → cập nhật/vướng mắc → nộp bằng chứng → quản lý nghiệm thu/trả lại. Kỳ cũ giữ chế độ LEGACY. Sổ đo/check-in đã bổ sung ở Phase 12, cố vấn AI ở Phase 13, kết quả cuối kỳ có nguồn ở Phase 14. Xem [đề xuất tổng thể](docs/nang-cap-quan-ly-hieu-suat-lien-tuc.vi.md), [contract](docs/phase-11-contract.vi.md) và [kế hoạch triển khai](docs/superpowers/plans/2026-11-25-phase-11-work-management.md).

## Chạy và xem ngay

**Phase 15D — chuẩn bị thử vận hành:** bộ công ty CONTINUOUS riêng gồm 60 hồ sơ, 8 phòng, 52 nhân viên tham gia kỳ, có kế hoạch/công việc/số nguồn/check-in để thao tác. Demo cổng **13119**, tài khoản và 12 kịch bản nằm trong [hướng dẫn thử theo role](docs/phase-15d-huong-dan.vi.md). Có công cụ đo tải GET có giới hạn, [contract](docs/phase-15d-pilot-contract.vi.md) và [báo cáo kết quả thực tế](docs/phase-15d-report.vi.md). Không đồng nhất test tự động với phiên thử người dùng; pilot chưa hoàn thành khi chưa có phản hồi thực tế. Bộ 60 LEGACY và dữ liệu bản chính được giữ nguyên.

**Phase 15C — bàn giao quản lý:** HR mở hồ sơ nhân viên → **Bàn giao quản lý** → chọn người nhận, nhập lý do → xem trước → xác nhận. Người mới tiếp nhận công việc và lịch sử dùng chung; người cũ mất quyền quản lý hồ sơ. Nội dung riêng, nguồn số, tác giả và kết quả đã chốt được giữ. Xem [hướng dẫn/demo 13109](docs/phase-15c-huong-dan.vi.md), [quy tắc](docs/phase-15c-handover-contract.vi.md) và [trạng thái kiểm chứng](docs/phase-15c-report.vi.md). Migration mới `20261209_0017`; xem báo cáo để biết trạng thái nâng bản chính. Pilot thực tế và đổi cách đo vẫn là công việc tiếp theo.

**Phase 15B2 — điều chỉnh mục tiêu có đồng thuận:** quản lý xem trước và gửi → nhân viên xem số hiện hành, chấp nhận/từ chối. Sau chấp nhận, chỉ tiêu/trọng số mới áp dụng cho cả kỳ; giữ nguyên số đã xác minh, cách đo và lịch sử. Dùng khung **Điều chỉnh mục tiêu KPI** trong cửa sổ kế hoạch và sidebar có sẵn. Xem [hướng dẫn/demo 13099](docs/phase-15b2-huong-dan.vi.md), [quy tắc](docs/phase-15b2-goal-amendments-contract.vi.md), [trạng thái kiểm chứng](docs/phase-15b2-report.vi.md). Mốc này dùng schema `20261209_0016`; bàn giao được bổ sung riêng ở 15C phía trên.

**Phase 15B1 — gia hạn có phê duyệt:** nhân viên đề nghị → quản lý trực tiếp duyệt/từ chối; hạn gốc và lịch sử được giữ, hạn mới chỉ áp dụng sau phê duyệt. Dùng khung **Thời hạn & đề nghị gia hạn** ngay trong chi tiết công việc và sidebar thông báo có sẵn. Xem [hướng dẫn và demo cổng 13089](docs/phase-15b-huong-dan.vi.md), [báo cáo kiểm chứng](docs/phase-15b-report.vi.md) và [quy tắc](docs/phase-15b-deadline-contract.vi.md). Mốc gia hạn dùng migration `20261206_0015`.

**Phase 15A — nhắc hạn tự động:** worker riêng nhắc đúng người đang giữ bước qua sidebar **Thông báo**, kể cả lúc người nhận không mở web. Có chống gửi trùng, giới hạn batch và tự thử lại khi bận/lỗi; không tự chấm điểm hoặc đổi trạng thái công việc. Xem [cách dùng và demo cổng 13079](docs/phase-15-huong-dan.vi.md), [báo cáo kiểm chứng](docs/phase-15-report.vi.md), [quy tắc nhắc hạn](docs/phase-15-reminders-contract.vi.md) và [kế hoạch Phase 15](docs/superpowers/plans/2026-12-06-phase-15-operational-workflows.md). Mốc 15A dùng schema `20261206_0014`; gia hạn có phê duyệt bổ sung ở 15B1 phía trên.

Phase 11 đã có [báo cáo nghiệm thu local](docs/phase-11-report.vi.md). Demo quy trình mới dùng `http://localhost:13039` theo [hướng dẫn riêng](docs/phase-11-huong-dan.vi.md); dữ liệu đang dùng ở cổng 3000 được giữ nguyên.

**Phase 12 — số đo và check-in:** đã bổ sung luồng nhân viên nộp số có nguồn → quản lý xác minh → KPI cập nhật → check-in → giao và xác nhận hỗ trợ. Xem [hướng dẫn theo từng role, demo cổng 13049](docs/phase-12-huong-dan.vi.md), [quy tắc nghiệp vụ](docs/phase-12-contract.vi.md) và [báo cáo kiểm chứng](docs/phase-12-report.vi.md). Migration Phase 12 là `20261125_0012`; số chưa xác minh không được cộng, sửa số giữ lịch sử, HR chỉ điều phối. Trạng thái Phase 13–14 xem bên dưới.

**Phase 13 — cố vấn AI trong quá trình làm việc:** đã bổ sung hội thoại riêng theo kế hoạch/công việc/check-in, xem nguồn và lịch sử, chọn đoạn → xem trước → xác nhận để đề xuất/giao việc, chuẩn bị check-in hoặc chia sẻ. HR chỉ hỏi điều phối tổng hợp; Admin không có chức năng này. Xem [hướng dẫn từng bước và demo riêng cổng 13059](docs/phase-13-huong-dan.vi.md), [báo cáo nghiệm thu local](docs/phase-13-report.vi.md), [nghiệp vụ và quyền riêng tư](docs/phase-13-contract.vi.md), [quy tắc kiểm chứng](docs/phase-13-validation.vi.md) và [8 task đã thực hiện](docs/superpowers/plans/2026-11-25-phase-13-contextual-ai-coaching.md). Schema `20261201_0013`; bản chính cổng 3000 đã cập nhật và giữ nguyên dữ liệu. Không tự tạo điểm hoặc chốt CONTINUOUS. Demo offline có nhãn rõ, Gemini thật chưa kiểm chứng trong lượt này.

**Phase 14 — kết quả cuối kỳ có căn cứ:** đã triển khai đối soát nguồn → quản lý công bố → nhân viên giải trình → quản lý trả lời → HR chốt → đóng kỳ CONTINUOUS. Điểm do công thức tính từ số đã xác minh, không để AI chấm; nhân viên có ít nhất 72 giờ phản hồi. Thiếu dữ liệu được ghi rõ là **không có điểm**, không thành 0. Giao diện dùng lại cửa sổ kết quả, có ba tab Kết quả / Căn cứ / Giải trình & lịch sử; HR có hàng đợi riêng. Xem [hướng dẫn demo từng bước, cổng 13069](docs/phase-14-huong-dan.vi.md), [báo cáo nghiệm thu local](docs/phase-14-report.vi.md), [quy tắc nghiệp vụ](docs/phase-14-contract.vi.md) và [kế hoạch 8 task đã thực hiện](docs/superpowers/plans/2026-12-05-phase-14-evidence-based-review.md). Schema `20261206_0014`; bản chính cổng 3000 đã nâng cấp, giữ đủ 1.311 bản ghi cũ và đã thử phục hồi backup ở DB riêng. Gemini thật được kiểm chứng riêng.

1. Mở **Docker Desktop**.
2. Mở terminal tại thư mục **`hrm-ai`** và chạy:

```powershell
docker compose --env-file .env up --build --wait
```

3. Vào **http://localhost:3000/login** và đăng nhập.

Nếu cài lần đầu, tạo file cấu hình trước khi chạy:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Khi code thay đổi, chạy lại lệnh có `--build`. Khi code không đổi, có thể bỏ `--build`. Tài khoản và dữ liệu cũ được giữ; không cần nạp lại demo.

Muốn dừng và giữ dữ liệu: `docker compose --env-file .env down`. [Cài đặt/terminal/kiểm thử chi tiết](docs/local-development.vi.md).

## Có dữ liệu để thực hành chưa?

Nếu đã nạp demo trước đó, dùng lại tài khoản hiện có. Với bộ cài mới, nạp dữ liệu hư cấu:

```powershell
docker compose --env-file .env exec api python -m app.cli.seed_demo
```

Lệnh tạo **10 tài khoản, 8 nhân viên, 3 chu kỳ**, in mật khẩu ngẫu nhiên một lần. Chạy lại giữ tiến độ và mật khẩu cũ. Xem [danh sách tài khoản và bài thực hành](docs/demo.vi.md).

Nếu muốn tạo ADMIN riêng:

```powershell
docker compose --env-file .env exec api python -m app.cli.create_admin --email admin@example.com
```

Nhập mật khẩu khi được hỏi; không đặt mật khẩu hoặc API key trong lệnh/Git.

## Dùng chức năng theo role

Đọc [ai làm gì và tương tác với nhau qua đâu](docs/vai-tro-va-quy-trinh.vi.md) để hiểu vai trò, dữ liệu bàn giao và luồng đánh giá từ đầu đến cuối.

Nếu chưa biết bắt đầu từ đâu, làm theo [hướng dẫn nghiệm thu từng bước](docs/nghiem-thu.vi.md), từ ADMIN → HR → Quản lý → Nhân viên → quay lại HR để chốt và đóng kỳ.

| Role | Công việc chính |
| --- | --- |
| ADMIN | Tạo/khóa tài khoản, đổi role, cấu hình trọng số tính điểm |
| HR | Hồ sơ/tổ chức, chu kỳ, danh mục KPI, giao phản hồi, theo dõi, chốt kết quả, đóng kỳ, yêu cầu AI |
| Quản lý | Theo dõi nhân viên trực tiếp, nhập kết quả KPI/tính điểm khi có quyền, gửi phản hồi được giao |
| Nhân viên | Xem KPI/kết quả của mình, gửi phản hồi được giao, đọc tư vấn chung đã lưu |

**Tab trên** chọn nhóm chức năng; **menu trái cố định theo role**. Trên điện thoại, bấm **Mở menu**. Hồ sơ và form tạo mới mở trong **khung nổi có nút × Đóng**, giữ danh sách bên dưới. Trong một chu kỳ, bấm **Mở đánh giá** để dùng ba tab KPI / Phản hồi / Kết quả. Xem [bản đồ menu và thao tác theo role](docs/giao-dien-theo-role.vi.md).

Luồng đánh giá: **HR lập kỳ và giao phản hồi → quản lý trực tiếp giao KPI, nhập thực tế → reviewer gửi phản hồi → quản lý tính điểm → HR kiểm tra, chốt từng người và đóng kỳ**. HR chỉ xem phân bổ/thực tế, không nhập thay hoặc tính thay quản lý. Nếu sửa KPI/phản hồi, kết quả chuyển “Cần tính lại”. Từ chu kỳ, chọn nhân viên rồi dùng các tab **KPI / Phản hồi 360 / Kết quả hiệu suất** để làm việc cùng ngữ cảnh.

**HR giao phản hồi:** mở **Phân công phản hồi** từ menu hoặc thẻ trên Tổng quan → chọn kỳ/người được đánh giá → chọn quan hệ. Đồng nghiệp/cấp dưới có thể chọn nhiều người, lọc phòng ban và **Chọn toàn bộ kết quả lọc** → xem lại → xác nhận một lần. Mỗi người nhận phiếu/thông báo riêng. Xem [hướng dẫn từng bước](docs/phan-cong-phan-hoi.vi.md).

Bấm chuông **Thông báo** trên header để mở sidebar bên phải. **Thông báo** cho biết thay đổi mới, có dấu chưa đọc/đã đọc; **Việc cần làm** chỉ rõ việc của bạn và việc đang chờ phối hợp. Cập nhật trực tiếp giữa các tab; bấm một tin mở đúng khung chi tiết, đóng bằng **×**. Đọc tin không hoàn thành công việc. Dữ liệu cũ không được phát lại thành tin mới, nhưng việc còn chờ vẫn hiện. Xem [cách nhận thông báo và phân chia trách nhiệm](docs/notifications-contract.vi.md).

## Dùng AI khi cần

Điểm số và nghiệp vụ chạy được khi AI tắt. HR mở báo cáo kết quả, chọn **Tư vấn chung** hoặc **Nội bộ HR**, đọc phạm vi dữ liệu rồi xác nhận tạo. Chỉ thao tác xác nhận mới gửi yêu cầu tới Gemini; mở/tải lại trang không gọi AI.

Muốn bật, tự điền `.env` trên máy của bạn:

```dotenv
GEMINI_ENABLED=true
GEMINI_API_KEY=<key của bạn>
GEMINI_MODEL=<model bạn được quyền sử dụng, hỗ trợ structured JSON>
```

Chạy lại lệnh Compose có `--build`. Không đưa key vào biến `NEXT_PUBLIC_` hoặc Git. Nội dung AI là tư vấn, không thay đổi điểm; private chỉ HR được đọc. Xem [cấu hình và xử lý lỗi AI](docs/deployment.md#phase-7-optional-gemini-operations).

## Kubernetes và tài liệu

**Compose** phù hợp để chạy hằng ngày. **Kubernetes local** dùng cho học triển khai, migration, ingress/TLS và phục hồi backup. Hai môi trường có dữ liệu riêng. Xem [hướng dẫn Kubernetes tiếng Việt](docs/kubernetes.vi.md).

- [Báo cáo Phase 10 và bằng chứng kiểm thử](docs/phase-10-report.vi.md).
- [Kiến trúc và lộ trình phát triển](docs/architecture.md).
- [Database](docs/database.md), [API](docs/api.md), [triển khai](docs/deployment.md).
- [Bảo mật và cấu hình vận hành](docs/phase-9-operations.vi.md).

Web dùng Next.js, API FastAPI và PostgreSQL. Gemini là thành phần tùy chọn. Tài liệu báo cáo từng phase ghi rõ phạm vi đã nghiệm thu và các giới hạn còn lại.
