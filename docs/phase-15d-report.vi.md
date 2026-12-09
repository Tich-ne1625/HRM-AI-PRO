# Trạng thái Phase 15D — chuẩn bị và thử vận hành

Baseline `60e1d82`, ngày 10/12/2026, schema giữ `20261209_0017`. **Đang triển khai D0/D1; chưa nghiệm thu pilot hoặc toàn Phase 15.**

Đã chốt [quy tắc](phase-15d-pilot-contract.vi.md), [kế hoạch](superpowers/plans/2026-12-10-phase-15d-operational-pilot.md) và [hướng dẫn theo role, phiếu người thử](phase-15d-huong-dan.vi.md). Bộ 60 LEGACY đang có được giữ nguyên; bộ CONTINUOUS mới tách database/volume/port riêng. Mã chức năng web, công thức điểm và lịch/cutoff không thay đổi; chỉ bổ sung CLI fixture, công cụ kiểm chứng và tài liệu.

Các kết quả seeder, benchmark, CI và trình duyệt sẽ cập nhật từ log chạy thực tế. Chưa có phiên thử/người tham gia thật, chưa có kết luận về trải nghiệm hoặc hiệu quả doanh nghiệp; không nghiệm thu Gemini live trong lượt này.

Bản chính và `.env` không được sửa để làm pilot. Chỉ đánh dấu D1/D2 đạt khi dữ liệu/rollback/scope và số đo đã kiểm chứng; D3/D4 còn cần phiên thử thực tế theo hướng dẫn. Các kiểm thử tự động của phase trước không được đếm thành người dùng đã thử.
