# Phase 14 — Thực hành đánh giá cuối kỳ theo từng role

Luồng cần theo dõi: **đã thống nhất mục tiêu → làm việc → nghiệm thu → xác minh số đo → đối soát → quản lý công bố → nhân viên giải trình → HR chốt → đóng kỳ**.

Quản lý chịu trách nhiệm nhận xét và căn cứ chuyên môn. Nhân viên có quyền xem nguồn, đọc và ghi ý kiến. HR tổ chức, kiểm tra quy trình và chốt đúng bản đã công bố. AI cố vấn ở giai đoạn làm việc; điểm cuối kỳ do thuật toán tính.

## 1. Chọn đúng môi trường

| Địa chỉ | Dùng để làm gì |
| --- | --- |
| `http://localhost:3000` | Bản chính với dữ liệu và kỳ bạn đang dùng; kỳ LEGACY giữ luồng cũ |
| `http://localhost:13069` | Demo Phase 14 biệt lập, một hồ sơ có bốn cách đo; tên kỳ có nhãn **MÔ PHỎNG THỜI GIAN** |

Demo sử dụng dữ liệu hư cấu, không gọi Gemini. Đồng hồ nghiệp vụ được mô phỏng để thực hành khoảng phản hồi 72 giờ. Điểm được engine của dự án tính từ sổ đo hư cấu đã qua service xác minh.

Mở demo bằng **profile trình duyệt khác** với bản chính. Cookie cùng `localhost` dùng chung giữa các cổng; hai tab hoặc hai cửa sổ thường của cùng profile không tách tài khoản. Để đóng vai nhiều người, dùng profile riêng hoặc đăng xuất rồi đăng nhập lần lượt.

## 2. Mở demo riêng

Tại terminal trong thư mục `hrm-ai`, chạy:

```powershell
docker compose --project-name insighthr-phase14-acceptance --env-file infrastructure/docker/phase14.env.example -f infrastructure/docker/phase14-test.compose.yml up --build --detach --wait
```

Sau khi các dịch vụ báo healthy, mở **http://localhost:13069**. Script tạo dữ liệu hư cấu qua các service nghiệp vụ: kế hoạch, công việc, số đo, check-in, phản hồi bắt buộc và quyết định đối soát mẫu. Chưa công bố/chốt kết quả để người thử tự làm các bước dưới đây. Những quyết định mẫu được gắn nhãn dữ liệu hư cấu.

PostgreSQL của demo dùng tmpfs: dừng/tạo lại container PostgreSQL có thể làm mất tiến độ demo và nạp lại câu chuyện mẫu. Khi chỉ cập nhật API/web, giữ PostgreSQL đang chạy nếu muốn giữ tiến độ. Không nạp bộ demo này vào bản chính.

| Vai trò | Tài khoản demo | Mật khẩu |
| --- | --- | --- |
| Quản lý của Huy | `care.manager.demo@example.com` | `1` |
| Nhân viên Huy | `care01.demo@example.com` | `1` |
| HR | `hr.demo@example.com` | `1` |
| ADMIN | `admin.demo@example.com` | `1` |

Ở trang đăng nhập, chọn tài khoản tương ứng nếu có trong danh sách; có thể dùng **Dùng tài khoản riêng** và nhập email ở bảng trên.

## 3. Quản lý — xem căn cứ và công bố

1. Đăng nhập quản lý. Vào **Chu kỳ đánh giá**, mở kỳ có nhãn **PHASE 14 · MÔ PHỎNG THỜI GIAN**.
2. Trong danh sách người tham gia, bấm **Kết quả & giải trình** của Huy. Cửa sổ chi tiết mở tại chỗ; nút **X** dùng để đóng.
3. Tab **Kết quả** ban đầu là **Xem trước · chưa công bố**. Xem điểm KPI, thành phần 360 và điểm tổng. Dòng trên chỉ ra trạng thái, người cần làm và hạn.
4. Mở tab **Căn cứ**. Với mỗi KPI, xem số xác minh, target, trọng số, chiều tốt, điểm quy đổi và đóng góp. Mở một nguồn để xem đúng revision bằng chứng đã ghim.
5. Mở **Nguồn không được tính trong gói này** để xem bản chờ/treo/rút và lý do. Bản sửa chưa xác minh không thay bản xác minh cũ. Nguồn treo không được khôi phục chỉ bằng một câu nhận xét.
6. Xem các việc/check-in/hỗ trợ còn mở. Trong nhận xét, ghi hướng xử lý/chuyển tiếp; không bấm hoàn thành giả để làm đẹp kết quả.
7. Quay về **Kết quả**, nhập nhận xét chuyên môn và lý do. Bấm **Xem trước công bố**. Kiểm tra điểm và nội dung trước khi bấm **Xác nhận công bố**.

