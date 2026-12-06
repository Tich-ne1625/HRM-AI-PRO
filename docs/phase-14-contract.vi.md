# Phase 14 — Đánh giá cuối kỳ có nguồn và giải trình

Ngày lập: **05/12/2026**, được người dùng duyệt triển khai **06/12/2026**; đã kiểm chứng local cùng ngày. Trạng thái: **đã triển khai trong phạm vi kiểm chứng local**. Baseline code `c2b7aac`, commit kế hoạch `3ff57af`; schema hiện tại `20261206_0014`. [Báo cáo nghiệm thu](phase-14-report.vi.md), [kế hoạch triển khai](superpowers/plans/2026-12-05-phase-14-evidence-based-review.md), [quyết định kiểm chứng](phase-14-validation.vi.md), [hướng dẫn theo role](phase-14-huong-dan.vi.md).

Phase 11–13 đã có kế hoạch được thống nhất, công việc, nghiệm thu, số đo có xác minh, check-in và cố vấn AI. Phase 14 nối các bước đó tới kết quả cuối kỳ có thể kiểm tra lại. Nghiệm thu Phase 13 là offline local; Gemini thật chưa được kiểm chứng. Tính và chốt kết quả Phase 14 không phụ thuộc provider.

## 1. Người sử dụng sẽ làm gì?

| Bước | Người làm | Thao tác và kết quả nhìn thấy |
| --- | --- | --- |
| 1. Rà soát trước hạn | Nhân viên, quản lý | Xem nguồn còn thiếu/chờ, việc chưa nghiệm thu và phản hồi 360 chưa đủ; xử lý bằng luồng hiện có |
| 2. Đối soát | Quản lý | Sau hạn nhập, xem bảng từng KPI: mục tiêu, cách đo, nguồn xác minh, số chưa được tính và lý do |
| 3. Xử lý sai lệch | Nhân viên → quản lý → HR nếu cần ngoại lệ hạn | Sửa theo phiên bản, xác minh lại hoặc ghi rõ thiếu dữ liệu; không nhập đè actual cuối kỳ |
| 4. Công bố đề nghị kết quả | Quản lý | Sau hạn xác minh và khi đủ điều kiện, đóng gói nguồn, tính bằng code và công bố nhận xét có căn cứ |
| 5. Phản hồi | Nhân viên ↔ quản lý | Nhân viên đọc, yêu cầu làm rõ hoặc ghi ý kiến khác; quản lý trả lời. Nếu số thay đổi, công bố bản mới |
| 6. Chốt cá nhân | HR | Kiểm tra quy trình, thời gian phản hồi, câu hỏi và phiên bản; xác nhận chốt đúng bản đã công bố |
| 7. Đóng kỳ | HR | Chỉ đóng khi mọi người trong kỳ có hồ sơ cuối cùng hợp lệ; sau đó kỳ chỉ đọc |

**Quản lý chịu trách nhiệm nhận xét chuyên môn và xác minh nguồn. HR tổ chức, kiểm tra quy trình và chốt. Nhân viên có quyền xem căn cứ và giải trình.** HR không sửa điểm, target, số đo hoặc viết thay kết luận chuyên môn của quản lý. ADMIN chỉ quản trị kỹ thuật, không có quyền truy cập hồ sơ đánh giá mới.

## 2. Phạm vi và những phần giữ nguyên

