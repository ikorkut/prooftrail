"""Browser check of the web interface (K-122): CSP really applied, untrusted text never code.

Runs locally with headless Chromium (``--dump-dom``); it is not part of pytest or CI, like
``docker_check.sh``. A temporary database and a live server (the real uvicorn configuration
and the real application with its Guard) are started in this process.

1. CSP probe. A page added only here, served through the same Guard, holds an inline script,
   an inline ``onerror`` handler, an inline ``style`` attribute and a script from another
   address. Expected: none of them runs or applies; the same-origin script does run.
2. Untrusted text. A file named ``<img src=x onerror=…>.csv`` with such text as actor and
   asset is analysed; every page is opened. Expected: the document title is unchanged by any
   payload, the DOM holds no element the payload would create, and the text is shown as text.
   On every page, with notices and without, the visible text holds no "null", "undefined",
   "NaN" or "[object" (a value that reached the page as text instead of being left out).
3. Notices (K-123). A second file with the same actor and asset brings E0 with other content
   and an in-file conflict on a severity 4 row. Expected: the "Dikkat" notice on Genel bakış,
   in the group, in Analizler and in the report preview, and the id reuse notice.

Usage: .venv/bin/python scripts/ui_check.py [--chromium PATH]
Exit code 0 when every check passes.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from starlette.responses import Response

from prooftrail.api.server import uvicorn_config
from prooftrail.config import parse_config
from prooftrail.core.startup import start_application

ROOT = Path(__file__).resolve().parents[1]
PORT = 18765
BASE = f"http://127.0.0.1:{PORT}"
MARK = "PWNED"

PROBE_HTML = f"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><title>CSP-OK</title>
<script>document.title = "{MARK}-inline";</script>
<script src="http://127.0.0.2:9/x.js"></script>
<script src="/csp-probe.js"></script>
</head><body>
<p id="styled" style="color: rgb(255, 0, 0)">metin</p>
<img src="/nothing.png" onerror="document.title = '{MARK}-onerror'">
</body></html>
"""
PROBE_JS = """
document.addEventListener("DOMContentLoaded", () => {
  const color = getComputedStyle(document.getElementById("styled")).color;
  document.body.dataset.selfScript = "ran";
  document.body.dataset.inlineColor = color;
});
"""

LOGO = re.compile(
    r'<img class="brand-logo" src="/static/logo\.svg" alt="" width="\d+" height="\d+">'
)
NAME = f"<img src=x onerror=\"document.title='{MARK}-name'\">.csv"
ACTOR = f"<img src=x onerror=document.title='{MARK}-actor'>"
ASSET = f"<script>document.title='{MARK}-asset'</script>"
EVENT = "<b>login_failed</b>"


def config_text(db_path: Path) -> str:
    text = (ROOT / "config.toml").read_text(encoding="utf-8")
    text = text.replace('"sqlite:///./data/prooftrail.db"', f'"sqlite:///{db_path}"', 1)
    return text.replace("port = 8000", f"port = {PORT}", 1)


def dump(chromium: str, profile: Path, url: str) -> str:
    result = subprocess.run(
        [
            chromium,
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={profile}",
            "--virtual-time-budget=6000",
            "--dump-dom",
            url,
        ],
        capture_output=True,
        text=True,
        timeout=90,
        check=True,
    )
    return result.stdout


LEAKS = re.compile(r"\b(null|undefined|NaN)\b|\[object")


def visible_text(body: str) -> str:
    """The text of the rendered page: scripts, styles and tags removed, entities kept."""
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", body, flags=re.S)
    return re.sub(r"<[^>]+>", " ", text)


def leaks(body: str) -> list[str]:
    return sorted({m.group(0) for m in LEAKS.finditer(visible_text(body))})


