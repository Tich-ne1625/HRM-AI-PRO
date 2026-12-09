# Điều chỉnh mục tiêu KPI giữa kỳ

Chức năng dùng khi phạm vi công việc đã thay đổi và hai bên cần thống nhất lại **chỉ tiêu hoặc trọng số**. Ví dụ: đã xác minh 40 hồ sơ, chỉ tiêu 100 → 80; sau khi nhân viên chấp nhận, điểm hoàn thành KPI là 50% cho cả kỳ. Các nguồn 40 hồ sơ vẫn giữ nguyên, không nhập lại. Điểm KPI này chưa phải kết quả cuối kỳ: kết quả còn phụ thuộc policy và phản hồi hợp lệ của kỳ.

## 1. Quản lý gửi đề nghị

1. Đăng nhập **Quản lý**, vào **Công việc → Kế hoạch & mục tiêu**, mở kế hoạch của nhân viên.
2. Trong tab **Nội dung**, mở **Điều chỉnh mục tiêu KPI**. Nhập chỉ tiêu/trọng số mới và lý do thực tế. Tổng trọng số của tất cả KPI phải đúng 100%.
3. Bấm **Xem trước tác động**. Đọc từng KPI: số đã xác minh, nguồn số, chỉ tiêu/trọng số trước–sau và phần điểm KPI thay đổi.
4. Kiểm tra xong mới bấm **Xác nhận gửi đề nghị điều chỉnh**. Lúc này trạng thái là **Chờ nhân viên xác nhận**; mục tiêu đang dùng chưa thay đổi.
5. Trong lúc chờ, quản lý có thể chọn **rút đề nghị**, ghi lý do, xem lại rồi xác nhận. Muốn sửa nội dung đã gửi, rút và gửi đề nghị mới để giữ lịch sử rõ ràng.

## 2. Nhân viên xem và quyết định

1. Đăng nhập **Nhân viên**, mở thông báo đề nghị điều chỉnh hoặc việc cần xác nhận trong sidebar. Hệ thống mở đúng cửa sổ kế hoạch.
2. Đọc lý do, chỉ tiêu cũ/mới và tác động lúc quản lý gửi. Nhân viên không có ô sửa chỉ tiêu và không phải tự nhớ mã kế hoạch.
3. Nếu đồng ý, nhập lý do xác nhận, chọn **chấp nhận mục tiêu mới**, bấm **Xem trước tác động** để lấy số đã xác minh mới nhất.
4. Đọc lại tác động hiện hành rồi bấm **Xác nhận chấp nhận mục tiêu mới**. Từ thời điểm này, mục tiêu mới áp dụng cho **cả kỳ**; kế hoạch, sổ đo và căn cứ tính kết quả cùng sử dụng nó.
5. Nếu chưa đồng ý, chọn **từ chối điều chỉnh**, ghi lý do, xem lại và xác nhận. Mục tiêu hiện hành giữ nguyên; quản lý nhận thông báo để trao đổi và có thể gửi đề nghị khác.

Nếu có số mới sau khi đã xem trước, hệ thống yêu cầu đọc lại. Giữ nguyên bản nhập, kiểm tra số vừa cập nhật, bấm **dùng phiên bản hiện hành**, rồi xem trước lại. Không bấm liên tục để cố áp dụng bản cũ.

## 3. Xem lịch sử và giới hạn

- **Đã áp dụng mục tiêu mới**: hai bên đã đồng thuận. Mở lịch sử để xem tác động tại lúc nhân viên xác nhận; mục **Tác động lúc quản lý gửi** giữ riêng bản trước đó.
- **Nhân viên đã từ chối / Quản lý đã rút đề nghị**: đề nghị đó không đổi mục tiêu. Muốn đổi cần đề nghị mới.
- Chưa đủ dữ liệu thì hiển thị thiếu dữ liệu, không tự xem là 0 và không đưa ra điểm KPI tổng.
- Khi KPI đã chạm trần điểm theo policy của kỳ, giảm chỉ tiêu có thể không tăng điểm nữa. Hệ thống giữ nguyên trần; xem phần đóng góp điểm trước–sau để hiểu tác động.
- Giữ nguyên số đo, cách đo, đơn vị, nguồn, mốc nghiệm thu, revision kế hoạch gốc, snapshot/check-in và hội thoại cũ. Muốn quay lại chỉ tiêu ban đầu cũng cần hai bên xác nhận đề nghị mới.
- Chỉ xử lý trong kỳ CONTINUOUS đang ACTIVE, kế hoạch đã duyệt/xác nhận, trước hạn nhập số và chưa chốt. Chức năng không tự gia hạn kỳ hoặc mở lại kết quả đã khóa.
- HR điều phối, Admin quản trị; không có nút xem/xử lý đề nghị riêng này. AI chỉ đọc ngữ cảnh hợp lệ hiện hành, không thay người dùng gửi hoặc chấp nhận.

## 4. Demo độc lập

Compose riêng: `infrastructure/docker/phase15b2-test.compose.yml`, cấu hình công khai không có khóa AI: `infrastructure/docker/phase15b2.env.example`. Demo dùng dữ liệu hư cấu, volume riêng, web **http://localhost:13099**, API **http://localhost:18099**. Không dùng `.env` của bản chính cho demo này.

Từ thư mục gốc dự án:

```powershell
docker compose --project-name insighthr-phase15b2-acceptance --env-file infrastructure/docker/phase15b2.env.example -f infrastructure/docker/phase15b2-test.compose.yml up -d --build --wait
```

Tài khoản `care.manager.demo@example.com` và `care01.demo@example.com`, mật khẩu demo **`1`**. Mở kế hoạch cùng nhân viên để thử chuỗi quản lý đề nghị → nhân viên nhận thông báo → xem trước → chấp nhận → kiểm tra sổ đo. Có thể chọn KPI SUM **Yêu cầu hỗ trợ đã được xác minh**, đổi chỉ tiêu **100 → 80** nếu chưa đổi, giữ trọng số và các KPI khác, để dễ thấy điểm thay đổi. Đọc [báo cáo kiểm chứng](phase-15b2-report.vi.md) để biết những phần đã chạy thực tế.

[Quy tắc nghiệp vụ](phase-15b2-goal-amendments-contract.vi.md) · [Vai trò và quy trình](vai-tro-va-quy-trinh.vi.md)