- Chỉ mở tính/chốt mới cho kỳ `CONTINUOUS`; giữ đường `LEGACY` và các phép tính, lịch sử, phân quyền hiện có.
- Kế hoạch đã duyệt và nhân viên đã nhận đúng revision là chuẩn. Không đổi baseline, target, trọng số, người quản lý hay lịch kỳ để giải quyết một kết quả không thuận lợi. Bàn giao/đổi chuẩn giữa kỳ thuộc Phase 15.
- Số đo Phase 12 là nguồn định lượng duy nhất. Không sao chép chúng vào `EmployeeKPI.actual`; không suy ra actual từ tỷ lệ hoàn thành việc, số lần chat, số thông báo, check-in hoặc lời khuyên AI.
- Phản hồi 360 tiếp tục là thành phần riêng theo chính sách đã đóng băng lúc kích hoạt. Không nhân đôi điểm từ nhận xét check-in hoặc tự tạo rating từ AI.
- Không thêm payroll, xếp hạng nhân sự tự động, quyết định thưởng/phạt, scheduler, queue hay vector DB trong phase này.

## 3. Thời điểm và khóa dữ liệu

Giữ múi giờ và bốn mốc của kỳ: `acknowledgement_due_at`, `input_cutoff_at`, `verification_due_at`, `response_due_at`. Khoảng nghiệp vụ vẫn là `[đầu ngày bắt đầu, đầu ngày sau kết thúc)` theo timezone kỳ. Thời điểm gửi/xác minh do server ghi; không chấp nhận client tự khai thời điểm hệ thống.

1. Trước hoặc đúng hạn nhập: làm việc/nộp số theo Phase 11–12. Đối soát xem trước chỉ đọc, chưa phải kết quả công bố.
2. Sau hạn nhập đến hết hạn xác minh: quản lý xử lý các bản đã nộp. Bản bị trả sau hạn không được nộp lại bằng API thường.
3. Sau hạn xác minh: quản lý mới công bố gói kết quả. Mọi ngoại lệ đang mở, nguồn còn treo hoặc bản chờ chưa có quyết định đối soát đều phải hiện rõ; không âm thầm chọn một phần nguồn để tính.
4. Phản hồi 360 trong CONTINUOUS cũng phải chịu khóa kỳ: gửi không muộn hơn hạn nhập và hạn riêng của phân công; HR chỉ tạo/sửa/hủy/thay người trước hạn nhập. Phân công mới có hạn không vượt cutoff. Các lệnh cũ phải kiểm tra trên server, gồm batch. LEGACY giữ hành vi hiện có.
5. Hạn phản hồi hiệu lực của mỗi lần công bố là `max(response_due_at, published_at + 72 giờ)`. Đây là thời gian tối thiểu để người nhận xem kết quả, không sửa lịch kỳ đã đóng băng. Công bố lại thay số/căn cứ/nhận xét hoặc trả lời một yêu cầu làm rõ mở thời gian phản hồi ít nhất 72 giờ từ lần đó. HR không chốt trước mốc hiệu lực dù nhân viên đã đọc.

Lịch ACTIVE cũ có hai mốc cuối bằng nhau vẫn đọc được và có thời gian phản hồi theo quy tắc trên; không sửa JSON lịch cũ. Mọi so sánh dùng UTC ở server, hiển thị timezone kỳ. Nhãn UI ghi cả hạn chung và hạn phản hồi hiệu lực nếu khác nhau. Không tự sinh thao tác nghiệp vụ khi đồng hồ qua hạn.

### Ngoại lệ đối soát có phạm vi

Khi phát hiện số sai sau hạn, quản lý đề nghị một phiếu đối soát, nêu dòng nguồn, revision, vấn đề và lý do. HR chỉ cho phép hoặc từ chối **cửa sổ xử lý**, không xác nhận giá trị số.

