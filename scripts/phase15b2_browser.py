"""Real goal-amendment forms on ONLY the fictional demo at localhost:13099."""

import base64
import json
import secrets
import subprocess
import time
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen

import phase9_browser as browser
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".superpowers/phase15b2/browser"
BASE = "http://localhost:13099"
browser.BASE, browser.OUT = BASE, OUT


class GoalPage(browser.Page):
    def shot(self, name):
        for width in (1280, 390):
            self.command(
                "Emulation.setDeviceMetricsOverride",
                {"width": width, "height": 1000, "deviceScaleFactor": 1, "mobile": False},
            )
            time.sleep(0.2)
            selector = (
                ".goal-amendment-panel .confirmation"
                if name == "manager-preview"
                else ".goal-amendment-panel"
            )
            self.js(
                "document.querySelector("
                + json.dumps(selector)
                + ").scrollIntoView({block:'start'})"
            )
            time.sleep(0.2)
            assert self.js("document.documentElement.scrollWidth<=innerWidth+2"), name
            assert self.js(
                "[...document.querySelectorAll('dialog[open]')].every(e=>e.scrollWidth<=e.clientWidth+2)"
            ), name
            data = self.command("Page.captureScreenshot", {"format": "png"})["data"]
            (OUT / f"{name}-{width}.png").write_bytes(base64.b64decode(data))
        self.command(
            "Emulation.setDeviceMetricsOverride",
            {"width": 1280, "height": 1000, "deviceScaleFactor": 1, "mobile": False},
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
            if process.poll() is not None:
                raise RuntimeError("Isolated browser did not start")
            time.sleep(0.2)
        port = int(active_port.read_text().splitlines()[0])
        with urlopen(f"http://127.0.0.1:{port}/json", timeout=5) as response:
            target = next(item for item in json.load(response) if item["type"] == "page")
        with connect(target["webSocketDebuggerUrl"], max_size=8 * 1024 * 1024) as socket:
            page = GoalPage(socket)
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
            work = page.get("/api/v1/work-management/items")["items"][0]
            identifier = work["plan_id"]
            endpoint = f"/api/v1/work-management/plans/{identifier}"
            progress_path = f"/api/v1/progress/plans/{identifier}/goals"
            before = page.get(endpoint)
            original_progress = page.get(progress_path)
            snapshots = page.get(f"/api/v1/progress/plans/{identifier}/snapshots")["items"]
            old_snapshot = page.get(f"/api/v1/progress/snapshots/{snapshots[0]['id']}")
            page.switch("manager", f"/work-management?plan={identifier}")
            page.wait("!!document.querySelector('.goal-amendment-panel summary')")
            page.js("document.querySelector('.goal-amendment-panel summary').click()")
            first = before["goals"][0]
            target_value = format(Decimal(first["target"]) * Decimal("0.8"), ".4f")
            page.fill(".goal-amendment-panel fieldset input", target_value)
            page.fill(
                ".goal-amendment-panel textarea",
                "Phạm vi khách hàng giảm; giữ toàn bộ nguồn đã được QA xác minh.",
            )
            preview = page.write(
                endpoint + "/goal-amendments/preview", lambda: page.click("Xem trước tác động")
            )
            assert page.get(endpoint)["goals"] == before["goals"]
            page.shot("manager-preview")
            page.write(
                endpoint + "/goal-amendments", lambda: page.click("Xác nhận gửi đề nghị điều chỉnh")
            )
            request = page.get(endpoint + "/goal-amendments")["items"][0]
            assert request["status"] == "PENDING"
            assert page.get(endpoint)["goals"] == before["goals"]
            page.switch("employee", "/dashboard")
            notice = next(
                item
                for item in page.get("/api/v1/notifications")["items"]
                if item["title"] == "Có đề nghị điều chỉnh mục tiêu chờ bạn xác nhận"
            )
            page.js("document.querySelector('.notification-trigger').click()")
            expression = (
                "[...document.querySelectorAll('.notification-item')].find(e=>e.textContent.includes("
                + json.dumps(notice["title"])
                + "))"
            )
            page.wait(f"!!{expression}")
            page.js(expression + ".click()")
            page.wait("!!document.querySelector('.goal-amendment-panel textarea')")
            assert page.js("document.querySelectorAll('dialog[open]').length") == 1
            assert page.js("!document.querySelector('.goal-amendment-panel input')")
            page.shot("employee-pending")
            page.fill(
                ".goal-amendment-panel textarea",
                "Đã đối chiếu số và chỉ tiêu mới, đồng ý áp dụng cho cả kỳ.",
            )
            acceptance = page.write(
                endpoint + "/goal-amendments/preview", lambda: page.click("Xem trước tác động")
            )
            page.write(
                endpoint + "/goal-decisions", lambda: page.click("Xác nhận chấp nhận mục tiêu mới")
            )
            page.wait(
                "!document.querySelector('.goal-amendment-panel form') && "
                "document.querySelector('.goal-amendment-panel')?.innerText"
                ".includes('Đã áp dụng mục tiêu mới')"
            )
            page.js("document.querySelector('.goal-amendment-panel details summary').click()")
            page.shot("employee-accepted")
            after = page.get(endpoint)
            assert after["goals"][0]["target"] == target_value
            assert after["revision"] == before["revision"]
            assert after["acknowledged_revision"] == before["acknowledged_revision"]
            after_progress = page.get(progress_path)
            for old, new in zip(original_progress["goals"], after_progress["goals"], strict=True):
                for key in (
                    "goal_id",
                    "actual",
                    "source_count",
                    "rule_hash",
                    "rule_revision_id",
                    "exact_numerator",
                    "exact_denominator",
                ):
                    assert old[key] == new[key], key
            assert page.get(f"/api/v1/progress/snapshots/{snapshots[0]['id']}") == old_snapshot
            latest = page.get(f"/api/v1/progress/plans/{identifier}/snapshots")["items"][0]
            new_snapshot = page.get(f"/api/v1/progress/snapshots/{latest['id']}")
            assert new_snapshot["sources"] == old_snapshot["sources"]
            for role in ("hr", "admin"):
                page.switch(role, "/dashboard")
                page.get(endpoint + "/goal-amendments", status=404)
            assert not page.exceptions, page.exceptions
            report = {
                "forms": "passed",
                "notification_deep_link": True,
                "whole_cycle_consent": True,
                "original_sources_and_snapshot_preserved": True,
                "private_scope_hr_admin": 404,
                "widths": [1280, 390],
                "runtime_exceptions": 0,
                "real_provider_calls": 0,
                "proposal_kpi": [preview["before_kpi_score"], preview["after_kpi_score"]],
                "accepted_kpi": [acceptance["before_kpi_score"], acceptance["after_kpi_score"]],
            }
            (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(report), flush=True)
    finally:
        process.terminate()
        process.wait(timeout=15)


if __name__ == "__main__":
    main()
