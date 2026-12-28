# Báo cáo Phase 15B2 — mục tiêu KPI có đồng thuận

Ngày 09/12/2026. Baseline `26efd2c`. **Đã nghiệm thu lát cắt chỉ tiêu/trọng số và nâng bản chính**. Runtime tại `2703528` đạt [CI 48248537148](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/48248537148). Toàn Phase 15 chưa hoàn thành.

Đã triển khai cơ chế quản lý đề nghị → nhân viên chấp nhận/từ chối → áp dụng chỉ tiêu/trọng số mới cho **toàn kỳ** theo lựa chọn người dùng. Đề nghị đang chờ chưa thay mục tiêu. Giữ nguyên nguồn số, cách đo và lịch sử; các reader kế hoạch/sổ đo/căn cứ kết quả/ngữ cảnh AI dùng chung mục tiêu hiệu lực. Giao diện đặt trong cửa sổ kế hoạch, thông báo và việc cần làm dùng sidebar có sẵn.

## Phạm vi kiểm chứng

| Kiểm tra | Kết quả thực tế |
| --- | --- |
| Full CI backend | **1.184/1.184**; Ruff sạch, mypy sạch trên **162 tệp** |
| Full CI web | **229/229** trên 31 file; lint, typecheck và production build đạt |
| CI Docker | Build, migration/schema và persistence qua restart đạt |
| Nghiệp vụ điều chỉnh riêng | **37/37**: toàn kỳ, bốn cách đo, nhiều trọng số, quyền, cutoff, thiếu dữ liệu, stale/hash, replay/CSRF, trigger/downgrade và rollback |
| Hồi quy local bổ sung | **54/54**, gồm kiểm tra lại nhiều trọng số, collector, tiến độ, nâng cấp coaching và số học; thêm **2/2** migration bảo toàn dữ liệu |
| Cạnh tranh | **5 lượt liên tiếp**, mỗi lượt gửi hai đề nghị và chấp nhận/từ chối đồng thời; chỉ một kết quả hợp lệ, không gửi trùng |
| Browser Edge production | Form quản lý → thông báo mở đúng kế hoạch → nhân viên xem trước/chấp nhận; HR/Admin GET lịch sử riêng trả 404; 6 ảnh ở **1280/390px**, không tràn ngang trang/cửa sổ hoặc lỗi runtime |

Tính tay: actual 40, target 100 → 80 cho điểm KPI 40 → 50; hai KPI có actual 40/100 và 160/200, trọng số 50/50 → 25/75 cho tổng KPI 60 → 70. RATIO giữ phân số chính xác, không tính từ số hiển thị đã làm tròn; SUM/LAST/MILESTONE giữ nguồn và quy tắc. Thiếu dữ liệu giữ `null`. Kiểm tra cố vấn dùng provider giả, xác nhận target/weight/hash mới cả khi đổi trở lại; **không gọi Gemini thật** và không nghiệm thu chất lượng trả lời live trong lượt này.

Windows Vitest đầy đủ gặp timeout worker; kiểm tra lại bằng Node Linux riêng cho summary 31/31 file, 229/229 test và CI frontend đạt độc lập. Các fixture nâng cấp cũ được sửa để tạo dữ liệu bằng dịch vụ hiện hành trước khi hạ về schema cũ; không thêm đường chạy production bỏ qua migration. Driver browser được sửa để đọc nguồn qua snapshot DTO và đợi hết form chờ sau khi query tải lại. Các sửa driver không thay runtime đã qua CI.

Migration `20261209_0016` thêm `work_goal_amendments`, partial unique một pending/kế hoạch và trigger lịch sử bất biến; không backfill goal/rule/source cũ. Khi có lịch sử, downgrade bị chặn để tránh xóa đồng thuận; cần sửa tiến hoặc phục hồi backup theo quy trình.

## Bản chính và demo

Đã lưu backup **293.049 byte**, phục hồi thật vào database test riêng và đối chiếu toàn bộ cột/dòng của **50 bảng, 1.311 dòng** trước nâng cấp. Sau migration, toàn bộ các fingerprint này vẫn khớp; tổng **51 bảng**, bảng `work_goal_amendments` mới có **0 dòng**. Không seed, đổi mật khẩu, chuyển kỳ LEGACY, sửa `.env` hoặc tạo lượt gọi AI trên bản chính. Giữ image quay lại `insighthr-api:phase15b1-before-phase15b2` / `insighthr-web:phase15b1-before-phase15b2` và backup dưới thư mục được Git bỏ qua `.superpowers/phase15b2/release/`.

Web **http://localhost:3000**, API **http://localhost:8000** cùng PostgreSQL và worker nhắc hạn đều healthy sau nâng cấp. Demo độc lập **http://localhost:13099** / API 18099 dùng dữ liệu hư cấu, volume riêng và Gemini tắt. Browser chỉ ghi vào demo này; nguồn số và snapshot cũ được đối chiếu giữ nguyên. Vì một KPI của demo đã chạm trần policy, hạ tiếp chỉ tiêu đó có thể không đổi tổng điểm; không bỏ cap để làm đẹp kết quả. Thử KPI SUM theo [hướng dẫn](phase-15b2-huong-dan.vi.md) để dễ thấy tác động.

Bằng chứng local nằm trong `.superpowers/phase15b2/`: XML/log hồi quy và migration, `race-report.json`, log CI, browser/report và ảnh, release/before–restore–after–health cùng image IDs. Không commit backup, cookie, token hoặc khóa AI.

## Giới hạn

Đây là lát cắt chỉ tiêu/trọng số của 15B2. Đổi cách đo, chia giai đoạn, chuyển KPI, bàn giao quản lý 15C và pilot thực tế 15D chưa triển khai/nghiệm thu. Không tự suy ra hiệu quả doanh nghiệp từ dữ liệu demo hư cấu.

[Hướng dẫn thao tác](phase-15b2-huong-dan.vi.md) · [Contract](phase-15b2-goal-amendments-contract.vi.md) · [Kế hoạch](superpowers/plans/2026-12-09-phase-15b2-goal-amendments.md)
