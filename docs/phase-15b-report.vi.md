# Báo cáo Phase 15B1 — gia hạn công việc có phê duyệt

Baseline `ffea0ed`, ngày triển khai **06/12/2026**. Phạm vi: đề nghị gia hạn của người thực hiện → quyết định của quản lý trực tiếp → cập nhật hạn hiệu lực, giữ hạn gốc và lịch sử. Xem [contract](phase-15b-deadline-contract.vi.md) và [hướng dẫn thực hành](phase-15b-huong-dan.vi.md).

**Trạng thái: đang kiểm chứng và đóng gói; chưa tuyên bố hoàn thành release.**

## Kết quả triển khai

- Bảng đề nghị riêng, một đề nghị đang chờ mỗi công việc; trường đề nghị bất biến và quyết định chỉ ghi một lần, có bảo vệ tại database.
- Nhân viên gửi/rút; quản lý hiện tại đồng thời là người nghiệm thu mới được duyệt/từ chối. Không có quyền duyệt thay cho HR/Admin.
- Kiểm tra cutoff, trạng thái, phiên bản và replay; deadline, lịch sử, audit, thông báo cùng transaction. Lỗi phát tín hiệu phải hoàn tác quyết định và hạn.
- Khung gia hạn trong chi tiết công việc hiện có, xem lại trước khi gửi; lịch sử có người gửi/người duyệt/người xử lý, hạn gốc và hạn hiệu lực. Nút thao tác theo quyền trả từ server.
- Sidebar sẵn có nhận thông báo và việc chờ duyệt. Bộ nhắc 15A đọc hạn hiệu lực mới sau khi phê duyệt; không xóa tin cũ hoặc dấu đọc.
- Migration `20261206_0015` thêm bảng và mở rộng loại sự kiện, không backfill công việc cũ. Hạ migration bị từ chối nếu đã có lịch sử đề nghị.

## Bằng chứng đang hoàn tất

Đợt hồi quy local đầu tiên đạt **82 test**. Web đạt **225/225**, gồm hai test luồng xem lại/xác nhận theo role; Ruff và mypy sạch trên 159 file nguồn. Đang kiểm chứng bổ sung migration, build cuối, browser, backup/restore và CI. Các con số nghiệm thu cuối sẽ được cập nhật sau khi chạy xong, không cộng các lần chạy trùng thành số test độc lập.

## Giới hạn

Đây là **15B1**, không phải toàn bộ Phase 15. Chưa có thay target/trọng số/cách đo giữa kỳ (15B2), bàn giao quản lý (15C), pilot người dùng và đánh giá hiệu quả doanh nghiệp (15D). Chỉ gia hạn, không rút ngắn hạn bằng một quyết định của quản lý. Không thay lịch workflow, số đo hoặc công thức tính điểm; không dùng AI duyệt hoặc chấm điểm. Không gọi Gemini thật trong lượt này.
