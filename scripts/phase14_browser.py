"""Real browser form acceptance on ONLY localhost:13069, with fictional accounts.

Requires Edge and websockets. Business writes use forms; only the external test
clock is advanced through its guarded controller. No cookies/passwords in artifacts.
"""

import json
import secrets
import subprocess
import time
from pathlib import Path
from urllib.request import Request, urlopen

import phase9_browser as browser
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".superpowers/phase14/browser"
BASE = "http://localhost:13069"
browser.BASE, browser.OUT = BASE, OUT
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


def link(page, text):
    expression = (
        "[...document.querySelectorAll('a')].find(e=>e.textContent.trim()==="
        + json.dumps(text)
        + ")"
    )
    page.wait(f"!!{expression}")
    page.js(expression + ".click()")


def open_result(page, role, cycle_id):
    page.switch(role, f"/review-cycles/{cycle_id}")
    link(page, "Xem kết quả & giải trình" if role == "hr" else "Kết quả & giải trình")
    page.wait("!!document.querySelector('dialog[open] .settlement-report h1')")
    assert page.js("document.querySelectorAll('dialog[open]').length") == 1


def shot(page, name):
    page.shot(name)
    for width in (1280, 390):
        page.command(
            "Emulation.setDeviceMetricsOverride",
            {"width": width, "height": 1000, "deviceScaleFactor": 1, "mobile": False},
        )
        page.js("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        assert page.js(
            "!document.querySelector('dialog[open]') || "
            "document.querySelector('dialog[open]').scrollWidth<="
            "document.querySelector('dialog[open]').clientWidth+1"
        ), (name, width)
    page.command(
        "Emulation.setDeviceMetricsOverride",
        {"width": 1280, "height": 1000, "deviceScaleFactor": 1, "mobile": False},
    )


