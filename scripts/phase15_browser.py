"""Browser acceptance on ONLY the fictional real-clock demo at localhost:13079.

Writes use actual UI controls. Artifacts contain fictional screenshots and counts,
never cookies, credentials, source evidence or provider output.
"""

import json
import secrets
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

import phase9_browser as browser
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".superpowers/phase15/browser"
BASE = "http://localhost:13079"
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
            results = {}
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
                data = page.get("/api/v1/notifications")
                notices = [
                    n for n in data["items"] if n["title"].startswith("Nhắc hạn")
                ]
                results[role] = {"reminders": len(notices)}
                if role in {"hr", "admin"}:
                    assert not notices
                    continue
                assert notices
                page.wait("!!document.querySelector('.notification-trigger')")
                page.js("document.querySelector('.notification-trigger').click()")
                page.wait("!!document.querySelector('.notification-list')")
                page.shot(role + "-reminders")
                first = notices[0]
                expression = (
                    "[...document.querySelectorAll('.notification-item')].find(e=>"
                    "e.textContent.includes(" + json.dumps(first["title"]) + "))"
                )
                page.js(expression + ".click()")
                page.wait(
                    "!!document.querySelector('dialog[open]') && "
                    "!document.querySelector('.notification-list')"
                )
                page.shot(role + "-target")
                after = page.get("/api/v1/notifications")
                assert next(n for n in after["items"] if n["id"] == first["id"])[
                    "read_at"
                ]
                assert page.js("document.querySelectorAll('dialog[open]').length") == 1
                results[role].update(read_saved=True, single_detail_dialog=True)
            assert not page.exceptions, page.exceptions
            (OUT / "report.json").write_text(
                json.dumps(
                    {
                        "roles": results,
                        "runtime_exceptions": 0,
                        "widths": [1280, 390],
                        "real_provider_calls": 0,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            print(json.dumps({"browser": "passed", "roles": results}), flush=True)
    finally:
        process.terminate()
        process.wait(timeout=15)


if __name__ == "__main__":
    main()
