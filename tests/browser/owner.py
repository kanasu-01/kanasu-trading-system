"""Run from the repository root after building frontend, with Playwright installed.

Only localhost, an ephemeral TLS key and a disposable Chromium profile are used.
No debug route, clock override or fixture is installed in the application.
"""

import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend/dist"


def run(tmp):
    os.chdir(tmp)
    os.environ.update(
        PYTHON_DOTENV_DISABLED="1",
        KANASU_SECURITY_DIR=str(tmp / "private"),
        KANASU_LOG_DIR=str(tmp / "diagnostics"),
        HISTORICAL_SOURCE_POLICY="LOCAL_ONLY",
        RESEARCH_DATABASE_PATH="research.db",
        HISTORICAL_DATABASE_PATH="history.db",
        RESEARCH_ARTIFACT_ROOT="artifacts",
    )
    for key in list(os.environ):
        if key.startswith(("ANGELONE_", "KANASU_BACKUP_")) or key == "KANASU_BREACH_FILE":
            del os.environ[key]
    from api.main import app
    from api import backtest_application as backtests
    from tests.api.test_saved_backtest import LocalFixture

    began, release = threading.Event(), threading.Event()
    original = backtests.execute_backtest_candles

    def controlled(**kwargs):
        began.set()
        assert release.wait(30)
        return original(**kwargs)

    backtests.create_historical_source = lambda _: LocalFixture()
    backtests.execute_backtest_candles = controlled
    from core.security.store import ABSOLUTE, security_store

    assets = StaticFiles(directory=DIST)

    async def server(scope, receive, send):
        if scope["type"] == "http" and not scope["path"].startswith("/api"):
            if scope["path"].startswith("/assets/"):
                return await assets(scope, receive, send)
            if scope["path"] in (
                "/",
                "/account",
                "/paper",
                "/portfolio",
                "/backtest",
                "/replay",
            ):
                return await FileResponse(
                    DIST / "index.html",
                    headers={
                        "Cache-Control": "no-store",
                        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
                    },
                )(scope, receive, send)
        await app(scope, receive, send)

    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-keyout",
            "key.pem",
            "-out",
            "crt.pem",
            "-subj",
            "/CN=localhost",
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"https://127.0.0.1:{port}"
    os.environ["KANASU_ORIGIN"] = url

    def start():
        instance = uvicorn.Server(
            uvicorn.Config(
                server,
                host="127.0.0.1",
                port=port,
                ssl_certfile="crt.pem",
                ssl_keyfile="key.pem",
                timeout_graceful_shutdown=3,
                timeout_keep_alive=1,
                access_log=False,
                log_level="error",
            )
        )
        thread = threading.Thread(target=instance.run, daemon=True)
        thread.start()
        for _ in range(150):
            if instance.started:
                return instance, thread
            time.sleep(0.05)
        raise RuntimeError("Could not start test service")

    def stop():
        instance.should_exit = True
        thread.join(10)
        assert not thread.is_alive()

    store = security_store()
    password = secrets.token_urlsafe(32)
    store.administer("create", "owner", password, password)
    instance, thread = start()
    try:
        with sync_playwright() as pw:
            for width, height, mobile in [(1366, 900, False), (390, 844, True)]:
                initial = "238000" if mobile else "100000"
                saved = "267000" if mobile else "238000"

                def launch(width=width, height=height, mobile=mobile):
                    return pw.chromium.launch_persistent_context(
                        str(tmp / str(width)),
                        executable_path=shutil.which("chromium"),
                        viewport={"width": width, "height": height},
                        is_mobile=mobile,
                        has_touch=mobile,
                        ignore_https_errors=True,
                        headless=True,
                    )

                def login(page, password):
                    dialog = page.get_by_role("dialog")
                    expect(dialog).to_be_visible()
                    dialog.get_by_label("Username").fill("owner")
                    entry = dialog.get_by_label("Password", exact=True)
                    expect(entry).to_have_attribute("type", "password")
                    entry.fill(password)
                    dialog.get_by_label("Show password").click()
                    expect(entry).to_have_attribute("type", "text")
                    dialog.get_by_label("Hide password").click()
                    entry.press("Enter")
                    expect(dialog).to_have_count(0)

                context = launch()
                page = context.new_page()
                errors = []
                page.on(
                    "pageerror",
                    lambda exc, errors=errors: errors.append(type(exc).__name__),
                )
                executions = []
                page.on(
                    "request",
                    lambda req, executions=executions: (
                        executions.append(req.method)
                        if req.url.endswith(("/run", "/start", "/stop"))
                        else None
                    ),
                )
                page.goto(url + "/account")
                expect(page.get_by_role("dialog")).to_be_visible()
                if os.getenv("SCREEN_DIR"):
                    page.screenshot(
                        path=str(Path(os.environ["SCREEN_DIR"]) / f"login-{width}.png")
                    )
                expect(page.get_by_text("Account overview")).to_have_count(0)
                page.get_by_text("Cancel", exact=True).click()
                expect(page).to_have_url(url + "/")
                page.get_by_label("Theme").select_option("dark")
                page.goto(url + "/backtest")
                login(page, password)
                report = context.request.get(url + "/api/system/backup")
                assert report.status == 200 and report.json()["available"] is False
                assert report.headers["cache-control"] == "private, no-store"
                page.get_by_role("link", name="Service status", exact=False).click()
                expect(page.get_by_role("heading", name="Backup")).to_be_visible()
                expect(page.get_by_text("Independent storage unconfigured")).to_be_visible()
                page.goto(url + "/backtest")
                capital = page.get_by_label("Initial Capital")
                expect(capital).to_have_value(initial)
                assert page.evaluate("document.querySelector('nav').scrollWidth <= document.querySelector('nav').clientWidth")
                capital.fill(saved)
                page.get_by_text("Log out", exact=True).click()
                page.get_by_text("Stay", exact=True).click()
                expect(capital).to_have_value(saved)
                page.get_by_text("Log out", exact=True).click()
                page.get_by_text("Save and log out", exact=True).click()
                expect(page).to_have_url(url + "/")
                expect(
                    page.get_by_role("alert")
                ).to_have_count(0)
                expect(page.get_by_label("Theme")).to_have_value("dark")
                page.goto(url + "/backtest")
                login(page, password)
                expect(capital).to_have_value(saved)
                assert not executions
                assert not errors, errors
                began.clear()
                release.clear()
                page.get_by_label("Backtest start").fill("2026-01-05T09:15")
                page.get_by_label("Backtest end").fill("2026-01-05T10:30")
                page.get_by_role("button", name="Run Backtest").click()
                try:
                    assert began.wait(10)
                    expect(page.get_by_role("button", name="Cancel Backtest")).to_be_visible()
                    context.close()
                finally:
                    release.set()
                context = launch()
                page = context.new_page()
                page.goto(url + "/backtest")
                section = page.get_by_role("region", name="Research activities")
                expect(section.get_by_role("article").first).to_contain_text("completed", timeout=12000)
                section.get_by_role("button", name="Open result").first.click()
                expect(page.get_by_text("Replay this Backtest")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                began.clear()
                release.clear()
                page.get_by_label("Backtest start").fill("2026-01-05T09:15")
                page.get_by_label("Backtest end").fill("2026-01-05T10:30")
                page.get_by_role("button", name="Run Backtest").click()
                try:
                    assert began.wait(10)
                    section.get_by_role("button", name="Cancel Backtest").click()
                    expect(section.get_by_role("article").first).to_contain_text("stopping")
                finally:
                    release.set()
                section.get_by_role("button", name="Retry Backtest").first.click(timeout=12000)
                expect(section.get_by_role("article").first).to_contain_text("completed", timeout=12000)
                section.get_by_role("button", name="View attempts").first.click()
                expect(section.get_by_role("listitem").first).to_contain_text("cancelled")
                assert all(
                    password not in x
                    for x in [
                        page.url,
                        page.evaluate(
                            "JSON.stringify([localStorage,sessionStorage,document.cookie])"
                        ),
                    ]
                )
                assert not page.evaluate("document.cookie")
                assert (
                    context.request.get(url + "/api/backtest/config").headers[
                        "cache-control"
                    ]
                    == "private, no-store"
                )
                assert (
                    context.request.get(url + "/replay/private.json").status == 401
                    or context.request.get(url + "/replay/private.json").status == 404
                )
                context.close()
                stop()
                instance, thread = start()
                context = launch()
                page = context.new_page()
                page.goto(url + "/account")
                expect(page.get_by_text("Account overview")).to_be_visible()
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                if os.getenv("SCREEN_DIR"):
                    page.screenshot(
                        path=str(
                            Path(os.environ["SCREEN_DIR"]) / f"account-{width}.png"
                        )
                    )
                peer = context.new_page()
                peer.goto(url + "/portfolio")
                expect(peer.get_by_text("Portfolio Dashboard")).to_be_visible()
                page.get_by_role("banner").get_by_text("Log out").click()
                page.get_by_text("Confirm logout").click()
                expect(peer.get_by_text("Portfolio Dashboard")).to_have_count(0)
                expect(peer).to_have_url(url + "/")
                expect(page).to_have_url(url + "/")
                expect(
                    page.get_by_role("alert")
                ).to_have_count(0)
                page.go_back()
                expect(page.get_by_text("Account overview")).to_have_count(0)
                page.goto(url + "/backtest")
                login(page, password)
                capital = page.get_by_label("Initial Capital")
                expect(capital).to_have_value(saved)
                capital.fill("455000")
                with store.transaction() as (db, now):
                    db.execute("UPDATE sessions SET created=?", (now - ABSOLUTE + 3,))
                page.evaluate("window.dispatchEvent(new Event('focus'))")
                expect(
                    page.get_by_text("Your session expires", exact=False)
                ).to_be_visible()
                expect(page.get_by_role("dialog")).to_be_visible(timeout=6500)
                expect(capital).to_have_count(0)
                login(page, password)
                expect(capital).to_have_value("455000")
                page.get_by_text("Log out", exact=True).click()
                page.get_by_text("Discard and log out", exact=True).click()
                expect(page).to_have_url(url + "/")
                expect(
                    page.get_by_role("alert")
                ).to_have_count(0)
                page.goto(url + "/account")
                login(page, password)
                page.get_by_label("Current password", exact=True).fill(password)
                replacement = secrets.token_urlsafe()
                page.get_by_label("New password", exact=True).fill(replacement)
                page.get_by_label("Confirm new password", exact=True).fill(replacement)
                page.get_by_text("Change password", exact=True).click()
                password = replacement
                login(page, password)
                expect(page.get_by_text("Account overview")).to_be_visible()
                page.route("**/api/auth/logout", lambda route: route.abort())
                page.get_by_role("banner").get_by_text("Log out").click()
                page.get_by_text("Confirm logout").click()
                expect(
                    page.get_by_text("Logout unconfirmed.", exact=False)
                ).to_be_visible()
                page.reload()
                expect(
                    page.get_by_text("Logout unconfirmed.", exact=False)
                ).to_be_visible()
                expect(page.get_by_text("Account overview")).to_have_count(0)
                page.unroute("**/api/auth/logout")
                page.get_by_text("Retry logout").click()
                expect(
                    page.get_by_role("alert")
                ).to_have_count(0)
                # A different browser profile cannot escape the fifth failure.
                def independent_browser(width=width):
                    return pw.chromium.launch_persistent_context(
                        str(tmp / f"independent-{width}"),
                        executable_path=shutil.which("chromium"),
                        headless=True,
                        ignore_https_errors=True,
                    )

                second = independent_browser()
                other = second.new_page()
                other.goto(url + "/portfolio")
                login(other, password)
                expect(other.get_by_text("Portfolio Dashboard")).to_be_visible()
                for count in range(1, 6):
                    r = context.request.post(
                        url + "/api/auth/login",
                        headers={"Origin": url, "X-Kanasu": "1"},
                        data={
                            "username": "unknown",
                            "password": secrets.token_urlsafe(),
                        },
                    )
                    assert r.status == (401 if count < 5 else 429)
                # Release both clients' TLS connections before stopping the server.
                # The same independent profile must retain its session across restart.
                second.close()
                context.close()
                stop()
                instance, thread = start()
                second = independent_browser()
                other = second.new_page()
                other.goto(url + "/portfolio")
                expect(other.get_by_text("Portfolio Dashboard")).to_be_visible()
                other.get_by_text("Log out", exact=True).click()
                other.get_by_text("Confirm logout").click()
                expect(other).to_have_url(url + "/")
                expect(
                    other.get_by_role("alert")
                ).to_have_count(0)
                other.goto(url + "/account")
                dialog = other.get_by_role("dialog")
                dialog.get_by_label("Username").fill("owner")
                dialog.get_by_label("Password", exact=True).fill(password)
                dialog.get_by_label("Password", exact=True).press("Enter")
                expect(dialog.get_by_role("status")).to_contain_text("Login restricted")
                store.administer("recover", password=password, confirmation=password)
                second.close()
                print(f"Passed Chromium {width}x{height}, touch={mobile}", flush=True)
    finally:
        stop()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        run(Path(directory))
