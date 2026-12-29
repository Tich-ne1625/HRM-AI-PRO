"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { SparklesIcon, UserCheckIcon } from "../../components/icons";
import { resetApiSession } from "../../lib/api-client";
import { useAuth } from "../auth/auth-provider";
import { demoApi, type DemoAccountStatus } from "./api";

const roleLabels: Record<string, string> = {
  HR: "Nhân sự (HR)",
  MANAGER: "Quản lý",
  EMPLOYEE: "Nhân viên",
  ADMIN: "Quản trị viên",
};

export function DemoRoleSwitcher() {
  const { user } = useAuth();
  const cache = useQueryClient();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);
  const statusQuery = useQuery({
    queryKey: ["demo", "status"],
    queryFn: demoApi.status,
    staleTime: 30_000,
    retry: false,
  });

  const switchMutation = useMutation({
    mutationFn: demoApi.switchAccount,
    onMutate: () => {
      resetApiSession();
    },
    onSuccess: async (nextUser) => {
      resetApiSession();
      cache.setQueryData(["auth", "me"], nextUser);
      cache.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth" });
      setOpen(false);
      await cache.invalidateQueries({ queryKey: ["demo", "status"] });
      router.push("/dashboard");
    },
  });

  useEffect(() => {
    if (!open) return;
    const closeOnOutside = (event: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", closeOnOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOnOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [open]);

  const data = statusQuery.data;
  if (!data?.demo_mode || !user) return null;

  const grouped = (["HR", "MANAGER", "EMPLOYEE", "ADMIN"] as const).map((role) => ({
    role,
    label: roleLabels[role],
    items: data.accounts.filter((item) => item.role === role),
  }));

  const currentAccount = data.accounts.find((a) => a.email === user.email);
  const aiBadge =
    data.ai_mode === "gemini"
      ? "Gemini Live"
      : data.ai_mode === "demo_mock"
        ? "Demo AI"
        : "AI tắt";

  return (
    <div className="demo-switcher" ref={boxRef}>
      <span
        className={`ai-mode-pill ${data.ai_mode === "off" ? "is-off" : ""}`}
        title="Trạng thái công cụ AI hiện tại"
      >
        <SparklesIcon size={14} />
        <span>{aiBadge}</span>
      </span>

      <button
        type="button"
        className="demo-switcher-trigger"
        aria-expanded={open}
        aria-haspopup="menu"
        disabled={switchMutation.isPending}
        onClick={() => setOpen((v) => !v)}
      >
        <UserCheckIcon size={16} />
        <span>
          {switchMutation.isPending
            ? "Đang chuyển…"
            : currentAccount?.display_name ?? user.email}
        </span>
        <small>Đổi vai trò</small>
      </button>

      {open && (
        <div className="demo-switcher-menu" role="menu" aria-label="Chuyển nhanh tài khoản demo">
          <div className="demo-switcher-head">
            <strong>Chuyển vai trò 1 chạm (Demo)</strong>
            <span>Phiên đăng nhập thật được cấp lại an toàn</span>
          </div>
          {switchMutation.isError && (
            <p role="alert" className="demo-switcher-error">
              Không thể chuyển tài khoản. Thử lại.
            </p>
          )}
          <div className="demo-switcher-groups">
            {grouped.map(
              (group) =>
                group.items.length > 0 && (
                  <div key={group.role} className="demo-switcher-group">
                    <span className="demo-group-label">{group.label}</span>
                    {group.items.map((account: DemoAccountStatus) => {
                      const active = account.email === user.email;
                      return (
                        <button
                          key={account.email}
                          type="button"
                          role="menuitem"
                          disabled={active || switchMutation.isPending}
                          className={`demo-account-item ${active ? "is-current" : ""}`}
                          onClick={() => switchMutation.mutate(account.email)}
                        >
                          <div>
                            <strong>{account.display_name}</strong>
                            <small>{account.summary}</small>
                          </div>
                          {active && <span className="badge active">Đang dùng</span>}
                        </button>
                      );
                    })}
                  </div>
                ),
            )}
          </div>
        </div>
      )}
    </div>
  );
}
