# Phase 14 — Quyết định triển khai và điều kiện kiểm chứng

Ngày chốt: **06/12/2026**, theo yêu cầu triển khai của người dùng. Baseline kế hoạch `3ff57af`, code trước đó `c2b7aac`. [Contract](phase-14-contract.vi.md), [kế hoạch](superpowers/plans/2026-12-05-phase-14-evidence-based-review.md). Tài liệu này ghi quyết định cụ thể trước nghiệm thu; kết quả chạy thực tế được ghi riêng trong báo cáo.

## 1. Máy trạng thái và quyền

| Lệnh | Người thực hiện | Điều kiện chính | Kết quả |
| --- | --- | --- | --- |
| Xem trước | Nhân viên của hồ sơ / quản lý trực tiếp | Có kế hoạch CONTINUOUS đúng scope | Chỉ đọc; chưa tạo review, nguồn hay điểm đã công bố |
| Công bố | Quản lý trực tiếp, không tự duyệt mình | ACTIVE, đã qua hạn xác minh, hash/version đúng, hết blocker | Publication mới bất biến, thông báo, hạn phản hồi ít nhất 72 giờ |
| Đã đọc | Nhân viên của hồ sơ | Đúng publication hiện hành, trong hạn, chưa có receipt đọc | Chỉ ghi đã đọc, không đồng ý và không giải quyết câu hỏi |
| Hỏi / ý kiến khác | Nhân viên của hồ sơ | Đúng publication, còn thời gian phản hồi | Bản ghi chia sẻ với quản lý và HR; không tự thêm actual |
| Trả lời | Quản lý trực tiếp | Câu hỏi cùng review, đúng publication của câu hỏi, chưa trả lời | Phụ lục bất biến, thêm ít nhất 72 giờ phản hồi |
| Đối soát nguồn chờ | Quản lý trực tiếp | Đúng dòng/revision hiện hành cần xử lý | Nêu lý do không dùng bản chờ; không sửa trạng thái ledger hoặc khôi phục nguồn treo |
| Đề nghị cửa sổ | Quản lý trực tiếp | Nguồn đã nộp trước cutoff, hai hạn tương lai có thứ tự, không có phiếu mở khác | `REQUESTED`, chặn công bố/chốt |
| Cho phép / từ chối | HR | Phiếu `REQUESTED`, version đúng; cho phép khi hạn nộp chưa qua | `APPROVED` hoặc `REJECTED`; không xác minh giá trị số |
| Đóng cửa sổ | HR | Phiếu `APPROVED`, có lý do | `CLOSED`; bản chờ vẫn cần được giải quyết hoặc có disposition |
| Chốt hồ sơ | HR | Publication/hash/version hiện hành, hết hạn phản hồi, mọi câu hỏi có trả lời, hết blocker | `FINALIZED`, khóa writer ở participant/plan |
| Đóng kỳ | HR | Mọi participant có hồ sơ chốt hợp lệ, snapshot/counter/hash khớp | `CLOSED` nguyên tử; chỉ đọc |

Review dùng `PREPARING → PUBLISHED → FINALIZED`. `STALE` là phép đối chiếu căn cứ, không viết lại publication cũ. Phiếu dùng `REQUESTED → APPROVED → CLOSED` hoặc `REQUESTED → REJECTED`. Mỗi plan chỉ có một phiếu REQUESTED/APPROVED. Hết hạn không tự đổi trạng thái hoặc tạo đồng thuận.

`expected_version=0` chỉ cho hồ sơ chưa tồn tại. Version tăng theo lệnh; client dùng version server trả về, không đoán tăng một đơn vị. Mọi command gắn actor/UUID/hash, retry xét quyền hiện hành trước đọc receipt. Cùng UUID khác target/action/nội dung trả 409. ACK cho cùng publication/người chỉ có một receipt đọc.

## 2. Căn cứ và tính điểm

