# Phase 13 — Dùng AI cố vấn trong quá trình làm việc

AI được dùng ngay khi đang thực hiện công việc, trước lúc đánh giá cuối kỳ. Bạn vẫn làm việc, nộp bằng chứng, xác minh số liệu và check-in theo quy trình hiện có. AI không tự chấm điểm, nghiệm thu hoặc thay người quản lý quyết định.

## 1. Mở đúng ngữ cảnh

| Bạn đang dùng vai trò | Mở ở đâu | AI được hỗ trợ việc gì |
| --- | --- | --- |
| Nhân viên | Công việc → mở một việc, kế hoạch hoặc check-in → **Trao đổi với cố vấn AI** | Gỡ vướng, làm rõ tiêu chuẩn, chuẩn bị câu hỏi và đề xuất việc |
| Quản lý | Mở việc/kế hoạch/check-in của nhân viên trực tiếp → nút cố vấn | Xem dữ kiện, phân biệt số xác minh và số chờ, chuẩn bị hỗ trợ |
| HR | Mở kế hoạch trong kỳ theo tiến trình → nút cố vấn | Điều phối khâu chờ/quá hạn bằng số lượng tổng hợp, không đánh giá cá nhân |
| Admin | Không có chức năng cố vấn nghiệp vụ | Quản trị tài khoản không cấp quyền đọc hội thoại riêng |

Hội thoại của nhân viên và hội thoại của quản lý là hai nội dung riêng. Có cùng một công việc không có nghĩa là được đọc hội thoại AI của nhau. Thay đổi vai trò, quản lý hoặc quyền xem có thể làm lịch sử không còn truy cập được.

Không có tab nghiệp vụ thứ năm. Cố vấn mở ngay trong khung chi tiết; nút **Về nội dung đang xem** trở lại bản nhập trước đó. X đóng khung, có nhắc khi còn nội dung chưa gửi. Mở cố vấn không tự gọi Gemini; chỉ **Gửi câu hỏi** mới gửi yêu cầu.

## 2. Thử theo thứ tự Nhân viên → Quản lý → HR

1. Nhân viên mở một công việc đang vướng và bấm nút cố vấn. Chọn **Bắt đầu hội thoại riêng**.
2. Hỏi cụ thể: “Tôi đang chờ kết quả QA. Tôi cần chuẩn bị gì, nên hỏi quản lý điều gì?” Không gửi thông tin nhạy cảm không cần thiết.
3. Đọc lần lượt lời khuyên, điều quan sát được, giả thuyết, câu hỏi cần làm rõ và giới hạn. “Chưa có dữ liệu” khác với kết quả bằng 0; số đang chờ không phải số đã xác minh.
4. Chọn **Nguồn** hoặc nút S1/S2 để xem dữ kiện của đúng lượt hỏi: loại nguồn, phiên bản và giá trị lúc gửi. Liên kết **Mở dữ liệu hiện hành** mở tab mới, có thể khác nguồn cũ đã lưu.
5. Muốn trao đổi với quản lý: chọn **Dùng phần lời khuyên đã chọn…**, tích tối đa 4 đoạn, chọn **Chia sẻ đoạn vào trao đổi công việc**, chọn đúng việc và ghi ý kiến bổ sung nếu cần.
6. Bấm **Xem trước nội dung và người nhận**, kiểm tra nguyên văn phần sẽ gửi, rồi **Xác nhận lưu nội dung này**. Chưa xác nhận thì chưa có comment hay công việc mới.
7. Đăng nhập quản lý bằng trình duyệt khác hoặc profile riêng. Mở thông báo hoặc công việc → **Trao đổi** để đọc đoạn đã chia sẻ. Quản lý không mở được hội thoại riêng của nhân viên. Hai tab/cửa sổ thường trong cùng profile dùng chung phiên đăng nhập.
8. Quản lý có thể hỏi AI trong hội thoại riêng, sau đó chọn **Thêm vào chuẩn bị riêng của check-in**. Chọn buổi cùng kế hoạch và xem trước. Hệ thống ghép phần đã chọn sau bản chuẩn bị riêng đang có; chưa chia sẻ cho nhân viên.
9. Hai bên tiếp tục rà soát, xác minh số liệu hoặc xử lý hỗ trợ tại các màn hình nghiệp vụ hiện có. Khi nguồn thay đổi, lời khuyên trước mang nhãn dữ liệu cũ; hỏi lại trước khi dùng vào hành động mới.
10. HR mở cố vấn của kỳ để hỏi “Khâu nào đang chờ hoặc quá hạn, nên nhắc việc gì?”. HR nhận số lượng tổng hợp, không nhận số KPI hay biên bản riêng của cá nhân.

## 3. Ba cách dùng lời khuyên

