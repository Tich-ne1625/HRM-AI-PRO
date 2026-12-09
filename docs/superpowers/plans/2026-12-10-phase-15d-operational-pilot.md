# Phase 15D — thử vận hành theo quy mô văn phòng

Baseline `60e1d82`, ngày 10/12/2026. Phase 15C đã nghiệm thu; [contract 15D](../../phase-15d-pilot-contract.vi.md) tách kiểm chứng tự động và phiên thử người dùng. Không thêm migration hoặc sửa quy tắc tính điểm.

| Bước | Công việc cụ thể | Đầu ra và gate |
| --- | --- | --- |
| D0 | Đối chiếu LEGACY/CONTINUOUS, role, quyền riêng và lịch công bố/chốt | Contract, quy mô và tiêu chí; không dùng bộ 60 cũ như dữ liệu theo tiến trình |
| D1 | Seeder công ty hư cấu, 8 phòng/60 hồ sơ/62 tài khoản, một kỳ CONTINUOUS cho 52 nhân viên | Kế hoạch 4 cách đo, việc ở nhiều trạng thái, số verified/pending, check-in và phiếu SELF/MANAGER; test nguyên tử, repeat, từ chối database/dữ liệu khác |
| D2 | Stack riêng web 13119/API 18119; tải GET qua proxy ở mức 1/4/8, warm-up, timeout và giới hạn batch | Số đo thực tế, lỗi và tài nguyên/môi trường; không gọi AI hoặc ghi nghiệp vụ trong lượt GET |
| D3 | Hướng dẫn từng role, diễn tập lỗi/quyền, phiếu thử dễ điền | Giữ layout/sidebar/cửa sổ đang có; người thử ghi khó hiểu/chờ lâu/không làm được và ảnh mô tả |
| D4 | Tổng hợp gate, thiếu sót và quyết định | Chỉ kết luận pilot sau phiên thử thực tế và xử lý lỗi; benchmark và test không thay feedback người dùng |

Thứ tự thao tác: **HR chuẩn bị → quản lý thống nhất kế hoạch → nhân viên xác nhận → HR kích hoạt → nhân viên thực hiện/nộp → quản lý nghiệm thu/xác minh → hai bên check-in → điều chỉnh/gia hạn/bàn giao khi cần → công bố căn cứ/trao đổi → HR chốt sau đủ điều kiện**. Seeder đưa kỳ đến giai đoạn đang làm để còn việc thực hành; công bố/chốt dùng lịch thật và hướng dẫn Phase 14.

Trạng thái: bắt đầu D0/D1; chưa nghiệm thu 15D. Các thay đổi chỉ phục vụ fixture/công cụ kiểm chứng và tài liệu. Nếu phát hiện lỗi runtime qua thử, tạo sửa có kiểm thử và CI riêng trước khi nâng bản chính; không sửa ngầm để làm đẹp số đo. Đổi cách đo giữa kỳ vẫn ngoài phạm vi đã phê duyệt.