Ví dụ nhận xét cho demo: “Kết quả sử dụng nguồn đã được xác minh. Một số bản khai chưa đủ xác nhận được ghi riêng. Các việc hỗ trợ còn mở cần được theo dõi tiếp; nhân viên được xem căn cứ và phản hồi trước khi HR chốt.”

Sau công bố có số phiên bản, thông báo tới người liên quan và hạn phản hồi hiệu lực. Nếu căn cứ đổi, hồ sơ hiển thị **cần công bố lại**; bản cũ vẫn còn trong lịch sử.

## 4. Nhân viên — đọc và giải trình

1. Đăng nhập Huy, mở cùng kỳ và **Kết quả & giải trình** của mình.
2. Đọc tab **Kết quả**, đối chiếu tab **Căn cứ**. Huy không có nút tính/công bố/chốt.
3. Bấm **Đã đọc kết quả**. Việc này chỉ ghi đã đọc đúng bản công bố; không có nghĩa đồng ý với đánh giá.
4. Chuyển sang **Giải trình & lịch sử**. Nhập câu hỏi hoặc bối cảnh muốn ghi lại.
5. Bấm **Yêu cầu làm rõ** nếu cần câu trả lời; bấm **Ghi ý kiến khác** nếu muốn ghi nhận điểm chưa thống nhất.

Ví dụ: “Tôi muốn ghi nhận đầu việc còn chờ hỗ trợ. Xin giải thích nguồn nào chưa được tính và hướng xử lý việc còn mở.”

Nội dung tại tab này được chia sẻ với quản lý và HR. Hội thoại cố vấn AI riêng và phần chuẩn bị check-in riêng vẫn ở phạm vi riêng của chúng. Lời giải trình mới không tự trở thành số xác minh.

## 5. Quản lý — trả lời, hoặc sửa số theo quy trình

1. Quản lý mở thông báo hoặc quay lại hồ sơ của Huy.
2. Trong **Giải trình & lịch sử**, đọc ý kiến, nhập câu trả lời và bấm **Gửi trả lời cho ý kiến này**.
3. Câu trả lời được lưu thành phụ lục. Thời gian phản hồi còn ít nhất 72 giờ từ lần trả lời. Ý kiến khác của nhân viên được giữ lại.

Nếu phát hiện số sai sau cutoff, mở tab **Căn cứ** và đề nghị cửa sổ đối soát:

1. Chọn đúng dòng nguồn đã nộp trước hạn, ghi lý do và hai hạn mới cho lần sửa này.
2. HR đọc đề nghị và cho phép hoặc từ chối cửa sổ. HR chỉ quyết định quy trình/thời hạn.
3. Khi được phép, nhân viên mở dòng số đo tương ứng trong **Số đo KPI**, sửa/nộp lại; quản lý xác minh. Các kiểm tra nguồn WORK, revision, version và quyền vẫn áp dụng.
4. HR đóng cửa sổ sau xử lý. Quản lý công bố lại căn cứ/kết quả mới; nhân viên được xem lại và có thời gian phản hồi mới.

Chỉ sửa/rút dòng đã nộp trước hạn. Nguồn hoàn toàn mới sau cutoff, đổi target/baseline hay bàn giao quản lý không thuộc cửa sổ này. Bản chờ chưa được chấp nhận có thể được quản lý ghi quyết định không đưa vào gói, kèm lý do công bố; quyết định đó không xác minh con số.

## 6. HR — hàng đợi và chốt cá nhân

