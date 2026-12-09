# Báo cáo Phase 15D — chuẩn bị và kiểm chứng vận hành

Ngày **10/12/2026**, baseline `60e1d82`, mã fixture nghiệm thu `5557e30`. **D0/D1/D2 đạt; phần tự động của D3 đạt trong phạm vi dưới đây. Chưa có người dùng thật thử, D3/D4 và toàn Phase 15 chưa đóng.** Schema giữ `20261209_0017`; không thêm migration, sửa công thức điểm, cutoff hoặc chức năng web.

[Quy tắc](phase-15d-pilot-contract.vi.md) · [Kế hoạch](superpowers/plans/2026-12-10-phase-15d-operational-pilot.md) · [Hướng dẫn và phiếu thử P01–P12](phase-15d-huong-dan.vi.md).

## 1. Bộ vận hành riêng đã chạy

Web **http://localhost:13119**, API **http://localhost:18119**, project `insighthr-phase15d-acceptance`, database `pilot_demo_test`, volume riêng. API/web/PostgreSQL/worker nhắc hạn đều healthy. Gemini tắt; không gọi provider ngoài trong lượt này. Mở đăng nhập → **Dùng tài khoản riêng** → `hr.pilot@example.com`, mật khẩu **`1`**; các tài khoản khác có trong hướng dẫn.

| Dữ liệu ban đầu | Số lượng / trạng thái |
| --- | --- |
| Hồ sơ / phòng / tài khoản | 60 / 8 / 62; gồm 8 quản lý và 52 nhân viên, thêm HR/Admin |
| Chức danh / danh mục KPI | 9 / 32 |
| Kỳ / kế hoạch | 1 CONTINUOUS ACTIVE / 52 kế hoạch đã được xác nhận |
| Mục tiêu | 208; SUM, RATIO, LAST, MILESTONE, mỗi loại 25% mỗi kế hoạch |
| Công việc | 208; mỗi người có TODO, IN_PROGRESS, SUBMITTED, ACCEPTED |
| Nguồn đo | 260; 208 đã xác minh, 52 đang chờ |
| Check-in / ghi chú riêng / hỗ trợ mở | 60 / 52 / 16; có 8 biên bản đã chia sẻ |
| Phân công phản hồi | 104 SELF/MANAGER đang mở; PEER để HR thực hành giao nhiều người |

SUM ban đầu chỉ tính **3**, không cộng nguồn **2** chưa xác minh; RATIO **8/10 = 80%**, LAST **50**, MILESTONE **30%**. Bộ này được dựng qua các service nghiệp vụ, không chèn sẵn điểm tổng hoặc kết quả AI. Quản lý chưa có cấp trên không được đưa vào kỳ để tự chấm mình. Bộ 60 LEGACY cũ không bị chuyển đổi.

Seeder chỉ chấp nhận môi trường dev/test và database `_test` phù hợp, kiểm tra dữ liệu rỗng và giữ khóa tổ chức trong giao dịch. Toàn bộ fixture cùng marker hoàn tác nếu lỗi muộn; session CLI được thu hồi sau nạp. Chạy lại đúng marker giữ nguyên tiến độ, không reset dữ liệu để trình diễn lại.

## 2. Kiểm thử và CI

[CI tại `5557e30`](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/48379425031) đạt **1.224 backend / 233 web**; Ruff sạch, mypy không lỗi trên **167 file**, Docker smoke đạt. Năm test mới kiểm tra quy mô/nguồn đo/session, chạy lại sau chỉnh dữ liệu, từ chối database hoặc dữ liệu khác, từ chối marker của demo khác và hoàn tác khi lỗi sau khi đã tạo công việc/số đo của người đầu tiên.

Luồng trình duyệt thực hiện bằng form thật: nhân viên bắt đầu/nộp việc → HR xem trước/xác nhận bàn giao → quản lý mới mở thông báo/biên nhận → nghiệm thu việc đang chờ. Đã đối chiếu quản lý cũ nhận 404 khi đọc kế hoạch, Admin nhận 403 khi vào danh sách nhân sự, nguồn KPI giữ nguyên sau bàn giao. Ghi chú check-in chưa chia sẻ vẫn chỉ người sở hữu đọc được. Ở 1280/390 px không tràn ngang trong các màn đã chụp và không có runtime exception.

Công cụ chụp ảnh được bổ sung bước chờ trạng thái UI sau response; giữ ảnh gốc và chụp thêm sáu ảnh readonly khi dữ liệu đã hiển thị ổn định. Đây là kiểm tra tự động, **0 người tham gia thử thực tế**; không thay bằng chứng usability hoặc toàn bộ P01–P12.

Lịch sử thử được giữ: `care01` (Huy) hiện thuộc quản lý kỹ thuật, việc `PILOT-001` đã nghiệm thu. Tổng vẫn 208 việc/260 nguồn; phân công phản hồi thành **105** (gồm phân công cũ đã hủy), có **1 biên nhận bàn giao**. Chạy lại seeder sau luồng này giữ fingerprint của **48 bảng nghiệp vụ**. Để thực hành từ đầu, dùng `care03` theo hướng dẫn, không xóa lịch sử Huy.

