# Phase 15 — Ngoại lệ văn phòng và vận hành theo tiến trình

Ngày lập **06/12/2026**, baseline **`4c86ae6`**, schema lúc lập `20261206_0014`. Phase 14 đã nghiệm thu local và [CI đạt](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/47642670801). Người dùng chọn ưu tiên **nhắc hạn tự động, chống gửi trùng**. **15A, 15B1 gia hạn, 15B2 chỉ tiêu/trọng số và 15C bàn giao** đã nghiệm thu riêng. 15B2 theo [lựa chọn toàn kỳ, có đồng thuận ngày 09/12](../../phase-15b2-goal-amendments-contract.vi.md); 15C theo chính sách tiếp nhận lịch sử dùng chung, giữ kín nội dung riêng. Đổi cách đo và 15D vẫn ngoài phạm vi đã nghiệm thu.

[Lộ trình tổng thể](../../nang-cap-quan-ly-hieu-suat-lien-tuc.vi.md) · [Contract 15A](../../phase-15-reminders-contract.vi.md) · [Hướng dẫn vận hành](../../phase-15-huong-dan.vi.md).

## 1. Phân chia phạm vi

| Phần | Kết quả dùng được | Điều kiện và giới hạn |
| --- | --- | --- |
| **15A — Nhắc hạn tự động** | Worker riêng tạo thông báo bền vững khi người nhận offline; chống trùng, đúng scope, heartbeat, retry | Đã triển khai và nghiệm thu A0–A5; xem [báo cáo](../../phase-15-report.vi.md) |
| **15B — Đề nghị thay đổi có hiệu lực** | Gia hạn và thay mục tiêu/trọng số có lịch sử, xem trước và đồng thuận | **15B1 gia hạn đã nghiệm thu**, xem [báo cáo](../../phase-15b-report.vi.md). **15B2 chỉ tiêu/trọng số đã nghiệm thu**, xem [báo cáo mới](../../phase-15b2-report.vi.md). Đổi cách đo cần đặc tả/di trú nguồn riêng, chưa triển khai |
| **15C — Bàn giao quản lý** | HR xem trước/xác nhận hiệu lực ngay; chuyển việc chờ và lịch sử dùng chung, biên nhận bất biến | Đã nghiệm thu và nâng bản chính 10/12; [CI 1.219 backend / 233 web](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/48358909871), browser, backup/restore và bảo toàn dữ liệu đạt. Xem [báo cáo](../../phase-15c-report.vi.md). Không bàn giao nội dung riêng hoặc sửa tác giả/kết quả đã chốt |
| **15D — Thử vận hành thực tế** | Bộ 60 hồ sơ/8 phòng/52 kế hoạch CONTINUOUS, đo GET và hướng dẫn P01–P12 | D0/D1/D2 đạt; kiểm tra browser tự động đạt trong phạm vi báo cáo. D3 người dùng thật/D4 chưa đóng; xem [báo cáo](../../phase-15d-report.vi.md) và [hướng dẫn thử](../../phase-15d-huong-dan.vi.md) |

Không sửa ngầm target/policy đang ACTIVE, đổi quản lý bằng thao tác tổ chức cũ hoặc mở lại hồ sơ FINALIZED để làm demo. Khi 15B/15C được triển khai phải có contract và nghiệm thu riêng. Các phần này không phải một danh sách phase cố định mới cho toàn dự án.

## 2. Task của 15A

