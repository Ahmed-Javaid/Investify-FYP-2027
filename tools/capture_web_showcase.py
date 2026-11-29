"""Capture the research service's web page for the report, with headless Microsoft Edge on E:.

The page is served by the standard-library demonstration server (the same page
and functions as the FastAPI service, without sign-in) from this checkout. The
browser emulates reduced motion, so every animation is already at its end and
each capture is deterministic apart from the illustrative hero candles. The
sign-in page is rendered from investify.service.session. Usage, from the
repository root:

    python tools/capture_web_showcase.py --output report/figures/web_final1_20261129         --receipt evidence/web_capture_final1_20261129.json

The receipt records the commit, the page's SHA-256 at that commit and on disk,
the browser, the values the page showed and every figure's SHA-256.
"""
import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "code"
SCRATCH = Path("E:/AI-Tools/Temp").resolve()
MODULES = Path("E:/AI-Tools/Work/investify-browser-tools").resolve()
for key in ("TEMP", "TMP"):
    os.environ[key] = str(SCRATCH)
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "E:/AI-Tools/Cache/playwright"
sys.path.insert(0, str(MODULES))
sys.path.insert(0, str(CODE / "src"))


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def wait_ready(url):
    opener = build_opener(ProxyHandler({}))
    for _ in range(120):
        try:
            with opener.open(url + "/health", timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(.25)
    raise RuntimeError("The demonstration server did not become healthy")


SHOWS = {
    "01-sign-in.png": "Sign-in page (investify.service.session.login_page), scriptless",
    "02-home-hero.png": "Home page hero with the illustrative random-walk candles",
    "03-certificate-and-stats.png": "Live explanation certificate and the four headline numbers",
    "04-showcase-toolbar.png": "Showcase toolbar: record set, session and the 186-session strip",
    "05-decision.png": "Decision tab: probabilities, confidence against the 50-80% band, policy outcome",
    "06-evidence.png": "Evidence tab: TreeSHAP contributions of the eleven inputs",
    "07-ai-explainer.png": "AI explainer tab after Explain this record: checked guided explanation",
    "08-explanation-check.png": "Explanation check after Wrong probability and Run the checker",
    "09-risk-profile.png": "Risk profile: every question at its third option, then Compare for this session",
    "10-research-findings.png": "Research findings: company audit, Gate B and C3",
    "11-phone-home.png": "Home page at a 390-pixel phone width",
}
READ_BACK = r"""() => {
  const text = id => (document.getElementById(id) || {}).textContent?.replace(/\s+/g, ' ').trim();
  return {certificate_chip: text('cert-chip'), certificate_score: text('cert-score'),
          certificate_tiles: text('cert-tiles'), explanation_check_verdict: text('verdict'),
          explanation_check_metrics: text('metrics'), risk_policy: text('risk-policy'),
          risk_fixed_blend: text('risk-fixed') + ' ' + text('risk-fixed-score'),
          risk_profile_blend: text('risk-conditioned') + ' ' + text('risk-conditioned-score'),
          ai_explainer_state: text('ai-state'), ai_explainer_claims: text('ai-claimbar')};
}"""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def lf(data):
    """Git stores these files with LF line ends; a Windows checkout may have CRLF."""
    return data.replace(b"\r\n", b"\n")


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--palette", default="daylight", choices=("daylight", "paper", "slate", "midnight"))
    parser.add_argument("--receipt", type=Path, help="write a capture receipt under evidence/")
    args = parser.parse_args()
    if args.receipt and not args.receipt.resolve().is_relative_to(ROOT / "evidence"):
        raise ValueError("Write the receipt under evidence")
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / "report/figures"):
        raise ValueError("Write captures under report/figures")
    output.mkdir(parents=True, exist_ok=True)
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    env = dict(os.environ, PYTHONPATH=str(CODE / "src"), PYTHONDONTWRITEBYTECODE="1")
    server = subprocess.Popen([sys.executable, "-B", "-m", "investify.demo_server", "--port", str(port)], cwd=CODE,
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    errors = []
    shown = {}
    started = datetime.now(timezone.utc).isoformat()
    try:
        wait_ready(url)
        from playwright.sync_api import sync_playwright
        from investify.service.session import login_page
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True, chromium_sandbox=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2,
                                          reduced_motion="reduce")
            page = context.new_page()
            page.set_default_timeout(30000)
            page.on("pageerror", lambda error: errors.append(str(error)))

            with tempfile.TemporaryDirectory(dir=SCRATCH) as folder:
                signin = Path(folder) / "login.html"
                signin.write_bytes(login_page())
                page.goto(signin.as_uri())
                page.locator("main").screenshot(path=str(output / "01-sign-in.png"))

            page.goto(f"{url}/?palette={args.palette}", wait_until="domcontentloaded")
            page.wait_for_function("() => document.getElementById('status').textContent.startsWith('Historical record loaded')")
            page.wait_for_function("() => /Verified|Rejected/.test(document.getElementById('cert-chip').textContent)")
            # The floating palette switcher, the sticky navigation bar and the scroll
            # progress line would overlap the element captures of tall panels.
            page.add_style_tag(content=".palette,.progress{display:none!important}.nav{position:relative!important}")
            page.locator(".hero").screenshot(path=str(output / "02-home-hero.png"))
            page.locator(".cert-grid").screenshot(path=str(output / "03-certificate-and-stats.png"))

            def settle():
                # Reduced motion shortens transitions but keeps their delays, such as
                # the staggered Gate B candles; wait until none is still running.
                page.wait_for_function("() => document.getAnimations().every(a => a.playState !== 'running')")

            def tab(name):
                page.locator(f".tab[data-panel={name}]").click()
                page.locator(f"#{name}").wait_for(state="visible")
                settle()

            page.locator(".toolbar").screenshot(path=str(output / "04-showcase-toolbar.png"))
            tab("p-decision")
            page.locator("#p-decision").screenshot(path=str(output / "05-decision.png"))
            tab("p-evidence")
            page.locator("#p-evidence").screenshot(path=str(output / "06-evidence.png"))
            tab("p-ai")
            page.locator("#explain").click()
            page.wait_for_function("() => /Verified|Rejected/.test(document.getElementById('ai-state').textContent)")
            page.locator("#p-ai").screenshot(path=str(output / "07-ai-explainer.png"))
            tab("p-check")
            page.locator("#inject-chips button[data-kind=probability]").click()
            page.locator("#verify").click()
            page.locator("#result").wait_for(state="visible")
            page.locator("#p-check").screenshot(path=str(output / "08-explanation-check.png"))
            tab("p-risk")
            page.wait_for_function("() => document.querySelectorAll('#profile-fields select').length === 8")
            for select in page.locator("#profile-fields select").all():
                select.select_option(index=2)
            page.locator("#compare-risk").click()
            page.locator("#risk-result").wait_for(state="visible")
            page.locator("#p-risk").screenshot(path=str(output / "09-risk-profile.png"))
            tab("p-research")
            # The research panel starts its reveal 60 ms after the tab opens.
            page.wait_for_function("() => [...document.querySelectorAll('#gateb g')].every(g => g.style.transform === 'none')")
            settle()
            page.locator("#p-research").screenshot(path=str(output / "10-research-findings.png"))
            shown = page.evaluate(READ_BACK)
            engine = browser.version

            phone = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                        reduced_motion="reduce", is_mobile=True, has_touch=True).new_page()
            phone.on("pageerror", lambda error: errors.append(str(error)))
            phone.goto(f"{url}/?palette={args.palette}", wait_until="domcontentloaded")
            phone.wait_for_function("() => document.getElementById('status').textContent.startsWith('Historical record loaded')")
            # Mobile emulation widens the layout viewport to fit wide content, so
            # compare the page's scroll width with the phone's own 390 pixels.
            width = [390, phone.evaluate("() => document.documentElement.scrollWidth")]
            if width[1] > width[0]:
                errors.append(f"Phone layout overflows: {width}")
            phone_width = width
            phone.screenshot(path=str(output / "11-phone-home.png"))
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
    if errors:
        raise RuntimeError("Page errors: " + "; ".join(errors))
    figures = []
    for path in sorted(output.glob("*.png")):
        data = path.read_bytes()
        width, height = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
        figures.append({"file": path.relative_to(ROOT).as_posix(), "sha256": sha256(data), "bytes": len(data),
                        "width_px": width, "height_px": height, "shows": SHOWS.get(path.name, "")})
        print(path.relative_to(ROOT).as_posix())
    if args.receipt:
        commit = git("rev-parse", "HEAD").decode().strip()
        page_files = {}
        for name in ("code/app/mideval_demo.html", "code/app/demo_state.js", "code/src/investify/demo_server.py",
                     "code/src/investify/service/session.py"):
            page_files[name] = {"sha256_at_commit": sha256(git("show", f"{commit}:{name}")),
                                "sha256_on_disk": sha256(lf((ROOT / name).read_bytes()))}
        receipt = {
            "schema": "investify-web-capture-v1",
            "label": "Screenshots of the research service's web page for the FYP-1 final report. Recorded "
                     "historical case only; the hero candles are an illustrative random walk, not market data.",
            "started_utc": started,
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "case": {"ticker": "NVDA", "session": "2023-12-21", "horizon_sessions": 5,
                     "record_set": "Alpaca, multiclass calibration (frozen)"},
            "server": {"module": "investify.demo_server", "bound_to": "127.0.0.1 only",
                       "why": "the same page and view functions as the FastAPI service, without sign-in; "
                              "the parity tests compare their responses byte for byte"},
            "browser": {"driver": f"Playwright for Python {version('playwright')}", "engine": f"Microsoft Edge {engine}, headless",
                        "viewport": {"width": 1440, "height": 900}, "device_scale_factor": 2,
                        "reduced_motion": "reduce", "palette": args.palette,
                        "phone": {"viewport": {"width": 390, "height": 844}, "viewport_and_scroll_width": phone_width}},
            "checks": {"page_errors": 0, "phone_horizontal_overflow": phone_width[1] > phone_width[0]},
            "values_shown": shown,
            "source_identity": {"commit": commit, "files": page_files,
                                "match": all(f["sha256_at_commit"] == f["sha256_on_disk"] for f in page_files.values())},
            "screenshots": figures,
            "tool": {"path": "tools/capture_web_showcase.py",
                     "sha256": sha256(lf(Path(__file__).read_bytes()))},
        }
        args.receipt.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + chr(10), encoding="utf-8")
        print(args.receipt.as_posix())


if __name__ == "__main__":
    main()
