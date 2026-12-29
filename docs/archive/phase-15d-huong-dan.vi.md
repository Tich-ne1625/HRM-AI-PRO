# Thử vận hành văn phòng — Phase 15D

Đây là công ty hư cấu riêng để thử quy trình đang làm, không thay dữ liệu của trang chính. [Quy tắc và giới hạn](phase-15d-pilot-contract.vi.md) · [Kế hoạch](superpowers/plans/2026-12-10-phase-15d-operational-pilot.md) · [Kết quả thực tế](phase-15d-report.vi.md).

## 1. Mở đúng môi trường

Web **http://localhost:13119**, API **http://localhost:18119**. Gemini tắt. Từ thư mục `hrm-ai`:

```powershell
docker compose --project-name insighthr-phase15d-acceptance --env-file infrastructure/docker/phase15d.env.example -f infrastructure/docker/phase15d-test.compose.yml up -d --build --wait
```

Chỉ chạy seeder trên database trống của stack riêng; chạy lại giữ tiến độ, không reset để làm lại. Không đổi `.env` chính hoặc chạy seed vào cổng 3000. Lượt đầu nạp nhiều lịch sử qua service nên cần chờ seed hoàn tất trước khi đăng nhập.

Đăng nhập → **Dùng tài khoản riêng** → email trong bảng, mật khẩu **`1`**. Để thử hai người cùng lúc, dùng cửa sổ thường và ẩn danh hoặc hai trình duyệt; hai tab thường dùng chung cookie nên không giữ được hai tài khoản độc lập.

| Vai trò thực hành | Email |
| --- | --- |
| HR tổ chức, phân công, bàn giao | `hr.pilot@example.com` |
| Quản trị tài khoản | `admin.pilot@example.com` |
| Quản lý CSKH ban đầu | `care.manager.pilot@example.com` |
| Nhân viên CSKH chính — Vũ Đức Huy | `care01.pilot@example.com` |
| Nhân viên khác để thử khóa tài khoản | `care02.pilot@example.com` |
| Nhân viên còn nguyên luồng để tự thực hành từ đầu | `care03.pilot@example.com` |
| Quản lý khác để nhận bàn giao | `tech.manager.pilot@example.com` |
| Nhân viên khác phòng để đối chiếu quyền | `tech01.pilot@example.com` |

| Phòng | Tổng hồ sơ gồm quản lý | Nhân viên tham gia kỳ | Mẫu email |
| --- | ---: | ---: | --- |
| CSKH | 6 | 5 | `care01`…`care05.pilot@example.com` |
| Kỹ thuật | 12 | 11 | `tech01`…`tech11.pilot@example.com` |
| Kinh doanh | 10 | 9 | `sales01`…`sales09.pilot@example.com` |
| Sản phẩm | 7 | 6 | `product01`…`product06.pilot@example.com` |
| Thiết kế | 6 | 5 | `design01`…`design05.pilot@example.com` |
| Marketing | 7 | 6 | `marketing01`…`marketing06.pilot@example.com` |
| Tài chính - Kế toán | 6 | 5 | `finance01`…`finance05.pilot@example.com` |
| Vận hành | 6 | 5 | `ops01`…`ops05.pilot@example.com` |

Quản lý từng phòng dùng `<mã phòng>.manager.pilot@example.com`. Có **60 hồ sơ / 62 tài khoản / 8 phòng / 52 người tham gia kỳ**. HR/Admin không phải nhân viên được chấm. 8 quản lý chưa có quản lý cấp trên nên không tự thêm họ vào kỳ.

## 2. Dữ liệu đã chuẩn bị đến đâu?

Một kỳ **CONTINUOUS đang ACTIVE**; kế hoạch đã được quản lý gửi/duyệt, nhân viên xác nhận và HR kích hoạt. Có 52 kế hoạch, mỗi kế hoạch 4 cách đo và tổng trọng số 100%. Mỗi nhân viên có 4 việc: chưa bắt đầu, đang làm, chờ nghiệm thu, đã nghiệm thu. Một số việc đang làm có vướng mắc.

Ban đầu mỗi kế hoạch có SUM **3**, RATIO **8/10 = 80%**, LAST **50**, MILESTONE **30%**. Số SUM **2** đang chờ xác minh không được cộng thành 5. Có chuẩn bị check-in riêng cho mỗi người; nhân viên đầu mỗi phòng còn có biên bản dùng chung và hai việc hỗ trợ. Phiếu SELF và MANAGER đang mở; PEER còn để HR thực hành phân công nhiều người.

Đây là trạng thái khởi đầu hư cấu để thao tác. Nếu ai đó đã dùng, số/trạng thái có thể thay đổi; đối chiếu lịch sử thay vì yêu cầu seeder trả về dữ liệu ban đầu.