| Task | Đầu ra | Gate |
| --- | --- | --- |
| A0 | Contract: loại nhắc, người nhận, cutoff, chu kỳ lặp, quyền riêng tư | Đối chiếu writer và khả năng thao tác hiện hành |
| A1 | Bộ chọn ứng viên bằng SQL, batch hữu hạn | Không N+1; loại bản đã nhắc trước LIMIT để không bỏ đói việc phía sau |
| A2 | Receipt xác định + audit + notification + pg_notify trong một transaction | Lặp/chạy cạnh tranh không trùng; lỗi ghi hoặc signal hoàn tác toàn bộ |
| A3 | CLI một lượt và worker loop độc lập API | Không cần người mở web; không truyền giờ giả hoặc key Gemini; retry an toàn, SIGTERM và heartbeat |
| A4 | Hiển thị trong sidebar có sẵn, deep link đúng role | Không thêm tab/menu; đã đọc không hoàn thành nghiệp vụ |
| A5 | Test, hướng dẫn, deploy có đối chiếu dữ liệu và báo cáo | Unit/integration/race, quality, Docker worker, hồi quy CI, bảo toàn dữ liệu |

15A dùng schema hiện có: `audit_logs` làm receipt với UUID xác định, `notifications` lưu inbox. Không thêm migration hoặc đổi head chỉ để chạy lịch. Worker dùng pool tối đa một kết nối, giới hạn batch 100 (tối đa 200), khóa transaction phối hợp với writer; không giữ transaction hay mượn kết nối từ pool trong lúc ngủ.

## 3. Kiểm chứng bắt buộc

- Gửi khi không có SSE/browser; mở lại web vẫn thấy tin; đọc tin rồi chạy lại cùng chu kỳ không gửi trùng.
- Trước/sau hạn, ngày UTC mới, đổi deadline/role, nhiều batch và khởi động lại process.
- Hai worker cùng chạy, writer đang giữ khóa, audit/notification/signal thất bại; không có trạng thái nửa ghi.
- Tài khoản bị khóa/đổi role, không còn thuộc cặp quản lý–nhân viên, việc đã xong/hủy, participant đã chốt hoặc cycle đã đóng.
- Hết cutoff không nhắc người thực hiện thao tác đã bị khóa; HR chỉ nhận tin điều phối cấp kỳ, không nội dung nguồn/chấm điểm riêng.
- Hành động hỗ trợ nhắc người giữ bước hiện tại; phản hồi dùng hạn hiệu lực; đã đọc đúng publication dừng nhắc đọc bản đó.
- Hàng đợi lọc receipt trước LIMIT; không chỉ quét lặp 100 bản đã gửi rồi bỏ qua các bản phía sau.
- Không gọi Gemini, tự công bố/chốt, tự phê duyệt, trừ điểm hoặc tạo đồng thuận.

## 4. Bàn giao và bước tiếp

**15A đã hoàn thành A0–A5:** 32 test riêng, 522 hồi quy local, năm lượt cạnh tranh, browser bốn role, phục hồi backup và đối chiếu dữ liệu đều đạt. [CI nghiệm thu tại `b4042ed`](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/47652873656) đạt 1.117 test backend cùng quality/frontend/Docker; bản chính và demo đã healthy. Chi tiết và giới hạn ở [báo cáo](../../phase-15-report.vi.md).

Toàn Phase 15 vẫn chưa hoàn thành. **15B1 gia hạn đã hoàn thành** theo [contract](../../phase-15b-deadline-contract.vi.md), [báo cáo](../../phase-15b-report.vi.md) và [CI tại `0470d7a`](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/47669748282): 1.147 backend / 225 web. **15B2 chỉ tiêu/trọng số đã hoàn thành** theo [báo cáo mới](../../phase-15b2-report.vi.md) và [CI runtime `2703528`](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/48248537148): 1.184 backend / 229 web, browser, backup/restore và bảo toàn dữ liệu bản chính đạt. **15C đã hoàn thành C1–C5** theo [báo cáo bàn giao](../../phase-15c-report.vi.md), schema 0017. **15D đã chuẩn bị dữ liệu, kiểm thử và đo tải** theo [báo cáo](../../phase-15d-report.vi.md); bước tiếp là người dùng thực hành/ghi phản hồi và xử lý lỗi trước khi đóng pilot. Đổi cách đo vẫn cần đặc tả/di trú nguồn riêng.
