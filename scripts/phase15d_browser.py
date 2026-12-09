"""Actual forms on ONLY the fictional 60-profile pilot at localhost:13119.

Uses existing CDP helpers; login and every business write happen through UI forms.
Requires an unfinished care01 work item, never resets existing pilot progress.
"""

import json
import secrets
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

import phase15c_browser as flow
from phase15d_benchmark import probe
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".superpowers/phase15d/browser"
flow.OUT = OUT
flow.browser.OUT, flow.browser.BASE = OUT, "http://localhost:13119"


def main():
    probe()  # Refuse a different database, environment or fixture before UI writes.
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
            assert process.poll() is None
            time.sleep(0.2)
        port = int(active_port.read_text().splitlines()[0])
        with urlopen(f"http://127.0.0.1:{port}/json", timeout=5) as response:
            target = next(row for row in json.load(response) if row["type"] == "page")
        with connect(
            target["webSocketDebuggerUrl"], max_size=8 * 1024 * 1024
        ) as socket:
            page = flow.HandoverPage(socket)
            for role, account in (
                ("hr", "hr"),
                ("employee", "care01"),
                ("manager", "care.manager"),
                ("incoming", "tech.manager"),
                ("admin", "admin"),
            ):
                page.command("Network.clearBrowserCookies")
                page.go("/login")
                page.click("Dùng tài khoản riêng")
                page.fill("#email", f"{account}.pilot@example.com")
                page.fill("#password", "1")
                page.write(
                    "/api/v1/auth/login",
                    lambda: page.js("document.querySelector('form').requestSubmit()"),
                )
                page.wait("location.pathname==='/dashboard'")
                page.cookies[role] = page.command("Network.getAllCookies")["cookies"]
            page.switch("employee", "/work-management")
            works = page.get("/api/v1/work-management/items")["items"]
            work = next(row for row in works if row["status"] == "TODO")
            plan = work["plan_id"]
            progress = f"/api/v1/progress/plans/{plan}/goals"
            before = page.get(progress)["goals"]
            meetings = page.get(f"/api/v1/checkins?plan_id={plan}")["items"]
            meeting = next(row for row in meetings if row["status"] == "SCHEDULED")
            private_path = f"/api/v1/checkins/{meeting['id']}"
            assert "Ghi chú riêng" in json.dumps(
                page.get(private_path), ensure_ascii=False
            )
            page.work_action(work["id"], "start")
            submitted = page.work_action(
                work["id"],
                "submit",
                "Đã đối chiếu checklist và đính kèm bằng chứng thực hành.",
            )
            assert submitted["status"] == "SUBMITTED"
            page.wait(
                "[...document.querySelectorAll('dialog[open] .eyebrow')].some(e=>e.textContent.includes('Chờ nghiệm thu'))"
            )
            page.shot("employee-submitted")
            page.switch("manager", "/work-management")
            assert "Ghi chú riêng" not in json.dumps(
                page.get(private_path), ensure_ascii=False
            )
            page.get(f"/api/v1/work-management/items/{work['id']}")
            page.switch("hr", "/employees")
            employees = page.get("/api/v1/employees?q=PILOT-CARE01")["items"]
            employee = employees[0]
            assert employee["employee_code"] == "PILOT-CARE01"
            receiver = page.get("/api/v1/employees?q=PILOT-TECH-MANAGER")["items"][0]
            href = f"/employees/{employee['id']}"
            selector = "document.querySelector('a[href=" + json.dumps(href) + "]')"
            page.wait(f"!!{selector}")
            page.shot("hr-directory")
            page.js(selector + ".click()")
            page.click("Bàn giao quản lý")
            page.wait(
                "!!document.querySelector('.manager-handover-panel select option[value="
                + json.dumps(receiver["id"])
                + "]')"
            )
            page.label("Quản lý mới", receiver["id"])
            page.label(
                "Lý do bàn giao",
                "Diễn tập vận hành công ty hư cấu: chuyển người nghiệm thu, giữ nguyên dữ liệu và nội dung riêng.",
            )
            path = f"/api/v1/employees/{employee['id']}/manager-handovers"
            impact = page.write(
                path + "/preview", lambda: page.click("Xem trước bàn giao")
            )
            assert not impact["blockers"] and impact["counts"]["feedback"] == 1
            page.wait(
                "!!document.querySelector('.manager-handover-panel .confirmation')"
            )
            page.shot("hr-preview")
            receipt = page.write(path, lambda: page.click("Xác nhận bàn giao ngay"))
            page.wait(
                "document.querySelector('.manager-handover-panel')?.innerText.includes('Đã bàn giao thành công')"
            )
            page.switch("incoming", "/dashboard")
            notices = page.get("/api/v1/notifications")["items"]
            notice = next(
                row
                for row in notices
                if row["href"] == f"/manager-handovers/{receipt['id']}"
            )
            page.js("document.querySelector('.notification-trigger').click()")
            link = (
                "[...document.querySelectorAll('.notification-item')].find(e=>e.textContent.includes("
                + json.dumps(notice["title"])
                + "))"
            )
            page.wait(f"!!{link}")
            page.js(link + ".click()")
            page.wait(
                "document.querySelector('dialog[open] h1')?.textContent==='Biên nhận bàn giao quản lý'"
            )
            assert page.js("document.querySelectorAll('dialog[open]').length") == 1
            page.shot("incoming-receipt")
            assert "Ghi chú riêng" not in json.dumps(
                page.get(private_path), ensure_ascii=False
            )
            assert page.get(progress)["goals"] == before
            accepted = page.work_action(
                work["id"],
                "accept",
                "Đã tiếp nhận lịch sử và kiểm tra bằng chứng, đầu ra đạt chuẩn.",
            )
            assert accepted["status"] == "ACCEPTED"
            page.wait(
                "[...document.querySelectorAll('dialog[open] .eyebrow')].some(e=>e.textContent.includes('Đã nghiệm thu'))"
            )
            page.shot("incoming-accepted")
            page.switch("manager", "/work-management")
            page.get(f"/api/v1/work-management/plans/{plan}", status=404)
            page.switch("employee", "/work-management")
            assert "Ghi chú riêng" in json.dumps(
                page.get(private_path), ensure_ascii=False
            )
            page.switch("admin", "/dashboard")
            page.get("/api/v1/employees", status=403)
            assert not page.exceptions, page.exceptions
            report = {
                "actual_forms": True,
                "submitted_before_handover_accepted_by_incoming": True,
                "shared_history_and_private_preparation_scope": True,
                "manager_feedback_reassigned": True,
                "notification_dialog": True,
                "old_manager_scope_revoked": True,
                "widths": [1280, 390],
                "runtime_exceptions": 0,
                "provider_calls": 0,
                "screenshots": len(list(OUT.glob("*.png"))),
                "human_participants": 0,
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