- Không sửa engine v1 hoặc `EmployeeKPI.actual`. `continuous-1` nhận exact numerator/denominator, mục tiêu, chiều tốt và weight đã duyệt; policy từ cycle snapshot.
- Giữ luật SUM/LAST/RATIO/MILESTONE, cap, trọng số 70/30 nếu đó là policy của kỳ, và cách lấy trung bình rating SUBMITTED hiện có. HALF_UP ở ranh giới lưu/hiển thị; không cộng lại các điểm con đã làm tròn.
- Một nguồn được ghim bằng measurement/revision và **event xác minh có thật**, có FK và payload số để tái tính. Thiếu lịch sử xác minh là lỗi căn cứ, không được công bố số đó. Chỉ có nguồn đã xác minh hiệu lực; VOID/treo/chờ được tách riêng.
- Hash bao gồm manifest, policy, thuật toán, lịch kỳ, counter số đo/feedback và `source_version` của đối soát. `known_at` được lưu để đọc lịch sử, không làm hash thay đổi mỗi GET.
- `source_version` tăng khi phiếu hoặc disposition thay đổi; hỏi/trả lời/đọc không làm nguồn số tự stale. HR queue dùng các counter để lọc nhanh; lúc chốt luôn thu thập/kiểm tra hash đầy đủ dưới khóa.
- Việc, check-in và hỗ trợ còn mở được ghim bằng trạng thái/người giữ bước/hạn. Không tự hoàn thành việc hoặc tạo kế hoạch kỳ sau. Nội dung riêng của preparation và hội thoại AI không đi vào gói.
- Policy không hợp lệ hoặc điểm vượt phạm vi lưu không được cắt/ép số. Kỳ mới có LOWER_IS_BETTER phải có cap hữu hạn trước kích hoạt. Không chữa policy ACTIVE cũ bằng sửa snapshot ngầm.
- Đủ dữ liệu phải công bố SCORED; thiếu dữ liệu được công bố INSUFFICIENT_DATA có lý do, `result=null`. Không biến thiếu số/rating thành 0 hoặc chia lại trọng số. Hồ sơ không điểm tách khỏi trung bình.
- Phiếu optional còn OPEN được đếm và hiển thị riêng; HR xác nhận đúng số này khi chốt. Phiếu này không có rating để tính, nhưng không được giấu khỏi hồ sơ.

Fixture chuẩn bốn cách đo cho KPI **90,78**, 360 **90,00**, tổng **90,54**. Fixture làm tròn: actual `1/6`, target `0,8`, KPI weight 100% cho **20,83**; dùng nhầm `0,1667` cho **20,84**. Bộ test phải phân biệt hai kết quả.

## 3. Quyền đọc và giao diện

Nhân viên/quản lý xem nguồn thuộc scope hiện hành. HR chỉ nhận điểm tổng/thành phần, policy, số lượng, lý do/giải trình đã công bố và metadata; không nhận source payload, bảng rating riêng hay chat/preparation riêng. ADMIN không có API/entry kết quả mới. Publication, lịch sử và nguồn mở chi tiết đều kiểm tra quyền, không chỉ ẩn nút.

```text
Chu kỳ → người tham gia → [Kết quả & giải trình]
┌ Tên người · kỳ · trạng thái · người cần làm · hạn ─── [X] ┐
│ [Kết quả] [Căn cứ] [Giải trình & lịch sử]                 │
│ Điểm / thiếu dữ liệu → lý do → một hành động theo role   │
│ Mở nguồn tại chỗ; giữ bản nhập khi mạng lỗi              │
└─────────────────────────────────────────────────────────┘
```

HR dùng hàng đợi ngay trong chi tiết kỳ, lọc người/phòng ban/quản lý/bước. Giữ bốn tab công việc và sidebar hiện có. Gói công bố có bước xem trước/xác nhận; phiên bản/căn cứ đổi làm xác nhận cũ mất hiệu lực. Bản nhập từng tab độc lập, đóng modal khi còn bản nhập có cảnh báo. SSE làm mới hồ sơ/hàng đợi/thông báo; đọc notification không phải đọc kết quả hoặc hoàn thành công việc.

Nguồn mở bằng chi tiết revision được ghim, không điều hướng sang bản số hiện hành rồi giả là lịch sử. Không hiển thị dữ liệu cache khi server trả lỗi quyền; key query có người/role/scope.