**Trên máy hiện tại sau kiểm tra tự động ngày 10/12:** Huy (`care01`) đã được bàn giao cho quản lý kỹ thuật; việc đầu tiên đã nghiệm thu. Dữ liệu đó được giữ làm lịch sử. Để tự đi hết P02–P08 từ đầu, dùng `care03.pilot@example.com` và mã `PILOT-CARE03` thay cho Huy; quản lý ban đầu vẫn là quản lý CSKH. Nếu dùng Huy, chọn việc đang làm/chờ nghiệm thu còn lại và dùng quản lý đang hiển thị, không bàn giao lại cùng người nhận.

## 3. Lượt thử theo thứ tự

Mỗi người thử ghi một dòng vào phiếu ở mục 5 sau từng kịch bản. Không cần hoàn thành tất cả trong một lần; lưu mã việc/nguồn đang thử để tiếp tục.

Lượt đầu có thể dành 30–60 phút cho P01–P11, rồi ghi thời gian thực tế vào phiếu. P12 đối chiếu việc khóa/mở bước theo lịch; không đổi giờ máy để ép chốt kỳ trong buổi demo. Nhân viên không có menu danh sách nhân sự; HR có **Tổ chức**, quản lý có **Nhóm của tôi**, còn nhân viên theo dõi hồ sơ qua công việc và thông báo của mình.

| Mã | Người thao tác và cách thử | Kết quả phải thấy |
| --- | --- | --- |
| P01 | **HR → Tổ chức → Nhân viên**: xem ba trang, lọc phòng/tìm mã `PILOT-CARE01`; đối chiếu với quản lý và nhân viên đăng nhập riêng | HR thấy toàn công ty; người khác chỉ thấy phạm vi được cấp, không phải 60 hồ sơ giống HR |
| P02 | **Nhân viên → Công việc & mục tiêu**: mở việc chưa bắt đầu → thực hiện/cập nhật tiến trình → bắt đầu → cập nhật → nộp bằng chứng. **Quản lý hiện tại** mở việc đó → xem bằng chứng → nghiệm thu hoặc yêu cầu bổ sung có lý do | Các bước có xác nhận, lịch sử giữ đúng người; việc chuyển chờ đúng bên. Đóng × trở về danh sách đang xem |
| P03 | **Nhân viên → Số liệu/tiến độ**: mở KPI SUM, xem nguồn đã xác minh 3 và nguồn chờ 2. **Quản lý** đối chiếu rồi xác minh nguồn chờ | Trước xác minh chỉ có 3; sau xác minh hợp lệ thành 5, có snapshot/lịch sử mới, bản cũ giữ nguyên. Không gõ trực tiếp vào tổng KPI |
| P04 | **Nhân viên → Check-in**: xem ghi chú riêng của mình. Quản lý mở cùng cuộc hẹn, sau đó nhân viên chủ động chia sẻ. Với biên bản đã có, hai bên xử lý hỗ trợ đúng người giữ bước | Ghi chú chưa chia sẻ không hiện cho người kia; HR chỉ có số lượng điều phối. Hỗ trợ không tự hoàn thành vì đọc thông báo |
| P05 | **HR → Phân công phản hồi**: chọn một nhân viên, quan hệ PEER, lọc người hợp lệ theo phòng, chọn nhiều người rồi xem trước/xác nhận. Đăng nhập một người được giao và gửi phiếu | Giao nhiều người một lần, không giao trùng hoặc tự đánh giá sai quan hệ; người nhận thấy việc cần làm. Không biến HR thành người chấm thay |
| P06 | **Nhân viên** xin gia hạn một việc còn làm được. **Quản lý** đọc hạn gốc/hạn đề nghị và quyết định | Trong lúc chờ, hạn chưa đổi; chỉ sau duyệt mới có hạn hiệu lực mới, vẫn giữ lịch sử và hạn gốc |
| P07 | **Quản lý** đề nghị chỉ tiêu SUM từ 20 lên 25, xem trước. **Nhân viên** xem số đang có rồi chấp nhận/từ chối | Chỉ tiêu mới chỉ có hiệu lực sau đồng thuận, áp dụng cả kỳ; actual/nguồn giữ nguyên. Không sửa trực tiếp bản ACTIVE |
| P08 | **HR** mở nhân viên đang thử (dùng `PILOT-CARE03` nếu Huy đã bàn giao) → Bàn giao quản lý → chọn quản lý kỹ thuật → lý do → xem trước → xác nhận. Mở hai tài khoản quản lý để đối chiếu | Người mới nhận hồ sơ dùng chung và việc chờ; người cũ mất quyền quản lý nhân viên đó. Phòng ban không đổi. Nội dung riêng không chuyển; pending KPI/gia hạn dừng do bàn giao. Xem [hướng dẫn 15C](phase-15c-huong-dan.vi.md) |
| P09 | **Admin** khóa riêng `care02.pilot@example.com`; thử lại phiên nhân viên đó, rồi mở khóa và đăng nhập lại | Phiên bị khóa không ghi tiếp được. Quản lý/HR thấy tình trạng cần xử lý, không tự được làm thay nhân viên. Không khóa HR/Admin đang dùng |
| P10 | Mở hai trình duyệt cho quản lý hiện tại và nhân viên: nộp/đổi trạng thái một việc; mở chuông và đánh dấu đã đọc; thử chat trong nhóm và bài viết có @nhắc | Người liên quan nhận tin và đường dẫn đúng, đọc tin đồng bộ. Chat riêng không hiện cho người ngoài cuộc, kể cả HR; ghi chú riêng chỉ được chia sẻ theo quyền. Ghi thời gian chờ thực tế, không coi benchmark GET là đo realtime |
| P11 | Hai phiên cùng mở một việc; phiên thứ nhất thay trạng thái, phiên thứ hai gửi bản cũ | Bản cũ bị yêu cầu đọc lại, không ghi đè; nội dung nhập được giữ. Thử lại không tạo hai quyết định |
| P12 | Đối chiếu lịch kỳ, bước công bố căn cứ và chốt theo [Phase 14](phase-14-huong-dan.vi.md) | Trong cửa sổ nhập số, không giả thành đã qua xác minh/chốt. Khi đến lịch, nhân viên có ít nhất 72 giờ phản hồi sau công bố; HR chỉ chốt khi hết hạn và hết câu hỏi chưa trả lời |

