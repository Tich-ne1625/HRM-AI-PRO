# Phase 15B2 — Điều chỉnh mục tiêu có đồng thuận

Baseline `26efd2c`; [quy tắc đã chọn](../../phase-15b2-goal-amendments-contract.vi.md): target mới áp dụng toàn kỳ sau khi quản lý gửi và nhân viên xác nhận. Không thay cách đo hoặc chia giai đoạn.

| Bước | Đầu ra | Gate |
| --- | --- | --- |
| 1 | Model/migration bất biến và bộ phân giải mục tiêu hiệu lực | Không sửa goal/rule/snapshot cũ; một pending/plan; schema tương đương |
| 2 | Preview số học chính xác, đề nghị và quyết định có version/replay | Scope, cutoff, chống tự xác nhận, stale nguồn và rollback/cạnh tranh |
| 3 | Kế hoạch/sổ đo/kết quả/AI thống nhất mục tiêu hiện hành | Actual và liên kết nguồn không đổi; snapshot cũ giữ nguyên; hash mới |
| 4 | Khung điều chỉnh trong cửa sổ kế hoạch và sidebar | Xem trước → xác nhận; nút theo role; không thêm menu hoặc trang chuyển tiếp |
| 5 | Kiểm chứng, hướng dẫn, CI và nâng bản chính có backup/restore | Numeric/regression/race, web/browser, preservation, báo cáo đúng scope |

Trạng thái: đang triển khai. Chưa tuyên bố hoàn thành 15B2 hoặc toàn Phase 15.
