"""Verify the learning IDE using a real CodeMirror editor and browser Python worker.

Default: start temporary local and public-mode servers, then test both.
Use --url http://127.0.0.1:8778 [--public] to test an already running app.
Screenshots and a JSON report are written under artifacts/. No cloud changes.
"""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
BROWSERS = [
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("chromium"),
    shutil.which("google-chrome"),
]


@contextmanager
def temporary_server(public=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    mode = "public" if public else "local"
    with tempfile.TemporaryDirectory(prefix=f"arena-course-{mode}-") as work:
        env = {
            **os.environ,
            "ARENA_MODE": mode,
            "ARENA_DATA_DIR": work,
            "DATABASE_URL": f"sqlite:///{work}/arena.db",
            "ROUND_INTERVAL_SECONDS": "0",
        }
        with (ARTIFACTS / f"course-{mode}-server.log").open("w") as log:
            process = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port), "--no-access-log"],
                cwd=ROOT, env=env, stdout=log, stderr=log,
            )
        url = f"http://127.0.0.1:{port}"
        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError(f"Course {mode} server exited; inspect artifacts/course-{mode}-server.log")
                try:
                    with urllib.request.urlopen(url + "/healthz", timeout=1) as response:
                        if response.status == 200:
                            break
                except (OSError, urllib.error.URLError):
                    time.sleep(0.1)
            else:
                raise RuntimeError("Course test server did not become healthy.")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def test_workflow(browser, url, public=False):
    """Exercise the actual editor and Python worker; do not mock simulations."""
    mode = "public" if public else "local"
    checks, errors, external, api_requests = [], [], [], []
    context = browser.new_context(viewport={"width":1440,"height":1100}, device_scale_factor=1, accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(60000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    origin = urllib.parse.urlsplit(url)

    def track(request):
        parsed = urllib.parse.urlsplit(request.url)
        if parsed.scheme in {"http","https","ws","wss"} and parsed.netloc != origin.netloc:
            external.append(request.url)
        if parsed.path.startswith("/api/"):
            api_requests.append((request.method,parsed.path,request.post_data))
    context.on("request",track)

    def check(name):
        checks.append(name)
        print(f"PASS [{mode}] {name}",flush=True)

    def set_code(code):
        page.evaluate("code => window.botArenaEditor.setCode(code)",code)

    def run_bot():
        page.locator("#run").click()
        expect(page.locator("#execution-label")).to_contain_text("Finished",timeout=60000)
        expect(page.locator("#result")).to_be_visible()
        expect(page.locator("#error")).to_be_hidden()
        expect(page.locator("#run")).to_be_enabled()
        return [page.locator(selector).inner_text() for selector in ["#strategy-return","#benchmark-return","#difference-return"]]

    flat = "# Browser smoke: stay out of the market.\ndef decide(prices, position, state):\n    return 0\n"
    try:
        page.goto(url)
        expect(page.locator('h1')).to_have_text('A small lab for trading ideas.')
        assert page.locator('.cm-content').count() == 0
        assert not api_requests, 'Home should not load the editor or run API work'
        expect(page.get_by_role('navigation',name='Main navigation').get_by_role('link')).to_have_text(['Home','Workspace','Guide'])
        assert page.locator('.app-nav a[aria-current="page"]').inner_text() == 'Home'
        page.get_by_role('navigation',name='Main navigation').get_by_role('link',name='Guide',exact=True).click()
        expect(page.locator('h1')).to_have_text('How the simulator works')
        expect(page.locator('#bot-function')).to_contain_text('target position')
        expect(page.locator('#results')).to_contain_text('percentage points')
        expect(page.locator('#limits')).to_contain_text('starting capital')
        assert page.locator('.cm-content').count() == 0
        for path in ['/','/guide']:
            page.set_viewport_size({'width':375,'height':1000})
            page.goto(url+path)
            assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
        page.set_viewport_size({'width':1440,'height':1100})
        page.get_by_role('navigation',name='Main navigation').get_by_role('link',name='Workspace',exact=True).click()
        expect(page).to_have_url(url+'/workspace')
        expect(page.locator('#run')).to_be_enabled()
        expect(page.locator('.cm-content')).to_be_visible()
        expect(page.locator('h1')).to_have_text('Workspace')
        expect(page.locator('#result')).to_be_hidden()
        assert page.locator('#learning-panel,#guide-dialog,#tutor-form').count() == 0
        assert page.locator('.app-nav a[aria-current="page"]').inner_text() == 'Workspace'
        assert not any(path == '/api/markets' for _,path,_ in api_requests)
        assert page.request.get(url+'/api/config').json()['public_demo'] is public
        check('Minimal Home, separate explanatory Guide, and Workspace navigation; Results stays inside Workspace')
        check('Real CodeMirror editor loads only in Workspace; no automatic simulation')

        for starter,market in [('momentum','bull'),('mean_reversion','bear'),('breakout','sideways')]:
            page.locator('#strategy').select_option(starter)
            page.locator('#market').select_option(market)
            code=page.evaluate('window.botArenaEditor.getCode()')
            assert 'def decide(' in code
            values=run_bot()
            assert all('%' in value or 'pp' in value for value in values)
            expect(page.locator('#result-context')).to_contain_text(market.capitalize())
            expect(page.locator('#chart-wrapper')).to_be_visible()
            assert page.locator('#result-chart path').count() == 2
        check("All three actual Python starters run on bull, bear and sideways markets with real charts")

        set_code(flat)
        page.locator('#market').select_option('bull')
        page.locator('.cm-content').focus()
        page.keyboard.press('ControlOrMeta+Enter')
        expect(page.locator('#execution-label')).to_contain_text('Finished',timeout=60000)
        expect(page.locator('#strategy-return')).to_have_text('+0.00%')
        assert page.locator('#benchmark-return').inner_text() != '+0.00%'
        check("Edited Python changes the actual result; keyboard run shortcut works")

        page.locator('#market').select_option('bear')
        page.locator('#test-kind').select_option('robustness')
        values=run_bot()
        expect(page.locator('#strategy-return')).to_have_text('+0.00%')
        expect(page.locator('#difference-return')).to_have_text('100%')
        expect(page.locator('#comparison')).to_contain_text('20 of 20')
        expect(page.locator('#chart-title')).to_contain_text('First market only')
        assert run_bot() == values
        check("Twenty paired markets, true win rate/median returns, repeatability and correctly labeled sample chart")

        page.locator('#test-kind').select_option('daily')
        expect(page.locator('#market')).to_be_disabled()
        expect(page.locator('#run')).to_be_enabled()
        values=run_bot()
        expect(page.locator('#result-context')).to_contain_text('UTC')
        assert run_bot() == values
        check("Server-selected UTC daily challenge locks the market and reproduces the same result")

        page.get_by_role('navigation',name='Main navigation').get_by_role('link',name='Home',exact=True).click()
        expect(page.locator('h1')).to_have_text('A small lab for trading ideas.')
        page.get_by_role('navigation',name='Main navigation').get_by_role('link',name='Workspace',exact=True).click()
        expect(page.locator('#run')).to_be_enabled()
        assert page.evaluate('window.botArenaEditor.getCode()') == flat
        assert page.locator('#strategy').input_value() == 'breakout'
        check("Latest selected starter and exact edited draft survive Home/Workspace navigation")

        page.locator('#test-kind').select_option('single')
        set_code('def decide(prices, position, state):\n    while True:\n        pass\n')
        page.locator('#run').click()
        expect(page.locator('#execution-label')).to_have_text('Running your bot…')
        assert page.locator('.app-nav').is_visible()
        page.locator('#stop').click()
        expect(page.locator('#execution-label')).to_contain_text('Run stopped')
        expect(page.locator('#run')).to_be_enabled()
        check("Infinite Python loop cannot freeze the page; navigation stays responsive and Stop terminates the worker")

        set_code('def decide(prices, position, state)\n    return 0\n')
        page.locator('#run').click()
        expect(page.locator('#error')).to_contain_text('Line 1',timeout=60000)
        assert page.locator('.cm-error-line').count() == 1
        set_code(flat)
        run_bot()
        check("Syntax errors identify and highlight their line; corrected code runs again")

        page.route('**/api/markets',lambda route:route.fulfill(status=503,content_type='application/json',body='{"detail":"Temporarily unavailable"}'))
        page.locator('#run').click()
        expect(page.locator('#error')).to_have_text('Temporarily unavailable')
        expect(page.locator('#run')).to_be_enabled()
        page.unroute('**/api/markets')
        run_bot()
        check("Market API failures are displayed and can be retried")

        page.locator('#reset-code').click()
        assert page.evaluate('window.botArenaEditor.getCode()') != flat
        with page.expect_download() as download:
            page.locator('#download-code').click()
        assert download.value.suggested_filename == 'bot.py'
        check("Reset restores the selected example and the actual Python source can be downloaded")

        run_bot()
        page.screenshot(path=str(ARTIFACTS/f'learning-{mode}-desktop.png'),full_page=True)
        page.set_viewport_size({'width':375,'height':1000})
        page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
        assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
        expect(page.locator('.cm-content')).to_be_visible()
        page.screenshot(path=str(ARTIFACTS/f'learning-{mode}-mobile.png'),full_page=True)
        page.set_viewport_size({'width':812,'height':375})
        assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
        page.emulate_media(reduced_motion='reduce')
        page.locator('#strategy').focus()
        expect(page.locator('#strategy')).to_be_focused()
        check("375px and landscape layouts fit, with keyboard focus and reduced motion")

        for method,path,body in api_requests:
            assert path in {'/api/workspace','/api/markets','/api/challenge'},path
            if method == 'POST':
                assert path == '/api/markets'
                assert 'code' not in json.loads(body), 'Edited Python must stay in the browser'
        assert not errors,errors
        assert not external,external
        check("No server-side custom code, external resources or JavaScript errors")
        return {'mode':mode,'url':url,'checks':checks,'browser_errors':errors,'external_requests':external}
    except Exception:
        page.screenshot(path=str(ARTIFACTS/f'learning-{mode}-failure.png'),full_page=True)
        raise
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Test an existing workspace; browser runs do not save server-side bots or history.")
    parser.add_argument("--public", action="store_true", help="Expect public mode when --url is supplied.")
    parser.add_argument("--browser", help="Path to a Chromium browser executable.")
    args = parser.parse_args()
    ARTIFACTS.mkdir(exist_ok=True)
    executable = args.browser or next((path for path in BROWSERS if path and Path(path).exists()), None)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(**({"executable_path":executable} if executable else {}),headless=True)
        try:
            if args.url:
                reports = [test_workflow(browser, args.url.rstrip("/"), args.public)]
            else:
                reports = []
                for public in (False, True):
                    with temporary_server(public) as url:
                        reports.append(test_workflow(browser, url, public))
        finally:
            browser.close()
    (ARTIFACTS / "learning-browser-validation.json").write_text(json.dumps(reports, indent=2))
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
