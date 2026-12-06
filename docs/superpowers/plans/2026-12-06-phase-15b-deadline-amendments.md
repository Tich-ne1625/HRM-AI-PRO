# Phase 15B1 — Gia hạn có phê duyệt

Baseline `ffea0ed`, sau 15A đã nghiệm thu. Người dùng yêu cầu tiếp tục triển khai; chọn lát cắt gia hạn với quy tắc trong [contract](../../phase-15b-deadline-contract.vi.md). Không coi yêu cầu này là duyệt thuật toán thay mục tiêu/trọng số giữa kỳ.

| Bước | Đầu ra | Gate |
| --- | --- | --- |
| B1 | Model/migration request bất biến và quyết định một lần | Không sửa dữ liệu cũ; một đề nghị pending/việc; metadata khớp |
| B2 | API có scope, version, replay, cutoff và atomic events/notification | Nhân viên gửi/rút, quản lý duyệt/từ chối; HR/Admin không truy cập |
| B3 | Khung gia hạn trong chi tiết công việc | Hạn gốc/hiệu lực/đề nghị rõ; xem lại trước gửi; chỉ hiện nút đúng quyền |
| B4 | Kiểm chứng, hướng dẫn, báo cáo và nâng cấp có bảo toàn dữ liệu | Test nghiệp vụ/cạnh tranh/rollback, web quality, CI, backup/restore |

Trạng thái: đang triển khai. 15B2 thay mục tiêu/cách đo và 15C bàn giao quản lý cần contract và nghiệm thu riêng.
