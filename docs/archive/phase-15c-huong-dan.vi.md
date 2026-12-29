# Bàn giao quản lý trực tiếp

Dùng khi công ty cần chuyển một nhân viên sang quản lý khác và vẫn tiếp tục công việc đang làm. **HR thực hiện bàn giao**. Quản lý mới nhận hồ sơ dùng chung và việc đang chờ; quản lý cũ mất quyền quản lý hồ sơ đó, còn tên tác giả trong lịch sử vẫn giữ nguyên. Hội thoại AI, phần chuẩn bị riêng và chat cá nhân không được chuyển.

## 1. HR xem trước và xác nhận

1. Vào **Tổ chức → Nhân viên**, mở hồ sơ nhân viên cần chuyển.
2. Bấm **Bàn giao quản lý**. Tìm/chọn quản lý đang hoạt động, có quyền MANAGER, rồi ghi lý do cụ thể.
3. Bấm **Xem trước bàn giao**. Đọc người giao/nhận, các kỳ liên quan và số kế hoạch, công việc, hỗ trợ, đề nghị KPI/gia hạn, phiếu phản hồi chịu tác động.
4. Nếu có cảnh báo chặn, xử lý đúng vấn đề rồi xem trước lại. Hệ thống không tự đổi hạn, tạo phiếu giả hoặc sửa vai trò của phiếu đã có.
5. Bấm **Xác nhận bàn giao ngay**. Bàn giao chỉ có hiệu lực khi ghi thành công; không phải lịch chuyển trong tương lai. Mở biên nhận để kiểm tra người nhận, lý do, thời điểm và số lượng trách nhiệm.

Nếu hồ sơ/số liệu/trách nhiệm thay đổi sau xem trước, hệ thống yêu cầu đọc và xem trước lại. Bản nhập được giữ; không tự thay phiên bản để gửi. Khi mất phản hồi mạng, thử lại đúng nội dung không tạo thêm bàn giao.

## 2. Người quản lý mới làm gì

- Mở thông báo **Bàn giao quản lý đã có hiệu lực** để đọc biên nhận trong cửa sổ chi tiết, đóng bằng **×** để giữ trang đang xem.
- Vào **Công việc & mục tiêu → Điều phối nhóm**. Nhân viên và các công việc cần nghiệm thu đã thuộc phạm vi mới; tiếp tục xác minh số, trả lời check-in và xử lý hỗ trợ theo bước hiện hành.
- Phiếu MANAGER chưa gửi được tạo phân công mới cho người nhận, giữ hạn và tính bắt buộc. Phiếu cũ được hủy phân công, không chuyển tên hoặc sao chép nội dung người đánh giá. Nếu phiếu cũ đã gửi thì giữ nguyên, không yêu cầu đánh giá trùng.
- Đọc kế hoạch, bằng chứng, số đã xác minh và biên bản dùng chung để nắm tiến trình. Có thể mở hội thoại AI riêng mới; không được đọc hội thoại hay chuẩn bị riêng của quản lý cũ.

## 3. Nhân viên và người quản lý cũ

Nhân viên nhận thông báo, xem người tiếp nhận và tiếp tục kế hoạch hiện hành. Không phải xác nhận lại toàn bộ nguồn số hoặc nhập lại KPI chỉ vì đổi quản lý. Quản lý cũ có thể đọc biên nhận bàn giao liên quan đến mình, nhưng biên nhận không cấp lại quyền mở hồ sơ công việc. Phản hồi riêng do mình đã gửi vẫn giữ đúng tác giả và quyền xem phiếu của chính mình.

Đề nghị đổi chỉ tiêu/gia hạn còn chờ sẽ hiện **Dừng đề nghị do bàn giao quản lý**. HR được ghi là người kết thúc do bàn giao; đó không phải quyết định chấp nhận/phê duyệt hay rút đề nghị thay người khác. Mục tiêu và hạn hiện hành giữ nguyên. Nếu vẫn cần thay đổi, hai bên gửi đề nghị mới theo người quản lý hiện tại.

