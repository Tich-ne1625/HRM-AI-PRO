# Menu theo role và cách dùng khung chi tiết

**CONTINUOUS đã có kết quả cuối kỳ ở Phase 14:** entry **Kết quả & giải trình** mở ba tab Kết quả / Căn cứ / Giải trình & lịch sử. Quản lý đối soát/công bố, nhân viên đọc/giải trình, HR dùng hàng đợi điều phối/chốt; ADMIN không thấy hồ sơ nghiệp vụ. Xem [hướng dẫn từng bước](phase-14-huong-dan.vi.md). Các mục KPI/Phản hồi/Kết quả truyền thống bên dưới mô tả kỳ LEGACY.

Menu trái được giữ cố định theo tài khoản đang đăng nhập. Đổi tab trên chỉ đổi nội dung và dấu chọn hiện tại; không thêm hoặc bớt mục của cùng một role.

## Mỗi role có những mục nào?

| Nhóm | ADMIN | HR | Quản lý | Nhân viên |
| --- | --- | --- | --- | --- |
| Tổng quan | Thống kê tài khoản | Tổng quan đánh giá toàn phạm vi HR | Tổng quan nhóm trực tiếp | Tổng quan kết quả bản thân |
| Đánh giá hiệu suất | Không hiển thị | Chu kỳ đánh giá; Phân công phản hồi; Danh mục KPI; Tư vấn AI đã lưu | Chu kỳ đánh giá; Tư vấn AI đã lưu | Chu kỳ đánh giá; Tư vấn AI đã lưu |
| Tổ chức / Nhóm của tôi | Không hiển thị | Nhân viên; Phòng ban; Chức danh | Nhân viên trực tiếp | Không hiển thị danh mục tổ chức |
| Quản trị hệ thống | Quản lý tài khoản; Cấu hình chấm điểm | Không hiển thị | Không hiển thị | Không hiển thị |
| Cá nhân | Phản hồi của tôi; Tài khoản | Phản hồi của tôi; Tài khoản | Phản hồi của tôi; Tài khoản | Phản hồi của tôi; Tài khoản |

“Phản hồi của tôi” là các phiếu chính người đăng nhập được giao, kể cả khi họ có role ADMIN hoặc HR. Nó không cấp thêm quyền quản trị hoặc xem hồ sơ của người khác. Tài khoản có liên kết nhân viên có thể mở **Hồ sơ của tôi** từ trang **Tài khoản**.

Danh mục phòng ban/chức danh/KPI phục vụ quản trị được đưa vào không gian HR. Quản lý và nhân viên xem các thông tin đã gán ngay trong hồ sơ đánh giá, không cần đi qua các danh mục này. Gõ trực tiếp URL quản trị không làm các form và truy vấn của trang đó xuất hiện với role khác; API vẫn kiểm tra quyền và phạm vi độc lập.

## Mở chi tiết mà không rời danh sách

1. Chọn **Chu kỳ đánh giá** rồi bấm tên một kỳ: một khung nổi mở ra trên danh sách.
2. Tại **Người tham gia**, mỗi người có một thao tác **Mở đánh giá**.
3. Hồ sơ mở trong cùng khung với ba tab cố định: **KPI & kết quả thực tế / Phản hồi 360 / Kết quả hiệu suất**.
4. Chuyển giữa ba tab giữ nguyên nhân viên và chu kỳ. Các nút bên trong chỉ xuất hiện khi role, phạm vi và trạng thái hồ sơ cho phép.
5. HR có **Phân công phản hồi** trong phần kết quả hoặc **Phân công phản hồi** trong tab phản hồi. Quản lý và nhân viên không thấy các thao tác quản trị này.
6. Bấm **× Đóng** ở góc trên hoặc nhấn **Escape** để đóng toàn bộ khung. Danh sách bên dưới giữ bộ lọc, trang và trạng thái đang xem.

Nút **Về chu kỳ** bên trong hồ sơ mở danh sách người tham gia của kỳ trong cùng khung. Nút **Đóng** luôn kết thúc khung chi tiết và trở về trang phía dưới; không cần bấm Back qua các tab vừa xem.

Trong **Nhân viên**, bấm tên để mở hồ sơ nổi. Trong **Phản hồi của tôi**, bấm phiếu để xem/gửi trong khung nổi. Trong **Tư vấn AI đã lưu**, bấm xem nội dung để mở khung đọc và đóng khi xong.

Các nút **Thêm nhân viên**, **Thêm mới phòng ban/chức danh**, **Thêm định nghĩa KPI**, **Tạo chu kỳ mới** mở form trong khung riêng. Lưu thành công cập nhật danh sách; lưu lỗi giữ dữ liệu đang nhập để sửa. Đóng form chưa lưu sẽ bỏ phần nhập chưa lưu; tránh đóng khi đang cần giữ nội dung đó.