Sau P08, “quản lý hiện tại” của Huy có thể là người nhận bàn giao; dùng tên đang hiển thị trên hồ sơ. Nghiệm thu lại một việc từng bị mở lại có thể làm nguồn liên quan được tính trở lại; bàn giao riêng không tự đổi actual. Mọi minh chứng cần ghi thời điểm và trạng thái trước/sau để phân biệt nguyên nhân.

## 4. Chạy đo tải GET có giới hạn

Khi stack đã seed xong, từ `hrm-ai`, dùng Python môi trường API:

```powershell
apps/api/.venv/Scripts/python.exe scripts/phase15d_benchmark.py
```

Chỉ nhắm stack riêng 13119 có nhãn/marker đúng, kiểm tra quyền và dữ liệu trước khi đo. Cùng tập request chạy ở 1/4/8 đồng thời, đăng nhập/warm-up ngoài thời gian đo. Log tổng hợp tại `.superpowers/phase15d/benchmark.json`; không lưu cookie/khóa. Có fingerprint dữ liệu nghiệp vụ trước/sau; auth, audit và thông báo được tách vì đăng nhập/worker có ghi hợp lệ. Nếu báo lỗi hoặc vượt mục tiêu, giữ nguyên kết quả để điều tra, không hạ ngưỡng sau khi xem số.

Số đo này không bao gồm thao tác người dùng, render UI, mạng Internet, SSE hoặc Gemini. Không chạy trên bản chính để lấy thành tích.

Công cụ giữ URL/cookie/Origin `localhost`, nhưng kết nối TCP trực tiếp IPv4 `127.0.0.1`, đúng địa chỉ Docker bind. Lượt đầu dùng phân giải mặc định trên Windows bị chờ thử `::1` khoảng 2 giây rồi mới sang IPv4; kết quả vượt ngưỡng đó vẫn được giữ trong [báo cáo](phase-15d-report.vi.md). Đây là cách đo đường truyền cục bộ có kiểm soát; tốc độ khi mở trình duyệt còn phải ghi riêng vào phiếu thử.

## 5. Phiếu ghi nhận người thử

Một người dùng nhiều role vẫn tính là một người. Điền bản sao bảng này và lưu vào hồ sơ nghiệm thu; không ghi mật khẩu, key hoặc nội dung riêng vào ảnh/log.

| Ngày/phiên | Người thử (mã tự đặt) | Role | Mã Pxx | Hoàn thành/tổng bước | Thời gian | Điểm khó hiểu/chờ lâu/lỗi | Kết quả mong đợi và thực tế | Ảnh/mã việc |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | |

Kết thúc phiên: ghi số người thật, số kịch bản hoàn thành, lỗi ngăn thao tác/sai quyền/sai số, lỗi trình bày và nhận xét dễ hiểu (1–5). Lỗi sai quyền, mất dữ liệu, sai số hoặc ghi trùng phải xử lý trước khi chốt pilot. Không có phiên/người thử thì ghi **chưa có**, không điền kết quả giả.
