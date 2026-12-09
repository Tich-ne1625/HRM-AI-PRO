# Báo cáo Phase 15C — bàn giao quản lý

Baseline `8faa8b8`, ngày 09/12/2026. **Đang kiểm chứng, chưa nghiệm thu hoặc nâng bản chính.** Chính sách quyền lịch sử đã được người dùng chọn rõ ràng theo [contract](phase-15c-handover-contract.vi.md).

Đã xây dựng preview và xác nhận bàn giao do HR thực hiện, biên nhận bất biến, chuyển trách nhiệm đang mở, kết thúc đề nghị chưa duyệt bằng SUPERSEDED và phân công mới cho phiếu MANAGER chưa gửi khi còn hợp lệ. Giữ nguyên tác giả, nguồn số và nội dung riêng. Giao diện dùng hồ sơ/cửa sổ chi tiết và sidebar thông báo hiện có.

Migration `20261209_0017` thêm `manager_handovers`, liên kết nullable trên thông báo và đề nghị KPI/gia hạn. Ngoại lệ đổi chủ thể hỗ trợ yêu cầu biên bản khớp đầy đủ ID, phiên bản và hai chủ thể; không mở quyền sửa nội dung hoặc danh tính số đo. Khi đã có biên bản, downgrade bị chặn.

Kết quả kiểm chứng, CI, browser và bảo toàn dữ liệu sẽ ghi từ log chạy thực tế. Không dùng provider giả hoặc dữ liệu demo để khẳng định hiệu quả doanh nghiệp hay chất lượng Gemini live. Phase 15D và thay cách đo vẫn chưa nghiệm thu.

[Hướng dẫn từng vai trò](phase-15c-huong-dan.vi.md) · [Kế hoạch](superpowers/plans/2026-12-09-phase-15c-manager-handover.md)
