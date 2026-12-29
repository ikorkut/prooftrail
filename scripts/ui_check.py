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

4. "Olay gruplarını aç" only when the analysis has a group.
5. New plugins (K-124, K-125, K-128…K-130, K-139). T-58…T-62, T-64, T-65 and T-69 are
   analysed; Genel bakış, Olay grubu and Bulgular show their scores and descriptions. The
   pages are also laid out in a real browser window
   (Chromium driven through ``--remote-debugging-pipe``, standard library only) at 1280x585
   and 390x844: the 20-event trail must not make the page wider than the window. With
   ``--shots DIR`` the 1280x585 views are saved there as PNG.

6. Large finding (K-128). T-63, generated here and never stored: 10.000 web_error in one
   finding. Olay grubu shows at most 12 trail events, no page is wider than the window, and
   the opening time of Olay grubu, Bulgular and Raporlar is printed (median of 3).
   ``--time FILE`` measures the same three pages for another CSV (for example a converted
   AIT-ADS part), without any check.

8. Invisible characters (K-137). ``web/js/visible.js`` gives the shared vectors'
   results; a file with ``alice\\x00ops`` and ``LAB\\u200b`` shows them only in visible form
   on Genel bakış, Olay grubu, Bulgular and Raporlar, with the information notice; an
   ordinary backslash (``SIRKET\\idil``) is unchanged and brings no notice.

9. Report budget (K-138). The check runs with ``max_report_mb = 64``; a 600-group file
   exceeds it: Raporlar shows the API's message and no retry button, the other pages of the
   same analysis open.

7. Other groups on the same asset (K-131). T-66: in Olay grubu five rows, "2 grup daha", the
   not-proven note and gap texts, no page wider than the window at both sizes; a group with no
   neighbour has no section. The link beside the score note (K-132) names the count, keeps the
   head and trail above the fold at 1280x585 and moves down to the section. The new event
   types show their Turkish names, the raw type below. With ``--shots`` the section is saved
   at 1280x585.

Usage: .venv/bin/python scripts/ui_check.py [--chromium PATH] [--shots DIR] [--time FILE]
Exit code 0 when every check passes.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import uvicorn
from chromium_env import QUIET_FLAGS, SCRATCH, chromium_env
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
    text = text.replace("port = 8000", f"port = {PORT}", 1)
    # K-138: a small report budget, so that section 9 can exceed it with a 600-group file;
    # every other file of this check stays far below it (t63: about 30 MB estimated).
    return text.replace("max_report_mb = 512", f"max_report_mb = {REPORT_BUDGET_MB}", 1)


def dump(chromium: str, profile: Path, url: str) -> str:
    result = subprocess.run(
        [
            chromium,
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={profile}",
            *QUIET_FLAGS,
            "--virtual-time-budget=6000",
            "--dump-dom",
            url,
        ],
        capture_output=True,
        text=True,
        timeout=90,
        check=True,
        env=chromium_env(),  # TMPDIR not in /tmp (tmpfs)
    )
    return result.stdout


# Chromium reads DevTools commands from fd 3 and writes replies to fd 4. This launcher moves
# the two pipe ends there (first above 9, so neither overwrites the other) and starts it.
PIPE_LAUNCHER = """
import fcntl, os, sys
r, w = (fcntl.fcntl(int(fd), fcntl.F_DUPFD, 10) for fd in sys.argv[1:3])
os.dup2(r, 3)
os.dup2(w, 4)
os.execv(sys.argv[3], sys.argv[3:])
"""


