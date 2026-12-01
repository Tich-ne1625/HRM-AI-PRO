# Báo cáo Phase 13 — AI cố vấn trong quá trình làm việc

Ngày **01/12/2026**. Baseline code Phase 12 `2f2e29d`, kế hoạch `1565569`, schema cũ `20261125_0012`, schema mới **`20261201_0013`**.

**Trạng thái: hoàn thành Phase 13 trong phạm vi nghiệm thu offline local; đã cập nhật bản Docker chính và giữ nguyên dữ liệu cũ.** Chưa kiểm chứng Gemini thật trong lượt này. Đây là nghiệm thu local, không phải xác nhận CI hoặc sẵn sàng production.

## 1. Đã xây dựng

| Người dùng | Chức năng được cung cấp |
| --- | --- |
| Nhân viên | Hỏi riêng trên kế hoạch/việc/check-in của mình; xem nguồn; đề xuất việc, chuẩn bị check-in riêng hoặc chọn đoạn để chia sẻ |
| Quản lý | Hội thoại riêng trong phạm vi nhân viên trực tiếp; xem dữ kiện và quy tắc KPI; xác nhận giao việc TODO hoặc chuẩn bị hỗ trợ |
| HR | Hội thoại theo kỳ với số lượng trạng thái/chờ/quá hạn, gồm check-in quá hạn; không nhận số KPI, biên bản riêng hoặc hội thoại cá nhân |
| Admin | Không có nút hay quyền cố vấn nghiệp vụ |

Ngữ cảnh dùng lại phép tổng hợp Phase 12, gồm chiều mục tiêu, baseline, target, tiêu chuẩn nghiệm thu, quy tắc nguồn và mốc. Không cộng số chờ vào actual, không coi thiếu dữ liệu là 0, không tự chia target theo ngày để kết luận chậm. Lời khuyên không tự trở thành điểm, số xác minh hoặc kết quả nghiệm thu.

UI giữ bốn tab nghiệp vụ. Khung cố vấn có Trao đổi/Nguồn/Lượt trước, quay về nội dung mà giữ bản nhập; nguồn ghi đúng lượt và thời điểm. Chat có nội dung chưa gửi ngăn việc chuyển panel tự động; chat trống có thể thu gọn. Người nhận chỉ đọc comment đã được chọn chia sẻ, không mở hội thoại riêng của người gửi.

Ba hành động có xem trước và xác nhận:

- Tạo công việc qua form dùng chung: nhân viên tạo **PROPOSED**, quản lý giao **TODO**; mã nguồn, mục tiêu, đầu ra và hạn do người dùng kiểm tra.
- Ghép vào chuẩn bị riêng của check-in SCHEDULED/OPEN cùng kế hoạch; dùng đúng version preparation, giữ phần riêng đã có, không ghi đè bản đang chia sẻ.
- Chia sẻ các đoạn đã chọn vào comment của một việc cùng kế hoạch, có nhãn AI và người nhận rõ; thông báo đi cùng transaction.

## 2. Ràng buộc kỹ thuật

Năm bảng mới lưu thread, turn, context bất biến, handoff/receipt và usage. Owner/audience/anchor cố định. Các trigger và FK kiểm tra cùng cycle/plan/owner, khóa sửa nguồn đã lưu và kết quả terminal. Không backfill dữ liệu hoặc hội thoại giả.

Mỗi lượt thực hiện reserve → nhả transaction/connection → gọi provider → reauthorize/fence → complete. Replay cùng UUID không gọi lại provider. Giới hạn bền vững: 1 RUNNING/người, mặc định 4 toàn hệ thống, 10 giây giữa lượt, 5 lượt/10 phút và 50 lượt/ngày UTC. Lịch sử tối đa 6 lượt thành công có quyền; 40 nguồn, context 32.000 byte và ngân sách nội dung gửi gồm prompt/câu hỏi/lịch sử tối đa 48.000 byte.

Nguồn tự động loại chuẩn bị riêng, chat riêng, 360 gốc và HR_PRIVATE cũ. Provider nhận alias cùng nội dung đã giảm định danh, không nhận manifest ID/route nội bộ. Giảm định danh văn bản tự do là best effort. Chuẩn bị đã chia sẻ bị đổi phiên bản/thu hồi làm lời khuyên phụ thuộc RESTRICTED, bị loại khỏi lịch sử tiếp theo; chia sẻ lại không làm bản cũ hiện lại. Replay receipt giữ được kết quả đã xác nhận nhưng không trả preview bị hạn chế.

Handoff gọi domain service hiện có trong cùng transaction với receipt/audit/notification. Deadline được kiểm tra cả ở đường tạo việc thông thường và đường AI. Không có đường vòng qua nghiệm thu hoặc xác minh. AI báo cáo LEGACY vẫn dùng schema sáu trường và quyền PUBLIC/HR_PRIVATE cũ.

## 3. Kiểm chứng đã chạy

