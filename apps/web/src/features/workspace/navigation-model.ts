import type { UserRole } from "../auth/types";

export type NavItem = { href: string; label: string; icon: string };
export type NavigationGroup = { label: string; href: string; items: NavItem[] };

export function navigationGroups(role: UserRole): NavigationGroup[] {
  const groups: NavigationGroup[] = [
    {
      label: "Không gian chính",
      href: "/dashboard",
      items: [
        { href: "/dashboard", label: "Tổng quan", icon: "dashboard" },
        { href: "/news", label: "Bảng tin nội bộ", icon: "news" },
      ],
    },
  ];
  if (role === "HR" || role === "MANAGER" || role === "EMPLOYEE") {
    groups.push({
      label: "Công việc & mục tiêu",
      href: "/work-management",
      items: [
        {
          href: "/work-management",
          label:
            role === "HR"
              ? "Theo dõi kế hoạch"
              : role === "MANAGER"
                ? "Điều phối nhóm"
                : "Công việc của tôi",
          icon: "work",
        },
      ],
    });
  }
  if (role !== "ADMIN") {
    groups.push({
      label: "Đánh giá & AI",
      href: "/review-cycles",
      items: [
        { href: "/review-cycles", label: "Chu kỳ đánh giá", icon: "review" },
        ...(role === "HR"
          ? [
              { href: "/feedback-administration", label: "Phân công phản hồi", icon: "users" },
              { href: "/kpis", label: "Danh mục KPI", icon: "target" },
            ]
          : []),
        { href: "/ai-reports", label: "Trung tâm AI & Cố vấn", icon: "ai" },
      ],
    });
  }
  if (role === "HR" || role === "MANAGER") {
    groups.push({
      label: role === "HR" ? "Tổ chức" : "Nhóm của tôi",
      href: "/employees",
      items: [
        {
          href: "/employees",
          label: role === "HR" ? "Nhân viên" : "Nhân viên trực tiếp",
          icon: "users",
        },
        ...(role === "HR"
          ? [
              { href: "/departments", label: "Phòng ban", icon: "org" },
              { href: "/positions", label: "Chức danh", icon: "org" },
            ]
          : []),
      ],
    });
  }
  if (role === "ADMIN") {
    groups.push({
      label: "Quản trị hệ thống",
      href: "/admin/users",
      items: [
        { href: "/admin/users", label: "Quản lý tài khoản", icon: "shield" },
        { href: "/settings/scoring", label: "Cấu hình chấm điểm", icon: "target" },
      ],
    });
  }
  groups.push({
    label: "Cá nhân",
    href: "/account",
    items: [
      { href: "/feedback", label: "Phản hồi của tôi", icon: "feedback" },
      { href: "/account", label: "Tài khoản", icon: "account" },
    ],
  });
  return groups;
}

export function navigationPath(path: string): string {
  if (/^\/employees\/[^/]+\/(kpis|feedback|performance)$/.test(path)) return "/review-cycles";
  return path;
}

export function workspaceRouteAllowed(role: UserRole, path: string): boolean {
  if (/^\/manager-handovers\//.test(path)) return role !== "ADMIN";
  if (path === "/work-management") return role !== "ADMIN";
  if (/^\/(admin|settings)(\/|$)/.test(path)) return role === "ADMIN";
  if (/^\/(departments|positions|kpis|feedback-administration)(\/|$)/.test(path))
    return role === "HR";
  if (path === "/employees") return role === "HR" || role === "MANAGER";
  if (/^\/(employees|review-cycles|ai-reports)(\/|$)/.test(path)) return role !== "ADMIN";
  return (
    path === "/news" ||
    path === "/dashboard" ||
    path === "/account" ||
    /^\/feedback(\/|$)/.test(path)
  );
}