- Phiếu chỉ áp dụng cho dòng số đo đã được nộp trước cutoff của chính participant. Cho phép sửa/VOID dòng đó hoặc giải quyết bản đang chờ; không tạo nguồn mới, không đổi goal/mã nguồn/thời điểm định danh/target và không hồi sinh việc chưa được nghiệm thu.
- Phiếu có tập dòng và thao tác cụ thể, hạn nộp bổ sung và hạn xác minh rõ ràng, `now < hạn nộp <= hạn xác minh`; không thay các hạn gốc. Người nộp vẫn là nhân viên, người xác minh vẫn là quản lý hợp lệ, WORK vẫn phải ACCEPTED đúng lần.
- Tạo/duyệt/mở/đóng phiếu có lý do và lịch sử bất biến. Phiếu đang mở chặn công bố/chốt. Hết hạn không tự coi bản chờ là đã duyệt hay đã từ chối; cần quyết định đối soát rõ.
- Các API thường, batch và AI handoff không nhận một cờ tùy ý để bỏ cutoff. Chỉ service đối soát kiểm tra phiếu hợp lệ và gọi lại kiểm tra nghiệp vụ trong cùng giao dịch.
- Mở phiếu làm bản công bố trước đó hết hiệu lực để chốt. Thay đổi nguồn sau sửa đòi hỏi tính/công bố bản mới và nhân viên được xem lại đủ thời gian.
- Thiếu toàn bộ một nguồn chưa từng nộp không được chữa bằng backdate. Hiển thị hạn chế này và xử lý hồ sơ không đủ dữ liệu ở mục 5; không bịa lại lịch sử. Bổ sung chính sách tiếp nhận nguồn muộn là thay đổi phạm vi cần duyệt riêng.

## 4. Gói căn cứ và đối soát

Một gói công bố bất biến thuộc đúng participant/plan, gồm:

- Snapshot chủ thể, revision kế hoạch đã thống nhất, lịch kỳ, chính sách chấm đã đóng băng, phiên bản thuật toán tổng hợp và chấm điểm.
- Với từng goal: định nghĩa/đơn vị/chiều tốt, baseline/target/weight, rule hash, mọi revision xác minh hiệu lực và quyết định liên quan; nguồn WORK gắn đúng lần nộp/nghiệm thu. Lưu số hữu tỷ chính xác và số hiển thị riêng.
- Các nguồn không được tính và lý do: nháp, chưa xác minh, bị trả/từ chối, VOID, bị treo, ngoài cửa sổ. Bản sửa chờ không tự thay bản xác minh cũ, nhưng phải có quyết định đối soát trước công bố.
- Snapshot trạng thái phân công 360, rating dùng tính ở vùng nội bộ, coverage và bản tổng hợp theo quyền. Reviewer/comment gốc không xuất hiện trong DTO công khai, notification hoặc context AI mới.
- Nhận xét quản lý, giải thích chênh lệch, tồn đọng và hành động đề nghị kỳ sau; chỉ nội dung chủ động chọn công bố. Không kéo phần chuẩn bị riêng, chat riêng hay hội thoại AI vào gói tự động.
- `known_at`, source/version manifest, evidence hash, phiên bản gói và người công bố. Hash chuẩn hóa danh sách/thứ tự, số hữu tỷ, policy và phiên bản thuật toán; không dùng timestamp mới của mỗi GET làm gói luôn stale.

Không dùng cờ hiệu lực hiện tại để giả lập một gói lịch sử. Gói đã công bố lưu đủ payload định lượng/event cần thiết để tính lại mà không đọc lại projection đang thay đổi. Truy cập bản gốc vẫn xét quyền hiện hành. Hash giúp kiểm tra tính nhất quán, không được quảng cáo là chứng thực pháp lý hay bảo đảm dữ liệu ngoài hệ thống là đúng.

Quản lý quyết định đối soát nguồn còn chờ: xử lý bằng cửa sổ hợp lệ hoặc ghi **không đưa vào gói này**, có lý do và công bố cho nhân viên. Việc này không biến revision chờ thành VERIFIED và không xóa lịch sử. Khi còn bản xác minh hiệu lực cũ, gói chỉ dùng bản đó và chỉ rõ yêu cầu sửa chưa được chấp nhận. Nguồn treo không được đưa lại vào tổng bằng một quyết định đối soát.