Các kỳ đã đóng, participant đã chốt và kết quả đã công bố không bị viết lại. Người nhận đọc lịch sử dùng chung theo quyền mới; nguồn, snapshot, biên bản đã công bố và tác giả cũ được giữ.

## 4. Khi nào cần xử lý trước

| Tình huống | Cách xử lý |
| --- | --- |
| Nhân viên có kỳ LEGACY đang ACTIVE | Hoàn tất quy trình cũ trước; không chuyển ngầm snapshot lịch sử |
| Phiếu MANAGER còn mở nhưng đã hết hạn | HR xử lý ngoại lệ theo nghiệp vụ trước; bàn giao không tự gia hạn hoặc tự nộp phiếu |
| Người nhận đã có phiếu ở cùng kỳ | Đối chiếu phân công/quan hệ; không biến phiếu PEER đã gửi thành MANAGER |
| Tài khoản/người nhận ngừng hoạt động hoặc không phải MANAGER | Sửa đúng liên kết tài khoản hoặc chọn người nhận hợp lệ |
| Chọn chính nhân viên hoặc cấp dưới gây vòng lặp | Chọn quản lý khác theo cây tổ chức |
| Người nghiệm thu/hỗ trợ không khớp cặp hiện hành | HR đối chiếu dữ liệu trách nhiệm; không bỏ qua kiểm tra |

Bàn giao chỉ đổi người quản lý trực tiếp của nhân viên được chọn; không chuyển phòng ban, vị trí, tài khoản hoặc tự chuyển cả nhóm cấp dưới.

## 5. Demo riêng

Demo web **http://localhost:13109**, API **http://localhost:18109**, dữ liệu hư cấu và volume độc lập; Gemini tắt. Từ thư mục gốc dự án:

```powershell
docker compose --project-name insighthr-phase15c-acceptance --env-file infrastructure/docker/phase15c.env.example -f infrastructure/docker/phase15c-test.compose.yml up -d --build --wait
```

Các tài khoản demo dùng mật khẩu **`1`**:

Ở trang đăng nhập, chọn **Dùng tài khoản riêng**, nhập đúng email trong bảng và mật khẩu `1`. Đổi tài khoản bằng đăng xuất rồi đăng nhập lại; dữ liệu vẫn được giữ. Đây là bộ dữ liệu riêng có 5 tài khoản, không phải bộ 60 nhân viên ở bản chính/demo mở rộng.

| Vai trò | Tài khoản |
| --- | --- |
| HR thao tác bàn giao | `hr.demo@example.com` |
| Nhân viên | `care01.demo@example.com` |
| Quản lý ban đầu | `care.manager.demo@example.com` |
| Quản lý tiếp nhận | `receiver.manager.demo@example.com` |

HR mở nhân viên **Vũ Đức Huy**, chọn **Nguyễn Hải Nam** nếu chưa bàn giao, xem trước rồi xác nhận. Sau đó đổi tài khoản để đối chiếu công việc và quyền. Nếu demo đã bàn giao, xem biên nhận hoặc chọn người quản lý còn lại để thử một lần chuyển mới; không xóa/reset lịch sử để làm lại.

Các việc mẫu có thể đã được nghiệm thu trong lượt kiểm tra giao diện. Muốn thực hành từ đầu, đăng nhập quản lý hiện tại, mở kế hoạch của Huy và giao một công việc hư cấu mới với mã nguồn mới, chuẩn nghiệm thu rõ và hạn trong kỳ. Nhân viên bắt đầu, cập nhật rồi nộp bằng chứng; sau bàn giao, quản lý tiếp nhận sẽ nghiệm thu công việc đó. KPI được tổng hợp theo nguồn hợp lệ và trạng thái công việc: nghiệm thu lại một việc từng bị mở lại có thể làm nguồn của việc đó được tính trở lại. Bàn giao riêng không tự đổi số đã xác minh hoặc snapshot cũ.

[Contract](phase-15c-handover-contract.vi.md) · [Báo cáo kiểm chứng](phase-15c-report.vi.md)
