# Phase 14 — Kế hoạch đánh giá cuối kỳ có nguồn và giải trình

Thiết kế **05/12/2026**, được người dùng duyệt triển khai **06/12/2026**. Trạng thái: **hoàn thành 8 task trong phạm vi nghiệm thu local ngày 06/12/2026**. Baseline code `c2b7aac`, commit kế hoạch `3ff57af`; migration `20261206_0014`. Bản chính đã nâng cấp sau backup/restore và giữ đủ dữ liệu cũ. CI/live Gemini được báo riêng, không suy từ local. [Báo cáo kết quả và artifact](../../phase-14-report.vi.md), [contract nghiệp vụ](../../phase-14-contract.vi.md), [quyết định kiểm chứng](../../phase-14-validation.vi.md), [hướng dẫn theo role](../../phase-14-huong-dan.vi.md), [lộ trình tổng thể](../../nang-cap-quan-ly-hieu-suat-lien-tuc.vi.md), [kết quả Phase 13](../../phase-13-report.vi.md).

## 1. Mục tiêu và căn cứ

Người xem phải theo được câu chuyện: **đã thống nhất việc gì → đã làm gì → nguồn nào được xác minh → vì sao ra con số này → nhân viên có ý kiến gì → ai chốt bản nào**. Quản lý đánh giá chuyên môn; HR tổ chức/chốt; AI chỉ cố vấn trong quá trình làm.

Phase 13 đã nghiệm thu offline local, không chứng minh chất lượng Gemini thật. Phase 14 có thể thực hiện và nghiệm thu độc lập với provider vì kết quả do code tính từ dữ kiện đã xác minh. Live coaching vẫn là gate riêng trước khi tuyên bố AI dùng thực tế tốt.

| Đối chiếu code hiện tại | Hệ quả khi triển khai |
| --- | --- |
| `progress/aggregation.py` đã giữ exact numerator/denominator, số hiển thị có làm tròn | Adapter phải nhận số chính xác, không chuyển ngược chuỗi phần trăm hiển thị |
| `performance/engine.py` v1 giới hạn actual 4 số lẻ và đòi rating; `evidence.collect` đánh dấu CONTINUOUS là chưa đủ điều kiện | Không gỡ guard rồi gọi lại engine cũ với actual giả; thêm adapter pure và gói căn cứ riêng |
| `EmployeeKPI.actual` và review/revision hiện có thuộc workflow LEGACY | Không ghi đè hoặc chuyển loại lịch sử cũ; schema/serializer mới tách rõ |
| `review_cycles/activation.py` đã chụp scoring policy cho cả CONTINUOUS | Đọc snapshot 70/30/cap của kỳ, không lấy cấu hình mới nhất và không đổi ý nghĩa chính sách |
| `feedback/service.py` khóa ACTIVE/finalized, chưa áp cutoff CONTINUOUS | Cần bổ sung kiểm tra hạn/cửa sổ khóa cho mọi lệnh phân công và gửi, gồm batch; giữ LEGACY |
| Phase 11–12 chặn nộp lại sau cutoff; response deadline có thể bằng verification deadline | Cần phiếu đối soát hạn chế và hạn phản hồi theo lần công bố; không sửa lịch đã đóng băng |
| HR hiện chỉ đọc metadata công việc; check-in/coaching có vùng riêng | Chỉ mở cho HR kết quả/giải trình đã công bố, không mở rộng quyền đọc nguồn riêng |
| `PerformanceService.close` chỉ cho LEGACY; AI/dashboard đọc mô hình review cũ | Thêm close/readiness/reader CONTINUOUS riêng; không làm các mô-đun cũ tưởng đã có kết quả tương thích |
| Web có role sidebar, participant modal, SSE và cache fencing | Tận dụng entry Kết quả, dialog/notice có sẵn; không xây thêm một hệ thống điều hướng |

## 2. Các quyết định đề xuất cần duyệt cùng kế hoạch

