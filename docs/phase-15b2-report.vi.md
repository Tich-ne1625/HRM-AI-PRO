# Báo cáo Phase 15B2 — mục tiêu KPI có đồng thuận

Ngày 09/12/2026. Baseline `26efd2c`. **Đang kiểm chứng; chưa nghiệm thu hoặc nâng bản chính.**

Đã triển khai cơ chế quản lý đề nghị → nhân viên chấp nhận/từ chối → áp dụng chỉ tiêu/trọng số mới cho **toàn kỳ** theo lựa chọn người dùng. Đề nghị đang chờ chưa thay mục tiêu. Giữ nguyên nguồn số, cách đo và lịch sử; các reader kế hoạch/sổ đo/căn cứ kết quả/ngữ cảnh AI dùng chung mục tiêu hiệu lực. Giao diện đặt trong cửa sổ kế hoạch, thông báo và việc cần làm dùng sidebar có sẵn.

## Phạm vi kiểm chứng

Kết quả sẽ ghi từ log chạy thực tế: numeric, phân quyền, replay/CSRF, stale preview, cạnh tranh, rollback, migration, web/browser, full CI và backup/restore/bảo toàn dữ liệu. Không dùng kiểm thử offline để khẳng định Gemini live hoạt động.

Migration `20261209_0016` thêm `work_goal_amendments`, partial unique một pending/kế hoạch và trigger lịch sử bất biến; không backfill goal/rule/source cũ. Khi có lịch sử, downgrade bị chặn để tránh xóa đồng thuận; cần sửa tiến hoặc phục hồi backup theo quy trình.

## Giới hạn

Đây là lát cắt chỉ tiêu/trọng số của 15B2. Đổi cách đo, chia giai đoạn, chuyển KPI, bàn giao quản lý 15C và pilot thực tế 15D chưa triển khai/nghiệm thu. Không tự suy ra hiệu quả doanh nghiệp từ dữ liệu demo hư cấu.

[Hướng dẫn thao tác](phase-15b2-huong-dan.vi.md) · [Contract](phase-15b2-goal-amendments-contract.vi.md) · [Kế hoạch](superpowers/plans/2026-12-09-phase-15b2-goal-amendments.md)
