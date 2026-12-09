# Phase 15C — Bàn giao quản lý

Baseline `8faa8b8`. [Contract và chính sách đã chọn](../../phase-15c-handover-contract.vi.md).

| Bước | Đầu ra | Gate |
| --- | --- | --- |
| C1 | Biên bản bất biến, preview trách nhiệm và fingerprint | Không ghi khi xem trước; quyền, vòng lặp và giới hạn |
| C2 | HR xác nhận bàn giao nguyên tử | Chuyển trách nhiệm; không giả đồng thuận; replay/stale/race/rollback |
| C3 | Reader, feedback, thông báo và quyền riêng tư | Đúng người giữ bước; giữ nguồn, tác giả và nội dung riêng |
| C4 | Form trong hồ sơ và biên nhận trong cửa sổ hiện có | Xem trước rồi xác nhận; đúng role; không thêm menu |
| C5 | Kiểm chứng, tài liệu và nâng bản | Full CI, browser, backup/restore/preservation |

Trạng thái ngày 10/12/2026: **đã hoàn thành C1–C5 và nâng bản chính**. [CI tại `d8cb83f`](https://github.com/Tich-ne1625/HRM-AI-PRO/actions/runs/48358909871) đạt 1.219 backend / 233 web, Ruff/mypy/lint/typecheck/build/Docker. Browser, năm lượt cạnh tranh, phục hồi backup và đối chiếu đủ 51 bảng/1.311 dòng cũ đạt; head mới 0017, bốn dịch vụ bản chính healthy. Xem [báo cáo và giới hạn](../../phase-15c-report.vi.md). Toàn Phase 15 chưa hoàn thành: 15D và đổi cách đo còn để riêng.
