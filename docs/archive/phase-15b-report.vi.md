# Báo cáo Phase 15B1 — gia hạn công việc có phê duyệt

Baseline `ffea0ed`, ngày triển khai **06/12/2026**. Phạm vi: đề nghị gia hạn của người thực hiện → quyết định của quản lý trực tiếp → cập nhật hạn hiệu lực, giữ hạn gốc và lịch sử. Xem [contract](phase-15b-deadline-contract.vi.md) và [hướng dẫn thực hành](phase-15b-huong-dan.vi.md).

**Đã hoàn thành Phase 15B1 và nâng bản chính trong phạm vi đã kiểm chứng.** CI nghiệm thu tại `0470d7a`: **1.147 backend / 225 web**, quality/build và Docker smoke/persistence đều đạt. Các phần 15B2–15D chưa hoàn thành.

## Kết quả triển khai

- Bảng đề nghị riêng, một đề nghị đang chờ mỗi công việc; trường đề nghị bất biến và quyết định chỉ ghi một lần, có bảo vệ tại database.
- Nhân viên gửi/rút; quản lý hiện tại đồng thời là người nghiệm thu mới được duyệt/từ chối. Không có quyền duyệt thay cho HR/Admin.
- Kiểm tra cutoff, trạng thái, phiên bản và replay; deadline, lịch sử, audit, thông báo cùng transaction. Lỗi phát tín hiệu phải hoàn tác quyết định và hạn.
- Khung gia hạn trong chi tiết công việc hiện có, xem lại trước khi gửi; lịch sử có người gửi/người duyệt/người xử lý, hạn gốc và hạn hiệu lực. Nút thao tác theo quyền trả từ server.
- Sidebar sẵn có nhận thông báo và việc chờ duyệt. Bộ nhắc 15A đọc hạn hiệu lực mới sau khi phê duyệt; không xóa tin cũ hoặc dấu đọc.
- Migration `20261206_0015` thêm bảng và mở rộng loại sự kiện, không backfill công việc cũ. Hạ migration bị từ chối nếu đã có lịch sử đề nghị.

## Bằng chứng kiểm chứng

| Gate | Kết quả |
| --- | --- |
| Hồi quy local | **82/82**: gia hạn, công việc, nhắc hạn, thông báo và smoke |
| Migration/quyền bổ sung local | **48/48**: nâng/hạ, metadata, dữ liệu cũ, tài khoản khóa và hoàn tác đề nghị khi lỗi signal, cùng các kiểm tra schema/quyền đã có |
| Cạnh tranh | **5 lượt liên tiếp đạt**, mỗi lượt gồm hai yêu cầu gửi cạnh tranh và hai quyết định cạnh tranh; chỉ một yêu cầu/quyết định thắng |
| Backend quality | Ruff sạch; mypy **159 file nguồn** không lỗi |
| Web | **225/225**, gồm hai test xác nhận đề nghị/quyết định; sau cập nhật nhỏ chạy lại 10/10 test workspace, TypeScript và ESLint đều đạt |
| Image production | API và web build thành công; demo dùng hai image cuối tại `insighthr-*:phase15b-acceptance` |
| Edge thật | Đăng nhập bốn role; gửi qua form → quản lý mở từ thông báo → duyệt qua form → nhân viên đọc hạn mới; HR/Admin GET riêng trả 404 |
| Bố cục | Sáu ảnh ở **1280/390px**, không tràn ngang, một cửa sổ công việc, không lỗi JavaScript runtime |
| Bảo toàn nghiệp vụ | Hạn gốc giữ nguyên; deadline chỉ đổi sau duyệt; version/revision/mục tiêu/xác nhận kế hoạch không đổi |
| Backup/restore | Backup bản chính schema `0014`, phục hồi thật vào DB riêng; **49 bảng / 1.311 bản ghi** có fingerprint toàn bộ cột/dòng khớp |
| CI | **1.147 backend / 225 web**, Ruff/mypy 159 file, lint/typecheck/build và Docker smoke/persistence đều đạt ở [run 47669748282, commit `0470d7a`](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/47669748282) |
| Nâng bản chính | Head **`20261206_0015`**, 50 bảng; toàn bộ 49 bảng / 1.311 dòng cũ giữ nguyên, bảng gia hạn mới rỗng |
| Vận hành sau nâng cấp | Cổng **3000/8000** và demo **13089/18089** kết nối web–API thành công; API/web/PostgreSQL/worker cả hai stack healthy, migration/seed thoát mã 0 |

Các lượt có kiểm tra trùng nên không cộng 82, 48 và các lượt cạnh tranh thành tổng test độc lập. Nhóm gia hạn có **30 trường hợp**; CI đầy đủ là gate hồi quy cuối.

Đã sửa hai kỳ vọng kiểm chứng: trường hợp tài khoản bị khóa trả **403 tại lớp phân quyền** thay vì 409; Docker/persistence probe trước đây còn kỳ vọng schema `0014`, nay đồng bộ `0015`. Không bỏ hoặc nới bước đối chiếu dữ liệu trước/sau restart.

Bằng chứng local ở thư mục Git-ignored `.superpowers/phase15b/`: `regression.xml`, `migration.xml`, `race-1.xml` đến `race-5.xml`, `browser/report.json`, sáu ảnh PNG và `release/before.json`, `release/restore.json`, `release/after.json`, `release/health.json`, `release/phase15b-before.dump`. Log/ảnh/metadata không in key Gemini, mật khẩu thật, token GitHub hoặc cookie; metadata dữ liệu chỉ có hash/count. Dump là bản sao đầy đủ của database, được giữ cục bộ ngoài Git.

## Bàn giao bản chạy

Bản chính `http://localhost:3000` đã dùng image mới, giữ nguyên volume PostgreSQL, tài khoản, mật khẩu và cấu hình `.env`. Không nạp lại demo, không chuyển kỳ LEGACY thành CONTINUOUS. Worker được tạm dừng trong lúc đối chiếu dữ liệu và đã bật lại bằng image mới sau khi khớp fingerprint.

Image trước nâng cấp giữ tại `insighthr-api:phase15a-before-phase15b` và `insighthr-web:phase15a-before-phase15b`. Đây là bản lưu phục vụ phục hồi có kiểm soát; không chỉ đổi image về cũ khi database đã có lịch sử schema mới. Khi có đề nghị, downgrade bị chặn để giữ lịch sử; dùng forward fix hoặc bản phục hồi riêng.

Demo `http://localhost:13089` đã có một đề nghị được duyệt qua form thật để xem hạn gốc/hạn hiệu lực. Có thể tiếp tục thử việc khác theo [hướng dẫn](phase-15b-huong-dan.vi.md). Container PostgreSQL test và hồ sơ Edge tạm của lượt nghiệm thu đã được dọn; giữ backup, ảnh, log và các stack demo hiện có.

## Giới hạn

Đây là **15B1**, không phải toàn bộ Phase 15. Chưa có thay target/trọng số/cách đo giữa kỳ (15B2), bàn giao quản lý (15C), pilot người dùng và đánh giá hiệu quả doanh nghiệp (15D). Chỉ gia hạn, không rút ngắn hạn bằng một quyết định của quản lý. Không thay lịch workflow, số đo hoặc công thức tính điểm; không dùng AI duyệt hoặc chấm điểm. Không gọi Gemini thật trong lượt này.