class Browser:
    """A Chromium window driven through the DevTools protocol on a pipe (fd 3 in, fd 4 out).

    Messages are JSON, each ended by a NUL byte. Only what the layout check needs: open a page
    at a window size, wait until an expression is true, evaluate, take a screenshot.
    """

    def __init__(self, chromium: str, profile: Path) -> None:
        self._chromium, self._profile = chromium, profile
        to_chrome, self._send_fd = os.pipe()
        self._recv_fd, from_chrome = os.pipe()
        flags = [
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--user-data-dir={profile}",
            "--remote-debugging-pipe",
            *QUIET_FLAGS,
        ]
        self._process = subprocess.Popen(
            [
                sys.executable,
                "-c",
                PIPE_LAUNCHER,
                str(to_chrome),
                str(from_chrome),
                chromium,
                *flags,
            ],
            pass_fds=(to_chrome, from_chrome),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=chromium_env(),  # TMPDIR not in /tmp (tmpfs)
        )
        os.close(to_chrome)
        os.close(from_chrome)
        self._buffer = b""
        self._next = 0
        self._target = self.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self._session = self.call(
            "Target.attachToTarget", {"targetId": self._target, "flatten": True}
        )["sessionId"]

    def call(self, method: str, params: dict[str, object] | None = None, page: bool = False) -> Any:
        self._next += 1
        message: dict[str, object] = {"id": self._next, "method": method, "params": params or {}}
        if page:
            message["sessionId"] = self._session
        os.write(self._send_fd, json.dumps(message).encode() + b"\0")
        while True:
            while b"\0" not in self._buffer:
                chunk = os.read(self._recv_fd, 1 << 16)
                if not chunk:
                    raise SystemExit("chromium closed the DevTools pipe")
                self._buffer += chunk
            raw, self._buffer = self._buffer.split(b"\0", 1)
            reply = json.loads(raw)
            if reply.get("id") == self._next:
                if "error" in reply:
                    raise SystemExit(f"DevTools error: {reply['error']}")
                return reply.get("result", {})

    def evaluate(self, expression: str) -> Any:
        result = self.call(
            "Runtime.evaluate", {"expression": expression, "returnByValue": True}, page=True
        )
        return result["result"].get("value")

    def evaluate_promise(self, expression: str) -> Any:
        result = self.call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
            page=True,
        )
        return result["result"].get("value")

    def open(self, url: str, width: int, height: int, ready: str, poll: float = 0.1) -> bool:
        self.call(
            "Emulation.setDeviceMetricsOverride",
            {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 600},
            page=True,
        )
        self.call("Page.navigate", {"url": url}, page=True)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.evaluate(f"document.readyState === 'complete' && !!({ready})"):
                return True
            time.sleep(poll)
        return False

    def seconds_to_open(self, url: str, ready: str) -> float | None:
        """Navigation to drawn page, polled every 10 ms (about that resolution)."""
        self.open("about:blank", 1280, 585, "true")  # no earlier document to read from
        start = time.monotonic()
        if not self.open(url, 1280, 585, ready, poll=0.01):
            return None
        return time.monotonic() - start

    def restart(self) -> None:
        """A new browser process on the same profile, between sections: whatever the old one
        held (shared memory, caches, renderer processes) is given back."""
        self.close()
        self.__init__(self._chromium, self._profile)  # type: ignore[misc]

    def screenshot(self, path: Path) -> None:
        data = self.call("Page.captureScreenshot", {"format": "png"}, page=True)["data"]
        path.write_bytes(base64.b64decode(data))

    def close(self) -> None:
        """Close the tab, ask the browser to quit, then close the pipe and wait for it."""
        try:
            self.call("Target.closeTarget", {"targetId": self._target})
            self.call("Browser.close")
        except SystemExit, OSError:
            pass  # already gone: the pipe is closed below and the process waited for
        os.close(self._send_fd)
        try:
            self._process.wait(10)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        os.close(self._recv_fd)


# Page wider than the window? Both the document and the body are measured.
OVERFLOW = (
    "JSON.stringify([document.documentElement.scrollWidth, document.body.scrollWidth,"
    " document.documentElement.clientWidth])"
)


# Olay grubu above the fold: bottom edges (px) of the title, score, buttons and trail; the
# trail counts up to its finding bars. The page is opened at the top (scrollY 0).
ABOVE_FOLD = (
    "JSON.stringify([window.innerHeight, window.scrollY, ...['h1.title', '.score-box',"
    " '.remove-bar', '.trail-scroll'].map((s) => {"
    " const e = document.querySelector(s); return e ? e.getBoundingClientRect().bottom : 1e9;"
    " })])"
)

# Ayarlar: values whose top is below their name's top (dropped to the next line).
DROPPED_VALUES = (
    "JSON.stringify([...document.querySelectorAll('.facts .fact:not(.fact-long)')]"
    ".filter((f) => f.querySelector('dd').getBoundingClientRect().top"
    " > f.querySelector('dt').getBoundingClientRect().top + 2)"
    ".map((f) => f.querySelector('dd').textContent))"
)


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


