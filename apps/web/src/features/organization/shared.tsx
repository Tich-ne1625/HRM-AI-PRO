"use client";

import type { ReactNode } from "react";
import { ApiClientError } from "../../lib/api-client";
import { useAuth } from "../auth/auth-provider";

export function OrganizationAccess({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  if (!user || !["HR", "MANAGER", "EMPLOYEE"].includes(user.role)) {
    return <p role="alert">Bạn không có quyền truy cập dữ liệu tổ chức.</p>;
  }
  return children;
}

export function organizationError(error: Error | null): string {
  const messages: Record<string, string> = {
    handover_preview_stale: "Hồ sơ hoặc trách nhiệm vừa đổi. Giữ bản nhập, đọc lại và xem trước một lần nữa.",
    handover_identity_unavailable: "Cần nhân viên có tài khoản hoạt động và quản lý tiếp nhận có quyền MANAGER. Hãy kiểm tra liên kết tài khoản.",
    handover_blocked: "Cần xử lý các vấn đề trong bản xem trước trước khi bàn giao.",
    handover_scope_limit: "Phạm vi bàn giao quá lớn cho một lần xử lý; cần HR đối chiếu lại.",
    request_id_conflict: "Mã gửi đã dùng cho nội dung khác; đọc lại trước khi gửi đề nghị mới.",
    handover_not_found: "Không tìm thấy biên nhận trong phạm vi truy cập.",
    active_workflow_handover_required: "Nhân viên đang tham gia kỳ theo tiến trình. Cần quy trình bàn giao trước khi đổi tổ chức hoặc quản lý; liên hệ HR.",
    duplicate_code: "Mã này đã tồn tại.", employee_code_already_exists: "Mã nhân viên đã tồn tại.",
    user_already_linked: "Tài khoản đã liên kết với hồ sơ khác.",
    reporting_cycle: "Quan hệ quản lý tạo thành vòng lặp. Hãy chọn người quản lý khác.",
    reference_inactive: "Phòng ban hoặc chức danh đã ngừng hoạt động. Hãy chọn lại.",
    manager_inactive: "Người quản lý đã ngừng làm việc. Hãy chọn lại.",
    user_not_found: "Không tìm thấy tài khoản cần liên kết.",
    employee_not_found: "Không tìm thấy hồ sơ trong phạm vi truy cập.",
    reference_not_found: "Phòng ban hoặc chức danh không còn tồn tại.",
    forbidden: "Bạn không có quyền thực hiện thao tác này.",
    validation_error: "Dữ liệu không hợp lệ. Hãy kiểm tra mã, tên và các lựa chọn.",
  };
  return error instanceof ApiClientError
    ? messages[error.code] ?? "Không thể lưu thay đổi. Vui lòng thử lại."
    : "Không thể kết nối. Vui lòng thử lại.";
}

export function Pagination({ page, total, size = 20, pending, onPage }: {
  page: number; total: number; size?: number; pending: boolean; onPage: (page: number) => void;
}) {
  return <nav className="pagination" aria-label="Phân trang">
    <button type="button" className="secondary" disabled={page <= 1 || pending} onClick={() => onPage(page - 1)}>Trang trước</button>
    <span>Trang {page} · {total} kết quả</span>
    <button type="button" className="secondary" disabled={page * size >= total || pending} onClick={() => onPage(page + 1)}>Trang sau</button>
  </nav>;
}