## 4. Giới hạn vận hành và giao dịch

Budget MVP cho một hồ sơ: **5.000 dòng nguồn**, **1.000 việc/check-in/hỗ trợ tồn đọng**, **2 MiB gói căn cứ UTF-8**; vượt budget trả lỗi rõ, không bỏ nguồn âm thầm. Lịch sử/queue phân trang 20 dòng. Bộ kiểm chứng phải đo query với 1 và 1.001 nguồn, chặn N+1; ngưỡng kiểm thử hiện tại tối đa 24 truy vấn trong collector và không tăng theo từng nguồn. Đây là giới hạn được công bố, chưa phải benchmark production toàn công ty.

Thứ tự khóa: organization guard → user/session → cycle → participant → plan → đối tượng miền/settlement/case. Writer cũ và handoff cũng chịu khóa cuối kỳ, không có cờ client để bỏ cutoff. Không gọi provider trong giao dịch. Publication/receipt/lịch sử/audit/notification cùng commit hoặc rollback. DB chặn sửa/xóa publication, nguồn, discussion, disposition, scope và receipt; identity của case/review được giữ, review đã chốt bất biến.

## 5. Kiểm chứng cần có

- Số học/golden/zero/null/cap/overflow; lấy lại đúng kết quả từ gói cũ.
- Fresh migration và metadata parity; nâng 0013 → 0014 → 0013 → 0014 với fingerprint toàn cột/bản ghi cũ không đổi.
- Role × scope × trạng thái × hạn; CSRF, giả UUID, quyền đổi, không tự duyệt, HR không xác minh/nhập số.
- Correction sau hạn chỉ trên nguồn được phép, không tạo nguồn mới; disposition không chuyển pending thành verified; pending cũ không bị cộng hai lần.
- Retry cùng UUID, khác nội dung, hai publication cạnh tranh, mở phiếu với chốt cạnh tranh; lặp race ít nhất 5 vòng, không deadlock hoặc nhân notification.
- Fault injection sau ghi dữ liệu/audit/notification phải rollback cả gói và receipt. Close không có trạng thái chốt nửa chừng.
- Đã đọc không giải quyết câu hỏi; công bố lại không thừa kế receipt; câu hỏi cũ còn chờ vẫn chặn chốt; ý kiến khác giữ nguyên trong lịch sử.
- Full backend/web, Ruff/mypy, lint/typecheck, production build; browser thật bốn role tại 1280 và 390 px. Chỉ báo kết quả đã chạy, tách local/CI/live AI.

## 6. Demo thời gian và bảo toàn bản chính

`scripts/phase14_acceptance_app.py` chỉ được mount trong stack test có đúng DB `settlement_demo_test`, APP_ENV=test và Gemini tắt. Nó seed dữ liệu hư cấu qua service thật và cho bộ kiểm thử chuyển thời gian nghiệp vụ qua hạn. Đồng hồ xác thực vẫn thực; production package không chứa script hoặc cấu hình đổi đồng hồ. Điểm do engine tính từ nguồn hư cấu, không phải số fixture được gán vào review.

Stack riêng cổng **13069/18069**, PostgreSQL tmpfs, không đọc `.env` hoặc volume công ty. Không gọi Gemini, không thay key/mật khẩu/kỳ ACTIVE chính để làm demo. Clock controller có token chỉ của test stack và ghi lịch sử mô phỏng. Tài liệu dùng phải ghi rõ đây là mô phỏng thời gian.

Nâng bản chính chỉ sau các gate: backup → restore kiểm tra ở môi trường riêng → fingerprint/cột/bản ghi cũ → migration/build/deploy → đối chiếu lại. Image rollback riêng giữ code Phase 13, kèm migration head mới để readiness nhận đúng schema, và **chặn ghi nghiệp vụ**: đăng nhập/xem dữ liệu cũ vẫn được, writer cũ không làm sai quy tắc Phase 14. Chỉ giữ tag image cũ chưa đủ vì readiness của nó chưa biết head 0014. Không downgrade schema sau khi đã có hồ sơ mới vì đó là xóa lịch sử mới; khôi phục chức năng đầy đủ bằng bản sửa tiến.
