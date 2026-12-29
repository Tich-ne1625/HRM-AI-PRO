# Phase 15D — quy tắc thử vận hành

Ngày 10/12/2026, baseline `60e1d82`, schema `20261209_0017`. Đây là kiểm chứng vận hành của các chức năng đã có, không thay công thức điểm, quyền, cutoff hay chính sách bàn giao.

## Phạm vi

- Bộ dữ liệu **riêng**: 60 hồ sơ (8 quản lý, 52 nhân viên), 8 phòng, 62 tài khoản gồm HR/Admin. Chỉ 52 nhân viên có quản lý hợp lệ được đưa vào kỳ CONTINUOUS; không tự đánh giá quản lý chưa có cấp trên.
- Kế hoạch được gửi, duyệt, xác nhận và kích hoạt bằng service hiện hành; công việc có đầu ra/chuẩn nghiệm thu, số đo có nguồn và quyết định xác minh, check-in và hỗ trợ có người giữ bước. Không chèn sẵn điểm tổng hoặc câu trả lời AI.
- Tên/email hư cấu; chạy trong database `_test` độc lập. Seeder từ chối dữ liệu có sẵn, giao dịch nguyên tử, khóa chống hai lượt nạp cùng lúc. Chạy lại đúng marker không reset mật khẩu, tiến độ hoặc lịch sử.
- Không dùng `expand_demo` LEGACY để giả thành quy trình CONTINUOUS; không seed, thay `.env` hoặc chạy tải trên bản chính.

## Các gate

| Gate | Điều kiện |
| --- | --- |
| D0 — đặc tả | Quy mô, vai trò, kịch bản, cách đo và giới hạn được ghi rõ |
| D1 — dữ liệu vận hành | Đúng số lượng/phân công; dữ liệu qua service và constraints; pending không tính vào actual; không còn session CLI hoạt động; repeat/rollback/refusal đạt |
| D2 — tải có giới hạn | HTTP thật qua web proxy, cùng tập request ở mức 1/4/8 đồng thời; warm-up và đăng nhập ngoài thời gian đo; ghi p50/p95/p99, lỗi và throughput; tối đa 8 worker, timeout, không gọi AI |
| D3 — chức năng và người dùng | Kiểm tra role, thông báo, stale, gia hạn, đổi KPI, bàn giao, tài khoản khóa, check-in; có phiếu ghi nhận thao tác của người thử |
| D4 — kết luận | Ghi môi trường và số đo thật, liên kết bằng chứng, phân biệt tự động với phản hồi người dùng; chỉ đóng pilot khi đã có phiên thử và lỗi quan trọng được xử lý |

Mục tiêu thử ban đầu cho lượt GET cục bộ: p95 ≤ 1.500 ms tại 8 request đồng thời, không có lỗi HTTP ngoài dự kiến. Đây là ngưỡng kiểm tra của dự án trên máy ghi trong báo cáo, không phải SLA hoặc cam kết năng lực doanh nghiệp. Không đồng nhất 60 hồ sơ với 60 người dùng đồng thời. Không suy từ GET benchmark sang tốc độ AI, kết quả SSE hay thời gian thao tác của con người.

## Phiên thử và ngoại lệ

Người thử có thể tự đổi các role ở lượt đầu; một người đổi nhiều role không được ghi là nhiều người tham gia. Phiên có người dùng khác cần ghi số người thật, ngày, role, số bước hoàn thành, lỗi và phản hồi. Không gửi lời mời hay tin nhắn cho người khác thay người dùng.

Tình huống khóa tài khoản/bàn giao chỉ thực hiện trên tài khoản hư cấu của stack riêng, mở khóa sau thử. Không giả ngày hệ thống để đi qua kỳ: nhập số → xác minh → công bố căn cứ → thời gian phản hồi tối thiểu → HR chốt phải theo lịch thật. Kỳ đang nhập số không thể cùng lúc được trình bày là đã nghiệm thu bước chốt. Các kiểm thử tự động lịch/cutoff hiện có là bằng chứng contract, không thay phiên vận hành theo thời gian thực.

AI tắt trong fixture và benchmark. Nghiệm thu Gemini live, nếu làm sau, phải ghi riêng model, thời gian, kết quả thực tế và không đưa nội dung riêng của người khác vào hội thoại. Không coi dữ liệu hư cấu hoặc provider giả là bằng chứng chất lượng AI hay hiệu quả doanh nghiệp.