try:
    active_port = profile / "DevToolsActivePort"
    for _ in range(100):
        if active_port.exists():
            break
        if process.poll() is not None:
            raise RuntimeError("The isolated headless browser did not start")
        time.sleep(0.2)
    port = int(active_port.read_text().splitlines()[0])
    with urlopen(f"http://127.0.0.1:{port}/json", timeout=5) as response:
        target = next(item for item in json.load(response) if item["type"] == "page")
    with connect(target["webSocketDebuggerUrl"], max_size=8 * 1024 * 1024) as socket:
        page = browser.Page(socket)
        for role, email in (
            ("manager", "care.manager.demo@example.com"),
            ("employee", "care01.demo@example.com"),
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
        page.switch("hr", "/review-cycles")
        cycles = page.get("/api/v1/review-cycles?status=ACTIVE")["items"]
        cycle = next(c for c in cycles if "PHASE 14" in c["name"])
        cycle_id = cycle["id"]
        queue = page.get(f"/api/v1/settlements/cycles/{cycle_id}/queue")
        participant = queue["items"][0]
        endpoint = f"/api/v1/settlements/participants/{participant['participant_id']}"

        open_result(page, "manager", cycle_id)
        initial = page.get(endpoint)
        assert initial["preview"]["result"] is not None, (
            "The demo needs verified measurements and complete mandatory feedback"
        )
        page.fill(
            "#settlement-reason",
            "[DỮ LIỆU HƯ CẤU] Đối chiếu số xác minh, công việc và hỗ trợ còn mở. "
            "Nguồn chờ được ghi rõ; đề nghị chuyển tiếp các việc chưa xong, "
            "không đánh dấu hoàn thành giả.",
        )
        page.click("Xem trước công bố")
        page.wait("!!document.querySelector('.settlement-report .confirmation')")
        page.js("document.querySelector('.settlement-report .confirmation').scrollIntoView()")
        shot(page, "manager-publication-preview")
        published = page.write(
            endpoint + "/publish", lambda: page.click("Xác nhận công bố")
        )
        page.wait(
            "document.querySelector('.settlement-report').innerText.includes('Bản công bố 1')"
        )
        assert published["publication"]["result"] == initial["preview"]["result"]
        assert published["publication"]["content_hash"] == initial["preview"]["hash"]
        page.click("Căn cứ")
        page.js(
            "document.querySelector('.settlement-report details > summary').click()"
        )
        page.wait("!!document.querySelector('.settlement-report details details > summary')")
        page.js("document.querySelector('.settlement-report details details > summary').click()")
        page.wait(
            "document.querySelector('.settlement-report').innerText.includes('Bản số đo được ghim')"
        )
        shot(page, "manager-frozen-sources")

        open_result(page, "employee", cycle_id)
        acknowledged = page.write(
            endpoint + "/discuss", lambda: page.click("Đã đọc kết quả")
        )
        assert acknowledged["acknowledged"] and not acknowledged["has_dissent"]
        page.click("Giải trình & lịch sử")
        page.fill(
            ".settlement-report textarea",
            "[DỮ LIỆU HƯ CẤU] Tôi muốn ghi nhận việc còn chờ hỗ trợ; "
            "đã đọc không có nghĩa đồng ý toàn bộ kết quả.",
        )
        question = page.write(
            endpoint + "/discuss", lambda: page.click("Ghi ý kiến khác")
        )
        assert question["pending_questions"] == 1 and question["has_dissent"]
        shot(page, "employee-explanation")

        open_result(page, "manager", cycle_id)
        page.click("Giải trình & lịch sử")
        page.fill(
            ".settlement-report textarea",
            "[DỮ LIỆU HƯ CẤU] Đã ghi nhận vướng mắc và hành động hỗ trợ. "
            "Điểm chỉ dùng nguồn xác minh; phần chưa thống nhất được giữ trong hồ sơ.",
        )
        reply = page.write(
            endpoint + "/discuss", lambda: page.click("Gửi trả lời cho ý kiến này")
        )
        assert reply["pending_questions"] == 0 and reply["has_dissent"]
        shot(page, "manager-reply")

        open_result(page, "hr", cycle_id)
        hr_view = page.get(endpoint)
        assert (
            hr_view["preview"] is None
            and "progress" not in hr_view["publication"]["evidence"]
        )
        assert "items" not in hr_view["publication"]["result"]
        assert not page.js(
            "[...document.querySelectorAll('.settlement-report button')]"
            ".some(e=>e.textContent==='Kiểm tra để chốt hồ sơ')"
        )
        page.click("Căn cứ")
        shot(page, "hr-coordination-scope")
        request = Request(
            "http://localhost:18069/__phase14_test__/clock",
            data=json.dumps({"phase": "AFTER_RESPONSE"}).encode(),
            headers={
                "Content-Type": "application/json",
                "X-Test-Control": "phase14-isolated-control",
            },
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            clock = json.load(response)
        assert "MÔ PHỎNG" in clock["label"]
        page.click("Kết quả")
        page.click("Kiểm tra trạng thái mới")
        page.wait("!!document.querySelector('#settlement-reason')")
        page.fill(
            "#settlement-reason",
            "[DỮ LIỆU HƯ CẤU] Đã kiểm tra nguồn chốt, thời hạn và trả lời. "
            "Ghi nhận ý kiến khác của nhân viên, không chuyển thành đồng ý.",
        )
        page.click("Kiểm tra để chốt hồ sơ")
        finalized = page.write(
            endpoint + "/finalize", lambda: page.click("Xác nhận chốt")
        )
        assert finalized["status"] == "FINALIZED" and finalized["has_dissent"]
        page.wait(
            "document.querySelector('.settlement-report').innerText.includes('HR đã chốt')"
        )
        shot(page, "hr-finalized-with-dissent")
        page.js("document.querySelector('dialog[open] .dialog-close').click()")
        page.wait("!document.querySelector('dialog[open]')")
        page.click("Kiểm tra và đóng kỳ")
        closed = page.write(
            f"/api/v1/settlements/cycles/{cycle_id}/close",
            lambda: page.click("Xác nhận đóng kỳ"),
        )
        assert closed["status"] == "CLOSED" and closed["scored"] == 1
        shot(page, "hr-closed-cycle")

        page.switch("admin", "/dashboard")
        page.get(endpoint, status=404)
        assert not page.js(
            "[...document.querySelectorAll('a')].some(e=>e.textContent==='Chu kỳ đánh giá')"
        )
        shot(page, "admin-no-business-access")
        assert not page.exceptions, page.exceptions
        report = {
            "roles": ["EMPLOYEE", "MANAGER", "HR", "ADMIN"],
            "viewports": [1280, 390],
            "final_score": published["publication"]["result"]["final_score"],
            "confirmed_writes": page.writes,
            "runtime_exceptions": page.exceptions,
            "test_clock_only": True,
            "live_provider_requests": 0,
        }
        (OUT / "result.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    "passed": True,
                    "writes": len(page.writes),
                    "screenshots": len(list(OUT.glob("*.png"))),
                }
            ),
            flush=True,
        )
finally:
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)