Việc/check-in/hỗ trợ còn mở được liệt kê cùng người phụ trách và hướng xử lý. Không buộc hoàn thành giả để chốt kỳ; hướng xử lý chỉ là đề nghị chuyển tiếp, chưa tạo kế hoạch hay baseline kỳ sau. Câu hỏi tác động tới căn cứ kết quả phải đi qua luồng giải trình ở mục 7.

## 5. Điều kiện có điểm và trường hợp không đủ dữ liệu

Để công bố **kết quả có điểm**, phải có: kế hoạch hợp lệ; mọi KPI có actual xác minh hợp lệ; tổng trọng số đúng 100%; policy tương thích; đủ phản hồi SELF/MANAGER và các phân công bắt buộc theo coverage hiện có; không còn ngoại lệ đang mở, nguồn treo chưa xử lý hoặc bản chờ chưa có quyết định đối soát. Nguồn đã VOID không được tính; nếu vì vậy một goal hết nguồn thì goal thiếu dữ liệu.

`null` không phải `0`. SUM/LAST có bản 0 xác minh là dữ liệu bằng 0; RATIO tổng mẫu 0 và MILESTONE chưa có mốc xác minh là thiếu dữ liệu. Không chia lại trọng số của các KPI còn dữ liệu, bỏ KPI khó, giả rating trung tính, hoặc tự lấy số cũ từ kỳ khác.

Nếu hết khả năng xử lý trong phạm vi trên, quản lý có thể công bố đề nghị **KHÔNG ĐỦ DỮ LIỆU — KHÔNG CÓ ĐIỂM TỔNG**. Gói nêu chính xác goal/coverage thiếu, nguồn hiện có, lý do và hướng bổ sung quy trình kỳ sau. Nhân viên vẫn được giải trình, HR chỉ chốt sau đầy đủ gate như hồ sơ có điểm. Đây là kết quả hành chính riêng, không phải điểm 0, đánh giá không đạt hay quyền bỏ qua tranh chấp chưa trả lời.

Khi đóng kỳ, mọi participant phải có hồ sơ cuối cùng loại `SCORED` hoặc `INSUFFICIENT_DATA`. Dashboard ghi riêng số hồ sơ không có điểm, không đưa vào trung bình/phân phối, không tuyên bố kỳ đủ dữ liệu nếu có loại thứ hai. HR không chuyển hồ sơ sang loại này để tránh xử lý ý kiến không đồng thuận.

## 6. Công thức xác định, không dùng AI chấm

Giữ ý nghĩa chính sách Phase 6 đã đóng băng khi kích hoạt: `kpi_weight`, `feedback_weight`, `kpi_cap`; không áp mặc định hiện tại lên kỳ cũ. Mặc định hiện tại 70/30, cap 100, nhưng mỗi kỳ phải đọc snapshot của chính nó.

| Thành phần | Cách tính chính xác |
| --- | --- |
| HIGHER_IS_BETTER | `raw = actual / target × 100` |
| LOWER_IS_BETTER | `raw = target / actual × 100`; nếu actual có dữ liệu và bằng 0 thì raw bằng cap; cần cap hữu hạn |
| Một KPI | `normalized = min(raw, cap)` nếu có cap, sau đó nhân trọng số KPI / 100 |
| Điểm KPI | Tổng đóng góp các goal, tính từ actual hữu tỷ chưa làm tròn |
| Điểm 360 | `20 × tổng rating / số rating SUBMITTED`, giữ cách tính hiện có, không tự cân lại theo nhóm quan hệ |
| Điểm cuối | `điểm KPI chính xác × kpi_weight / 100 + điểm 360 chính xác × feedback_weight / 100` |

SUM/LAST/RATIO/MILESTONE lấy đúng luật Phase 12: SUM cộng delta; LAST chọn thời điểm nghiệp vụ gần nhất với quy tắc tie-break ổn định; RATIO cộng tử/mẫu rồi mới chia; MILESTONE chỉ cộng mốc cố định đã xác minh một lần. Baseline là chuẩn đối chiếu, không tự cộng vào actual.

