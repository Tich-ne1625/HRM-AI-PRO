# Phase 14 — Báo cáo nghiệm thu local

Ngày nghiệm thu: **06/12/2026**. Baseline code `c2b7aac`, kế hoạch được duyệt `3ff57af`. **Đã triển khai và nghiệm thu local**, schema `20261206_0014`. Bản chính ở **http://localhost:3000** đã cập nhật và giữ nguyên dữ liệu. Trạng thái CI được theo dõi riêng sau khi push; các số liệu dưới đây là kiểm chứng local, không phải kết quả CI hoặc chứng nhận production.

[Hướng dẫn thực hành theo role](phase-14-huong-dan.vi.md) · [Contract](phase-14-contract.vi.md) · [Quyết định kiểm chứng](phase-14-validation.vi.md) · [Kế hoạch 8 task](superpowers/plans/2026-12-05-phase-14-evidence-based-review.md).

## 1. Đã làm được gì?

Luồng CONTINUOUS đã nối từ kế hoạch/công việc/số đo/check-in/AI cố vấn tới **đối soát → quản lý công bố → nhân viên giải trình → quản lý trả lời → HR chốt → đóng kỳ**.

| Người sử dụng | Trách nhiệm và giới hạn |
| --- | --- |
| Quản lý trực tiếp | Đối chiếu nguồn, ghi lý do loại bản chờ, đề nghị cửa sổ sửa số, công bố nhận xét/kết quả và trả lời giải trình; không tự duyệt mình |
| Nhân viên | Xem đúng nguồn đã ghim, xác nhận đã đọc, hỏi hoặc ghi ý kiến khác; không sửa điểm hoặc tự xác minh |
| HR | Hàng đợi theo người/phòng ban/quản lý/bước; duyệt thời gian đối soát, kiểm tra quy trình, chốt và đóng kỳ; không nhập actual hoặc xác minh số |
| ADMIN | Quản trị tài khoản; không có entry/API đọc hồ sơ nghiệp vụ mới |

Giao diện dùng lại cửa sổ kết quả với ba tab **Kết quả / Căn cứ / Giải trình & lịch sử**. Nguồn mở tại chỗ, đóng bằng X/Escape, giữ bản nhập giữa các tab và khi gửi lỗi. Thông báo/việc cần làm dùng lại hạ tầng realtime. HR queue thay bảng người tham gia chung trong kỳ phù hợp; không thêm một bảng trùng nội dung.

## 2. Quy tắc đã kiểm chứng

- Engine `continuous-1` dùng phân số chính xác từ SUM/LAST/RATIO/MILESTONE và policy đã đóng băng. Không sửa engine LEGACY hoặc `EmployeeKPI.actual`; không dùng tỷ lệ task hoàn thành làm điểm.
- Publication giữ manifest, policy, số liệu và hash; mỗi nguồn tham chiếu revision và event xác minh có thật. Bản công bố cũ, giải trình, quyết định đối soát và receipt không bị ghi đè.
- Thiếu số/rating là **INSUFFICIENT_DATA**, `result=null`; không tạo điểm 0 hoặc chia lại trọng số. Hồ sơ này không nằm trong mẫu trung bình.
- Cửa sổ đối soát chỉ cho dòng đã nộp trước cutoff. HR mở thời gian; nhân viên sửa/nộp, quản lý xác minh. Không tạo nguồn mới muộn, backdate hoặc đổi baseline.
- Công bố/trả lời dành ít nhất 72 giờ phản hồi. Đã đọc không phải đồng ý. Câu hỏi chưa trả lời chặn chốt; ý kiến khác đã được trả lời vẫn còn trong hồ sơ sau khi HR chốt.
- Hash/version/counter, quyền hiện hành, CSRF/Origin và khóa miền được kiểm tra trước ghi. Publication/receipt/audit/notification nguyên tử; lỗi giữa giao dịch hoàn tác toàn bộ. Đóng kỳ kiểm tra đủ mọi participant.
- Dữ liệu nguồn, reviewer riêng, preparation và hội thoại AI không được mở rộng quyền chỉ vì có điểm cuối. HR nhận tổng điểm và metadata được phép; API AI báo cáo cũ không nhận nhầm ID mới.