def upload(name: str, data: bytes) -> str:
    boundary = "uicheckboundary"
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            "Content-Type: text/csv\r\n\r\n"
        ).encode()
        + data
        + f"\r\n--{boundary}--\r\n".encode()
    )
    request = urllib.request.Request(
        f"{BASE}/api/v1/analyses",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        job_id: str = json.load(response)["job_id"]
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        with urllib.request.urlopen(f"{BASE}/api/v1/analyses/{job_id}", timeout=10) as response:
            if json.load(response)["status"] in ("completed", "failed"):
                return job_id
        time.sleep(0.2)
    raise SystemExit("analysis did not finish")


def main() -> int:
    args = sys.argv[1:]
    chromium = args[args.index("--chromium") + 1] if "--chromium" in args else None
    chromium = chromium or shutil.which("chromium") or shutil.which("google-chrome")
    if chromium is None:
        print("chromium not found")
        return 2
    failures: list[str] = []

    def check(label: str, ok: bool) -> None:
        print(("ok    " if ok else "FAIL  ") + label)
        if not ok:
            failures.append(label)

    with tempfile.TemporaryDirectory(prefix="prooftrail-ui-check-") as tmp:
        folder = Path(tmp)
        application = start_application(parse_config(config_text(folder / "prooftrail.db")))
        config = uvicorn_config(application)
        app = config.app
        assert isinstance(app, FastAPI)

        async def probe() -> Response:
            return Response(PROBE_HTML, media_type="text/html; charset=utf-8")

        async def probe_js() -> Response:
            return Response(PROBE_JS, media_type="text/javascript; charset=utf-8")

        app.add_api_route("/csp-probe", probe, methods=["GET"])
        app.add_api_route("/csp-probe.js", probe_js, methods=["GET"])
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.05)
        try:
            profile = folder / "chromium"
            # 1. CSP probe
            with urllib.request.urlopen(f"{BASE}/csp-probe", timeout=10) as response:
                csp = response.headers.get("content-security-policy", "")
            check("probe page carries the CSP header", "script-src 'self'" in csp)
            dom = dump(chromium, profile, f"{BASE}/csp-probe")
            check("inline script and onerror did not run", "<title>CSP-OK</title>" in dom)
            check("same-origin script ran", 'data-self-script="ran"' in dom)
            check(
                "inline style attribute was not applied",
                "rgb(255, 0, 0)" not in dom.split("<body")[1].split(">")[0],
            )
            # 2. untrusted text on every page
            rows = "".join(
                f"E{i},2026-01-01T10:0{i}:00Z,auth,{ASSET},{EVENT},{4 if i == 3 else 2},{ACTOR}\n"
                for i in range(4)
            )
            header = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"
            job_id = upload(NAME, (header + rows).encode())
            pages = [
                "/",
                "/analizler",
                "/olay-gruplari",
                f"/olay-grubu?job={job_id}&no=1",
                f"/bulgular?job={job_id}",
                f"/raporlar?job={job_id}",
                "/ayarlar",
                "/yeni-analiz",
            ]
            for page in pages:
                dom = dump(chromium, profile, BASE + page)
                body = dom.split("<body", 1)[1] if "<body" in dom else ""
                check(f"{page}: page rendered", 'id="app"' in dom and "<main" in dom)
                check(f"{page}: no payload ran", MARK not in dom.split("</title>")[0])
                # The logo is the only image the interface draws; any other <img> is a payload.
                logos = LOGO.findall(body)
                check(f"{page}: logo drawn once", len(logos) == 1)
                rest = LOGO.sub("", body)
                check(f"{page}: no payload element", "<img" not in rest and "<b>" not in rest)
                found = leaks(body)
                check(f"{page}: no null/undefined/NaN/[object in text {found}", not found)
                if page.startswith("/olay-grubu"):
                    check(f"{page}: data drawn", 'class="trail-events' in body)
                    check(
                        f"{page}: payload shown as text", "&lt;img" in body and "&lt;script" in body
                    )
                elif "&lt;img" in body or "&lt;script" in body:
                    print(f"      {page}: payload shown as text")
            # 3. notices (K-123)
            second = (
                f"E0,2026-01-01T11:00:00Z,auth,{ASSET},{EVENT},3,{ACTOR}\n"
                + "".join(
                    f"N{i},2026-01-01T11:0{i}:00Z,auth,{ASSET},login_failed,2,{ACTOR}\n"
                    for i in range(1, 4)
                )
                + f"C1,2026-01-01T11:05:00Z,file,{ASSET},file_changed,4,{ACTOR}\n"
                + f"C1,2026-01-01T11:06:00Z,file,{ASSET},file_changed,2,{ACTOR}\n"
            )
            notice_job = upload("notices.csv", (header + second).encode())
            for page, wanted in (
                ("/", ('class="latest-notices"', "notice notice-attention", "C1")),
                (f"/olay-grubu?job={notice_job}&no=1", ("notice notice-attention", "C1 (")),
                (f"/analizler?job={notice_job}", ("notice notice-attention", "E0 ")),
                (f"/raporlar?job={notice_job}", ("notice notice-attention", "E0 ")),
            ):
                dom = dump(chromium, profile, BASE + page)
                body = dom.split("<body", 1)[1] if "<body" in dom else ""
                check(f"{page}: notices shown", all(w in body for w in wanted))
                found = leaks(body)
                check(f"{page}: no null/undefined/NaN/[object in text {found}", not found)
                rest = LOGO.sub("", body)
                check(f"{page}: no payload element", "<img" not in rest and "<b>" not in rest)
            # 4. "Olay gruplarını aç" only when the analysis has a group (4. oturum)
            lone = upload("lone.csv", (header + "L1,2026-01-02T10:00:00Z,auth,L,x,1,u\n").encode())
            for target, expected in ((lone, False), (notice_job, True)):
                dom = dump(chromium, profile, f"{BASE}/analizler?job={target}")
                link = f'href="/olay-gruplari?job={target}"' in dom
                check(
                    f"/analizler?job={target}: groups link {'shown' if expected else 'absent'}",
                    link is expected,
                )
                found = leaks(dom.split("<body", 1)[1] if "<body" in dom else "")
                check(
                    f"/analizler?job={target}: no null/undefined/NaN/[object in text {found}",
                    not found,
                )
        finally:
            server.should_exit = True
            thread.join(10)
            application.shutdown()
    print("all checks passed" if not failures else f"{len(failures)} check(s) failed")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