1. Giữ công thức và scoring policy đã đóng băng; thực hiện tính chính xác qua adapter `continuous-1`, không để quản lý/HR sửa tay điểm.
2. Chốt gói nguồn theo lần công bố sau hạn xác minh. Chỉ nguồn VERIFIED hiệu lực hợp lệ vào actual; bản chờ/tồn đọng có quyết định đối soát và lý do rõ.
3. Ngoại lệ sau hạn chỉ cho dòng đã nộp trước cutoff, có HR mở cửa sổ và quản lý xác minh. Không cho tạo nguồn muộn/backdate hoặc thay baseline.
4. Thiếu dữ liệu không thành 0: có loại hồ sơ cuối cùng `INSUFFICIENT_DATA`, không có điểm tổng, tách thống kê. Đây là đề xuất mới để kỳ có thể kết thúc minh bạch khi không còn đủ căn cứ.
5. Nhân viên có tối thiểu 72 giờ phản hồi mỗi bản công bố/trả lời. Đã đọc không phải đồng ý; không ép đồng thuận. Câu hỏi chưa trả lời chặn chốt; còn ý kiến khác đã được trả lời được ghi nguyên trạng khi HR chốt.
6. Không mở khóa sửa hồ sơ FINALIZED, bàn giao quản lý, scheduler hoặc nhận nguồn hoàn toàn mới sau hạn trong Phase 14. Những nhu cầu đó cần chính sách riêng.

## 3. Thứ tự thực hiện

| Task | Phụ thuộc | Đầu ra review được | Trạng thái |
| --- | --- | --- | --- |
| 0 | Baseline Phase 13 | Chốt contract, state machine, fixture và wireframe | Đã chốt theo phê duyệt; xem validation |
| 1 | 0 | Schema hồ sơ/publication/nguồn/giải trình/phiếu/receipt và upgrade test | Đạt local: fresh/upgrade/downgrade/parity và fingerprint dữ liệu |
| 2 | 1 | Đối soát read-only, gói nguồn và kiểm tra freshness | Đạt local: 1/1.001 nguồn cùng 16 query, source hash/provenance và projection |
| 3 | 1–2 | Adapter tính chính xác và hồi quy LEGACY | Đạt local: golden 90,54, làm tròn exact và hồi quy chế độ cũ |
| 4 | 1–3 | Phiếu đối soát có phạm vi, cutoff feedback và khóa writer | Đạt local: phạm vi/cutoff/rollback, 5 vòng cạnh tranh mới |
| 5 | 2–4 | Công bố, phản hồi, chốt và đóng kỳ nguyên tử | Đạt local: luồng API/browser trọn vòng; ý kiến khác giữ sau chốt |
| 6 | 2–5 | UI role/modal, thông báo, dashboard và reader theo mode | Đạt local: 223 test web, browser 4 role/2 viewport, Tab/Escape/focus |
| 7 | 0–6 | Demo trọn vòng, gate kỹ thuật, backup/restore và tài liệu bàn giao | Đạt local: ma trận 1.085 backend, build/quality, restore thật, bản chính giữ 1.311 dòng; xem báo cáo để phân biệt lượt chạy lại/CI/live |

Không có ước lượng ngày hoàn thành trước khi chốt phạm vi. Mỗi task phải có kết quả kiểm chứng riêng; không đợi đến cuối phase mới thử quyền và rollback.

## Task 0 — Chốt nghiệp vụ và kịch bản