Adapter mới nhận `exact_numerator/exact_denominator` và policy/definition đã ghim, dùng Fraction/Decimal, không đi vòng qua chuỗi phần trăm đã làm tròn hoặc float. Chỉ HALF_UP hai chữ số ở ranh giới lưu/hiển thị điểm; không lấy tổng các đóng góp đã làm tròn để tính điểm cuối. Dữ liệu ngoài giới hạn lưu trữ trả lỗi và giữ nguyên hồ sơ, không cắt số. Giữ nguyên `ENGINE_VERSION=1` và contract LEGACY; thuật toán CONTINUOUS có mã riêng `continuous-1` trong snapshot mới.

**Fixture tính tay đề xuất cho nghiệm thu**, không phải dữ liệu đang có ở DB chính:

| Goal | Nguồn xác minh | Target; chiều | Weight | Đóng góp chính xác trước hiển thị |
| --- | --- | --- | ---: | --- |
| Khối lượng SUM | 20 + 35 + 50 = 105 | 100; cao tốt | 40% | 40 với cap 100 |
| Chất lượng RATIO | 9/10 và 1/2 → 250/3% | 90%; cao tốt | 30% | 250/9 = 27,777… |
| Thời gian LAST | 12 rồi 8 giờ → 8 | 10 giờ; thấp tốt | 20% | 20 với cap 100 |
| Đầu ra MILESTONE | Mốc 30% đã xác minh, mốc 70% chưa | 100%; cao tốt | 10% | 3 |

Điểm KPI chính xác `817/9` → **90,78**. Rating `[4, 5]` → **90,00**. Chính sách 70/30 → điểm cuối `8149/90` → **90,54**. Hai nguồn RATIO là đối tượng không trùng theo contract Phase 12; không dùng nộp lô chồng lấn để dựng ví dụ.

## 7. Công bố, giải trình và chốt

Trạng thái hồ sơ: `PREPARING → PUBLISHED → FINALIZED`. `STALE` là tình trạng bản công bố so với căn cứ hiện hành, không sửa nội dung gói cũ. Mỗi lần công bố mới có version và thay thế bản hiện hành; lịch sử và ý kiến ở bản trước vẫn giữ.

- **Nhân viên:** đọc nguồn được phép, bấm “Đã đọc”, gửi câu hỏi/ý kiến khác kèm nguồn có sẵn hoặc lời giải trình. Lời khai mới không tự thành số xác minh. Receipt đã đọc gắn đúng publication; công bố lại không kế thừa receipt cũ.
- **Quản lý:** trả lời bằng phụ lục bất biến. Nếu cần sửa số, dùng luồng đối soát rồi công bố lại; sửa nhận xét cũng là publication mới. Không chỉnh trực tiếp điểm engine, không sửa/xóa ý kiến của nhân viên.
- **HR:** thấy gate, phiên bản, điểm tổng/các thành phần, policy, phần nhận xét/giải trình đã chủ động công bố và nhãn kết quả. HR không nhận nội dung công việc/biên bản riêng hay payload số đo chi tiết; đối soát chuyên môn thuộc quản lý.
- Chưa đọc sau hạn vẫn là **chưa đọc**. Hết hạn không tự tạo đồng thuận hoặc đánh dấu câu hỏi đã được trả lời. Câu hỏi chưa có trả lời chặn chốt. Với ý kiến khác đã được trả lời và đã đủ thời gian phản hồi, HR có thể chốt kèm trạng thái **còn ý kiến khác**, có lý do ghi nhận; không sửa thành “nhân viên đồng ý”.
- Chốt cá nhân cần đúng publication/hash/version hiện hành; không còn phiếu mở hoặc thay đổi số/coverage; mọi câu hỏi có trả lời; hết hạn phản hồi hiệu lực. Kiểm tra lại trong transaction, không tin kết quả preview cũ. Chốt ghi đồng thời participant lock cuối kỳ, lịch sử, receipt, audit và thông báo.
- Đóng kỳ cần mọi hồ sơ đã FINALIZED và manifest còn khớp. Khóa kỳ/participant chống cạnh tranh với writer; không đóng một phần. Sau chốt không sửa số/feedback/work qua bất kỳ API cũ, batch hoặc handoff nào. Phase 14 chưa mở sửa lại hồ sơ FINALIZED; phát hiện sai sau đó phải được ghi nhận, không âm thầm sửa lịch sử.

