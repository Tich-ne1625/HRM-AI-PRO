# Phase 15B2 — thay mục tiêu KPI có đồng thuận

Ngày **09/12/2026**, baseline `26efd2c`. Người dùng đã chọn: **mục tiêu mới áp dụng cho cả kỳ, quản lý đề nghị và nhân viên xác nhận**. Ví dụ đã xác minh 40 hồ sơ, mục tiêu đổi 100 → 80 thì tỷ lệ từ 40% thành 50% sau xác nhận. Không chia kỳ theo ngày hoặc suy đoán sản lượng theo thời gian.

## Phạm vi và vai trò

- Quản lý trực tiếp gửi đề nghị thay **target/trọng số** của các KPI hiện có, có lý do và xem trước tác động. Tổng trọng số vẫn đúng 100%; không thêm/xóa KPI, đổi baseline, đơn vị, chiều, nguồn, cách đo hay mốc nghiệm thu trong lát cắt này.
- Nhân viên xem mục tiêu cũ/mới và tác động theo **số đã xác minh hiện hành**, rồi chấp nhận hoặc từ chối có lý do. Quản lý được rút đề nghị đang chờ, không tự chấp nhận; nhân viên không xác nhận hộ người khác.
- HR điều phối, Admin quản trị; không đọc hoặc xử lý đề nghị riêng. AI không gửi hoặc chấp nhận đề nghị thay người dùng.
- Một đề nghị đang chờ mỗi kế hoạch. Trong lúc chờ, mục tiêu hiện tại tiếp tục có hiệu lực; việc, số đo, check-in và nhắc hạn vẫn hoạt động.

## Điều kiện và số học

Chỉ CONTINUOUS ACTIVE, kế hoạch APPROVED/đã xác nhận, cặp nhân viên–quản lý còn hoạt động, participant chưa chốt và **trước input cutoff**. Không mở lại kỳ/participant đã khóa hoặc nới lịch workflow. Ngày đề nghị không phải ngày cắt nguồn: mục tiêu mới áp dụng cho toàn bộ nguồn hợp lệ của kỳ.

SUM cộng giá trị; LAST lấy snapshot gần nhất; RATIO cộng tử/mẫu rồi chia; MILESTONE giữ nguyên danh sách mốc. Không đưa nguồn chưa xác minh, VOID hoặc đang treo vào tổng. `null` vẫn là thiếu dữ liệu, không thành 0. Tính bằng Fraction/Decimal, chỉ làm tròn HALF_UP ở đầu ra; không cộng các điểm thành phần đã làm tròn. Giữ policy/cap đóng băng của kỳ và thuật toán `continuous-1`.

Xem trước hiển thị actual, target/trọng số trước–sau và tác động lên **điểm KPI**, có nhãn mô phỏng. Không tạo điểm cuối kỳ, rating giả hoặc kết quả công bố. Khi thiếu một KPI, không đưa ra điểm KPI tổng. Phản hồi 360 và policy 70/30 của kỳ không bị thay đổi.

## Đồng thuận và phiên bản

Quản lý xem trước rồi xác nhận gửi. Nhân viên phải xem trước lại bằng số hiện hành trước khi chấp nhận. Nếu số đo hoặc kế hoạch thay đổi sau xem trước, trả 409, giữ bản nhập và yêu cầu đọc lại; không tự thay phiên bản rồi gửi. Đề nghị vẫn tồn tại khi có số mới; chỉ preview cũ hết hiệu lực.

Lưu bất biến người đề nghị/người nhận, target/trọng số cũ/mới, lý do và tác động tại lúc gửi. Quyết định một lần, kèm lý do/thời điểm; khi chấp nhận lưu thêm tác động tại thời điểm xác nhận. Từ chối/rút không đổi mục tiêu hiệu lực. Đổi trở lại cần đề nghị mới, không sửa/xóa lịch sử.

## Tích hợp và lưu trữ

Giữ `WorkGoal`, revision kế hoạch và `MetricRule` cũ; bảng đề nghị lưu lớp điều chỉnh đã được chấp nhận. Các reader dùng chung bộ phân giải mục tiêu hiệu lực: kế hoạch, sổ đo hiện hành, căn cứ kết quả và ngữ cảnh AI. Lịch sử revision, số đo, snapshot, publication và hội thoại đã lưu giữ nguyên.

Chấp nhận tăng phiên bản kế hoạch và measurement version, tạo snapshot mới từ đúng các nguồn cũ; không nộp/xác minh lại nguồn, không cộng hai lần và không chuyển liên kết goal/work. Nguồn/hash mới làm preview/căn cứ AI cũ hết hiệu lực. Khi chưa có điều chỉnh, dữ liệu snapshot giữ định dạng và ý nghĩa cũ.

Thứ tự khóa dùng lại organization → user/session → cycle/participant/plan → đề nghị. Lệnh có CSRF, expected versions, replay và fingerprint preview; quyết định, snapshot, event, audit, thông báo cùng transaction. Lỗi phải hoàn tác toàn bộ. Partial unique index và trigger bảo vệ lịch sử tại database. Downgrade từ chối khi đã có đề nghị; không backfill hoặc cập nhật dữ liệu cũ để chạy demo.

## Giao diện và nghiệm thu

Dùng khung **Điều chỉnh mục tiêu KPI** trong tab Nội dung của cửa sổ kế hoạch, không thêm menu. Chỉ hiện nút theo quyền; có bảng trước/sau, nguồn số hiện hành, nhãn đang chờ/đã áp dụng và lịch sử có phân trang. Sidebar thông báo/việc cần làm mở đúng kế hoạch.

Gate: số học tính tay, thiếu dữ liệu/zero/ratio/cap, quyền và tự duyệt, cutoff/khóa, replay/stale, hai quyết định đồng thời, lỗi snapshot/audit/signal, bảo toàn số và snapshot cũ, kết quả cuối kỳ/AI dùng đúng mục tiêu mới, migration metadata/preservation, browser hai role ở 1280/390px và full CI. Chỉ nâng bản chính sau backup phục hồi thật và đối chiếu dữ liệu; demo riêng dùng dữ liệu hư cấu và tắt AI thật.

Thay cách đo, chuyển KPI, chia giai đoạn và bàn giao quản lý vẫn ngoài phạm vi này.