| Lựa chọn | Bạn cần nhập/chọn | Kết quả sau xác nhận |
| --- | --- | --- |
| Đề xuất/giao việc | Tên việc, chuẩn nghiệm thu, mã hồ sơ riêng, mục tiêu hoặc việc hỗ trợ, ưu tiên, hạn trong kỳ | Nhân viên: **PROPOSED**, chờ quản lý duyệt. Quản lý: **TODO**, giao nhân viên thực hiện |
| Chuẩn bị check-in | Buổi SCHEDULED/OPEN thuộc cùng kế hoạch, các đoạn muốn dùng | Ghép vào chuẩn bị riêng của chính bạn, không gửi thông báo; không ghi đè bản đã chia sẻ |
| Chia sẻ vào công việc | Một việc cùng kế hoạch, các đoạn và ý kiến bổ sung | Comment có nhãn lời khuyên AI, thông báo cho bên còn lại; không gửi cả hội thoại |

Các giới hạn và hạn xử lý của nghiệp vụ vẫn áp dụng. AI không tạo đường vòng qua việc duyệt đề xuất, nghiệm thu bằng chứng hoặc xác minh số đo. Mã nguồn và dữ liệu công việc do người dùng kiểm tra, không do AI tự cấp.

## 4. Đọc trạng thái và xử lý lỗi

- **Dữ liệu hiện hành:** nguồn chưa đổi kể từ lượt hỏi. Vẫn cần tự xem xét lời khuyên.
- **Dữ liệu đã thay đổi:** được đọc lời khuyên cũ nhưng không chuyển thành hành động mới; hỏi lại với nguồn hiện hành.
- **Nguồn bị thu hồi/thay đổi quyền:** phần câu trả lời và nguồn phụ thuộc được ẩn. Chia sẻ lại bản chuẩn bị mới không khôi phục lời khuyên theo bản cũ.
- **Chưa cấu hình Gemini:** xem lịch sử được, chưa gửi câu hỏi mới. Cấu hình dùng chung `GEMINI_*` phía API; không đặt key trong mã frontend.
- **Mất kết nối:** câu hỏi được giữ. **Thử lại cùng yêu cầu** dùng cùng mã để tránh gọi/tạo bản ghi hai lần. Nếu lượt đã thất bại rõ ràng, gửi lượt thử lại mới là một yêu cầu mới có tính hạn mức.
- **Dữ liệu đổi lúc đang nhập:** giữ bản nhập, kiểm tra trạng thái mới trước khi xác nhận lại. Bản xem trước hết hạn sau 5 phút.
- **Hạn mức:** mặc định chờ 10 giây giữa các lượt; 5 lượt/10 phút, 50 lượt/ngày UTC, 1 lượt đang chạy/người và tối đa 4 lượt đang chạy toàn hệ thống.

Không tự động gọi lại Gemini khi tải lịch sử, đổi tab, nhận thông báo hay khởi động lại server. Rời khung không có nghĩa là đã hủy request đang xử lý.

## 5. Demo offline tách dữ liệu chính

Bộ demo dùng dữ liệu hư cấu Mai Anh–Huy, có quá trình công việc và số đo của Phase 12. Không nhập seed này vào DB chính. Đáp án tại cổng demo có nhãn **KIỂM THỬ OFFLINE**, không phải Gemini thật.

Tại thư mục dự án:

```powershell
docker compose --env-file infrastructure/docker/phase13.env.example -f infrastructure/docker/phase13-test.compose.yml -p insighthr-phase13-acceptance up -d --build --wait
docker compose --env-file infrastructure/docker/phase13.env.example -f infrastructure/docker/phase13-test.compose.yml -p insighthr-phase13-acceptance exec -T api python -m app.cli.seed_coaching_demo
```

Mở **http://localhost:13059** bằng profile/trình duyệt riêng với bản chính ở cổng 3000 để tránh dùng chung cookie localhost. Tài khoản `care01.demo@example.com`, `care.manager.demo@example.com`, `hr.demo@example.com`, `admin.demo@example.com`; mật khẩu demo đều là `1`. API demo ở `http://localhost:18059`. Đây là tài khoản của DB demo riêng, không đổi mật khẩu hệ thống đang dùng.

DB demo dùng tmpfs: dừng container PostgreSQL có thể mất dữ liệu demo. Không dùng lệnh xóa volume chung hoặc dọn toàn bộ Docker. Khi cần demo mới, chỉ thao tác project `insighthr-phase13-acceptance`.

Muốn dùng Gemini thật ở bản chính: giữ cấu hình đã được người vận hành thiết lập, cập nhật image/migration theo hướng dẫn triển khai. Nghiệm thu offline không chứng minh chất lượng, quota hoặc khả năng kết nối Gemini thật; xem [báo cáo Phase 13](phase-13-report.vi.md) để biết phạm vi đã kiểm chứng.