1. Đăng nhập HR, mở kỳ demo. **Hàng đợi hồ sơ cuối kỳ** cho lọc nhân viên, phòng ban, quản lý và bước hiện tại.
2. Bấm **Xem kết quả & giải trình**. HR xem điểm đã công bố, policy, tình trạng quy trình, lý do và phần giải trình chia sẻ; không có form nhập actual/xác minh số hoặc sửa điểm.
3. Kiểm tra đúng bản công bố, không còn phiếu đối soát mở, mọi câu hỏi đã có trả lời và đã hết hạn phản hồi hiệu lực.
4. Nếu còn phiếu 360 optional chưa gửi, kiểm tra số lượng hiển thị và xác nhận chúng chưa được tính.
5. Ghi nhận kiểm tra quy trình và ý kiến còn khác, bấm **Kiểm tra để chốt hồ sơ**, rồi **Xác nhận chốt**.

HR chưa được chốt khi còn thời gian phản hồi hoặc câu hỏi chưa trả lời. Người đã đọc vẫn có quyền phản hồi trong thời gian được dành. Hết hạn không tự tạo receipt đã đọc, tự trả lời câu hỏi hoặc biến ý kiến khác thành đồng ý.

### Đi qua 72 giờ trong demo

Trong sử dụng bình thường, chờ đúng hạn server hiển thị rồi bấm **Kiểm tra trạng thái mới**. Riêng stack mô phỏng, người điều phối demo có thể chuyển đồng hồ nghiệp vụ qua hạn phản hồi bằng terminal:

```powershell
Invoke-RestMethod -Method Post -Uri 'http://localhost:18069/__phase14_test__/clock' -Headers @{'X-Test-Control'='phase14-isolated-control'} -ContentType 'application/json' -Body '{"phase":"AFTER_RESPONSE"}'
```

Sau đó HR bấm **Kiểm tra trạng thái mới** trong cửa sổ kết quả. Controller này chỉ có trong stack thử riêng và ghi lịch sử mô phỏng; nó không hoàn thành câu hỏi chưa trả lời. Nếu chưa giải trình xong, quay lại quản lý để xử lý rồi mới chuyển qua hạn tương ứng.

## 7. HR — đóng kỳ

1. Đóng cửa sổ cá nhân bằng **X**, về chi tiết kỳ.
2. Kiểm tra thống kê hồ sơ có điểm và hồ sơ thiếu dữ liệu đã chốt.
3. Khi mọi participant đều đủ điều kiện, bấm **Kiểm tra và đóng kỳ**, đọc xác nhận rồi bấm **Xác nhận đóng kỳ**.
4. Kỳ chuyển sang CLOSED, hồ sơ chỉ đọc. Mở Tổng quan để xem số mẫu hợp lệ và điểm trung bình trong scope.

Khi thiếu dữ liệu, kết quả cuối có nhãn **Không đủ dữ liệu — không có điểm tổng**. Hồ sơ vẫn phải trải qua công bố/giải trình/chốt; nó không được tính thành điểm 0 hoặc đưa vào mẫu trung bình. Các kịch bản này có test riêng trong bộ kiểm chứng Phase 14.

## 8. ADMIN và những tình huống dễ nhầm

ADMIN quản trị tài khoản/cấu hình, không có entry hoặc quyền đọc hồ sơ đánh giá mới. Việc đổi cấu hình mặc định không thay policy đã đóng băng của kỳ đang chạy.

| Thấy gì | Cần làm gì |
| --- | --- |
| Chưa đủ điều kiện công bố | Kiểm tra hạn xác minh và cảnh báo ở Căn cứ |
| Căn cứ đã đổi | Quản lý đối soát, xem trước và công bố lại; không dùng xác nhận cũ |
| Chưa thấy nút chốt | Kiểm tra hạn hiệu lực, câu hỏi chưa trả lời, phiếu mở và người đang đăng nhập |
| Nguồn không có trong actual | Xem trạng thái chưa xác minh/treo/VOID và lý do đối soát |
| Mạng lỗi khi gửi | Giữ bản nhập, thử lại cùng thao tác; không tạo thêm nội dung chỉ để ép gửi |
| Muốn đóng cửa sổ nhưng còn bản nhập | Xác nhận bỏ bản nhập nếu thực sự không muốn gửi |
| Không đọc được nguồn cũ | Kiểm tra quyền hiện hành; lịch sử không tự cấp lại quyền đã mất |

[Quyết định kiểm chứng](phase-14-validation.vi.md) · [Contract](phase-14-contract.vi.md) · [Kế hoạch](superpowers/plans/2026-12-05-phase-14-evidence-based-review.md).
