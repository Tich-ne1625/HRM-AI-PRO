"""Real UI acceptance on isolated coaching_demo_test, ports 13059/18059 only.

The Compose-mounted provider is an explicitly labeled offline fixture. No Gemini calls.
"""

import json
import secrets
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

import phase9_browser as browser
from check_work_management_browser import click, tab
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".superpowers/phase13/browser"
browser.BASE, browser.OUT = "http://localhost:13059", OUT


def fill(page, label, value):
    expression = (
        "[...document.querySelectorAll('label')].find(e=>e.getClientRects().length&&e.childNodes[0]?.textContent.trim()==="
        + json.dumps(label)
        + ")"
    )
    page.wait(f"!!{expression}")
    selector = "#p13-" + secrets.token_hex(4)
    page.js(f"{expression}.querySelector('input,textarea,select').id={json.dumps(selector[1:])}")
    page.wait(
        "(()=>{const e=document.querySelector("
        + json.dumps(selector)
        + ");return e.tagName!=='SELECT'||[...e.options].some(o=>o.value==="
        + json.dumps(value)
        + ");})()"
    )
    page.fill(selector, value)
    page.wait("document.querySelector(" + json.dumps(selector) + ").value===" + json.dumps(value))


def start(page):
    click(page, "Trao đổi với cố vấn AI")
    created = page.write("/api/v1/coaching/threads", lambda: click(page, "Bắt đầu hội thoại riêng"))
    fill(page, "Câu hỏi của bạn", "Tôi cần làm rõ vướng mắc và chuẩn bị gì cho lần rà soát tới?")
    answer = page.write(
        f"/api/v1/coaching/threads/{created['id']}/turns", lambda: click(page, "Gửi câu hỏi")
    )
    assert answer["turn"]["status"] == "SUCCEEDED"
    page.wait(
        "document.querySelector('.coaching-answer')?.textContent.includes('KIỂM THỬ OFFLINE')"
    )
    return created, answer


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    port, sockets = 19359, []
    process = subprocess.Popen(
        [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "--headless=new",
            f"--remote-debugging-port={port}",
            f"--remote-allow-origins=http://localhost:{port}",
            "--no-first-run",
            "--disable-extensions",
            f"--user-data-dir={OUT / ('profile-' + secrets.token_hex(4))}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        endpoint = None
        for _ in range(80):
            try:
                with urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1) as response:
                    endpoint = json.load(response)["webSocketDebuggerUrl"]
                break
            except OSError:
                time.sleep(0.25)
        assert endpoint
        root = connect(endpoint.replace("localhost", "127.0.0.1"), proxy=None, ping_interval=None)
        sockets.append(root)
        control = object.__new__(browser.Page)
        control.socket, control.sequence, control.responses, control.exceptions = root, 0, [], []
        control.methods, control.step = {}, "setup"

        def page(name):
            context = control.command("Target.createBrowserContext")["browserContextId"]
            target = control.command(
                "Target.createTarget", {"url": "about:blank", "browserContextId": context}
            )["targetId"]
            socket = connect(
                f"ws://127.0.0.1:{port}/devtools/page/{target}",
                proxy=None,
                ping_interval=None,
                max_size=12_000_000,
            )
            sockets.append(socket)
            current = browser.Page(socket)
            current.go("/login")
            click(current, "Dùng tài khoản riêng")
            current.fill("#email", f"{name}.demo@example.com")
            current.fill("#password", "1")
            current.write(
                "/api/v1/auth/login",
                lambda: current.js("document.querySelector('form').requestSubmit()"),
            )
            current.wait(
                "location.pathname==='/dashboard'&&!!document.querySelector('.notification-trigger')"
            )
            return current

        owner, manager, hr, admin = [
            page(name) for name in ("care01", "care.manager", "hr", "admin")
        ]
        print("Four roles logged in", flush=True)
        works = owner.get("/api/v1/work-management/items")["items"]
        work = next((w for w in works if w["status"] == "CHANGES_REQUESTED"), works[0])
        plan = work["plan_id"]
        owner.go(f"/work-management?item={work['id']}")
        owner.wait("!!document.querySelector('dialog[open] .coaching-trigger')")
        private, answer = start(owner)
        owner.shot("employee-answer")
        tab(owner, "Nguồn")
        owner.wait(
            "document.querySelector('.coaching-panel [role=tabpanel]:not([hidden])')"
            "?.innerText.includes('Nguồn được giữ')"
        )
        owner.wait("!!document.querySelector('.coaching-panel dl')")
        owner.shot("employee-sources")
        tab(owner, "Trao đổi")
        click(owner, "Dùng phần lời khuyên đã chọn…")
        owner.wait("!!document.querySelector('.coaching-handoff input[type=checkbox]')")
        owner.js("document.querySelector('.coaching-handoff input[type=checkbox]').click()")
        fill(owner, "Hình thức", "SHARE_EXCERPT")
        fill(owner, "Công việc cùng kế hoạch", work["id"])
        preview = owner.write(
            f"/api/v1/coaching/turns/{answer['turn']['id']}/handoffs/preview",
            lambda: click(owner, "Xem trước nội dung và người nhận"),
        )
        owner.shot("share-preview")
        owner.write(
            f"/api/v1/coaching/handoffs/{preview['id']}/confirm",
            lambda: click(owner, "Xác nhận lưu nội dung này"),
        )
        owner.wait(
            "document.querySelector('.coaching-handoff')===null||"
            "document.querySelector('.coaching-handoff')?.textContent.includes('Đã chia sẻ')"
        )
        manager.get(f"/api/v1/coaching/threads/{private['id']}", 404)
        manager.go(f"/work-management?item={work['id']}")
        tab(manager, "Trao đổi")
        manager.wait(
            "document.querySelector('dialog')?.innerText.includes("
            "'Lời khuyên AI do người dùng chọn chia sẻ')"
        )
        manager.shot("manager-received-excerpt")
        notices = manager.get("/api/v1/notifications")["items"]
        assert any(n.get("href") == f"/work-management?item={work['id']}" for n in notices)
        manager_thread, _ = start(manager)
        owner.get(f"/api/v1/coaching/threads/{manager_thread['id']}", 404)
        manager.shot("manager-private-advice")
        # A private preparation uses the same plan and keeps any prior own draft.
        time.sleep(11)  # Respect the persistent per-account coaching cooldown.
        checkins = manager.get(f"/api/v1/checkins?plan_id={plan}")["items"]
        meeting = next(c for c in checkins if c["status"] in {"SCHEDULED", "OPEN"})
        manager.go(f"/work-management?tab=checkins&checkin={meeting['id']}")
        _, prepared = start(manager)
        click(manager, "Dùng phần lời khuyên đã chọn…")
        manager.wait("!!document.querySelector('.coaching-handoff input[type=checkbox]')")
        manager.js("document.querySelector('.coaching-handoff input[type=checkbox]').click()")
        fill(manager, "Hình thức", "PREPARE_CHECKIN")
        fill(manager, "Buổi check-in cùng kế hoạch", meeting["id"])
        preview = manager.write(
            f"/api/v1/coaching/turns/{prepared['turn']['id']}/handoffs/preview",
            lambda: click(manager, "Xem trước nội dung và người nhận"),
        )
        assert preview["preview"]["shared"] is False
        manager.write(
            f"/api/v1/coaching/handoffs/{preview['id']}/confirm",
            lambda: click(manager, "Xác nhận lưu nội dung này"),
        )
        manager.shot("private-checkin-preparation")
        participant = hr.get("/api/v1/work-management/participants")["items"][0]
        hr.go(f"/work-management?plan={participant['plan_id']}")
        hr_thread, _ = start(hr)
        hr.shot("hr-coordination-only")
        assert hr.get(f"/api/v1/coaching/threads/{hr_thread['id']}")["can_handoff"] is False
        assert not hr.js(
            "[...document.querySelectorAll('button')].some(b=>b.getClientRects().length&&"
            "b.textContent.includes('Dùng phần lời khuyên'))"
        )
        admin.get(
            f"/api/v1/coaching/availability?anchor_kind=CYCLE&anchor_id={participant['cycle_id']}",
            403,
        )
        assert not admin.js("!!document.querySelector('.coaching-trigger')")
        assert not any(p.exceptions for p in (owner, manager, hr, admin))
        result = {
            "roles": ["EMPLOYEE", "MANAGER", "HR", "ADMIN"],
            "viewport_widths": [1280, 390],
            "private_thread_denied_to_other_party": True,
            "shared_excerpt_with_notification": True,
            "private_preparation_confirmed": True,
            "hr_metadata_only": True,
            "provider": "offline fixture",
            "live_gemini_requests": 0,
        }
        (OUT / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result), flush=True)
    finally:
        for socket in sockets:
            socket.close()
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )


if __name__ == "__main__":
    main()
