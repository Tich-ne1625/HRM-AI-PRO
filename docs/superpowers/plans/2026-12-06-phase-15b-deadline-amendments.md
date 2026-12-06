# Phase 15B1 — Gia hạn có phê duyệt

Baseline `ffea0ed`, sau 15A đã nghiệm thu. Người dùng yêu cầu tiếp tục triển khai; chọn lát cắt gia hạn với quy tắc trong [contract](../../phase-15b-deadline-contract.vi.md). Không coi yêu cầu này là duyệt thuật toán thay mục tiêu/trọng số giữa kỳ.

| Bước | Đầu ra | Gate |
| --- | --- | --- |
| 1 | Model/migration request bất biến và quyết định một lần | Không sửa dữ liệu cũ; một đề nghị pending/việc; metadata khớp |
| 2 | API có scope, version, replay, cutoff và atomic events/notification | Nhân viên gửi/rút, quản lý duyệt/từ chối; HR/Admin không truy cập |
| 3 | Khung gia hạn trong chi tiết công việc | Hạn gốc/hiệu lực/đề nghị rõ; xem lại trước gửi; chỉ hiện nút đúng quyền |
| 4 | Kiểm chứng, hướng dẫn, báo cáo và nâng cấp có bảo toàn dữ liệu | Test nghiệp vụ/cạnh tranh/rollback, web quality, CI, backup/restore |

**Đã hoàn thành cả bốn bước ngày 06/12/2026.** [CI tại `0470d7a`](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/47669748282) đạt 1.147 backend / 225 web và quality/Docker. Local đạt hồi quy 82, bổ sung migration/quyền 48, năm lượt cạnh tranh và browser 1280/390px. Backup được phục hồi thật; bản chính nâng schema `20261206_0015`, giữ đủ 1.311 dòng cũ; API/web/PostgreSQL/worker healthy.

Xem [hướng dẫn thao tác](../../phase-15b-huong-dan.vi.md) và [báo cáo cùng giới hạn](../../phase-15b-report.vi.md). Chỉ hoàn thành **15B1 gia hạn**. 15B2 thay mục tiêu/cách đo, 15C bàn giao quản lý và 15D pilot cần contract/chính sách và nghiệm thu riêng; không được coi là đã triển khai.
