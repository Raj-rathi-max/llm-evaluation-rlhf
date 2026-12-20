"""Optional full-browser UI checks. Requires playwright + its Chromium binary.

Run with: python tests/browser_smoke.py
The test uses a temporary backend/store and never sends external API requests.
"""
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import urllib.request
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
def main():
    demo = "--demo" in sys.argv
    with TemporaryDirectory() as temp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        base=f"http://127.0.0.1:{port}"
        env={**os.environ,"PORT":str(port),"EVAL_DB_PATH":str(Path(temp)/"feedback.sqlite3"),
             "LLM_API_KEY":"","LLM_MODEL":"","EVAL_DEMO_MODE":"1" if demo else "0"}
        with subprocess.Popen([sys.executable,"-m","evalstudio.server"],cwd=ROOT,env=env,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as server:
            try:
                for _ in range(100):
                    try:
                        with urllib.request.urlopen(base+"/api/health",timeout=.5): break
                    except OSError: time.sleep(.1)
                else: raise RuntimeError("Backend did not start")
                with sync_playwright() as p:
                    browser=p.chromium.launch(headless=True)
                    page=browser.new_page(viewport={"width":1440,"height":1000})
                    errors=[]
                    page.on("pageerror",lambda e:errors.append(str(e)))
                    page.goto(base)
                    expect(page.locator("#caseTitle")).to_have_text("Planetary fact check")
                    expect(page.locator("#scoreA")).not_to_have_text("—")
                    expect(page.locator("#systemPreference")).to_have_text("Heuristic favors A")
                    expect(page.locator("#metricCases")).to_have_text("24")
                    if demo:
                        expect(page.locator("#demoNotice")).to_be_visible()
                        expect(page.locator("#runJudge")).to_be_disabled()
                    # Screenshot actual running UI only if the browser test succeeds.
                    if os.getenv("EVAL_SCREENSHOT_DIR"):
                        dest=Path(os.environ["EVAL_SCREENSHOT_DIR"])
                        dest.mkdir(parents=True,exist_ok=True)
                        page.screenshot(path=dest/("public-demo.png" if demo else "dashboard.png"),full_page=True)
                    page.get_by_role("button",name="Blind review off").click()
                    expect(page.locator("#scoringPanel")).to_be_hidden()
                    expect(page.locator("#referencePanel")).to_be_hidden()
                    expect(page.get_by_role("button",name="Blind review on")).to_be_visible()
                    page.locator("#responseA").fill("A reviewed response")
                    page.locator("#responseB").fill("B reviewed response")
                    page.get_by_role("button",name="A is better").click()
                    page.locator("#notes").fill("Browser regression test")
                    page.get_by_role("button",name="Save preference").click()
                    expect(page.locator("#metricPairs")).to_have_text("1")
                    if demo:
                        other=browser.new_page()
                        other.goto(base)
                        expect(other.locator("#metricPairs")).to_have_text("0")
                        other.close()
                        assert page.request.get(base+"/api/feedback").json()==[]
                    page.get_by_role("button",name="Feedback history").click()
                    expect(page.locator("#historyRows")).to_contain_text("Browser regression test")
                    with page.expect_download() as download:
                        page.get_by_role("button",name="Preferences JSONL").click()
                    assert download.value.suggested_filename=="preferences.jsonl"
                    page.get_by_role("button",name="Benchmark",exact=True).click()
                    expect(page.locator("#benchmarkRows tr")).to_have_count(24)
                    page.get_by_role("button",name="Pairwise review").click()
                    page.get_by_role("button",name="Blind review on").click()
                    page.locator("#categoryFilter").select_option("Coding")
                    expect(page.locator("#queueCount")).to_have_text("3")
                    page.get_by_role("button",name="Python list filtering",exact=False).click()
                    expect(page.locator("#caseTitle")).to_have_text("Python list filtering")
                    page.set_viewport_size({"width":390,"height":844})
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Mobile horizontal overflow"
                    assert not errors,errors
                    browser.close()
                print("Browser smoke test passed")
            finally:
                server.terminate()
                server.wait(timeout=10)

if __name__=="__main__":
    main()
