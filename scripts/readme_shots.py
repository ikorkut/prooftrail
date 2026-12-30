"""The README's pictures (docs/gorseller), from synthetic data only.

Starts the application on a temporary database under ``data/external/tmp``, uploads the
guide's example (``web/ornek/guide_7rows.csv``) and ``docs/gorseller/ornek_gece.csv``, and
takes three pictures with headless Chromium (the ``Browser`` of ``ui_check.py``):

1. ``olay-grubu.webp``: Olay grubu of the guide's example (80,50).
2. ``ayni-makine.webp``: Olay grubu of u1 on WEB-01 in the night example, scrolled to
   "Aynı makinede başka gruplar".
3. ``genel-bakis.webp``: Genel bakış with both analyses.

WebP, so that a picture stays small. No address bar, no settings page: no host, path or
user name is in a picture. The menu's foot note shows the page's address (``location.host``,
here 127.0.0.1 and a test port); it is hidden before each picture, nothing else is changed.
Local only; not part of pytest or CI.

Usage: .venv/bin/python scripts/readme_shots.py [OUT_DIR]   (default docs/gorseller)
"""

import base64
import json
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn
from chromium_env import SCRATCH
from ui_check import BASE, Browser, config_text, incident_list, upload

from prooftrail.api.server import uvicorn_config
from prooftrail.config import parse_config
from prooftrail.core.startup import start_application

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 1280, 720
QUALITY = 82


def finished(job: str) -> None:
    for _ in range(300):
        with urllib.request.urlopen(f"{BASE}/api/v1/analyses/{job}", timeout=30) as response:
            status = json.load(response)["status"]
        if status == "completed":
            return
        if status == "failed":
            raise SystemExit(f"analysis {job} failed")
        time.sleep(0.1)
    raise SystemExit(f"analysis {job} did not finish")


def shot(browser: Browser, path: Path) -> None:
    browser.evaluate("document.querySelector('.nav-foot').style.visibility = 'hidden'")
    time.sleep(0.4)  # fonts and layout settle
    data = browser.call(
        "Page.captureScreenshot", {"format": "webp", "quality": QUALITY}, page=True
    )["data"]
    path.write_bytes(base64.b64decode(data))
    print(f"{path.name}: {path.stat().st_size // 1024} KiB")


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "gorseller"
    chromium = shutil.which("chromium") or shutil.which("google-chrome")
    if chromium is None:
        print("chromium not found")
        return 2
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="prooftrail-shots-", dir=SCRATCH) as tmp:
        folder = Path(tmp)
        application = start_application(parse_config(config_text(folder / "prooftrail.db")))
        server = uvicorn.Server(uvicorn_config(application))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.05)
        browser = Browser(chromium, folder / "chromium")
        try:
            guide_csv = ROOT / "src" / "prooftrail" / "web" / "ornek" / "guide_7rows.csv"
            guide = upload("guide_7rows.csv", guide_csv.read_bytes())
            finished(guide)
            night_csv = ROOT / "docs" / "gorseller" / "ornek_gece.csv"
            night = upload("ornek_gece.csv", night_csv.read_bytes())
            finished(night)

            trail = "document.querySelector('.trail-events')"
            if not browser.open(f"{BASE}/olay-grubu?job={guide}&no=1", WIDTH, HEIGHT, trail):
                raise SystemExit("olay-grubu not drawn")
            shot(browser, out / "olay-grubu.webp")

            no = next(
                int(i["incident_no"])
                for i in incident_list(night)
                if (i["actor"], i["asset_id"]) == ("u1", "WEB-01")
            )
            near = "document.querySelector('.near')"
            if not browser.open(f"{BASE}/olay-grubu?job={night}&no={no}", WIDTH, HEIGHT, near):
                raise SystemExit("same-asset section not drawn")
            browser.evaluate("document.querySelector('.near').scrollIntoView({block: 'start'})")
            shot(browser, out / "ayni-makine.webp")

            rows = "document.querySelectorAll('main a[href*=\"olay-grubu\"]').length >= 5"
            if not browser.open(f"{BASE}/", WIDTH, HEIGHT, rows):
                raise SystemExit("genel bakış not drawn")
            shot(browser, out / "genel-bakis.webp")
        finally:
            browser.close()
            server.should_exit = True
            thread.join(10)
            application.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
