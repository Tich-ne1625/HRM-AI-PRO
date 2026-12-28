export const demoRoles = [
  {
    id: "HR",
    label: "Nhân sự",
    description: "Tổ chức chu kỳ, theo dõi kế hoạch, phân công 360° & chốt kết quả",
    accounts: [{ email: "hr.demo@example.com", name: "Minh Anh · Nhân sự điều phối" }],
  },
  {
    id: "MANAGER",
    label: "Quản lý",
    description: "Nghiệm thu công việc, xác minh số đo KPI & check-in nhóm",
    accounts: [
      { email: "manager.demo@example.com", name: "Nguyễn Lan · Quản lý Kỹ thuật" },
      { email: "sales.manager.demo@example.com", name: "Trần Huy · Quản lý Kinh doanh" },
      { email: "care.manager.demo@example.com", name: "Hoàng Mai Anh · Quản lý CSKH" },
    ],
  },
  {
    id: "EMPLOYEE",
    label: "Nhân viên",
    description: "Thực hiện công việc, hỏi Cố vấn AI, nộp số đo & đồng thuận mục tiêu",
    accounts: [
      { email: "binh.demo@example.com", name: "Phạm Thanh Bình · Việc vướng & AI Cố vấn" },
      { email: "an.demo@example.com", name: "Lê Minh An · Số đo KPI & Check-in" },
      { email: "chi.demo@example.com", name: "Hoàng Mai Chi · Chờ đồng thuận mục tiêu" },
      { email: "dung.demo@example.com", name: "Vũ Anh Dũng · Đủ số liệu chờ đối soát" },
      { email: "nam.demo@example.com", name: "Đặng Quang Nam · Hỗ trợ Check-in" },
      { email: "ha.demo@example.com", name: "Đỗ Thu Hà · Kinh doanh (có kết quả Q3)" },
      { email: "linh.demo@example.com", name: "Bùi Ngọc Linh · Phản hồi đồng nghiệp" },
    ],
  },
  {
    id: "ADMIN",
    label: "Quản trị",
    description: "Quản lý tài khoản và cấu hình chấm điểm hệ thống",
    accounts: [{ email: "admin.demo@example.com", name: "Quản trị viên hệ thống" }],
  },
] as const;