- Đối chiếu HEAD/working tree lúc bắt đầu; không đè thay đổi mới của người dùng. Kiểm tra toàn bộ contract Phase 11–13 và writer liên quan.
- Chốt outcome có điểm/không đủ dữ liệu, loại quyết định đối soát, phạm vi phiếu, quyền HR đọc gói đã công bố và nguyên tắc không đồng thuận.
- Chốt state transition cụ thể cho publication, câu hỏi/trả lời/receipt, phiếu ngoại lệ; mỗi command ghi role, scope, hạn, version, lock, side effect và mã lỗi.
- Chốt projection dữ liệu theo role trước schema. Nội bộ có rating/ID nguồn không có nghĩa được serialize sang nhân viên, quản lý, HR hay provider.
- Fixture có đầu–cuối: một nhân viên/hai người vận hành/HR, bốn phương pháp đo; có case số sai, thiếu nguồn, hỏi lại, đủ điểm và không có điểm. Dùng số tính tay trong contract.
- Wireframe cửa sổ ba tab và HR queue, desktop/mobile, dirty draft, keyboard, nhãn bước tiếp theo. Không thêm tính năng không phục vụ luồng cuối kỳ.

**Gate:** không còn quyết định về scoring, thiếu dữ liệu, hạn, quyền hoặc freeze/correction bị để lại sau migration. Người duyệt nhìn thấy rõ các đề xuất mới ở mục 2.

## Task 1 — Schema và repository

- Thêm module `review_settlement` và migration sau `20261201_0013`; chỉ định mã migration khi triển khai thực tế.
- Một hồ sơ/participant, publication tăng đơn điệu, FK nguồn có kiểu/cùng participant, outcome/nullable score checks, receipt unique theo actor/action/UUID; kiểm soát UPDATE/DELETE vùng bất biến.
- Gắn plan revision, source event/revision, policy/algorithm/hash và hạn phản hồi vào publication. Projection có đủ lịch sử để dựng lại.
- Repository scope hiện hành: nhân viên chính mình; quản lý trực tiếp hợp lệ; HR phần đã công bố và metadata điều phối; ADMIN từ chối. Không chỉ dựa role/ID trong client.
- Dùng fixture upgrade từ 0013 có LEGACY/CONTINUOUS, 360, private check-in/coaching/AI cũ; không tạo kết quả giả cho dữ liệu cũ.

**Gate:** fresh migration + upgrade có dữ liệu + metadata parity; FK/check/unique/immutability và phép đọc trái scope đều được kiểm thử. Cột, mật khẩu, role, nguồn/lịch sử cũ không đổi.

## Task 2 — Đối soát và gói nguồn

- API GET preview không ghi rule/snapshot/event. Tái sử dụng luật tổng hợp Phase 12; gom nguồn theo lô, không truy vấn từng dòng trong vòng lặp.
- Tách VERIFIED hiệu lực, pending correction, VOID, suspended và dữ liệu thiếu; không dùng số hiển thị hoặc trộn dữ liệu tự khai vào actual.
- Manifest ghi revision/event và exact arithmetic; có payload đủ để replay kết quả lịch sử mà không dùng projection hiện hành.
- Readiness trả mã lỗi nghiệp vụ, số lượng đầy đủ, danh sách giới hạn/phân trang và người cần làm bước tiếp theo. Hash ổn định, không đổi vì mở trang hay đổi thứ tự query.
- Mọi nguồn không tính có lý do. Dữ liệu mới sau known_at không được xuất hiện trong bản lịch sử. Kiểm tra riêng scope khi mở chi tiết nguồn.

**Gate:** read-only kiểm chứng không có DML; snapshot cũ giữ nguyên sau correction/VOID/reopen; canonical hash ổn định; sentinel private không xuất hiện trong DTO/HTML/log/SSE. Với 60 người/1.000 nguồn, số query không tăng tuyến tính theo từng dòng và response có giới hạn rõ.

## Task 3 — Adapter tính điểm chính xác

- Adapter `continuous-1` nhận exact values từ bundle, target/weight/direction và policy snapshot; giữ ý nghĩa SUM/LAST/RATIO/MILESTONE và 360 như contract.
- Xử lý rõ actual 0 vs null, mẫu 0, lower-is-better cần cap, chính sách không tương thích, thiếu rating/coverage, số quá lớn và phạm vi Numeric lưu trữ.
- Không thay `ENGINE_VERSION=1`, contract hoặc snapshot LEGACY. Nếu tách helper số học chung thì bộ golden fixture v1 phải giữ nguyên byte kết quả/hash lịch sử.
- Tính lại từ payload đóng băng, không đọc nguồn mutable để ra kết quả của publication cũ. Outcome thiếu dữ liệu giữ score null, không đi vào engine hoặc tính trung bình như 0.