TIMED_PAGES = (
    ("olay-grubu", "/olay-grubu?job={job}&no=1", "document.querySelector('.trail-events')"),
    ("bulgular", "/bulgular?job={job}", "document.querySelector('.finding-item')"),
    ("raporlar", "/raporlar?job={job}", "document.querySelector('.report-score')"),
)


def opening_times(browser: Browser, job: str) -> dict[str, float | None]:
    """Median of three openings per page, in seconds (None if a page never drew)."""
    result: dict[str, float | None] = {}
    for name, address, ready in TIMED_PAGES:
        runs = [browser.seconds_to_open(BASE + address.format(job=job), ready) for _ in range(3)]
        print(f"      {name}: runs {[None if r is None else round(r, 3) for r in runs]}")
        done = sorted(r for r in runs if r is not None)
        result[name] = done[1] if len(done) == 3 else None
    return result


EVENT_NAMES_CSV = (
    b"event_id,timestamp,source,asset_id,event_type,severity,actor\n"
    b"N1,2026-01-01T10:00:00Z,network,LAB-01,scan_detected,4,u1\n"
    b"N2,2026-01-01T10:00:10Z,web,LAB-01,web_error,4,u1\n"
    b"N3,2026-01-01T10:00:20Z,auth,LAB-01,privilege_change,4,u1\n"
)  # severity 4: CriticalSeverity makes three groups, one per type (K-132 check)
LEAK_WORDS = ("null", "undefined", "NaN", "[object")


def incident_list(job: str) -> list[dict[str, Any]]:
    url = f"{BASE}/api/v1/incidents?job_id={job}&limit=50"
    with urllib.request.urlopen(url, timeout=30) as response:
        items: list[dict[str, Any]] = json.load(response)["incidents"]
    return items


def number_of(listed: list[dict[str, Any]], actor: str, asset: str) -> int:
    """T-66: the group of ``actor`` on ``asset`` that starts at 2026-01-01 10:00."""
    return next(
        int(i["incident_no"])
        for i in listed
        if (i["actor"], i["asset_id"]) == (actor, asset)
        and i["first_ts"].startswith("2026-01-01T10:00")
    )


def t63_csv() -> bytes:
    """T-63 (K-128): 10.000 web_error for u1 on LAB-01, 5 ms apart."""
    start = datetime(2026, 1, 1, 10, tzinfo=UTC)
    rows = "".join(
        f"W{k:05d},{(start + timedelta(milliseconds=5 * k)).strftime('%Y-%m-%dT%H:%M:%S.%fZ')},"
        "web,LAB-01,web_error,2,u1\n"
        for k in range(10_000)
    )
    return ("event_id,timestamp,source,asset_id,event_type,severity,actor\n" + rows).encode()


REPORT_BUDGET_MB = 64
BUDGET_PAIRS = 600  # 600 x 144 rows read: 101 MB estimated (8 + 93, K-138)


def report_budget(browser: Browser, check: Any, shots: Path | None) -> None:
    """9. K-138: above the report budget Raporlar shows the API's message (no retry button,
    no broken page); Olay grubu and Bulgular of the same analysis still open."""
    header = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"
    rows = "".join(
        f"B{p:03d}-{i:02d},2026-01-03T10:00:{i:02d}Z,file,A{p:03d},file_changed,4,u{p:03d}\n"
        for p in range(BUDGET_PAIRS)
        for i in range(24)
    )
    job = upload("rapor_siniri.csv", (header + rows).encode())
    drawn = browser.open(
        f"{BASE}/raporlar?job={job}", 1280, 585, "document.querySelector('.state-error')"
    )
    shown = browser.evaluate("document.body.innerText") or ""
    check("budget raporlar: error drawn", drawn)
    check(
        "budget raporlar: the API's message with the numbers",
        "tahmini 101 MB bellek gerekiyor, sınır 64 MB" in shown
        and "CSV tabloları da aynı veriyi okuduğu için" in shown,
    )
    check("budget raporlar: code shown", "REPORT_TOO_LARGE" in shown)
    retry = browser.evaluate("!!document.querySelector('.state-error button')")
    check("budget raporlar: no retry button", not retry)
    check(
        "budget raporlar: the job picker stays",
        bool(browser.evaluate("!!document.querySelector('#picker-select')")),
    )
    found = sorted({m.group(0) for m in LEAKS.finditer(shown)})
    check(f"budget raporlar: no null/undefined/NaN/[object {found}", not found)
    doc, body, view = json.loads(browser.evaluate(OVERFLOW))
    check("budget raporlar: not wider than the window", max(doc, body) <= view)
    if shots is not None:
        browser.screenshot(shots / "k138_raporlar_1280x585.png")
    for name, address, ready in (
        ("olay-grubu", f"/olay-grubu?job={job}&no=1", ".trail-events"),
        ("bulgular", f"/bulgular?job={job}", ".finding-item"),
        ("genel-bakis", "/", ".incident-list"),
    ):
        ok = browser.open(BASE + address, 1280, 585, f"document.querySelector('{ready}')")
        check(f"budget {name}: still drawn", ok)


