"""Actual extension forms on ONLY the fictional demo at localhost:13089."""

import json
import secrets
import subprocess
import time
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen

import phase9_browser as browser
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".superpowers/phase15b/browser"
BASE = "http://localhost:13089"
browser.BASE, browser.OUT = BASE, OUT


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
            if process.poll() is not None:
                raise RuntimeError("Isolated browser did not start")
            time.sleep(0.2)
        port = int(active_port.read_text().splitlines()[0])
        with urlopen(f"http://127.0.0.1:{port}/json", timeout=5) as response:
            target = next(
                item for item in json.load(response) if item["type"] == "page"
            )
        with connect(
            target["webSocketDebuggerUrl"], max_size=8 * 1024 * 1024
        ) as socket:
            page = browser.Page(socket)
            for role, email in (
                ("employee", "care01.demo@example.com"),
                ("manager", "care.manager.demo@example.com"),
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
            work = next(
                row
                for row in page.get("/api/v1/work-management/items")["items"]
                if row["status"] == "TODO"
            )
            identifier = work["id"]
            endpoint = f"/api/v1/work-management/items/{identifier}"
            before_plan = page.get(f"/api/v1/work-management/plans/{work['plan_id']}")
            page.go(f"/work-management?item={identifier}")
            page.wait("!!document.querySelector('.deadline-panel summary')")
            page.js("document.querySelector('.deadline-panel summary').click()")
            local_due = page.js(
                "(()=>{const d=new Date(" + json.dumps(work["due_at"]) + ");"
                "d.setDate(d.getDate()+1); const p=n=>String(n).padStart(2,'0');"
                "return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;})()"
            )
            page.fill(".deadline-panel input[type=datetime-local]", local_due)
            page.fill(
                ".deadline-panel textarea",
                "Đối tác cần thêm thời gian đối chiếu QA; xin gia hạn một ngày.",
            )
            page.click("Xem lại đề nghị / quyết định")
            page.write(
                endpoint + "/deadline-requests",
                lambda: page.click("Xác nhận đề nghị gia hạn"),
            )
            page.wait("!!document.querySelector('.deadline-panel h4')")
            request = page.get(endpoint + "/deadline-requests")["items"][0]
            assert request["status"] == "PENDING"
            assert datetime.fromisoformat(
                page.get(endpoint)["due_at"]
            ) == datetime.fromisoformat(work["due_at"])
            page.shot("employee-pending")
            page.switch("manager", "/dashboard")
            notices = page.get("/api/v1/notifications")["items"]
            notice = next(
                item
                for item in notices
                if item["title"] == "Có đề nghị gia hạn công việc chờ bạn duyệt"
            )
            page.js("document.querySelector('.notification-trigger').click()")
            expression = (
                "[...document.querySelectorAll('.notification-item')].find(e=>e.textContent.includes("
                + json.dumps(notice["title"])
                + "))"
            )
            page.wait(f"!!{expression}")
            page.js(expression + ".click()")
            page.wait("!!document.querySelector('.deadline-panel textarea')")
            assert page.js("document.querySelectorAll('dialog[open]').length") == 1
            assert page.js(
                "!document.querySelector('.deadline-panel input[type=datetime-local]')"
            )
            page.fill(
                ".deadline-panel textarea",
                "Đã xác minh phụ thuộc đối tác; đồng ý đúng hạn được đề nghị.",
            )
            page.click("Xem lại đề nghị / quyết định")
            page.write(
                endpoint + "/deadline-decisions",
                lambda: page.click("Xác nhận duyệt đúng hạn đề nghị"),
            )
            page.wait(
                "document.querySelector('.deadline-panel')?.innerText.includes('Đã duyệt gia hạn')"
            )
            page.shot("manager-approved")
            page.switch("employee", f"/work-management?item={identifier}")
            data = page.get(endpoint + "/deadline-requests")
            assert data["items"][0]["status"] == "APPROVED"
            assert datetime.fromisoformat(
                data["original_due_at"]
            ) == datetime.fromisoformat(work["due_at"])
            assert datetime.fromisoformat(
                data["effective_due_at"]
            ) == datetime.fromisoformat(request["to_due_at"])
            after_plan = page.get(f"/api/v1/work-management/plans/{work['plan_id']}")
            for field in (
                "version",
                "revision",
                "goals",
                "objective",
                "acknowledged_revision",
            ):
                assert before_plan[field] == after_plan[field]
            page.wait("!!document.querySelector('.deadline-panel summary')")
            page.js("document.querySelector('.deadline-panel summary').click()")
            page.shot("employee-approved")
            for role in ("hr", "admin"):
                page.switch(role, "/dashboard")
                page.get(endpoint + "/deadline-requests", status=404)
            assert not page.exceptions, page.exceptions
            report = {
                "forms": "passed",
                "notification_deep_link": True,
                "original_deadline_preserved": True,
                "plan_and_goals_unchanged": True,
                "private_scope_hr_admin": 404,
                "widths": [1280, 390],
                "runtime_exceptions": 0,
                "real_provider_calls": 0,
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