## 8. Giao diện theo role

Dùng **Chu kỳ đánh giá → participant → Kết quả**, mở trong `WorkspaceDialog` có nút X và quản lý focus/dirty draft. Không thêm một mục sidebar trùng “Công việc & mục tiêu”, không nhồi các lệnh chốt vào bốn tab làm việc đang có.

Trong cửa sổ kết quả chỉ có ba tab: **Kết quả**, **Căn cứ**, **Giải trình & lịch sử**. Thanh đầu hiển thị kỳ, trạng thái, người cần làm bước tiếp theo và hạn. Một nút chính theo bước; lệnh phụ đặt cạnh đối tượng liên quan. Nhãn LEGACY/CONTINUOUS rõ; không hiện form nhập actual của LEGACY trong kỳ mới.

| Role | Hiển thị và nút chính | Nội dung hoàn toàn không hiển thị |
| --- | --- | --- |
| EMPLOYEE | Kết quả của mình, bảng nguồn được phép, “Đã đọc” hoặc “Yêu cầu làm rõ” | Tính/công bố/chốt, hồ sơ người khác, danh tính/rating riêng của reviewer khác |
| MANAGER | Nhân viên trực tiếp, checklist đối soát, “Công bố đề nghị kết quả”, trả lời giải trình | Chốt HR, nhân viên ngoài scope, phần chuẩn bị/chat AI riêng của nhân viên |
| HR | Hàng đợi theo phòng ban/người phụ trách/gate, kết quả đã công bố, giải trình đã chia sẻ, “Chốt hồ sơ”; “Đóng kỳ” ở cấp kỳ | Nhập actual, xác minh số, sửa điểm, nguồn công việc và check-in riêng, hội thoại cố vấn riêng |
| ADMIN | Không có entry hoặc API cho hồ sơ đánh giá mới | Toàn bộ nghiệp vụ kết quả CONTINUOUS |

Ẩn hẳn thao tác ngoài quyền; nút thuộc quyền nhưng chưa đủ điều kiện ghi rõ việc cần xử lý và người chịu trách nhiệm. SSE dùng chung để báo công bố, yêu cầu làm rõ, phản hồi, phiếu đối soát, chốt và thay đổi trạng thái đọc. Thông báo chỉ có metadata/đích được phép; đọc thông báo không tương đương đã đọc kết quả hay đã hoàn tất việc.

Mobile 390 px dùng danh sách/card nguồn có mở chi tiết; desktop 1280 px dùng bảng gọn. Không mở nhiều modal chồng. Khi rời form chưa gửi có xác nhận bỏ nháp; mạng lỗi giữ nội dung và request UUID; đổi người dùng/role hoặc mất quyền xóa dữ liệu cache và không trả response muộn sang phiên mới.

## 9. Thiết kế kỹ thuật dự kiến

Thêm module `review_settlement`, tái sử dụng scope, progress aggregate, coverage, audit và notification services. Dự kiến các thực thể:

