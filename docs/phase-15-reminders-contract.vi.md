# Phase 15A — Nhắc hạn tự động

Ngày chốt **06/12/2026**, theo ưu tiên người dùng đã chọn. Mục tiêu: khi không mở web, người dùng vẫn được gửi một thông báo nội bộ bền vững cho bước còn cần làm. SSE vận chuyển thay đổi khi đang online; worker riêng tạo tin theo lịch. Không dùng email hoặc thông báo ra dịch vụ ngoài.

## 1. Loại tin và trách nhiệm

| Loại | Người nhận và hạn | Điều kiện dừng |
| --- | --- | --- |
| Công việc | Nhân viên khi đang làm/bổ sung; quản lý khi chờ duyệt/nghiệm thu hoặc đang vướng. Hạn là hạn công việc, không phải SLA duyệt mới được bịa thêm | Xong/hủy, hết cửa sổ thao tác, tài khoản/cặp làm việc không hoạt động, participant chốt/cycle đóng |
| Hỗ trợ sau check-in | Owner ở bước thực hiện; reviewer ở bước SUBMITTED; hạn action đã thống nhất | DONE/CANCELLED, check-in bị hủy, quá hạn xác minh hoặc không còn trong cặp được phép |
| Phiếu phản hồi | Reviewer đã được phân công, hạn nhỏ hơn giữa hạn phiếu và input cutoff | Đã gửi/hủy, không còn đúng tài khoản–hồ sơ, hết cutoff/chốt/đóng |
| Phản hồi kết quả | Nhân viên của hồ sơ PUBLISHED, hạn phản hồi hiệu lực | Đã đọc đúng publication hiện hành, hết thời gian phản hồi hoặc đã chốt/đóng |
| Điều phối cuối kỳ | HR đang hoạt động; một tin cấp kỳ sau hạn xác minh nếu còn participant chưa chốt | Tất cả participant chốt hoặc cycle đóng |

Phạm vi đầu là **CONTINUOUS**. ADMIN không nhận tin công việc/kết quả mới; nếu được phân công phản hồi hợp lệ thì quyền đọc phiếu tiếp tục theo cơ chế phân công có sẵn. HR không nhận payload số đo, bằng chứng, điểm từng nguồn, chat hoặc preparation riêng. Nhắc phản hồi là quyền xem/làm rõ, không ép đồng ý.

15A chưa nhắc riêng số đo chờ xác minh, lịch họp check-in hoặc tự escalates người vắng mặt; các mục đó vẫn có thông báo nghiệp vụ và Việc cần làm. Không báo đã có nhắc mọi loại tác vụ.

## 2. Thời gian, chống trùng và batch

- Mặc định worker kiểm tra **5 phút/lần**, nhắc việc đến hạn trong **24 giờ** và việc quá hạn còn có thể xử lý.
- Receipt gồm loại/bước, object, người nhận, role, deadline, pha sắp hạn/quá hạn và **ngày UTC**. Mỗi pha tối đa một tin/ngày với cùng deadline/role; vượt qua hạn có thể có tin thứ hai trong ngày. Đổi deadline hoặc người giữ bước tạo nghĩa vụ mới.
- Đọc thông báo không xóa receipt hoặc hoàn thành công việc. Ngày sau vẫn có thể được nhắc nếu còn việc; dừng theo trạng thái nghiệp vụ.
- Khi worker ngừng, lần chạy lại chỉ xét tình trạng hiện tại; không gửi bù dồn tất cả ngày đã bỏ lỡ.
- Tối đa 100 tin/lượt, cấu hình 1–200; các ứng viên đã gửi phải bị loại **trước LIMIT**, để lượt sau xử lý tiếp. Thứ tự theo hạn, loại và ID ổn định.
- Không sửa lịch kỳ/actual/điểm hoặc tự gia hạn. Giờ trong production là UTC thật; CLI/HTTP không có tham số giả lập đồng hồ.

## 3. Giao dịch, quyền và vận hành

Worker lấy khóa riêng bằng `pg_try_advisory_xact_lock`, rồi guard tổ chức và active-admin locks theo thứ tự miền hiện có. Quyền/role/trạng thái nguồn được đọc trong giao dịch này. Writer tổ chức hoặc worker khác đang giữ guard thì bỏ lượt và thử lại, không đứng chờ kéo dài. Timeout giới hạn thời gian khóa/truy vấn; giới hạn 200 tin giữ giao dịch hữu hạn.

Audit receipt và notification ghi cùng transaction, `pg_notify` chỉ được phát khi commit. Crash/timeout/lỗi ghi không để receipt đơn độc làm mất tin ở lượt sau. Không dựa vào bộ nhớ process để chống trùng, không chạy scheduler trong mỗi request/API replica. Sau khi quyền đổi, inbox vẫn áp bộ lọc quyền hiện hành của hệ thống.

Receipt nằm trong audit hiện có với action `reminder.sent`, actor hệ thống `null`, metadata chỉ deadline/pha; không đưa nguyên request hoặc nội dung riêng vào audit. Không cần schema mới; head vẫn `20261206_0014`.

Compose có service `reminders` riêng, không có cổng, không nhận key Gemini, một kết nối DB và heartbeat/healthcheck. CLI `--once` chạy một lượt, `--loop` chạy định kỳ. Lỗi chỉ log mã chung, không log DSN/cookie/SQL parameters. Không giữ giao dịch trong lúc ngủ; SIGTERM kết thúc vòng lặp. Không gọi provider hoặc sinh kết quả AI.
