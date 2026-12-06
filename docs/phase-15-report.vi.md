# Phase 15A — Báo cáo nhắc hạn tự động

Ngày kiểm chứng: **06/12/2026**. Baseline Phase 14: `4c86ae6`. Phạm vi người dùng chọn: **nhắc hạn tự động, chống gửi trùng**. [Kế hoạch](superpowers/plans/2026-12-06-phase-15-operational-workflows.md) · [Contract](phase-15-reminders-contract.vi.md) · [Hướng dẫn thao tác](phase-15-huong-dan.vi.md).

## Kết quả chức năng

Worker riêng tạo tin trong sidebar Thông báo hiện có, kể cả khi người nhận offline. Năm nhóm gồm công việc, hành động hỗ trợ, phiếu phản hồi, quyền đọc/phản hồi kết quả đã công bố và HR điều phối hồ sơ còn mở sau hạn xác minh. Người nhận theo bước hiện hành; HR không nhận nội dung nguồn riêng và không nhập/xác minh số thay quản lý. Đọc tin không hoàn thành công việc hoặc tạo đồng thuận với đánh giá.

Receipt UUID xác định lưu trong audit; receipt, notification và tín hiệu realtime cùng transaction. Lặp lệnh, chạy đồng thời hoặc khởi động lại không nhân đôi tin trong cùng pha/ngày UTC/deadline/role. Batch lọc tin đã gửi trước LIMIT, mặc định 100, tối đa 200. Không giữ transaction trong lúc ngủ. Không tự đổi deadline, baseline, điểm, trạng thái nghiệp vụ hay gọi Gemini.

## Bằng chứng kiểm chứng

| Hạng mục | Kết quả đã ghi nhận |
| --- | --- |
| Bộ kiểm tra 15A bản cuối | 32 test đạt, gồm 9 unit và 23 integration; batch 100 tin không N+1, đổi ngày/hạn, mất quản lý, LEGACY và lỗi ghi receipt |
| Lặp cạnh tranh | 5/5 lượt đạt: hai worker cùng chạy chỉ tạo một tin; writer giữ guard thì trả busy, không deadlock |
| Hồi quy mở rộng local | 522 test đạt: unit, nhắc hạn, thông báo, công việc, tiến trình, kết quả cuối kỳ/quyền và quản trị tài khoản |
| Unit heartbeat và cấu hình bản cuối | 9 test đạt; kiểm tra health không import ORM, settings ứng dụng hay provider |
| Chất lượng mã | Ruff sạch; mypy sạch 158 source files |
| CI nghiệm thu `b4042ed` | **1.117 test backend đạt**, Ruff/mypy đạt; frontend và Docker smoke/persistence đều đạt trong [workflow 47652873656](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/47652873656) |
| Docker demo riêng | Cổng web/API 13079/18079; seed hư cấu qua service nghiệp vụ, giờ thực, Gemini tắt; 4 tin nhắc, lượt sau 0 tin mới |
| Khởi động lại worker demo | Healthy; vẫn 4 receipt/4 tin và 2 tin đã đọc, lệnh `--once` trả 0 tin mới |
| Trình duyệt thực | Đủ 4 role; employee 3 tin, manager 1 tin, HR/Admin 0 tin việc riêng; lưu đã đọc và chỉ một dialog chi tiết |
| Bố cục | Ảnh tại 1280 và 390 px, không tràn ngang; không lỗi JavaScript runtime |
| Backup trước cập nhật | 285.622 byte, 49 bảng, 1.311 bản ghi; phục hồi thực vào DB riêng và đối chiếu toàn bộ cột/bản ghi đạt |
| Schema | Giữ `20261206_0014`, không thêm migration |
| Bản chính sau cập nhật | API/web/PostgreSQL/worker đều healthy; đối chiếu đủ 49 bảng/1.311 bản ghi giữ nguyên trước khi bật worker; lượt worker đầu 0 tin mới vì dữ liệu chính chưa thuộc điều kiện nhắc |

Một lỗi vận hành phát hiện trong quá trình thử: healthcheck ban đầu tải toàn bộ thư viện nên vượt timeout khi worker bị giới hạn 0,5 CPU. Đã chuyển sang đọc heartbeat chỉ dùng thư viện chuẩn; demo với giới hạn CPU/RAM đó đã healthy. Worker có giới hạn RAM 192 MB, một kết nối DB, không có cổng và không nhận key AI/signing key.

Artifacts local nằm trong `.superpowers/phase15/`: log/XML test, `browser/report.json`, ảnh các role, và `release/` chứa backup cùng fingerprint. Chúng không được commit; không đưa `.env`, cookie hoặc dữ liệu riêng vào báo cáo.

## Trạng thái bàn giao

**Phase 15A đã hoàn thành trong phạm vi contract.** Mã ứng dụng được đẩy tại `0eb84c8`, contract test được cập nhật tại `b4042ed`; [CI nghiệm thu đúng commit `b4042ed`](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/47652873656) đạt cả backend/frontend/Docker. Hồi quy local, bộ test cuối, năm lượt cạnh tranh và đối chiếu dữ liệu bản chính đều đạt. Bản chính cổng 3000 và demo cổng 13079 đã chạy healthy; giữ nguyên `.env`, tài khoản, mật khẩu và dữ liệu cũ.

[CI lượt đầu](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/47649243069) phát hiện smoke test chưa cập nhật danh sách service. Đã sửa và kiểm tra worker chạy non-root, dependency/healthcheck đúng, không mở cổng và chỉ nhận biến môi trường cần thiết; 15 kiểm tra liên quan đạt local trước khi CI nghiệm thu lại thành công. Không có thay đổi logic ứng dụng trong bản sửa test này.

Phần này triển khai cho Docker Compose. Kubernetes scheduler, email/push ngoài hệ thống và benchmark tải doanh nghiệp chưa thuộc phạm vi. Demo dùng bộ dữ liệu quy trình Phase 12 để kiểm tra nhắc hạn trên tiến trình có thật trong hệ thống; không giả giờ hoặc thay dữ liệu tại cổng 3000 để ép có tin.

**Toàn Phase 15 chưa hoàn thành:** 15B thay đổi hạn/mục tiêu, 15C bàn giao quản lý và 15D pilot vẫn là kế hoạch cần contract/nghiệm thu riêng. Kiểm chứng nhắc hạn không xác nhận khả năng kết nối hoặc chất lượng tư vấn Gemini thật.
