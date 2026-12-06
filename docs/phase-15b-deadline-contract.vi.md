# Phase 15B1 — Đề nghị gia hạn công việc

Phạm vi triển khai theo yêu cầu tiếp tục ngày 06/12/2026: **gia hạn công việc**, chưa thay mục tiêu, trọng số, phương pháp đo hoặc bàn giao quản lý. Dùng lại cửa sổ công việc và sidebar Thông báo.

## Quy trình và quyền

1. Người thực hiện công việc gửi hạn đề nghị và lý do. Quản lý không tự tạo đề nghị để tự duyệt; HR/Admin không có quyền đọc hay xử lý nội dung riêng này.
2. Quản lý trực tiếp đang phụ trách, đồng thời là reviewer của công việc, duyệt đúng hạn đã đề nghị hoặc từ chối kèm lý do. Không tự sửa hạn đề nghị khi duyệt.
3. Người đề nghị có thể rút khi cửa sổ thao tác còn mở. Mỗi việc chỉ có một đề nghị đang chờ. Việc vẫn tiếp tục theo hạn hiện hành trong lúc chờ.
4. Chỉ duyệt mới cập nhật hạn hiệu lực; hạn gốc, các hạn trước và quyết định được giữ trong lịch sử. Gia hạn sau khi đã trễ không xóa dấu vết trễ trước đó.

## Điều kiện

- Chỉ kỳ CONTINUOUS ACTIVE, kế hoạch đã duyệt/nhân viên đã xác nhận, chưa chốt participant và còn trước input cutoff.
- Việc phải ở TODO/IN_PROGRESS/CHANGES_REQUESTED. Không gia hạn việc PROPOSED, đã nộp chờ nghiệm thu, đã nghiệm thu hoặc đã hủy.
- Hạn mới phải sau hạn hiện hành, sau giờ thực khi gửi **và khi duyệt**, nằm trong ngày bắt đầu/kết thúc kỳ theo timezone của kỳ. Không nới input cutoff hoặc thời gian xác minh.
- Đề nghị đang chờ mất khả năng xử lý khi điều kiện trên không còn đúng; vẫn hiện lịch sử và giải thích bị khóa. Không coi đó là hạn đã được duyệt.
- Khi quyền/cặp quản lý thay đổi, kiểm tra lại scope. Người duyệt phải đúng người đã nhận đề nghị; bàn giao cần luồng riêng.

## Tính đúng và lưu trữ

- Shared organization guard → user/session authorization và CSRF → cycle/participant/plan/work locks theo thứ tự hiện có. Kiểm tra expected_version, idempotency và hạn nguồn hiện hành.
- Gửi, duyệt, từ chối, rút đều tăng version của công việc; audit/event/notification cùng transaction. Lỗi bất kỳ hoàn tác toàn bộ. Replay cùng nội dung không nhân đôi, khác nội dung với cùng request ID trả 409.
- Request giữ bất biến tác giả, người nhận, hạn cũ/mới, lý do và thời điểm. Quyết định chỉ được ghi một lần; không sửa/xóa lịch sử. Partial unique index bảo vệ một request PENDING mỗi việc.
- Hạn gốc được suy ra từ request đầu tiên; việc cũ chưa có request dùng hạn đang có. Không backfill hoặc sửa dữ liệu công việc cũ.
- Worker 15A tự đọc hạn hiệu lực mới; không đánh dấu đã đọc, tự hoàn thành việc hay thay đổi điểm. KPI và bằng chứng không được sửa bởi luồng này.

## Kiểm chứng và bàn giao

Migration mới chỉ thêm request/history và mở rộng loại WorkEvent. Kiểm chứng migration/metadata, quyền, CSRF, replay, stale version, cạnh tranh, lỗi transaction, cửa sổ thời gian và UI trong cửa sổ đang có trước khi nâng bản chính có backup. Báo riêng phạm vi B1; phần thay baseline/target và handover chưa được triển khai.
