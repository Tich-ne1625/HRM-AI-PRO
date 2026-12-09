# Phase 15C — Bàn giao quản lý có kiểm soát

Baseline `8faa8b8`, ngày 09/12/2026. Người dùng đã chọn: quản lý mới tiếp nhận lịch sử công việc dùng chung; quản lý cũ mất quyền quản lý hồ sơ, giữ nguyên tác giả lịch sử. Không chuyển hội thoại AI, chuẩn bị riêng hoặc tin nhắn cá nhân. Kết quả đã chốt giữ nguyên.

## Quy trình

HR mở hồ sơ nhân viên, chọn quản lý mới đang hoạt động, ghi lý do, xem trước các kỳ và trách nhiệm bị ảnh hưởng rồi xác nhận. Bàn giao hiệu lực ngay khi transaction thành công; không có lịch tương lai hoặc tự tạo sự đồng ý của nhân viên/quản lý. HR nhận biên nhận ngay trên form; nhân viên và hai quản lý đang hoạt động nhận thông báo. Biên nhận chỉ có thông tin bàn giao và số lượng trách nhiệm, không nội dung riêng.

HR chỉ đổi quản lý trực tiếp, không đổi phòng ban, tài khoản, vị trí hoặc chuyển luôn cấp dưới của nhân viên. Chặn tự quản lý, vòng lặp cây tổ chức, người nhận không có tài khoản MANAGER đang hoạt động và phạm vi vượt giới hạn xử lý. Thao tác tổ chức thông thường tiếp tục bị chặn khi có workflow ACTIVE.

## Trách nhiệm và dữ liệu

- Kế hoạch CONTINUOUS DRAFT/ACTIVE chưa chốt: tăng version để các bản nhập cũ phải đọc lại. Việc và người nghiệm thu chuyển cho quản lý mới; hỗ trợ đang mở do quản lý cũ giữ chuyển chủ thể/người kiểm tra đúng phía. Không đổi ngày, trạng thái việc, target, trọng số, policy hoặc actual.
- Số đo đã xác minh, nguồn, revision kế hoạch, snapshot, biên bản, phản hồi đã gửi và kết quả đã công bố giữ nguyên. Quản lý mới đọc lịch sử dùng chung và tiếp tục bước hiện hành. Kỳ CLOSED hoặc participant đã chốt chỉ được đọc, không sửa các hàng nghiệp vụ.
- Đề nghị target/gia hạn PENDING được kết thúc bằng trạng thái **SUPERSEDED — dừng do bàn giao**, ghi HR thực hiện và liên kết biên bản bàn giao. Không dùng ACCEPTED/APPROVED/WITHDRAWN thay người cũ; nội dung đề nghị và danh tính cũ bất biến. Không áp dụng target/hạn được đề nghị. Người có quyền có thể gửi đề nghị mới.
- Phiếu MANAGER chưa gửi ở kỳ CONTINUOUS đang mở: hủy phân công cũ và tạo phân công bắt buộc cho quản lý mới, giữ hạn. Không chuyển tên người viết hoặc nội dung phiếu. Nếu đã quá hạn nhập số/hạn phiếu, người nhận đã có phiếu khác hoặc danh tính xung đột thì preview chặn, nêu rõ để HR xử lý; không tạo điểm/phiếu giả hoặc nới cutoff. Phiếu MANAGER đã gửi giữ nguyên người đánh giá, không yêu cầu đánh giá trùng.
- Phân công LEGACY chưa hoàn tất phải được xử lý trước; không diễn giải lại snapshot hoặc cơ chế đánh giá cũ. Các kết quả và hồ sơ LEGACY dùng chung đã có tiếp tục theo quyền hiện hành.
- Chuẩn bị riêng và hội thoại AI không đổi chủ sở hữu. Quản lý mới có ngữ cảnh riêng mới; quản lý cũ không còn dùng ngữ cảnh của nhân viên sau bàn giao. Bản công bố đã chia sẻ vẫn giữ tác giả và căn cứ cũ.

## Tính nguyên tử và quyền

Preview không ghi nghiệp vụ. Fingerprint ràng buộc phiên bản hồ sơ, cặp quản lý và mọi hàng trách nhiệm liên quan; thay đổi sau preview trả 409 và giữ bản nhập. Request UUID chống gửi trùng; replay không tạo bàn giao/thông báo lần hai. Khóa theo organization → users/session → cycles → participants → plans → rows, thứ tự ID ổn định.

Biên bản bàn giao, cập nhật quan hệ, trách nhiệm, kết thúc đề nghị, phân công phản hồi, audit, notification và tín hiệu realtime cùng transaction. Lỗi hoàn tác toàn bộ. Trigger không cho sửa/xóa biên bản; downgrade từ chối khi có lịch sử. Các API cũ vẫn kiểm tra quyền hiện hành; biên nhận không cấp quyền đọc hồ sơ cho quản lý cũ.

## Gate nghiệm thu

Kiểm tra HR/manager/employee/admin, hai chiều chủ thể hỗ trợ, pending consent, phản hồi trước/sau hạn và xung đột danh tính, cây tổ chức, nhiều kỳ/participant đã chốt, privacy AI/preparation/chat, nguồn và snapshot giữ nguyên, stale/replay/CSRF/race/rollback, migration/metadata/preservation, web và browser 1280/390, full CI. Chỉ nâng bản chính sau backup phục hồi thật và đối chiếu toàn bộ dữ liệu; demo riêng dùng dữ liệu hư cấu, không gọi AI thật.
