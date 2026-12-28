"""Run from the repository root after building frontend, with Playwright installed.

Only localhost, an ephemeral TLS key and a disposable Chromium profile are used.
No debug route, clock override or fixture is installed in the application.
"""

import json
import os
import re
from datetime import timedelta
import secrets
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from uuid import uuid4

import uvicorn
from playwright.sync_api import expect, sync_playwright
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles

# A loaded PC can take longer than the 5-second default to redraw.
expect.set_options(timeout=15_000)

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend/dist"


def choose_theme(page, name):
    banner = page.get_by_role("banner")
    banner.locator("button[aria-label^='Theme:']").click()
    banner.get_by_role("group", name="Theme").get_by_role("button", name=name, exact=True).click()


def expect_theme(page, name):
    expect(page.get_by_role("banner").get_by_role("button", name=f"Theme: {name}", exact=True)).to_be_visible()


SECTIONS = (
    "Start Backtest", "Track Progress", "Past Results", "Overview", "Price Chart",
    "Equity & Drawdown", "Trades", "Orders", "Data & Assumptions", "Details", "More Tools",
)


def screen_checks(page, url, result_url):
    """M9.8.13 9.19: keyboard, both themes and no sideways scrolling, at this width."""

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator("#workspace").evaluate("el => el.scrollWidth <= el.clientWidth")

    page.goto(result_url)
    expect(page.locator(".result-line")).to_be_visible()
    page.wait_for_load_state("networkidle")
    button = page.locator(".section-button")
    menu = page.get_by_role("navigation", name="Backtest sections")
    for theme in ("Light", "Dark"):
        choose_theme(page, theme)
        for name in SECTIONS:
            button.press("Enter")
            expect(menu.get_by_role("button")).to_have_count(len(SECTIONS))
            menu.get_by_role("button", name=name, exact=True).press("Enter")
            expect(page.locator(".backtest-screen h1")).to_have_text(name)
            expect(page.get_by_text("Opening saved Backtest", exact=False)).to_have_count(0)
            fits()
    button.press("Enter")
    page.keyboard.press("Escape")
    expect(menu).to_have_count(0)
    # 9.3: the heading hides on the way down and returns on the way up.
    size = page.viewport_size
    page.set_viewport_size({"width": size["width"], "height": 420})
    page.goto(result_url)
    expect(page.get_by_text("Opening saved Backtest", exact=False)).to_have_count(0)
    expect(page.locator(".result-line")).to_be_visible()
    heading, workspace = page.locator(".topbar"), page.locator("#workspace")
    workspace.hover()
    for _ in range(12):
        page.mouse.wheel(0, 120)
        page.wait_for_timeout(100)
    assert workspace.evaluate("el => el.scrollTop") > 80
    expect(heading).to_have_class(re.compile(r"\baway\b"))
    for _ in range(16):
        page.mouse.wheel(0, -120)
        page.wait_for_timeout(100)
    expect(heading).not_to_have_class(re.compile(r"\baway\b"))
    assert workspace.evaluate("el => el.scrollTop") == 0
    page.set_viewport_size(size)
    # 9.5: every page carries the header symbols.
    for path in ("/", "/market", "/strategies", "/backtest", "/replay", "/wfa", "/paper",
                 "/portfolio", "/settings", "/account", "/control-panel"):
        page.goto(url + path)
        # A page still loading replaces the heading, which would close its menus.
        page.wait_for_load_state("networkidle")
        banner = page.get_by_role("banner")
        expect(banner.locator("a[href='/settings']")).to_be_visible()
        expect(banner.get_by_role("link", name="Account", exact=True)).to_be_visible()
        expect(banner.get_by_role("button", name="Log out", exact=True)).to_be_visible()
        theme_button = banner.locator("button[aria-label^='Theme:']")
        theme_button.press("Enter")
        expect(banner.get_by_role("group", name="Theme").get_by_role("button")).to_have_count(3)
        page.keyboard.press("Escape")
        expect(banner.get_by_role("group", name="Theme")).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def strategy_journey(page, url, width):
    # Start with a legacy draft to exercise the existing revision and Study workflows.
    strategy = str(uuid4())
    draft = page.request.put(
        f"{url}/api/workspace/strategy/{strategy}",
        headers={"Origin": url, "X-Kanasu": "1"},
        data={"version": 0, "request": str(uuid4()), "values": {}},
    )
    assert draft.ok
    page.goto(f"{url}/strategies?edit={strategy}")

    def button(label):
        return page.get_by_role("button", name=label, exact=True)

    def section(n):
        page.get_by_role("navigation", name="Strategy sections").get_by_role(
            "button"
        ).nth(n - 1).click()

    def field(label):
        if label in (
            "Style",
            "Candle interval",
            "Direction",
            "Sizing method",
            "Entry type", "Exit validity", "Execution interval", "Limit confirmation",
            "Basis",
            "Value",
            "Anchor",
        ):
            return page.get_by_role("combobox", name=label, exact=True)
        return page.get_by_label(label, exact=True)

    title = f"Morning {width}"
    field("Strategy name").fill(title)
    field("Style").select_option("Intraday")
    expect(page.locator(".strategies [role=status]")).to_contain_text("Draft saved")
    page.reload()
    expect(field("Strategy name")).to_have_value(title)
    section(2)
    page.get_by_label("Include historical listings").check()
    field("Signal instrument").fill("NSE-EQ-RELIANCE")
    expect(page.get_by_role("option", name="RELIANCE · NSE Equity", exact=False)).to_be_visible()
    field("Signal instrument").press("ArrowDown")
    field("Signal instrument").press("Enter")
    button("Use same instrument").click()
    field("Candle interval").select_option("15m")
    field("Direction").select_option("Long")
    section(3)
    for name, comparison in (("Entry", ">"), ("Exit", "<")):
        rule = page.get_by_role("group", name=name, exact=True)
        rule.get_by_label("Comparison or group").select_option(comparison)
        rule.get_by_role("combobox", name="Value", exact=True).first.select_option(
            "close"
        )
        rule.get_by_role("combobox", name="Value", exact=True).last.select_option(
            "number"
        )
        rule.get_by_label("Number", exact=True).fill("99")
    field("Entry type").select_option("SL")
    field("Entry trigger ₹").fill("101")
    field("Entry limit ₹").fill("102")
    field("Exit validity").select_option("IOC")
    section(4)
    button("Add size").click()
    field("Sizing method").select_option("Quantity")
    field("Amount").fill("1")
    section(5)
    button("Add protection").click()
    field("Basis").first.select_option("Points")
    field("Value").select_option("number")
    field("Number").fill("5")
    section(6)
    button("Add schedule").click()
    button("Add window").click()
    field("Anchor").nth(2).select_option("Before close")
    field("Anchor").nth(3).select_option("Before close")
    for i, minutes in enumerate(("5", "35", "30", "15")):
        field("Minutes").nth(i).fill(minutes)
    button("Validate").click()
    expect(button("Save Strategy")).to_be_enabled(timeout=10000)
    button("Save Strategy").click()
    card = page.get_by_role("article").filter(has_text=title)
    expect(card).to_contain_text("Revision 1")
    card.get_by_text("Compare revisions").click()
    expect(card).to_contain_text("Long entry")
    expect(card).to_contain_text("Buy entry · SL · DAY")
    expect(card).to_contain_text("Sell exit · MKT · IOC")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    card.get_by_text("Open Backtesting with revision 1").click()
    expect(field("Strategy")).to_contain_text(title)
    # The second viewport reopens the same owner's previous activity settings.
    expect(field("Execution interval")).to_have_value("15m" if width == 390 else "1m")
    field("Limit confirmation").select_option("Touch")
    charges = page.get_by_role("combobox", name="Transaction charges",exact=True)
    expect(charges).to_contain_text(f"Charges {width}")
    original = charges.input_value()
    charges.select_option(index=charges.locator("option").count()-1)
    expect(page.get_by_text("Exploratory research only", exact=False)).to_be_visible()
    charges.select_option(original)
    expect(page.locator(".order-settings").first).to_contain_text("sufficient liquidity")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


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
    from api import backtest_application as backtests
    from api.main import app
    from tests.api.test_saved_backtest import LocalFixture, START
    from tests.market_reference import CASH, example
    from tests.research.test_m94d_claimed_research_job_executor import StaticIdentityProvider
    from core.market_data.historical_coverage import TimeRange
    from core.market_data.sqlite_candle_store import SQLiteCandleStore
    from core.research.models.dataset import DatasetAcquisitionStreamIdentity, PriceAdjustmentBasis
    from core.research.models.registered_study import Study
    from core.research.sqlite_research_catalog_store import SQLiteResearchCatalogStore

    backtests.GitSoftwareIdentityProvider = StaticIdentityProvider
    os.environ["KANASU_RESEARCH_BINDINGS"] = str(tmp / "research-bindings.json")
    (tmp / "research-bindings.json").write_text(json.dumps({
        "instruments": [{"instrument_id": CASH, "symbol": "RELIANCE"}],
        "bindings": [{"binding_id": "b", "instrument_id": CASH, "provider": "angelone",
                      "provider_instrument_id": "one"}],
    }))
    SQLiteResearchCatalogStore("research.db").save_study(
        Study("browser-study", START, "Browser research")
    )
    stream = DatasetAcquisitionStreamIdentity(
        instrument_id=CASH, provider="angelone", binding_id="b",
        timeframe="15m", timezone="Asia/Kolkata", price_adjustment_basis=PriceAdjustmentBasis.RAW,
    )
    SQLiteCandleStore("history.db").save_acquisition_stream_retrieval(
        stream.stream_id, LocalFixture().retrieve(None, None),
        [TimeRange(START, START + timedelta(minutes=75))],
    )
    os.environ["KANASU_HISTORY_RIGHTS"] = str(tmp / "rights.json")
    (tmp / "rights.json").write_text(
        '{"angelone":{"until":"2099-01-01T00:00:00Z","instruments":["NSE-EQ-ABC"],'
        '"import":true,"backup":true,"retain":true,"use":true,"export":true}}'
    )
    os.environ["KANASU_MARKET_REFERENCE"] = str(tmp / "fixture.json")
    (tmp / "fixture.json").write_text(example().model_dump_json())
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
                "/market",
                "/control-panel",
                "/strategies",
                "/paper",
                "/portfolio",
                "/backtest",
                "/replay",
                "/wfa",
                "/settings",
                "/settings/system",
                "/settings/system/logs",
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
    studies_url = url + "/backtest?view=studies"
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
                initial = "455000" if mobile else "100000"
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
                    # The login request has a 15-second application timeout.
                    expect(dialog).to_have_count(0, timeout=16000)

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
                        if req.method == "POST" and (req.url.endswith(("/run", "/start", "/stop")) or "/api/activities/" in req.url)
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
                expect(page.get_by_role("dialog")).to_have_count(0)
                # 9.5: signed out, the heading offers Settings, Log in and theme symbols.
                signed_out = page.get_by_role("banner")
                expect(signed_out.locator("a[href='/settings']")).to_be_visible()
                expect(signed_out.get_by_role("button", name="Log in", exact=True)).to_be_visible()
                expect(signed_out.locator("button[aria-label^='Theme:']")).to_be_visible()
                nav = page.locator("#workspaces")
                expect(nav).to_have_attribute("data-mode", "hidden" if mobile else "expanded")
                expect(page.locator("a[href='/portfolio']")).to_have_count(0)
                if mobile:
                    page.get_by_role("button", name="Open menu").tap()
                expect(nav).to_be_visible()
                expect(nav.get_by_role("link")).to_have_count(7)
                nav.get_by_role("button", name="Compact menu").press("Enter")
                expect(nav).to_have_attribute("data-mode", "compact")
                nav.get_by_role("link", name="Walk-Forward Analysis").focus()
                assert nav.locator(":focus-visible").count() == 1
                page.keyboard.press("Escape")
                expect(nav).to_be_hidden()
                page.get_by_role("button", name="Open menu").press("Enter")
                expect(nav).to_have_attribute("data-mode", "expanded")
                def verify_contrast():
                    # Check the live theme colours used for ordinary workspace text.
                    assert page.evaluate("""() => {
                        const css = getComputedStyle(document.documentElement);
                        const luminance = key => {
                            const ctx = document.createElement('canvas').getContext('2d');
                            ctx.fillStyle = css.getPropertyValue('--' + key).trim();
                            const hex = ctx.fillStyle;
                            return hex.slice(1).match(/../g).map(pair => {
                                const c = parseInt(pair, 16) / 255;
                                return c <= .04045 ? c/12.92 : ((c+.055)/1.055)**2.4;
                            }).reduce((sum,c,i)=>sum+c*[.2126,.7152,.0722][i], 0);
                        };
                        return ['base', 'surface'].every(bg => ['muted','ink','accent'].every(fg=>{
                            const a=luminance(fg), b=luminance(bg);
                            return (Math.max(a,b)+.05)/(Math.min(a,b)+.05) >= 4.5;
                        }));
                    }""")

                page.emulate_media(color_scheme="dark")
                expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                verify_contrast()
                page.emulate_media(color_scheme="light")
                expect(page.locator("html")).to_have_attribute("data-theme", "light")
                verify_contrast()
                if mobile:
                    page.get_by_role("button", name="Hide menu", exact=True).tap()
                if os.getenv("SCREEN_DIR"):
                    page.screenshot(path=str(Path(os.environ["SCREEN_DIR"]) / f"home-{width}.png"))
                choose_theme(page, "Dark")
                page.goto(url + "/backtest")
                login(page, password)
                # M9.8.13 9.8 and 9.9: no result opens Start Backtest, else the latest result.
                heading = "Overview" if mobile else "Start Backtest"
                expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible(timeout=20000)
                if mobile:
                    page.locator(".section-button").click()
                    page.get_by_role("navigation", name="Backtest sections").get_by_role(
                        "button", name="Start Backtest", exact=True
                    ).click()
                launch_form = page.get_by_role("group", name="Configuration", exact=True)
                expect(launch_form.get_by_role("combobox", name="Select strategy")).to_be_visible()
                expect(launch_form.get_by_label("From date")).to_be_visible()
                expect(launch_form.get_by_label("To date")).to_be_visible()
                expect(launch_form.get_by_role("button", name="Start Backtest")).to_be_disabled()
                if mobile:
                    page.get_by_role("button", name="Open menu").tap()
                nav.get_by_role("link", name="Control Panel").click()
                expect(page.get_by_role("heading", name="Instrument Master")).to_be_visible()
                expect(page.get_by_role("button", name="Download instrument master data")).to_be_enabled()
                expect(page.get_by_role("button", name="Update instruments list")).to_be_disabled()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.goto(url + "/settings")
                page.get_by_text("New research profile", exact=True).click()
                page.get_by_label("Profile name").fill(f"Charges {width}")
                page.get_by_label("Source or basis").fill("Illustrative costs")
                page.get_by_label("Effective from").fill("2026-01-01")
                page.get_by_label("Rate or amount").fill("10")
                page.get_by_text("Keep schedule and copy to opposite side").click()
                page.get_by_text("Save profile version",exact=True).press("Enter")
                expect(page.get_by_text("Profile version saved.",exact=False)).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                strategy_journey(page,url,width)
                page.goto(url + "/market")
                page.get_by_text("Automatic Collection",exact=True).click()
                page.get_by_label("First collection date").fill("2026-01-05")
                page.get_by_label("Index members by date").select_option("NIFTY 50")
                page.get_by_role("button",name="Preview collection").click()
                expect(page.get_by_text("Collection preview",exact=True)).to_be_visible()
                page.get_by_role("button",name="Save disabled").click()
                expect(page.get_by_text("Collection settings saved.",exact=True)).to_be_visible()
                page.get_by_text("Automatic Collection",exact=True).click()
                page.get_by_text("Live Data · Indian Markets",exact=True).click()
                expect(page.get_by_text("Disconnected · Capacity",exact=False)).to_be_visible()
                page.get_by_text("Live Data · Indian Markets",exact=True).click()
                panel = page.get_by_text("Historical Data · Acquisition · Storage")
                if mobile:
                    panel.tap()
                else:
                    panel.press("Enter")
                page.get_by_label("Search historical listings").fill("NSE-EQ-ABC")
                page.locator(".history-options input").check()
                page.get_by_label("History start").fill("2026-01-05T09:15")
                page.get_by_label("History end").fill("2026-01-05T09:20")
                page.get_by_role("button", name="Check coverage").click()
                expect(page.get_by_text("of 5 observations verified", exact=False)).to_be_visible()
                page.get_by_text("CSV import and export").click()
                page.get_by_label("Authorized CSV files").set_input_files({
                    "name":"sample.csv","mimeType":"text/csv",
                    "buffer":b"timestamp,open,high,low,close,volume\n2026-01-05T09:15:00+05:30,100,101,99,101,1\n2026-01-05T09:17:00+05:30,100,102,98,101,2"
                })
                page.get_by_role("button", name="Preview CSV").click()
                page.get_by_role("button", name="Confirm import").click()
                expect(page.get_by_text("2 of 5 observations verified", exact=False)).to_be_visible()
                expect(page.get_by_text("Import result",exact=False)).to_be_visible()
                panel.click()
                chart_toggle = page.get_by_text("Instrument chart and indicators",exact=True)
                chart_toggle.click()
                view = page.get_by_role("region", name="Market price chart")
                if mobile:
                    expect(view.get_by_text("NSE · ABC · NSE-EQ-ABC",exact=True)).to_be_visible()
                else:
                    view.get_by_label("Find an instrument").fill("NSE-EQ-ABC")
                    view.get_by_role("button",name="Chart ABC",exact=True).click()
                expect(view.get_by_text("Numerical observations · 2", exact=True)).to_be_visible()
                # A missing minute splits the price series. Replacing the
                # view must detach gap markers before disposing its chart.
                expect(view.get_by_text("Incomplete coverage",exact=False).first).to_be_visible()
                for kind in ["Line","Area","Bar","Candlestick"]:
                    view.get_by_label("Chart type").select_option(kind)
                    expect(view.locator("canvas").first).to_be_visible()
                view.get_by_text("Indicators · 0 added",exact=True).click()
                view.get_by_role("button",name="Add EMA",exact=True).click()
                view.get_by_label("Periods",exact=True).fill("0")
                expect(view.get_by_role("alert")).to_contain_text("whole periods")
                view.get_by_label("Periods",exact=True).fill("1")
                view.get_by_role("button",name="Apply settings").click()
                expect(view.get_by_text("EMA 1 · EMA 101",exact=False).first).to_be_visible()
                view.get_by_label("Volume",exact=True).check()
                view.get_by_text("Indicator templates and chart defaults",exact=True).click()
                view.get_by_label("Template name").fill("Review "+str(width))
                view.get_by_role("button",name="Save indicator template").click()
                view.get_by_role("button",name="Remove EMA 1").click()
                view.get_by_role("button",name="Apply template").last.click()
                expect(view.get_by_text("Indicators · 1 added",exact=True)).to_be_visible()
                view.get_by_role("button",name="Expand chart").click()
                expect(view.get_by_role("button",name="Return to workspace")).to_be_visible()
                view.get_by_role("button",name="Return to workspace").click()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                view.get_by_role("button",name="Remove EMA 1").click()
                expect(view.get_by_text("Saving preferences…",exact=True)).to_have_count(0)
                chart_toggle.click()
                panel.click()
                page.get_by_label("Search historical listings").fill("NSE-EQ-ABC")
                page.locator(".history-options input").check()
                page.get_by_label("History start").fill("2026-01-05T09:15")
                page.get_by_label("History end").fill("2026-01-05T09:20")
                page.get_by_label("Select NSE-EQ-ABC 1m angelone raw for deletion review").check()
                page.get_by_text("Delete original history",exact=False).click()
                page.get_by_role("button",name="Review permanent deletion").click()
                confirm=page.get_by_role("button",name="Permanently delete reviewed history")
                expect(confirm).to_be_disabled()
                page.get_by_label("I have reviewed all listed revisions",exact=False).check()
                if mobile:
                    confirm.tap()
                else:
                    confirm.press("Enter")
                expect(page.get_by_text("Selected original history removed.",exact=False)).to_be_visible()
                page.get_by_role("button",name="Check coverage").click()
                expect(page.get_by_text("0 of 5 observations verified",exact=False)).to_be_visible()
                panel.click()
                assert not executions
                search = page.get_by_label("Find an instrument")
                search.fill("relIAnCe")
                page.get_by_label("Include historical listings").check()
                matches = page.locator(".market .suggestions > li")
                expect(matches).to_have_count(2)
                page.get_by_text("Exchange and contract filters").click()
                page.get_by_role("combobox",name="exchange",exact=True).select_option("NSE")
                expect(matches).to_have_count(1)
                page.get_by_role("button", name="New group").press("Enter")
                add = page.get_by_role("button",name="Add member")
                if mobile:
                    add.tap()
                else:
                    add.press("Enter")
                search.fill("missing")
                expect(matches).to_have_count(0)
                page.get_by_label("Group name").fill(f"Cash {width}")
                page.get_by_role("button",name="Save group").click()
                expect(page.get_by_text("Saved revision 1.")).to_be_visible()
                page.set_viewport_size({"width":820,"height":800})
                page.route("**/api/market?*",lambda route: route.abort())
                page.get_by_role("button",name="Refresh saved revisions").click()
                retry_market=page.locator(".market").get_by_role("button",name="Retry",exact=True)
                expect(retry_market).to_be_visible()
                page.unroute("**/api/market?*")
                retry_market.click()
                search.fill("reliance")
                expect(matches).to_have_count(1)
                expect(page.get_by_label("Group name")).to_have_value(f"Cash {width}")
                page.set_viewport_size({"width":width,"height":height})
                page.get_by_role("button",name="New selection").click()
                page.get_by_label("Selection name").fill(f"Historical cash {width}")
                page.get_by_role("button",name="Use as signal").first.click()
                page.get_by_role("button",name="Use for execution").first.click()
                page.get_by_label("Selection time").fill("2026-01-05T09:15")
                page.get_by_label("Until · IST").fill("2026-01-05T10:30")
                page.get_by_label("strategy interval").select_option("15m")
                page.get_by_label("Execution detail").select_option("15m")
                page.get_by_role("button",name="Check selection").click()
                expect(page.get_by_text("Checked against the latest release.",exact=False)).to_be_visible()
                page.get_by_role("button", name="Log out", exact=True).click()
                page.get_by_role("dialog").get_by_text("Stay",exact=True).click()
                page.get_by_role("button",name="Save selection").click()
                expect(page.get_by_text("Saved revision 1.")).to_be_visible()
                assert not executions and not errors
                page.goto(studies_url)
                page.get_by_role("button", name="Browse market listings", exact=True).click()
                page.once("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button",name=f"Load dates and listing · Historical cash {width}").click()
                expect(page.get_by_label("Backtest start")).to_have_value("2026-01-05T09:15")
                expect(page.get_by_text("Pinned listing · NSE-EQ-RELIANCE")).to_be_visible()
                assert not executions
                page.reload()
                report = context.request.get(url + "/api/system/backup")
                assert report.status == 200 and report.json()["available"] is False
                assert report.headers["cache-control"] == "private, no-store"
                page.get_by_role("link", name="Service status", exact=False).click()
                expect(page.get_by_role("heading", name="Settings", exact=True)).to_be_visible()
                page.get_by_role("link", name="System & Services", exact=True).click()
                expect(page.get_by_role("heading", name="Backup")).to_be_visible()
                expect(page.get_by_text("Independent storage unconfigured")).to_be_visible()
                page.goto(studies_url)
                capital = page.get_by_label("Initial Capital")
                expect(capital).to_have_value(initial)
                # Independent tab keeps its version until the owner reloads it.
                peer = context.new_page()
                peer.goto(studies_url)
                other_capital = peer.get_by_label("Initial Capital")
                expect(other_capital).to_have_value(initial)
                # Hold the second tab offline for drafts until the first saves.
                peer.route("**/api/workspace/backtest", lambda route: route.abort())
                other_capital.fill("125000")
                capital.fill("110000")
                page.route("**/api/workspace/backtest", lambda route: route.abort())
                page.get_by_role("button", name="Log out", exact=True).click()
                page.get_by_text("Save and log out", exact=True).click()
                expect(page.get_by_role("dialog").get_by_role("alert")).to_be_visible()
                page.get_by_role("dialog").get_by_text("Stay", exact=True).click()
                expect(capital).to_have_value("110000")
                page.unroute("**/api/workspace/backtest")
                page.get_by_text("Save inputs", exact=True).click()
                expect(page.get_by_text("Inputs saved.", exact=False)).to_be_visible()
                peer.unroute("**/api/workspace/backtest")
                peer.get_by_text("Save inputs", exact=True).click()
                expect(peer.get_by_text("Keep editing", exact=True)).to_be_visible()
                expect(other_capital).to_have_value("125000")
                peer.once("dialog", lambda dialog: dialog.accept())
                peer.get_by_text("Load latest", exact=True).click()
                expect(other_capital).to_have_value("110000")
                peer.close()
                context.set_offline(True)
                expect(page.get_by_text("Browser offline.", exact=False)).to_be_visible()
                expect(page.locator(".status-summary")).to_contain_text("Backtesting · Unknown")
                context.set_offline(False)
                expect(page.locator(".status-summary")).to_contain_text("Server Connected")
                assert not executions
                assert page.evaluate("document.querySelector('nav').scrollWidth <= document.querySelector('nav').clientWidth")
                capital.fill(saved)
                expect(page.get_by_text("Backtesting · Draft saved",exact=False)).to_be_visible()
                page.goto(url + "/settings")
                expect(page.get_by_role("heading",name="Settings",exact=True)).to_be_visible()
                page.get_by_label("Startup Page").select_option("custom")
                page.get_by_role("combobox",name="Destination").select_option("/backtest")
                page.get_by_role("button",name="Save startup page").click()
                expect(page.get_by_text("Saved for the next startup",exact=False)).to_be_visible()
                page.goto(url + "/")
                expect(page).to_have_url(url + "/backtest")
                expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible(timeout=20000)
                page.goto(studies_url)
                expect(capital).to_have_value(saved)
                page.goto(url + "/settings")
                page.once("dialog",lambda d:d.accept())
                page.get_by_role("button",name="Reset General").click()
                expect(page.get_by_text("Saved for the next startup",exact=False)).to_be_visible()
                page.goto(studies_url)
                expect(capital).to_have_value(saved)
                page.set_viewport_size({"width": height, "height": width})
                expect(capital).to_have_value(saved)
                page.set_viewport_size({"width": 320, "height": 640})
                page.evaluate("document.documentElement.style.fontSize='200%'")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.evaluate("document.documentElement.style.fontSize=''")
                page.set_viewport_size({"width": 820, "height": 700})
                expect(nav).to_have_attribute("data-mode", "compact")
                choose_theme(page, "Light")
                expect(capital).to_have_value(saved)
                choose_theme(page, "Dark")
                nav.get_by_role("link", name="Walk-Forward Analysis").click()
                expect(page).to_have_title("Walk-Forward Analysis · Kanasu")
                expect(page.get_by_role("button", name="Start Walk-Forward", exact=True).last).to_be_visible()
                page.go_back()
                expect(capital).to_have_value(saved)
                page.go_forward()
                expect(page).to_have_url(url + "/wfa")
                page.go_back()
                page.set_viewport_size({"width": width, "height": height})
                expect(capital).to_have_value(saved)
                page.get_by_role("button", name="Status details").click()
                expect(page.get_by_text("Last market receipt", exact=False)).to_be_visible()
                page.get_by_role("button", name="Less").click()
                if os.getenv("SCREEN_DIR"):
                    page.screenshot(path=str(Path(os.environ["SCREEN_DIR"]) / f"backtest-{width}.png"))
                page.get_by_role("button", name="Log out", exact=True).click()
                page.get_by_text("Stay", exact=True).click()
                expect(capital).to_have_value(saved)
                page.get_by_role("button", name="Log out", exact=True).click()
                page.get_by_text("Confirm logout", exact=True).click()
                expect(page).to_have_url(url + "/")
                expect(
                    page.get_by_role("alert")
                ).to_have_count(0)
                expect_theme(page, "Dark")
                page.goto(studies_url)
                login(page, password)
                expect(capital).to_have_value(saved)
                assert not executions
                assert not errors, errors
                began.clear()
                release.clear()
                page.get_by_role("combobox", name="Strategy", exact=True).click()
                page.get_by_role("option", name=f"Morning {width}").click()
                page.get_by_label("Timeframe").click()
                page.get_by_role("option",name="15 Minutes").click()
                # The isolated history fixture supplies 15-minute candles only.
                page.get_by_role("combobox",name="Execution interval", exact=True).select_option("15m")
                def start_historical():
                    page.get_by_label("Backtest start").fill("2026-01-05T09:45")
                    page.get_by_label("Backtest end").fill("2026-01-05T10:30")
                    page.get_by_label("Study", exact=True).select_option("browser-study")
                    page.get_by_role("combobox", name="Transaction charges", exact=True).select_option("1")
                    readiness = page.get_by_role("button", name="Check readiness", exact=True)
                    # The authoritative preview checks stored observations and the warm-up range.
                    expect(readiness).to_be_enabled(timeout=16000)
                    readiness.press("Enter")
                    expect(page.get_by_text("1 ready of 1", exact=False)).to_be_visible(timeout=20000)
                    start = page.get_by_role("button", name="Start Backtest", exact=True)
                    expect(start).to_be_enabled()
                    start.press("Enter")

                start_historical()
                try:
                    assert began.wait(20)
                    expect(page.get_by_role("button", name="Stop batch", exact=True).first).to_be_visible()
                    page.get_by_role("link", name="Walk-Forward Analysis (WFA)").click()
                    expect(page).to_have_url(url + "/wfa?view=studies")
                    context.close()
                finally:
                    release.set()
                context = launch()
                page = context.new_page()
                page.goto(studies_url)
                section = page.get_by_role("region", name="Backtest batch activities")
                done = section.get_by_text("1 completed of 1 proposed", exact=False).first
                expect(done).to_be_visible(timeout=20000)
                done.click()
                section.get_by_role("button", name="Open saved outcome").first.click()
                # M9.8.13 section 9: a saved outcome opens on the one-section screen.
                expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
                page.locator(".section-button").click()
                page.get_by_role("navigation", name="Backtest sections").get_by_role(
                    "button", name="Details", exact=True
                ).click()
                expect(page.get_by_text("Replay this Backtest")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                original_url = page.url
                assert "?evidence=" in original_url
                page.reload()
                page.get_by_text("Replay this Backtest").click()
                chart = page.get_by_role("region", name="Recorded price chart")
                expect(chart).to_be_visible()
                recorded = page.get_by_text("Recorded instruments and sessions")
                recorded.click()
                expect(page.get_by_text("Fixture calendar", exact=True)).to_be_visible()
                recorded.click()
                page.get_by_role("button", name="Next candle").click()
                expect(chart.get_by_text("Numerical observations · 2",exact=True)).to_be_visible()
                chart.get_by_label("Chart interval").select_option("1h")
                expect(chart.get_by_text("Numerical observations · 1",exact=True)).to_be_visible()
                # The scored range begins mid-bucket. Replay must not fill it with warm-up candles.
                source_status = chart.get_by_text("Replay · 1h · Saved research", exact=False)
                expect(source_status).to_contain_text("Incomplete coverage")
                chart.get_by_label("Chart interval").select_option("15m")
                expect(chart.get_by_text("Numerical observations · 2",exact=True)).to_be_visible()
                page.get_by_role("button", name="Zoom in").click()
                assert page.locator("#workspace").evaluate("el => el.scrollWidth <= el.clientWidth")
                page.get_by_label("Fast SMA", exact=True).uncheck()
                choose_theme(page, "Light")
                page.get_by_role("button", name="Reset chart").click()
                expect(page.get_by_text("Candle 2", exact=False)).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                if os.getenv("SCREEN_DIR"):
                    chart.screenshot(path=str(Path(os.environ["SCREEN_DIR"]) / f"chart-{width}.png"))
                page.go_back()
                expect(page).to_have_url(original_url)
                expect(page.get_by_text("Replay this Backtest")).to_be_visible()
                screen_checks(page, url, original_url)
                began.clear()
                release.clear()
                page.goto(studies_url)
                page.get_by_role("combobox", name="Strategy", exact=True).click()
                page.get_by_role("option", name=f"Morning {width}").click()
                page.get_by_label("Timeframe").click()
                page.get_by_role("option",name="15 Minutes").click()
                # The isolated history fixture supplies 15-minute candles only.
                page.get_by_role("combobox",name="Execution interval", exact=True).select_option("15m")
                start_historical()
                try:
                    assert began.wait(20)
                    section.get_by_role("button", name="Stop batch", exact=True).first.click()
                    expect(section.get_by_text("Stopping", exact=False).first).to_be_visible()
                finally:
                    release.set()
                section.get_by_role("button", name="Retry original test").first.click(timeout=20000)
                expect(section.get_by_text("1 completed of 1 proposed", exact=False)).to_have_count(
                    2 if width == 1366 else 4, timeout=20000
                )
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
                entry = page.get_by_label("Current password", exact=True)
                entry.fill("unsaved-secret")
                page.get_by_role("link", name="Kanasu").click()
                page.get_by_text("Stay on this page").click()
                expect(entry).to_have_value("unsaved-secret")
                page.get_by_role("link", name="Kanasu").click()
                page.get_by_text("Discard and continue").click()
                expect(page).to_have_url(url + "/")
                # Let the discard finish before going back.
                expect(page.get_by_text("Welcome to Kanasu")).to_be_visible()
                page.wait_for_timeout(1000)
                page.go_back()
                expect(entry).to_have_value("")
                peer = context.new_page()
                peer.goto(url + "/portfolio")
                expect(peer.get_by_text("Portfolio Dashboard")).to_be_visible()
                page.get_by_role("banner").get_by_role("button", name="Log out", exact=True).click()
                page.get_by_text("Confirm logout").click()
                expect(peer.get_by_text("Portfolio Dashboard")).to_have_count(0)
                expect(peer).to_have_url(url + "/")
                expect(page).to_have_url(url + "/")
                expect(
                    page.get_by_role("alert")
                ).to_have_count(0)
                page.go_back()
                expect(page.get_by_text("Account overview")).to_have_count(0)
                page.goto(studies_url)
                login(page, password)
                capital = page.get_by_label("Initial Capital")
                expect(capital).to_have_value(saved)
                capital.fill("455000")
                expect(page.get_by_text("Backtesting · Draft saved",exact=False)).to_be_visible()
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
                page.get_by_role("button", name="Log out", exact=True).click()
                page.get_by_text("Confirm logout", exact=True).click()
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
                page.get_by_role("banner").get_by_role("button", name="Log out", exact=True).click()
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
                other.get_by_role("button", name="Log out", exact=True).click()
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
    # Windows can hold browser profile files open for a moment after closing.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        run(Path(directory))