**Gate:** đáp án fixture **KPI 90,78; 360 90,00; cuối 90,54**; thêm biên làm tròn mà làm tròn actual sớm làm sai 0,01, cap/null/0, tỷ lệ có phần thập phân vô hạn, overflow và sum-weight. Hoán đổi thứ tự nguồn không đổi kết quả; rating/actual thiếu không được tự bù. LEGACY regression sạch.

## Task 4 — Đối soát sau hạn và khóa mọi writer

- Phiếu có yêu cầu của quản lý, phê duyệt cửa sổ của HR, phạm vi dòng/thao tác và hai hạn. Nhân viên sửa/nộp; quản lý xác minh; không tự duyệt và không có đường tạo nguồn mới.
- Dùng service/domain guard tập trung để mọi writer kiểm tra cutoff/phiếu/finalized: measurement, work accept/reopen, feedback single/batch, check-in/support, AI handoff. Phiếu chỉ cho phép lệnh đã nêu, không mở toàn bộ plan.
- Thêm cutoff CONTINUOUS cho phân công và gửi 360; xử lý assignment cũ có hạn sau cutoff bằng effective deadline, không sửa hàng loạt dữ liệu/hạn cũ.
- Disposition append-only giải thích bản chờ không đưa vào gói, giữ nguyên trạng thái nguồn; phiếu mở hoặc đổi hiệu lực đánh dấu publication stale và reset điều kiện công bố/chốt.
- Hết cửa sổ không tự duyệt/rút/khôi phục nguồn. Tồn đọng chưa giải quyết được phải hiện thành blocker hoặc hồ sơ thiếu dữ liệu có lý do.

**Gate:** không dùng UUID giả, request replay hoặc batch/handoff để vượt cutoff/scope; chặn sửa identity nguồn/target, nộp bởi HR, tự xác minh và phiếu thuộc người khác. Race open-case/publish/finalize, verify/reopen, correction/VOID và feedback/finalize chỉ có một kết quả hợp lệ. Fault injection ở audit/notification/receipt hoàn tác tất cả.

## Task 5 — Công bố, giải trình và chốt

- Manager publication mới: kiểm tra nguồn và policy, ghi bundle/score/nhận xét, version, response deadline và thông báo trong cùng transaction. Preview không tự công bố.
- Nhân viên đọc/đặt câu hỏi/ý kiến khác; quản lý trả lời bằng phụ lục, gắn đúng publication. Public revision mới reset read receipt và đủ thời gian phản hồi.
- HR finalization recheck hash/version/phiếu/coverage/discussion/deadline với khóa miền thống nhất; ghi participant.finalized_at và receipt/audit/notice đồng bộ. Không cho HR sửa score/outcome của publication quản lý.
- CONTINUOUS close kiểm tra mọi participant có hồ sơ hợp lệ đã chốt, gồm nhãn thiếu dữ liệu tách riêng; cycle.version và số hồ sơ phải khớp. Chưa đủ trả danh sách việc cần xử lý, không đóng một phần.
- Giữ đọc lịch sử sau chốt/đóng với quyền hiện hành. Không mở API sửa lại FINALIZED trong phase này.

**Gate:** hai tab cùng UUID không nhân publication/notice; UUID khác payload 409; finalization với version cũ bị từ chối; nhân viên đọc bản cũ không thành đã đọc bản mới; không chốt trước hạn/còn câu hỏi chưa trả lời. Close cạnh tranh với writer và lỗi giữa giao dịch không để trạng thái nửa chốt. Chạy lặp race ít nhất 5 vòng, ghi số case thực tế.