## 3. Kết quả kiểm thử

| Kiểm tra | Kết quả thực tế |
| --- | --- |
| Backend toàn bộ collection | **1.085 test có kết quả đạt cuối cùng**, không bỏ qua test; tổng hợp unit/smoke và ba shard tích hợp, kèm lượt chạy lại có ghi rõ dưới đây |
| Web | **223/223**, 31 file; lượt cuối chạy một worker để phù hợp máy 8 GB RAM |
| Cạnh tranh | **5 vòng × 4/4**: hai biến thể công bố đồng thời, chốt cạnh tranh mở phiếu và đăng nhập đồng thời |
| Số học chuẩn | KPI **90,78**, feedback **90,00**, tổng **90,54**; ca `1/6` phân biệt kết quả đúng **20,83** với làm tròn actual sớm cho **20,84** |
| Thu thập nguồn | 1 và 1.001 nguồn đều **16 truy vấn**; bundle 1.001 nguồn **513.755 byte**; GET không ghi lịch sử |
| Lược đồ | Fresh migration; fixture có dữ liệu Phase 13 nâng/hạ/nâng; ORM/schema parity và bất biến/FK/check/partial index |
| Nguyên tử và quyền | Lỗi audit/notification rollback; cutoff, nguồn ngoài phạm vi, HR projection, optional feedback acknowledgement, no-score dashboard, replay và version cũ |
| Chất lượng mã | Ruff `app tests alembic` sạch; mypy **155 file** sạch; ESLint và TypeScript sạch; production API/web build đạt |
| Trình duyệt thật | EMPLOYEE/MANAGER/HR/ADMIN; **10 lần ghi qua form** gồm 4 đăng nhập và 6 bước nghiệp vụ; **16 ảnh**, 1280/390 px; không tràn ngang hoặc lỗi JavaScript |
| Bàn phím | Focus vào dialog, Tab giữ trong dialog, Escape đóng, focus quay lại đúng liên kết mở |

Lượt hồi quy ban đầu có hai lỗi: một test đăng nhập khởi động cùng app trên hai event loop, và một lỗi kết nối PostgreSQL test hết 5 giây khi máy thiếu RAM. Đã tái hiện lỗi vòng đời, sửa **bộ test** dùng một server lifespan với hai HTTP client độc lập; đủ **21 test đăng nhập** đạt. Ca kết nối lỗi và các ca cạnh tranh mới được chạy lại trong 5 vòng, đều đạt. Không sửa xác thực production để che lỗi test. Ma trận 1.085 là **kết quả hợp nhất theo từng test**, không được diễn giải là một lượt duy nhất hoàn toàn xanh. Artifact `backend-summary.json` giữ cả lỗi ban đầu và kết quả cuối.

Browser phát hiện lỗi ghép prefix API trong lệnh mới; đã sửa transport và thêm ba test kiểm tra URL thực tế cho lệnh công việc/công bố/đóng kỳ. Lượt web 223 test và browser đạt nêu trên đều chạy sau bản sửa này. Sửa định dạng migration 0013/0014 để qua lint không thay quy tắc SQL; đã đối chiếu tương đương và chạy lại cài mới.

## 4. Bản chính, sao lưu và phương án dự phòng

Đã backup PostgreSQL thành pg_dump **246.282 byte**, kiểm tra danh mục, **thực sự phục hồi** vào DB test riêng và đối chiếu fingerprint mọi cột/bản ghi. Bản phục hồi nâng từ `20261201_0013` lên `20261206_0014` vẫn khớp dữ liệu cũ.

