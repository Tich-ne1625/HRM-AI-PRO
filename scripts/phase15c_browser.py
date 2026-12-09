"""Real HR handover forms on the fictional, isolated localhost:13109 demo.

Requires an unfinished work item. If previous runs completed all work, create a
new fictional item through the manager UI; never reset existing demo history.
"""

import base64
import json
import secrets
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

import phase9_browser as browser
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".superpowers/phase15c/browser"
browser.BASE, browser.OUT = "http://localhost:13109", OUT


class HandoverPage(browser.Page):
    def shot(self, name):
        for width in (1280, 390):
            self.command(
                "Emulation.setDeviceMetricsOverride",
                {
                    "width": width,
                    "height": 1000,
                    "deviceScaleFactor": 1,
                    "mobile": False,
                },
            )
            time.sleep(0.3)
            self.js(
                "(document.querySelector('.manager-handover-panel .confirmation') ?? document.querySelector('dialog[open] h1, main h1'))?.scrollIntoView({block:'start'})"
            )
            assert self.js("document.documentElement.scrollWidth<=innerWidth+2"), name
            assert self.js(
                "[...document.querySelectorAll('dialog[open]')].every(e=>e.scrollWidth<=e.clientWidth+2)"
            ), name
            data = self.command("Page.captureScreenshot", {"format": "png"})["data"]
            (OUT / f"{name}-{width}.png").write_bytes(base64.b64decode(data))
        self.command(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": 1280,
                "height": 1000,
                "deviceScaleFactor": 1,
                "mobile": False,
            },
        )

    def label(self, name, value):
        expr = (
            "[...document.querySelectorAll('label')].find(e=>e.textContent.startsWith("
            + json.dumps(name)
            + "))"
        )
        self.wait(f"!!{expr}?.querySelector('input,select,textarea')")
        selector = self.js(
            f"(()=>{{const e={expr}.querySelector('input,select,textarea');e.dataset.qa='handover-input';return '[data-qa=handover-input]';}})()"
        )
        self.fill(selector, value)
        self.js(
            "document.querySelector('[data-qa=handover-input]').removeAttribute('data-qa')"
        )

    def work_action(self, identifier, action, body=None):
        self.go(f"/work-management?item={identifier}")
        self.click("Thực hiện / cập nhật tiến trình")
        self.fill("#work-panel-1 select", action)
        if body:
            self.fill("#work-panel-1 textarea", body)
        self.click("Xem lại trước khi gửi")
        return self.write(
            f"/api/v1/work-management/items/{identifier}/actions",
            lambda: self.click("Xác nhận gửi"),
        )


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    profile = OUT / ("profile-" + secrets.token_hex(5))
    process = subprocess.Popen(
        [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "--headless=new",
            "--remote-debugging-port=0",
            "--remote-debugging-address=127.0.0.1",
            "--no-first-run",
            "--disable-extensions",
            f"--user-data-dir={profile}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        active_port = profile / "DevToolsActivePort"
        for _ in range(100):
            if active_port.exists():
                break
            assert process.poll() is None, "Isolated browser failed to start"
            time.sleep(0.2)
        port = int(active_port.read_text().splitlines()[0])
        with urlopen(f"http://127.0.0.1:{port}/json", timeout=5) as response:
            target = next(
                item for item in json.load(response) if item["type"] == "page"
            )
        with connect(
            target["webSocketDebuggerUrl"], max_size=8 * 1024 * 1024
        ) as socket:
            page = HandoverPage(socket)
            for role, email in (
                ("employee", "care01.demo@example.com"),
                ("original", "care.manager.demo@example.com"),
                ("receiver", "receiver.manager.demo@example.com"),
                ("hr", "hr.demo@example.com"),
                ("admin", "admin.demo@example.com"),
            ):
                page.command("Network.clearBrowserCookies")
                page.go("/login")
                page.click("Dùng tài khoản riêng")
                page.fill("#email", email)
                page.fill("#password", "1")
                page.write(
                    "/api/v1/auth/login",
                    lambda: page.js("document.querySelector('form').requestSubmit()"),
                )
                page.wait("location.pathname==='/dashboard'")
                page.cookies[role] = page.command("Network.getAllCookies")["cookies"]
            page.switch("employee", "/work-management")
            works = page.get("/api/v1/work-management/items")["items"]
            waiting = next(
                row for row in works if row["status"] not in {"ACCEPTED", "CANCELLED"}
            )
            current = page.get(f"/api/v1/work-management/items/{waiting['id']}")
            if "start" in current["actions"]:
                current = page.work_action(waiting["id"], "start")
            if "submit" in current["actions"]:
                current = page.work_action(
                    waiting["id"],
                    "submit",
                    "Đã bổ sung bằng chứng QA, chờ quản lý kiểm tra và nghiệm thu.",
                )
            assert current["status"] == "SUBMITTED"
            plan_id = works[0]["plan_id"]
            endpoint = f"/api/v1/work-management/plans/{plan_id}"
            progress = f"/api/v1/progress/plans/{plan_id}/goals"
            before = page.get(progress)["goals"]
            snapshots = page.get(f"/api/v1/progress/plans/{plan_id}/snapshots")["items"]
            snapshot_path = f"/api/v1/progress/snapshots/{snapshots[0]['id']}"
            old_snapshot = page.get(snapshot_path)
            page.switch("hr", "/employees")
            employees = page.get("/api/v1/employees")["items"]
            employee = next(
                row for row in employees if row["employee_code"] == "CONT-CARE01"
            )
            original = (
                next(row for row in employees if row["employee_code"] == "CONT-MANAGER")
                if any(row["employee_code"] == "CONT-MANAGER" for row in employees)
                else next(
                    row
                    for row in employees
                    if row["user_id"]
                    and row["id"] != employee["id"]
                    and row["employee_code"] != "CONT-RECEIVER"
                )
            )
            receiver = next(
                row for row in employees if row["employee_code"] == "CONT-RECEIVER"
            )
            outgoing, incoming = (
                ("original", "receiver")
                if employee["manager_id"] == original["id"]
                else ("receiver", "original")
            )
            next_manager = receiver if incoming == "receiver" else original
            path = f"/employees/{employee['id']}"
            link = "document.querySelector('a[href=" + json.dumps(path) + "]')"
            page.wait(f"!!{link}")
            page.js(link + ".click()")
            page.click("Bàn giao quản lý")
            page.wait(
                "!!document.querySelector('.manager-handover-panel select option[value="
                + json.dumps(next_manager["id"])
                + "]')"
            )
            page.label("Quản lý mới", next_manager["id"])
            page.label(
                "Lý do bàn giao",
                "Bàn giao thực hành: tiếp nhận việc và lịch sử dùng chung, giữ kín nội dung riêng.",
            )
            command_path = f"/api/v1/employees/{employee['id']}/manager-handovers"
            impact = page.write(
                command_path + "/preview", lambda: page.click("Xem trước bàn giao")
            )
            assert not impact["blockers"]
            assert page.js("document.querySelectorAll('dialog[open]').length") == 1
            page.shot("hr-preview")
            receipt = page.write(
                command_path, lambda: page.click("Xác nhận bàn giao ngay")
            )
            page.wait(
                "document.querySelector('.manager-handover-panel')?.innerText.includes('Đã bàn giao thành công')"
            )
            page.shot("hr-confirmed")
            receipt_path = f"/api/v1/employees/manager-handovers/{receipt['id']}"
            for role in (incoming, outgoing, "employee"):
                page.switch(role, "/dashboard")
                notices = page.get("/api/v1/notifications")["items"]
                notice = next(
                    row
                    for row in notices
                    if row["href"] == f"/manager-handovers/{receipt['id']}"
                )
                page.js("document.querySelector('.notification-trigger').click()")
                expression = (
                    "[...document.querySelectorAll('.notification-item')].find(e=>e.textContent.includes("
                    + json.dumps(notice["title"])
                    + "))"
                )
                page.wait(f"!!{expression}")
                page.js(expression + ".click()")
                page.wait(
                    "!!document.querySelector('dialog[open] h1') && document.querySelector('dialog[open] h1').textContent==='Biên nhận bàn giao quản lý'"
                )
                assert page.js("document.querySelectorAll('dialog[open]').length") == 1
                assert "manifest" not in page.get(receipt_path)
                page.shot(f"{role}-receipt")
                page.get(endpoint, status=404 if role == outgoing else 200)
            page.switch(incoming, f"/work-management?plan={plan_id}")
            assert page.get(endpoint)["is_manager"]
            page.wait("!!document.querySelector('dialog[open]')")
            page.shot("incoming-plan")
            page.switch("employee", "/work-management")
            assert page.get(progress)["goals"] == before
            assert page.get(snapshot_path) == old_snapshot
            page.switch(incoming, "/work-management")
            accepted = page.work_action(
                waiting["id"],
                "accept",
                "Đã đọc lịch sử bàn giao và đối chiếu bằng chứng, xác nhận đầu ra đạt yêu cầu.",
            )
            assert accepted["status"] == "ACCEPTED"
            page.shot("incoming-accepted")
            page.switch("admin", "/dashboard")
            page.get(receipt_path, status=403)
            assert not page.exceptions, page.exceptions
            report = {
                "hr_preview_and_confirm": True,
                "current_manager_shared_access": True,
                "submitted_before_handover_accepted_by_incoming_manager": True,
                "outgoing_work_revoked": True,
                "notification_dialog": True,
                "verified_goals_and_old_snapshot_preserved": True,
                "admin_receipt": 403,
                "widths": [1280, 390],
                "runtime_exceptions": 0,
                "real_provider_calls": 0,
                "screenshots": len(list(OUT.glob("*.png"))),
            }
            (OUT / "report.json").write_text(
                json.dumps(report, indent=2), encoding="utf-8"
            )
            print(json.dumps(report), flush=True)
    finally:
        process.terminate()
        process.wait(timeout=15)


if __name__ == "__main__":
    main()