INVISIBLE_ACTOR = "alice\x00ops"
INVISIBLE_ASSET = "LAB\u200b"


def invisible_characters(browser: Browser, check: Any, shots: Path | None) -> None:
    """8. K-137: the shared vectors in the browser's visible.js; the values on the pages in
    visible form, never as raw invisible characters; the information notice; an ordinary
    backslash unchanged. With ``--shots`` Genel bakış and Olay grubu are saved at 1280x585."""
    vectors = (ROOT / "tests" / "fixtures" / "visible_vectors.json").read_text(encoding="utf-8")
    browser.open(f"{BASE}/ayarlar", 1280, 585, "document.querySelector('main')")
    got = browser.evaluate_promise(
        f"import('/static/js/visible.js').then(m => JSON.stringify({vectors}.cases"
        ".map(c => [m.visible(c.in), c.out])))"
    )
    pairs = json.loads(got)
    wrong = [p for p in pairs if p[0] != p[1]]
    check(f"visible.js matches the {len(pairs)} shared vectors {wrong[:2]}", not wrong)
    header = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"
    rows = "".join(
        f"V{i},2026-01-02T10:0{i}:00Z,auth,{INVISIBLE_ASSET},login_failed,2,{INVISIBLE_ACTOR}\n"
        for i in range(3)
    )
    job = upload("gorunmez.csv", (header + rows).encode())
    raw = ("\x00", "\u200b")
    for name, address, ready, expect in (
        ("genel-bakis", "/", ".notices", "Bilgi: 2 değerde görünmez karakter var"),
        (
            "olay-grubu",
            f"/olay-grubu?job={job}&no=1",
            ".trail-events",
            "alice\\x00ops / LAB\\u200b",
        ),
        ("bulgular", f"/bulgular?job={job}", ".finding-item", "3 başarısız giriş"),
        ("raporlar", f"/raporlar?job={job}", ".report-downloads", "invisible_characters"),
    ):
        drawn = browser.open(BASE + address, 1280, 585, f"document.querySelector('{ready}')")
        shown = browser.evaluate("document.body.innerText") or ""
        check(f"invisible {name}: drawn, shows {expect}", drawn and expect in shown)
        check(
            f"invisible {name}: no raw invisible character in the text",
            not any(c in shown for c in raw),
        )
        if name == "olay-grubu":
            check(
                "invisible olay-grubu: information notice",
                "Bilgi: bu grubun aktör ve varlık adında" in shown,
            )
            check(
                "invisible olay-grubu: no accusation",
                "saldırı" not in shown.partition("Bilgi:")[2][:300],
            )
        if name == "raporlar":
            check(
                "invisible raporlar: report line in visible form", "aktör: alice\\x00ops" in shown
            )
        doc, body, view = json.loads(browser.evaluate(OVERFLOW))
        check(f"invisible {name}: not wider than the window", max(doc, body) <= view)
        if shots is not None and name in ("genel-bakis", "olay-grubu"):
            browser.screenshot(shots / f"k137_{name}_1280x585.png")
    plain = upload(
        "ters_bolu.csv",
        (
            header + rows.replace(INVISIBLE_ACTOR, "SIRKET\\idil").replace(INVISIBLE_ASSET, "LAB")
        ).encode(),
    )
    browser.open(
        f"{BASE}/olay-grubu?job={plain}&no=1", 1280, 585, "document.querySelector('.trail-events')"
    )
    shown = browser.evaluate("document.body.innerText") or ""
    check(
        "ordinary backslash unchanged: SIRKET\\idil",
        "SIRKET\\idil / LAB" in shown and "SIRKET\\\\idil" not in shown,
    )
    check("ordinary backslash: no invisible notice", "görünmez karakter" not in shown)