Ngay trước nâng bản chính, fingerprint được kiểm tra lại để phát hiện dữ liệu thay đổi sau backup. Sau nâng cấp, **41 bảng cũ / 1.311 bản ghi khớp hoàn toàn**; tám bảng settlement mới rỗng ở thời điểm đối chiếu, không backfill. Không sửa `.env`, key AI, mật khẩu, seed chính, kỳ đang chạy hoặc volume PostgreSQL. API/web/PostgreSQL đều healthy; login HTTP 200, readiness 200, endpoint settlement yêu cầu đăng nhập, controller đồng hồ test trả 404 trên bản chính.

Image đang chạy: API **`d64bbda064f6`**, web **`1cb06ff3e74f`**. Giữ image thật trước nâng cấp ở tag `phase13-before-phase14`. Image dự phòng `insighthr-api:phase14-readonly-rollback` dùng code Phase 13, migration head mới và chặn ghi nghiệp vụ; thử với bản DB phục hồi đã nâng 0014 cho **readiness 200 / ghi 503 / đọc chưa đăng nhập 401**. Một lần thử đầu dùng DB test đã được fixture dọn schema nên readiness đúng là 503; lượt hợp lệ sau đó dùng bản phục hồi đã nâng cấp. Không downgrade khi đã có dữ liệu mới; khôi phục chức năng đầy đủ bằng bản sửa tiến.

Backup/fingerprint giữ cục bộ trong `.superpowers/phase14/release/`, không đưa lên Git. Container PostgreSQL hồi quy do lượt này tạo đã được xác minh nhãn và dọn; bản sao dump vẫn giữ lại.

## 5. Demo để tự thực hành

**http://localhost:13069**, API 18069; project `insighthr-phase14-acceptance`, DB `settlement_demo_test` dùng tmpfs. Sau nghiệm thu vòng đời, demo được làm mới để người thử bắt đầu từ hồ sơ **chưa công bố**, không phải một kỳ đã bị đóng bởi bộ test. Theo [hướng dẫn](phase-14-huong-dan.vi.md) bằng tài khoản quản lý → nhân viên → quản lý → HR; mật khẩu demo `1`.

Kỳ và dữ liệu có nhãn **MÔ PHỎNG THỜI GIAN / DỮ LIỆU HƯ CẤU**. Số điểm browser là **54,23**, tính từ sổ đo của câu chuyện demo; đây là fixture khác với golden fixture 90,54. Đồng hồ nghiệp vụ test đi qua hạn phản hồi, đồng hồ xác thực vẫn thực. Controller chỉ được mount trong stack riêng, không đóng gói trong API production. Gemini tắt và không có output AI giả trong demo Phase 14.

Artifact local: `.superpowers/phase14/backend-{unit,group0,group1,group2}.xml`, `auth-fixed.xml`, `races-1.xml` đến `races-5.xml`, `backend-summary.json`, `web-final.log`, `browser/result.json`, `browser/navigation.json`, các ảnh và `release/{before,restore,restore-upgraded,after,smoke}.json`. Log build/stack ở `.superpowers/phase14*`; không commit cookie, profile trình duyệt hoặc dump.

## 6. Giới hạn và bước tiếp

**Gemini thật chưa kiểm chứng trong lượt này, 0 request live.** Phase 14 kiểm chứng nghiệp vụ và điểm xác định; không chứng minh chất lượng AI coaching. Chưa có pilot người dùng doanh nghiệp, benchmark đầy đủ 60 người, HA hoặc đánh giá production. Giới hạn gói 5.000 stream/1.000 việc tồn/2 MiB là guard rõ ràng; số đo 16 query chỉ thuộc fixture đã nêu.

Phase 15 vẫn cần kế hoạch và phê duyệt riêng cho đổi baseline giữa kỳ, bàn giao quản lý, scheduler hoặc mở lại hồ sơ đã chốt. Trước mắt nên thực hành Phase 14 theo role, ghi chỗ khó hiểu và điều chỉnh từ thao tác thực tế.
