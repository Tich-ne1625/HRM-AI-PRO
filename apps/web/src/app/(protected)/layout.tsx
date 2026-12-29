import type { ReactNode } from "react";
import { ProtectedRoute } from "../../features/auth/protected-route";
import { DemoWalkthrough } from "../../features/demo/demo-walkthrough";
import { WorkspaceHeader, WorkspaceNavigation } from "../../features/organization/navigation";
import { WorkspaceRouteAccess } from "../../features/workspace/route-access";
import { WorkspaceDetails } from "../../features/workspace/workspace-details";

export const dynamic = "force-dynamic";
export const revalidate = 0;

export default function ProtectedLayout({ children }: { children: ReactNode }) {
  return (
    <WorkspaceDetails>
      <div className="workspace">
        <a className="skip-link" href="#workspace-content">
          Đến nội dung chính
        </a>
        <aside className="workspace-sidebar">
          <WorkspaceNavigation />
        </aside>
        <div className="workspace-body">
          <WorkspaceHeader />
          <main id="workspace-content" className="workspace-main" tabIndex={-1}>
            <ProtectedRoute>
              <WorkspaceRouteAccess>{children}</WorkspaceRouteAccess>
            </ProtectedRoute>
          </main>
        </div>
        <DemoWalkthrough />
      </div>
    </WorkspaceDetails>
  );
}