## 3. Đo GET qua proxy web

Windows 11; Docker 8 CPU, RAM **4.063.920.128 byte ≈ 3,785 GiB**; **17 container đang chạy** khi đo, gồm các stack demo cũ và PostgreSQL test. Đây là môi trường dùng chung tài nguyên, không phải phòng đo riêng.

Mỗi mức chạy cùng **14 route × 6 lượt = 84 GET**, tổng **252 GET**: danh sách HR có kiểm tra đủ 3 trang/60 hồ sơ, dashboard, phạm vi hai quản lý, việc/mục tiêu/check-in/thông báo của nhân viên. Login và warm-up nằm ngoài stopwatch; thời gian đợi hàng trong client không tính vào độ trễ. Percentile dùng nearest-rank; tối đa 8 worker, timeout 10 giây. Worker nhắc hạn chạy độc lập trong nền.

| Đồng thời | Request | p50 (ms) | p95 (ms) | Request/giây | Lỗi ngoài dự kiến |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 84 | 48,52 | 181,59 | 13,93 | 0 |
| 4 | 84 | 147,14 | 573,55 | 15,09 | 0 |
| 8 | 84 | 321,50 | 606,63 | 19,73 | 0 |

Lượt cuối sau browser smoke đạt mục tiêu đã chốt **p95 ≤ 1.500 ms tại mức 8**, đồng thời 4 kiểm tra từ chối quyền đúng và 48 bảng nghiệp vụ giữ nguyên fingerprint trong lượt GET. Auth, audit, thông báo và bảng phiên bản migration được loại khỏi fingerprint nghiệp vụ vì login/worker có ghi hợp lệ; head được kiểm riêng. Lượt IPv4 trước browser cũng đạt, p95 mức 1/4/8 lần lượt **161,42 / 269,20 / 503,79 ms**; biến động giữa hai lượt được giữ nguyên.

**Kết quả không đạt ban đầu vẫn được ghi nhận:** urllib phân giải `localhost` sang `::1` trước, trong khi Docker bind IPv4; thử TCP IPv6 mất khoảng **2.030 ms** trước khi sang IPv4. Lượt mặc định có p95 **2.541,22 / 2.418,89 / 2.363,45 ms**, không lỗi HTTP nhưng vượt mục tiêu. Công cụ đo sau đó kết nối trực tiếp IPv4, vẫn giữ URL/Origin/cookie `localhost` và đi qua proxy Next.js; không đổi ngưỡng hay sửa runtime để bỏ kết quả này.

Không suy từ số đo GET thành tốc độ render web, ghi nghiệp vụ, realtime/SSE, Gemini hoặc khả năng phục vụ 60 người cùng lúc. Thời gian thao tác và cảm nhận phải ghi riêng khi người dùng thử.

## 4. Bảo toàn và bằng chứng

Bản chính cổng 3000 giữ nguyên **52 bảng / 1.311 dòng**, toàn bộ hash theo mọi cột trùng trước/sau; schema 0017 và cả bốn service healthy. `.env`, image đang dùng và dữ liệu bản chính không được thay để làm pilot. Không triển khai lại bản chính vì lượt này chỉ thêm CLI fixture, công cụ kiểm chứng và tài liệu.

Bằng chứng cục bộ tại `.superpowers/phase15d/` (bị Git bỏ qua):

- `api-fixed.xml`, `api-fixed.log`, `ci-status.json`, log job CI: kiểm thử và quality.
- `benchmark-localhost.json`, `transport.json`, `benchmark-ipv4-before-smoke.json`, `benchmark.json`: kết quả gốc, chẩn đoán transport và hai lượt IPv4; file cuối có SHA công cụ, fingerprint, phần cứng và số lượng dữ liệu.
- `browser/report.json`, ảnh gốc và `*-settled-*.png`, `capture-settled-retry.log`: form thật và đối chiếu giao diện sau khi ổn định. Lần khởi động Edge bổ sung đầu tiên bị đóng kết nối CDP; lượt chạy lại bằng profile kiểm thử riêng đã qua.
- `repeat-after-browser.json`, `main-before.json`, `main-after.json`, `preservation-summary.json`: giữ tiến độ demo, đối chiếu toàn bộ bản chính và health.

Không đưa cookie, API key, bản sao dữ liệu hoặc profile trình duyệt vào Git.

## 5. Phần tiếp theo còn cần làm

Thực hành theo [hướng dẫn P01–P12](phase-15d-huong-dan.vi.md), ghi người thật/role/bước hoàn thành/thời gian/lỗi và phản hồi. Tổng hợp rồi xử lý lỗi sai quyền, mất dữ liệu, sai số hoặc ghi trùng trước khi đóng D4. Bước công bố/chốt phải chờ đúng lịch và thời hạn phản hồi tối thiểu; không đổi đồng hồ để ép hoàn thành pilot. **Chưa có phiên dùng thử, chưa kết luận hiệu quả doanh nghiệp hoặc nghiệm thu Gemini live.**