## Nút theo quyền trong hồ sơ đánh giá

| Khu vực | HR | Quản lý trực tiếp | Nhân viên |
| --- | --- | --- | --- |
| KPI | Chỉ xem để theo dõi; quản trị danh mục tại tab riêng | Xem, phân bổ, nhập thực tế cho cấp dưới khi được phép | Chỉ xem |
| Phản hồi 360 | Xem tổng hợp, mở quản trị phân công | Xem tổng hợp được phép | Xem tổng hợp được phép |
| Kết quả | Xem, kiểm tra và chốt theo điều kiện | Xem, tính/tính lại theo điều kiện | Chỉ xem |
| Tư vấn AI | Chọn phạm vi, tạo khi đủ điều kiện, đọc lịch sử | Chỉ đọc tư vấn chung trong phạm vi | Chỉ đọc tư vấn chung trong phạm vi |
| Phiếu được giao | Chỉ gửi khi chính mình là người được giao | Như HR | Như HR |

Hồ sơ đã chốt hoặc kỳ đã đóng không còn thao tác sửa bằng chứng. Một nút không xuất hiện vì thiếu quyền khác với nút đang tạm khóa trong khi lưu hoặc chờ xác nhận.

Các liên kết chi tiết vẫn có địa chỉ để mở ở tab mới hoặc truy cập trực tiếp khi cần. Khi mở bằng cách bấm thông thường trong không gian làm việc, chúng dùng khung nổi để giữ ngữ cảnh của danh sách.

## Sidebar thông báo

Chuông **Thông báo** nằm trên header ở mọi role. Bấm để mở khung bên phải; đóng bằng **× Đóng** hoặc Escape. Có hai mục:

- **Thông báo**: tin gửi riêng cho người liên quan; chấm chưa đọc và số trên chuông; lọc chưa đọc, đánh dấu một tin hoặc đọc tất cả. Bấm tin mở đúng chi tiết, giữ trang đang xem.
- **Việc cần làm**: việc có thể thực hiện và việc đang chờ người khác. HR giao phiếu/kiểm tra/chốt; quản lý giao KPI/nhập thực tế/tính; người được giao gửi phiếu. Danh sách dựa trên dữ liệu hiện tại, không bị xóa khi đọc tin.

Cập nhật trực tiếp khi có tương tác và khi đọc ở tab khác. Khi mất kết nối, trang tự thử lại và kiểm tra định kỳ. Quyền đọc vẫn do API kiểm tra; thông báo không chứa nhận xét gốc hoặc tư vấn nội bộ gửi cho role khác. Xem [quy tắc người nhận](notifications-contract.vi.md).

## Kiểm tra thay đổi giao diện

**Bổ sung Phase 15C:** HR mở hồ sơ nhân viên và bấm **Bàn giao quản lý** để chọn người nhận, ghi lý do, xem trước trách nhiệm rồi xác nhận. Nhân viên/quản lý chỉ có **Lịch sử bàn giao quản lý**, không có form gửi. Thông báo mở **Biên nhận bàn giao** trong cửa sổ hiện có, đóng bằng ×; không thêm tab điều hướng. Nội dung riêng không xuất hiện trong biên nhận. [Hướng dẫn từng vai trò](phase-15c-huong-dan.vi.md).

**Bổ sung 09/12/2026 — Phase 15B2:** khung **Điều chỉnh mục tiêu KPI** nằm trong tab Nội dung của cửa sổ kế hoạch. Quản lý có ô chỉ tiêu/trọng số, xem trước rồi gửi/rút; nhân viên chỉ xem và chấp nhận/từ chối, không có ô sửa chỉ tiêu. HR/Admin không có lịch sử hoặc nút xử lý riêng này. Thông báo/việc cần làm mở đúng cửa sổ, không thêm menu. [Hướng dẫn](phase-15b2-huong-dan.vi.md) và [kiểm chứng 1280/390px](phase-15b2-report.vi.md).

Ngày 14/11/2026: **162 test web / 23 file** đạt; lint, typecheck và production build đạt. Kiểm tra Edge thực tế qua bốn role xác nhận menu cố định, phần quản trị đúng role, một khung cho các tab đánh giá, giữ bộ lọc khi đóng và thao tác bàn phím Tab/Escape. Đã kiểm tra bố cục ở 1280/390 px, mở/đóng các form tạo mới HR và phiếu phản hồi. Không ghi dữ liệu nghiệp vụ hoặc gọi AI trong lượt kiểm tra trình duyệt này. [Kết quả kiểm tra](evidence/workspace-ux-2026-11-14.json).


Hướng dẫn HR giao nhiều người cùng lúc, lọc phòng ban và xác nhận một lần: [Phân công phản hồi](phan-cong-phan-hoi.vi.md).