| Kiểm tra | Kết quả |
| --- | --- |
| Hồi quy backend toàn dự án | **1.038 passed**, 3.087,73 giây, PostgreSQL tmpfs riêng; không skip |
| Bộ cuối coaching + adapter Gemini cũ + migration/demo | **59 passed**, 284,25 giây, DB regression riêng; không skip |
| Web toàn dự án | **210 passed**, 29 file |
| Web sau điều chỉnh cuối phần chat/coaching | **17 passed**, gồm bảo vệ bản nhắn chưa gửi và nguồn đúng lượt |
| Ruff / mypy | Sạch; mypy **144 source files** |
| Web lint / TypeScript | Qua |
| Production Docker build API/web | Qua, TypeScript bật trong build |
| Browser form thực tế | EMPLOYEE/MANAGER/HR/ADMIN, **1280 và 390 px**, không lỗi runtime được ghi nhận |
| SDK Google thật với MockTransport | Cấu trúc coaching, lỗi SDK/output, một lần thử, không tools và đóng client; không gọi mạng Gemini |
| Dependency production web | `npm audit --omit=dev`: 0 advisory tại thời điểm chạy; không thay thế kiểm toán bảo mật |

Collection hiện tại có **1.041 test backend**: lượt tổng thể 1.038 chạy trước ba bổ sung cuối; ba ca đó và các sửa cuối thuộc bộ 59 đã qua. Không cộng các lượt chạy lại thành số test duy nhất. Web có thêm một ca chat sau lượt toàn bộ, nằm trong bộ 17 cuối.

Các ca trọng yếu gồm: đọc chéo role/owner; đổi quản lý/role/thu hồi session khi provider đang chạy; provider không giữ connection; cạnh tranh replay chỉ gọi một lần; hai lần xác nhận chỉ tạo một việc; quota/cooldown/lease; lỗi/citation sai; chuẩn bị riêng và thu hồi nguồn; chia sẻ đúng excerpt có thông báo; lỗi audit/notification rollback entity và receipt; cutoff; schema parity, nâng/hạ/nâng migration và giữ nguyên toàn bộ cột/bản ghi Phase 12; seed demo idempotent và từ chối DB có dữ liệu công ty.

Nguồn/preparation được kiểm tra theo batch khi đọc lịch sử hoặc chọn đích, không truy vấn từng bản chuẩn bị cho mỗi dòng. Probe chỉ đọc trên demo cuối:

| Role | SQL | Nguồn | Byte context | Thời gian dựng context tại máy nghiệm thu |
| --- | ---: | ---: | ---: | ---: |
| Nhân viên | 26 | 25 | 7.461 | 293,53 ms |
| Quản lý | 28 | 25 | 7.461 | 241,13 ms |
| HR | 13 | 1 | 922 | 115,75 ms |

Không có INSERT/UPDATE/DELETE, không gọi provider; các aggregate khớp Phase 12. Đây là số đo fixture local, không phải benchmark toàn công ty hoặc độ trễ Gemini thật. Truy vấn số liệu chỉ trong kế hoạch/kỳ được phép; các nguồn văn bản được chọn có giới hạn và thông báo giới hạn.

## 4. Triển khai và giữ dữ liệu

Đã nâng bản chính từ `20261125_0012` lên `20261201_0013`. Script `scripts/phase13_preserve.py` tạo pg_dump **219.686 byte**, kiểm tra danh mục dump, đối chiếu fingerprint **mọi cột và 1.311 bản ghi trong 36 bảng cũ**: hoàn toàn khớp. Năm bảng coaching mới rỗng tại thời điểm đối chiếu, không có backfill. API/web/PostgreSQL chính đều healthy. Chưa thử restore bản dump chính này; kiểm tra nâng/hạ/nâng và giữ dữ liệu đã thực hiện trên DB fixture riêng.

Image đã triển khai: API `5a0034f9c187`, web `662610f2d1ce`. Image cũ giữ tại tag `phase12-before-phase13` để quay lui. Không sửa `.env`, đổi mật khẩu, reseed, đóng kỳ chính hay chuyển LEGACY thành CONTINUOUS. Bản chính tiếp tục ở **http://localhost:3000**; dùng demo riêng dưới đây để thực hành quy trình CONTINUOUS khi kỳ chính vẫn là LEGACY.

Demo riêng **http://localhost:13059** / API **18059**, project `insighthr-phase13-acceptance`, database `coaching_demo_test` trên tmpfs. Marker `continuous-coaching-demo-v1`; seed không tạo output AI hoặc gọi provider. Runner offline nằm ngoài package production, chỉ mount trong Compose test và từ chối môi trường/database khác. Đáp án luôn có nhãn **KIỂM THỬ OFFLINE**.

Artifact local, không commit: `.superpowers/phase13/backend.xml`, `coaching-release.xml`, log web/build, `browser/result.json`, ảnh theo role/viewport, `context-probe.json` và thư mục backup/fingerprint `release/`.

## 5. Giới hạn và bước tiếp

**Gemini thật: chưa kiểm chứng, 0 request live trong lượt này.** Không dùng key đang lưu trong `.env` để chạy fixture hoặc tự đổi model/quota. MockTransport và fake provider chỉ chứng minh contract/quy trình; chưa chứng minh nội dung Gemini đáp ứng [rubric ngữ nghĩa](phase-13-validation.vi.md). Không suy ra ready production/HA hoặc an toàn tuyệt đối từ các kết quả local.

Phase 14–15 chưa triển khai: đối soát/giải trình/điểm/chốt CONTINUOUS, bàn giao quản lý, baseline và scheduler. Phase 13 không tự chấm điểm hoặc ra quyết định nhân sự. [Hướng dẫn thao tác theo role](phase-13-huong-dan.vi.md), [contract](phase-13-contract.vi.md), [kế hoạch](superpowers/plans/2026-11-25-phase-13-contextual-ai-coaching.md).