def main() -> int:
    args = sys.argv[1:]
    chromium = args[args.index("--chromium") + 1] if "--chromium" in args else None
    chromium = chromium or shutil.which("chromium") or shutil.which("google-chrome")
    shots = Path(args[args.index("--shots") + 1]) if "--shots" in args else None
    timed = Path(args[args.index("--time") + 1]) if "--time" in args else None
    if chromium is None:
        print("chromium not found")
        return 2
    failures: list[str] = []

    def check(label: str, ok: bool) -> None:
        print(("ok    " if ok else "FAIL  ") + label)
        if not ok:
            failures.append(label)

    # Not in /tmp: on this machine it is memory (tmpfs); the Chromium profiles are ~150 MB.
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="prooftrail-ui-check-", dir=SCRATCH) as tmp:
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
            # 5. new plugins (K-124, K-125): findings on the pages, layout at two window sizes
            inputs = ROOT / "tests" / "fixtures" / "inputs"
            new_plugins = (
                ("t58", "t58_mass_file_change.csv", "76,22", "60 sn içinde 20 dosya değişikliği."),
                ("t59", "t59_source_escalation.csv", "81,00", "120 sn içinde auth → app → file"),
                ("t60", "t60_escalation_to_critical.csv", "88,00", "sn içinde auth → app → file"),
                ("t61", "t61_escalation_and_mass_change.csv", "90,49", "dosya değişikliği"),
                ("t62", "t62_thirty_web_errors.csv", "67,50", "60 sn içinde 30 web hatası."),
                ("t63", "t63_ten_thousand_web_errors.csv", "67,50", "web hatası"),
                ("t64", "t64_scan_alerts.csv", "52,50", "2 tarama uyarısı."),
                (
                    "t65",
                    "t65_service_account_privilege.csv",
                    "17,50",
                    "Servis hesabıyla 1 yetki değişikliği.",
                ),
                (
                    "t69",
                    "t69_new_account_privilege.csv",
                    "81,00",
                    "Hesap açıldıktan 158 sn sonra ilk yetki değişikliği.",
                ),
            )
            browser = Browser(chromium, folder / "chromium-cdp")
            try:
                for test, file, score, text in new_plugins:
                    data = t63_csv() if test == "t63" else (inputs / file).read_bytes()
                    job = upload(file, data)
                    for name, address, ready, expect in (
                        # a medium group is not among the top groups of earlier files; the
                        # recent analyses list shows its file name instead
                        (
                            "genel-bakis",
                            "/",
                            "document.querySelector('.incident-list')",
                            file if test in ("t62", "t63", "t64", "t65", "t69") else score,
                        ),
                        (
                            "olay-grubu",
                            f"/olay-grubu?job={job}&no=1",
                            "document.querySelector('.trail-events')",
                            score,
                        ),
                        (
                            "bulgular",
                            f"/bulgular?job={job}",
                            "document.querySelector('.finding-item')",
                            text,
                        ),
                    ):
                        label = f"{test} {address}"
                        for width, height in ((1280, 585), (390, 844)):
                            drawn = browser.open(BASE + address, width, height, ready)
                            check(f"{label} {width}x{height}: page drawn", drawn)
                            shown = browser.evaluate("document.body.innerText")
                            check(f"{label} {width}x{height}: shows {expect}", expect in shown)
                            found = sorted({m.group(0) for m in LEAKS.finditer(shown)})
                            check(f"{label} {width}x{height}: no leaks {found}", not found)
                            doc, body, view = json.loads(browser.evaluate(OVERFLOW))
                            check(
                                f"{label} {width}x{height}: not wider than the window"
                                f" ({doc}/{body} <= {view})",
                                max(doc, body) <= view,
                            )
                            if name == "olay-grubu" and width == 1280:
                                view_h, top, *bottoms = json.loads(browser.evaluate(ABOVE_FOLD))
                                check(
                                    f"{label} 1280x585: title, score, buttons and trail without"
                                    f" scrolling ({', '.join(f'{b:.0f}' for b in bottoms)}"
                                    f" <= {view_h})",
                                    top == 0 and max(bottoms) <= view_h,
                                )
                                title = browser.evaluate(
                                    "document.querySelector('h1.title').innerText"
                                )
                                check(
                                    f"{label}: no signal sentence in the title {title!r}",
                                    not any(w in title for w in ("sinyal", "(Q)", "(F)")),
                                )
                                browser.evaluate("document.getElementById('tab-analysis').click()")
                                why = browser.evaluate("document.getElementById('layer').innerText")
                                frequency = test in ("t58", "t62", "t63")
                                severity_only = {"t64": "3", "t65": "1"}
                                reason = (
                                    f"En yüksek severity {severity_only[test]} / 4"
                                    if test in severity_only
                                    else "En yoğun pencerede"
                                    if frequency
                                    else "Sıra sinyali:"
                                )
                                check(f"{label}: Analiz names the score's source", reason in why)
                            if test == "t61" and name == "olay-grubu":
                                # control: the check must see a page that is too wide
                                wide = browser.evaluate(
                                    "const d = document.createElement('div');"
                                    " d.style.width = '3000px'; d.style.height = '1px';"
                                    " document.body.append(d);" + OVERFLOW
                                )
                                doc, body, view = json.loads(wide)
                                check(
                                    f"{label} {width}x{height}: a 3000 px element is caught",
                                    max(doc, body) > view,
                                )
                                browser.open(BASE + address, width, height, ready)
                            if shots is not None and width == 1280:
                                shots.mkdir(parents=True, exist_ok=True)
                                browser.screenshot(shots / f"{test}-{name}-1280x585.png")
                for width, height in ((1280, 585), (390, 844)):
                    drawn = browser.open(
                        BASE + "/ayarlar", width, height, "document.querySelector('.facts')"
                    )
                    dropped = json.loads(browser.evaluate(DROPPED_VALUES))
                    check(
                        f"/ayarlar {width}x{height}: values beside their names {dropped}",
                        drawn and not dropped,
                    )
                    if shots is not None and width == 1280:
                        browser.screenshot(shots / "ayarlar-1280x585.png")
                browser.restart()  # a fresh browser per section (memory on a 4 GB machine)
                # 7. other groups on the same asset (K-131): five rows, the rest counted, the note
                near_job = upload(
                    "t66_same_asset.csv", (inputs / "t66_same_asset.csv").read_bytes()
                )
                listed = incident_list(near_job)
                base_no = number_of(listed, "u1", "LAB-01")
                for width, height in ((1280, 585), (390, 844)):
                    browser.open(
                        f"{BASE}/olay-grubu?job={near_job}&no={base_no}",
                        width,
                        height,
                        "document.querySelector('.near')",
                    )
                    link = browser.evaluate(
                        "(document.querySelector('.score-near') || {}).textContent || ''"
                    )
                    label = f"t66 olay-grubu {width}x{height}"
                    check(
                        f"{label}: link beside the score note {link!r}",
                        link == "Aynı makinede 7 grup daha var",
                    )
                    if width == 1280:
                        view_h, top, *bottoms = json.loads(browser.evaluate(ABOVE_FOLD))
                        check(
                            f"{label}: title, score, link, buttons and trail without scrolling"
                            f" ({', '.join(f'{b:.0f}' for b in bottoms)} <= {view_h})",
                            top == 0 and max(bottoms) <= view_h,
                        )
                        browser.evaluate("document.querySelector('.score-near').click()")
                        time.sleep(0.5)
                        near_top = browser.evaluate(
                            "document.querySelector('.near').getBoundingClientRect().top"
                        )
                        check(
                            f"{label}: the link moves down to the section (top {near_top:.0f})",
                            0 <= near_top < 60,
                        )
                    rows = browser.evaluate("document.querySelectorAll('.near-row').length")
                    text = browser.evaluate("document.querySelector('.near').innerText")
                    check(f"{label}: five rows, the rest counted ({rows})", rows == 5)
                    check(f"{label}: '2 grup daha'", "2 grup daha" in text)
                    check(f"{label}: the not-proven note", "kanıtlanmış değildir" in text)
                    check(
                        f"{label}: gaps as text",
                        "30 dk sonra" in text and "aynı zaman aralığında" in text,
                    )
                    check(f"{label}: no leaks", not any(w in text for w in LEAK_WORDS))
                    doc, body, view = json.loads(browser.evaluate(OVERFLOW))
                    check(
                        f"{label}: not wider than the window ({doc}/{body} <= {view})",
                        max(doc, body) <= view,
                    )
                    if shots is not None and width == 1280:
                        browser.evaluate(
                            "document.querySelector('.near').scrollIntoView({block: 'start'})"
                        )
                        time.sleep(0.3)
                        browser.screenshot(shots / "t66-olay-grubu-near-1280x585.png")
                lone_no = number_of(listed, "u1", "LAB-02")
                browser.open(
                    f"{BASE}/olay-grubu?job={near_job}&no={lone_no}",
                    1280,
                    585,
                    "document.querySelector('.layers')",
                )
                check(
                    "t66 olay-grubu: no section and no link when no other group is near",
                    not browser.evaluate(
                        "!!document.querySelector('.near')"
                        " || !!document.querySelector('.score-near')"
                    ),
                )
                # K-132: Turkish names of the new event types; the raw type stays below
                names = upload("t66_event_names.csv", EVENT_NAMES_CSV)
                found_labels: list[str] = []
                found_ids = ""
                for no in (1, 2, 3):
                    browser.open(
                        f"{BASE}/olay-grubu?job={names}&no={no}",
                        1280,
                        585,
                        "document.querySelector('.trail-events')",
                    )
                    found_labels += json.loads(
                        browser.evaluate(
                            "JSON.stringify([...document.querySelectorAll('.ev-label')]"
                            ".map(e => e.textContent))"
                        )
                    )
                    found_ids += browser.evaluate(
                        "[...document.querySelectorAll('.ev-ids')]"
                        ".map(e => e.textContent).join(' ')"
                    )
                labels, ids = json.dumps(sorted(found_labels), ensure_ascii=False), found_ids
                check(
                    f"event names in Turkish {labels}",
                    sorted(found_labels) == ["Tarama uyarısı", "Web hatası", "Yetki değişti"],
                )
                check(
                    "raw event types stay below the names",
                    all(t in ids for t in ("scan_detected", "web_error", "privilege_change")),
                )
                browser.restart()
                # 6. the 10.000-evidence finding: bounded trail, opening times
                big = upload("t63_ten_thousand_web_errors.csv", t63_csv())
                browser.open(f"{BASE}/olay-grubu?job={big}&no=1", 1280, 585, TIMED_PAGES[0][2])
                shown_events = browser.evaluate(
                    "document.querySelectorAll('.trail-events .ev:not(.ev-hidden)').length"
                )
                check(
                    f"t63 olay-grubu: at most 12 trail events ({shown_events})", shown_events <= 12
                )
                browser.open(f"{BASE}/raporlar?job={big}", 1280, 585, TIMED_PAGES[2][2])
                shown = browser.evaluate("document.body.innerText")
                check("t63 raporlar: report preview drawn with 67,50", "67,50" in shown)
                doc, body, view = json.loads(browser.evaluate(OVERFLOW))
                check(
                    f"t63 raporlar: not wider than the window ({doc}/{body} <= {view})",
                    max(doc, body) <= view,
                )
                for name, seconds in opening_times(browser, big).items():
                    check(
                        f"t63 {name}: drawn (opening {seconds} s, median of 3)", seconds is not None
                    )
                if timed is not None:
                    other = upload(timed.name, timed.read_bytes())
                    for name, seconds in opening_times(browser, other).items():
                        print(f"      time {timed.name} {name}: {seconds} s (median of 3)")
                browser.restart()
                invisible_characters(browser, check, shots)
                browser.restart()
                report_budget(browser, check, shots)
            finally:
                browser.close()
        finally:
            server.should_exit = True
            thread.join(10)
            application.shutdown()
    print("all checks passed" if not failures else f"{len(failures)} check(s) failed")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