## Task 6 — Giao diện, thông báo và reader

- Tích hợp `Kết quả` trong participant dialog, ba tab gọn theo contract. Dùng lại `WorkspaceDialog`, `useWorkCommand`/UUID intent, cache fencing và SSE; không thêm back-navigation bắt buộc.
- HR queue lọc kỳ/phòng ban/gate/người phụ trách; một nút chính theo bước. Nhân viên chỉ xem/gửi giải trình; quản lý đối soát/công bố/trả lời; ADMIN không có entry.
- Giữ bốn tab Công việc hiện có. Từ nguồn trong kết quả mở chi tiết đúng quyền, quay lại giữ vị trí/bản nhập; không chồng modal hoặc mở cả chat và panel AI tranh focus.
- Dashboard cộng dữ liệu CONTINUOUS đã chốt qua reader mới, tách hồ sơ không điểm, loại stale/draft và không đếm trùng LEGACY. Nêu rõ mẫu số/kỳ/policy khi tổng hợp; không thêm bảng xếp hạng nhân sự.
- API AI báo cáo cũ không nhận nhầm review mới; coaching Phase 13 không tự thu gói/giải trình vào context. Không tăng phạm vi private access vì có điểm cuối.
- Cập nhật Việc cần làm: chỉ người có quyền nhận nhiệm vụ đang cần xử lý; read/unread sync không hoàn tất nghiệp vụ. Chuyển role/logout/request về muộn không lộ bản trước.

**Gate:** component tests và browser thật EMPLOYEE/MANAGER/HR/ADMIN, desktop 1280/mobile 390, bàn phím/Escape/focus, form chưa gửi, retry mạng, stale và mất quyền. HR không thấy nút hoặc endpoint xác minh; nhân viên không thấy reviewer riêng hay số ngoài scope. UI đủ dùng khi AI tắt.

## Task 7 — Demo, hồi quy và bàn giao

- Demo biệt lập bằng service thật: kế hoạch → nhận → kích hoạt → làm/nộp/nghiệm thu → số đo/xác minh → check-in → đối soát/công bố → câu hỏi/trả lời → HR chốt → đóng kỳ. Dùng clock injection chỉ trong test để kiểm tra nhiều mốc, không tạo công tắc đổi đồng hồ production hoặc backdate lịch sử nghiệp vụ.
- Fixture thêm: một người thiếu dữ liệu không có điểm, một correction có phiếu, một người còn ý kiến khác đã được trả lời. Không reseed/sửa kỳ ACTIVE chính; không gọi provider khi seed/test luồng tính điểm.
- Chạy full backend và web, Ruff/mypy, lint/typecheck, production build, fresh/upgrade DB; ghi head, thời gian, test pass/skip, giới hạn và đường dẫn artifact thật. Chạy CI nếu có commit/push; không đánh đồng local với CI.
- Kiểm chứng backup bằng restore DB biệt lập và đối chiếu fingerprint/schema; lưu baseline dữ liệu chính trước nâng cấp, kiểm tra đủ table/cột/bản ghi cũ sau nâng cấp. Chốt rollback tương thích trước khi deploy; không xóa volume/đổi `.env`/mật khẩu.
- Viết hướng dẫn theo role, báo cáo phase, API/database/architecture, cập nhật README. Có kịch bản trình giảng viên 10–15 phút theo một hồ sơ, chỉ rõ nguồn → công thức → trao đổi → người chốt.

**Gate cuối:** chạy hết vòng đời trên stack riêng khi Gemini tắt; kết quả tái tính khớp; mọi actual có nguồn; lịch sử và vùng riêng giữ nguyên; hồ sơ thiếu dữ liệu không thành điểm 0; đóng kỳ có người chịu trách nhiệm và không mất ý kiến khác. Chỉ cập nhật nhãn “hoàn thành” sau đủ evidence. Phase 15 lập kế hoạch riêng sau nghiệm thu này.
