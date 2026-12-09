# Báo cáo Phase 15C — bàn giao quản lý

Baseline `8faa8b8`, triển khai 09–10/12/2026. **Đã hoàn thành C1–C5, CI đạt và đã nâng bản chính ngày 10/12/2026.** Bản nghiệm thu `d8cb83f`. Chính sách quyền lịch sử đã được người dùng chọn rõ ràng theo [contract](phase-15c-handover-contract.vi.md). Toàn Phase 15 vẫn chưa hoàn thành: pilot 15D và đổi cách đo còn để riêng.

Đã xây dựng preview và xác nhận bàn giao do HR thực hiện, biên nhận bất biến, chuyển trách nhiệm đang mở, kết thúc đề nghị chưa duyệt bằng SUPERSEDED và phân công mới cho phiếu MANAGER chưa gửi khi còn hợp lệ. Giữ nguyên tác giả, nguồn số và nội dung riêng. Giao diện dùng hồ sơ/cửa sổ chi tiết và sidebar thông báo hiện có.

Migration `20261209_0017` thêm `manager_handovers`, liên kết nullable trên thông báo và đề nghị KPI/gia hạn. Ngoại lệ đổi chủ thể hỗ trợ yêu cầu biên bản khớp đầy đủ ID, phiên bản và hai chủ thể; không mở quyền sửa nội dung hoặc danh tính số đo. Khi đã có biên bản, downgrade bị chặn.

## Kết quả đã chạy

| Kiểm tra | Kết quả |
| --- | --- |
| Full CI backend | 1.219/1.219 đạt; Ruff sạch, mypy sạch trên 166 tệp |
| Hồi quy bàn giao, KPI, gia hạn và nâng cấp | 98/98 đạt |
| Hồi quy schema, bảo mật điểm và phản hồi | 40/40 đạt; ba mốc schema cũ được cập nhật từ 0016 sang 0017, giữ nguyên kiểm tra metadata, constraint và nâng/hạ cấp |
| Bàn giao riêng | 32/32 đạt trên runtime cuối; gồm nhiều lần bàn giao, tiếp tục nghiệm thu, giữ tác giả phiếu đã gửi, private coaching/preparation, rollback, migration và đổi role/ngừng làm việc |
| Seeder riêng | 3/3 đạt; chỉ dùng database `_test`, không ghi vào dữ liệu công ty, chạy lại giữ nguyên mọi bảng |
| Bảo vệ hỗ trợ sau bàn giao | 1/1 đạt bổ sung: không tái sử dụng biên nhận để đổi chủ thể hoặc sửa nội dung |
| Cạnh tranh | 5 lượt liên tiếp; mỗi lượt hai yêu cầu, chỉ một thành công, một 409 |
| Web tập trung | 20/20 trên ba file; lint và typecheck sạch |
| Quality backend | Ruff sạch; mypy sạch trên 166 tệp |
| CI frontend | 233/233 trên 32 file; lint, typecheck, production build đạt |
| CI Docker | Build, health, schema, persistence qua restart đạt |

[CI bản nghiệm thu `d8cb83f`](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/48358909871) đạt cả backend, frontend và Docker. Runtime cuối siết quyền xem toàn bộ lịch sử khi quản lý bị đổi role/ngừng làm việc; biên nhận cá nhân vẫn đọc được và không cấp lại phạm vi quản lý. Ba kiểm thử cũ từng còn mốc head 0016 đã được cập nhật đúng 0017 và kiểm tra lại đủ 40 ca schema/bảo mật, không bỏ hoặc nới constraint.

Browser Edge production kiểm tra form HR, biên nhận qua thông báo, quyền quản lý mới/cũ, số đã xác minh và snapshot cũ. Luồng bổ sung dùng form thật: nhân viên bắt đầu/nộp bằng chứng trước bàn giao → HR bàn giao → quản lý mới nghiệm thu thành công. Đã kiểm tra ở 1280/390px, 14 ảnh ở lượt cuối, không tràn ngang hoặc lỗi runtime. Demo riêng tại **http://localhost:13109**, API 18109, Gemini tắt. Đã thực hiện bàn giao cả hai chiều để thử lại mà không reset lịch sử. Driver được sửa đúng tham số `item` của chi tiết công việc và vị trí cuộn ảnh; các sửa này chỉ thuộc kiểm tra, không đổi runtime đã gửi CI.

## Bảo toàn dữ liệu

Trong browser, đối chiếu KPI ngay sau bàn giao và trước thao tác nghiệm thu tiếp: giữ nguyên danh sách goal/actual và snapshot cũ. Nghiệm thu công việc sau đó là một nghiệp vụ riêng; nguồn gắn với việc từng bị mở lại có thể được tính trở lại theo quy tắc sẵn có, không phải tác động của đổi quản lý.

Backup **300.998 byte** đã phục hồi thật vào database kiểm thử có nhãn sở hữu và đối chiếu đủ **51 bảng, 1.311 dòng** tại head 0016. Sau nâng cấp lên `20261209_0017`, toàn bộ cột/dòng cũ vẫn khớp fingerprint; tổng **52 bảng**, bảng `manager_handovers` mới có **0 dòng**. Các cột liên kết mới nullable, không backfill. Không seed, đổi mật khẩu, chuyển kỳ LEGACY, gọi AI hoặc sửa `.env` trên bản chính.

Worker nhắc hạn đã bật lại sau đối chiếu. PostgreSQL, API, web và reminders đều **running healthy**; API readiness, HTTP web và kết nối web → API đã kiểm tra đạt. Bản chính **http://localhost:3000**, API **http://localhost:8000**. Chỉ cần tải lại trang để nhận giao diện mới. Bộ dữ liệu CONTINUOUS để thực hành nằm ở demo riêng 13109; dữ liệu cũ của bản chính được giữ nguyên.

Bằng chứng được Git bỏ qua tại `.superpowers/phase15c/`: XML/log, `races.json`, CI, browser/report và ảnh, `release/before.json`, `restore.json`, dump và image IDs. Giữ image quay lại `insighthr-api:phase15b2-before-phase15c` / `insighthr-web:phase15b2-before-phase15c`. Không commit backup, cookie, token hoặc khóa AI.

## Giới hạn

Không dùng provider giả hoặc dữ liệu demo để khẳng định hiệu quả doanh nghiệp hay chất lượng Gemini live. Lượt này không gọi Gemini thật. Phase 15D và thay cách đo vẫn chưa nghiệm thu. Bàn giao chỉ hiệu lực ngay cho một nhân viên, không lập lịch tương lai/chuyển phòng ban/chuyển cả nhóm. Kỳ LEGACY đang ACTIVE, phiếu quản lý quá hạn hoặc xung đột người nhận phải xử lý trước theo contract; không bỏ kiểm tra để làm demo.

[Hướng dẫn từng vai trò](phase-15c-huong-dan.vi.md) · [Kế hoạch](superpowers/plans/2026-12-09-phase-15c-manager-handover.md)
