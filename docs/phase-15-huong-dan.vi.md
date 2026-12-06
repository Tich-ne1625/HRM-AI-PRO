# Phase 15A — Cách dùng nhắc hạn tự động

Nhắc hạn hiển thị ngay trong **Thông báo** ở sidebar hiện có. Không cần để trang web mở: worker ghi tin vào database, lần đăng nhập sau vẫn xem được.

## Người dùng thao tác thế nào?

1. Mở Thông báo và tìm tin bắt đầu bằng **Nhắc hạn** hoặc **Nhắc điều phối**.
2. Bấm tin để mở đúng công việc, check-in/hỗ trợ, phiếu phản hồi hoặc hồ sơ kết quả.
3. Xem người đang giữ bước và hạn hiện hành trên màn hình, rồi thực hiện thao tác được phép.
4. Đã đọc tin chỉ làm mất dấu chưa đọc. Việc hoàn thành khi bạn thực sự nộp/gửi/xác minh hoặc xử lý bước tương ứng.

Nhân viên được nhắc việc của mình. Quản lý được nhắc việc đang chờ mình xử lý. HR chỉ được nhắc điều phối các hồ sơ cuối kỳ còn mở, không được nhập/xác minh số thay quản lý. Đã đọc kết quả không có nghĩa đồng ý đánh giá.

Mặc định kiểm tra mỗi 5 phút; việc đến hạn trong 24 giờ được xét. Cùng bước/người/hạn không bị gửi lặp mỗi 5 phút. Qua hạn có thể có tin mới; ngày UTC tiếp theo vẫn có thể nhắc nếu chưa xử lý. Khi đã hoàn tất/chốt/đóng hoặc mất quyền thì dừng.

## Chạy bằng Docker

Tại thư mục `hrm-ai`:

```powershell
docker compose --env-file .env up --build --detach --wait
docker compose --env-file .env ps reminders
docker compose --env-file .env logs --tail 20 reminders
```

Service `reminders` báo healthy khi vòng lặp hoạt động. Log chỉ ghi số tin đã tạo, không in nội dung riêng. `sent: 0` là bình thường khi không có việc phù hợp, đang trong kỳ LEGACY hoặc các tin hôm nay đã gửi.

Muốn kiểm tra ngay một lượt:

```powershell
docker compose --env-file .env exec reminders python -m app.cli.send_reminders --once
```

Nếu vòng lặp khác đang xử lý, lệnh có thể trả `busy`; lượt sau tự thử lại. Chạy lệnh nhiều lần không nhân đôi tin. Không đổi hạn/kỳ chính để ép xuất hiện thông báo.

Ba cấu hình tùy chọn đã có trong `.env.example`: `REMINDER_INTERVAL_SECONDS=300`, `REMINDER_WINDOW_HOURS=24`, `REMINDER_BATCH_SIZE=100`. Không cần thay `.env` đang dùng để nhận mặc định. Giữ key Gemini trong cấu hình API; worker không dùng nó.

Tạm dừng hoặc chạy lại worker:

```powershell
docker compose --env-file .env stop reminders
docker compose --env-file .env up --detach --wait reminders
```

Dừng worker không xóa thông báo đã tạo. Phần quyền, thông báo nghiệp vụ và Việc cần làm vẫn hoạt động. Không dùng `down -v` để cập nhật code. Các bước đổi mục tiêu hoặc bàn giao quản lý chưa thuộc 15A; xem [kế hoạch Phase 15](superpowers/plans/2026-12-06-phase-15-operational-workflows.md).

## Demo riêng để nhìn thấy nhắc hạn

Bản demo dùng dữ liệu hư cấu, giờ thực và cửa sổ nhắc 72 giờ để bao gồm các việc mẫu đến hạn trong ba ngày. Không thay đổi kỳ hay dữ liệu tại cổng 3000.

```powershell
docker compose --project-name insighthr-phase15-acceptance --env-file infrastructure/docker/phase15.env.example -f infrastructure/docker/phase15-test.compose.yml up --build --detach --wait
```

Mở **http://localhost:13079/login**, chọn dùng tài khoản riêng. Mật khẩu mẫu đều là **`1`**:

| Tài khoản | Thực hành |
| --- | --- |
| `care01.demo@example.com` | Mở Thông báo → nhắc việc/hỗ trợ → xem đúng việc đang chờ mình |
| `care.manager.demo@example.com` | Mở Thông báo → nhắc hành động hỗ trợ của quản lý |
| `hr.demo@example.com` | Điều phối kỳ; không nhận nội dung việc riêng. Tin điều phối chỉ xuất hiện sau hạn xác minh khi còn hồ sơ mở |
| `admin.demo@example.com` | Quản trị tài khoản; không nhận nhắc việc riêng của nhân viên/quản lý |

Seed chỉ chạy trên DB riêng có tên kết thúc `_test`; chạy lại giữ dữ liệu demo và không nhân đôi seed. Worker demo kiểm tra mỗi 10 giây, bản chính mặc định mỗi 5 phút. Nhắc tiếp theo chỉ xuất hiện khi đủ điều kiện chống trùng, không phải cứ 10 giây có một tin mới. Bản cập nhật này có worker cho **Docker Compose**; cấu hình Kubernetes cũ chưa tự có scheduler tương ứng.
