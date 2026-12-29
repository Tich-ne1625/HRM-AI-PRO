"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import {
  DashboardIcon,
  MessageSquareIcon,
  NewspaperIcon,
  ReviewIcon,
  ShieldIcon,
  SparklesIcon,
  TargetIcon,
  UserCheckIcon,
  UsersIcon,
  WorkIcon,
} from "../../components/icons";
import { useAuth } from "../auth/auth-provider";
import { ChatWidget } from "../collaboration/chat-widget";
import { DemoRoleSwitcher } from "../demo/demo-switcher";
import { NotificationCenter } from "../notifications/notification-center";
import { navigationGroups, navigationPath } from "../workspace/navigation-model";

function NavIcon({ kind }: { kind: string }) {
  switch (kind) {
    case "dashboard":
      return <DashboardIcon size={17} />;
    case "news":
      return <NewspaperIcon size={17} />;
    case "work":
      return <WorkIcon size={17} />;
    case "review":
      return <ReviewIcon size={17} />;
    case "ai":
      return <SparklesIcon size={17} />;
    case "users":
    case "org":
      return <UsersIcon size={17} />;
    case "target":
      return <TargetIcon size={17} />;
    case "shield":
      return <ShieldIcon size={17} />;
    case "feedback":
      return <MessageSquareIcon size={17} />;
    default:
      return <UserCheckIcon size={17} />;
  }
}

export function WorkspaceHeader() {
  const { user } = useAuth();
  const path = navigationPath(usePathname() ?? "");
  const groups = user ? navigationGroups(user.role) : [];
  const activeItem = groups
    .flatMap((g) => g.items.map((item) => ({ ...item, group: g.label })))
    .find((item) => path === item.href || path.startsWith(`${item.href}/`));
  const roles = { ADMIN: "Quản trị viên", HR: "Nhân sự", MANAGER: "Quản lý", EMPLOYEE: "Nhân viên" };

  return (
    <header className="workspace-topbar">
      <div className="workspace-breadcrumb">
        <span className="workspace-breadcrumb-group">{activeItem?.group ?? "InsightHR"}</span>
        <strong>{activeItem?.label ?? "Không gian làm việc"}</strong>
      </div>
      <div className="workspace-topbar-actions">
        {user?.id && <DemoRoleSwitcher />}
        {user && (
          <Link href="/account" className="workspace-profile">
            <span className="profile-dot" aria-hidden="true">
              {user.role.slice(0, 1)}
            </span>
            <span>
              {roles[user.role]}
              <small>{user.email}</small>
            </span>
          </Link>
        )}
        {user?.id && <NotificationCenter key={`${user.id}:${user.role}`} />}
        {user?.id && <ChatWidget key={`chat:${user.id}:${user.role}`} />}
      </div>
    </header>
  );
}

export function WorkspaceNavigation() {
  const { user } = useAuth();
  const pathname = navigationPath(usePathname() ?? "");
  const [expanded, setExpanded] = useState(false);
  const groups = user ? navigationGroups(user.role) : [];

  return (
    <>
      <div className="sidebar-brand-row">
        <Link href="/dashboard" className="brand" onClick={() => setExpanded(false)}>
          Insight<span>HR</span>
          <small>Quản lý hiệu suất & AI</small>
        </Link>
        <button
          className="navigation-toggle secondary"
          type="button"
          aria-controls="workspace-navigation"
          aria-expanded={expanded}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded ? "Đóng menu" : "Mở menu"}
        </button>
      </div>
      <nav id="workspace-navigation" data-expanded={expanded} aria-label="Điều hướng không gian làm việc">
        {groups.map((group) => (
          <div className="navigation-group" key={group.label}>
            <span className="navigation-label">{group.label}</span>
            {group.items.map(({ href, label, icon }) => (
              <Link
                key={href}
                href={href}
                onClick={() => setExpanded(false)}
                aria-current={
                  pathname === href || pathname.startsWith(`${href}/`) ? "page" : undefined
                }
              >
                <NavIcon kind={icon} />
                <span>{label}</span>
              </Link>
            ))}
          </div>
        ))}
      </nav>
    </>
  );
}