| Thực thể | Trách nhiệm |
| --- | --- |
| SettlementReview | Một projection/participant: trạng thái, version, publication hiện hành, hạn phản hồi hiệu lực, finalization |
| SettlementPublication | Gói số/kết quả/nhận xét bất biến, outcome, hash/policy/algorithm, thời điểm và người công bố |
| SettlementSource | Manifest gắn publication với goal/rule/revision/event thật bằng FK và payload định lượng đã ghim; feedback nội bộ không nằm trong DTO chia sẻ |
| SettlementDiscussion | Câu hỏi, ý kiến khác, trả lời và receipt đã đọc append-only, gắn đúng publication; trường quan hệ có kiểu, không chỉ JSON ID |
| ReconciliationCase / ReconciliationScope | Lý do, phạm vi dòng nguồn/thao tác, quyết định HR, thời hạn ngoại lệ và lịch sử; unique/check ràng buộc cùng participant |
| SettlementDisposition | Quyết định đối soát bản chờ/tồn đọng, lý do và nguồn/revision cụ thể, không sửa ledger |
| SettlementCommand | Receipt lệnh idempotent: actor/action/UUID/hash/result và liên kết có kiểu |

Số bảng/FK cuối cùng phải chốt ở Task 0–1 trước migration. Publication/manifest/discussion/receipt không được UPDATE/DELETE nội dung. Projection chỉ giữ trạng thái có thể dựng lại từ sự kiện. `SCORED` bắt buộc bộ điểm hợp lệ; `INSUFFICIENT_DATA` bắt buộc điểm null và lý do có cấu trúc. Không thêm review mới vào các bảng LEGACY chỉ để tận dụng serializer cũ.

API dự kiến theo participant: GET đối soát/preview/hồ sơ/lịch sử; POST publication/acknowledge/question/reply/reconciliation/disposition/finalize; cấp cycle có readiness/close. GET không tạo rule/snapshot/publication. Command có CSRF/same-origin, `expected_version`, `client_request_id` và hash payload; cùng UUID khác nội dung trả 409, retry xét lại quyền hiện hành.

Thứ tự khóa tuân miền hiện có: organization → user/session theo ID → cycle → participant → plan → work → measurement → settlement/case theo ID ổn định. Rà lại mọi writer feedback/work/progress/coaching nhận handoff để không tạo thứ tự ngược; mọi lệnh chốt cùng chia sẻ cycle/participant/plan lock. Không giữ connection/lock khi gọi dịch vụ ngoài. Trạng thái + nguồn + receipt + audit + thông báo cùng commit/rollback.

Dashboard thêm reader riêng cho kết quả CONTINUOUS FINALIZED, theo cùng scope và policy; không giả là review LEGACY, không đếm hai lần. Endpoint AI báo cáo Phase 7 không tự nhận hồ sơ mới hoặc bỏ kiểm tra engine version. Coaching Phase 13 tiếp tục dùng nguồn cũ; Phase 14 chưa hứa giải thích gói kết quả bằng Gemini. Có thể xem công thức và nguồn trực tiếp ngay cả khi AI tắt.

## 10. Điều kiện bàn giao

Nghiệm thu trọn vòng trên DB test/stack biệt lập: đầu kỳ → thực hiện → xác minh → check-in → đối soát → công bố → giải trình → HR chốt → đóng kỳ. Có nhánh sửa số sau hạn, thiếu dữ liệu, còn ý kiến khác, stale/replay/race và rollback.

Kết quả phải tính lại từ gói đóng băng ra đúng số, truy ngược từng actual tới nguồn được phép; private data không lộ trong DTO/HTML/SSE/log. Chỉ nghiệm thu tính điểm khi Gemini bị tắt vẫn hoàn thành. Số lượng test/CI/browser chỉ báo sau khi chạy thực tế, không kế thừa thành tích Phase 13.

Không đổi `.env`, mật khẩu, seed hay đóng kỳ trên DB chính để làm demo. Trước nâng cấp thật phải backup có kiểm tra restore ở môi trường biệt lập, so sánh fingerprint/cột/bản ghi cũ và có rollback image/schema tương thích. Hiện tại đây chỉ là tài liệu đề xuất; runtime/schema vẫn Phase 13.
