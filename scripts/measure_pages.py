"""Page open times of the web interface on the 10 MiB analysis (data set (a), K-57, K-122).

Starts the application with the database of ``measure_ui.py`` (the same (a) analysis, created
if missing), serves it with the real uvicorn configuration, and opens every page in headless
Chromium through the DevTools protocol. A page counts as open when its data is drawn: the page
writes ``data-ready`` on its main element after its first data request has been rendered.
Times are from navigation start to that moment, read inside the page (``performance.now()``);
the bytes are the API responses the page downloaded until then. Each page is opened ``runs``
times in a fresh tab; the first opening of Raporlar builds the report preview (K-121 cache).

Local only (needs Chromium); not part of pytest or CI. No new dependency: the WebSocket client
for the DevTools protocol is a minimal standard-library one below.

Usage: PYTHONPATH=src:scripts .venv/bin/python scripts/measure_pages.py [runs] [--keep DIR]
"""

import base64
import json
import os
import shutil
import socket
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

import uvicorn
from chromium_env import QUIET_FLAGS, SCRATCH, chromium_env
from measure_ui import analysed_job, config_text

from prooftrail.api.server import uvicorn_config
from prooftrail.config import parse_config
from prooftrail.core.startup import start_application

PORT = 18766
DEVTOOLS = 18767
BASE = f"http://127.0.0.1:{PORT}"
TIMEOUT = 60.0


class DevTools:
    """A minimal WebSocket client (RFC 6455, text frames) for one DevTools target."""

    def __init__(self, url: str) -> None:
        rest = url.removeprefix("ws://")
        host_port, path = rest.split("/", 1)
        host, port = host_port.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=TIMEOUT)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(
            (
                f"GET /{path} HTTP/1.1\r\nHost: {host_port}\r\nUpgrade: websocket\r\n"
                f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            ).encode()
        )
        head = b""
        while b"\r\n\r\n" not in head:
            head += self.sock.recv(1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise RuntimeError("WebSocket handshake failed")
        self.next_id = 0

    def _recv_exact(self, n: int) -> bytes:
        data = b""
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise ConnectionError("DevTools closed")
            data += chunk
        return data

    def _frame(self) -> tuple[int, bytes]:
        first, second = self._recv_exact(2)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._recv_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._recv_exact(8))[0]
        return first & 0x0F, self._recv_exact(length)

    def _message(self) -> dict[str, Any]:
        opcode, data = self._frame()
        while not data or opcode not in (1, 0):
            opcode, data = self._frame()
        message: dict[str, Any] = json.loads(data)
        return message

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        self.next_id += 1
        payload = json.dumps({"id": self.next_id, "method": method, "params": params}).encode()
        mask = os.urandom(4)
        header = bytes([0x81])
        n = len(payload)
        if n < 126:
            header += bytes([0x80 | n])
        elif n < 65536:
            header += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            header += bytes([0x80 | 127]) + struct.pack(">Q", n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(header + mask + masked)
        while True:
            message = self._message()
            if message.get("id") == self.next_id:
                result: dict[str, Any] = message.get("result", {})
                return result

    def evaluate(self, expression: str) -> Any:
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True)
        return result.get("result", {}).get("value")

    def close(self) -> None:
        self.sock.close()


READY = (
    "(() => { const n = document.querySelector('[data-ready]');"
    " if (!n) return null;"
    " const api = performance.getEntriesByType('resource').filter(r => r.name.includes('/api/'));"
    " return { state: n.dataset.ready, ms: performance.now(),"
    " bytes: api.reduce((s, r) => s + r.encodedBodySize, 0), requests: api.length }; })()"
)


def open_page(path: str) -> dict[str, Any]:
    with urllib.request.urlopen(
        urllib.request.Request(f"http://127.0.0.1:{DEVTOOLS}/json/new?about:blank", method="PUT"),
        timeout=TIMEOUT,
    ) as response:
        target = json.load(response)
    tab = DevTools(target["webSocketDebuggerUrl"])
    try:
        tab.call("Page.enable")
        tab.call("Network.setCacheDisabled", cacheDisabled=False)
        tab.call("Page.navigate", url=BASE + path)
        deadline = time.monotonic() + TIMEOUT
        while time.monotonic() < deadline:
            value = tab.evaluate(READY)
            if value:
                if value["state"] != "true":
                    raise RuntimeError(f"{path}: page shows an error")
                return dict(value)
            time.sleep(0.01)
        raise TimeoutError(path)
    finally:
        tab.close()
        urllib.request.urlopen(
            f"http://127.0.0.1:{DEVTOOLS}/json/close/{target['id']}", timeout=TIMEOUT
        ).close()


def main() -> None:
    args = sys.argv[1:]
    keep = Path(args[args.index("--keep") + 1]) if "--keep" in args else None
    numbers = [a for a in args if a.isdigit()]
    runs = int(numbers[0]) if numbers else 3
    chromium = shutil.which("chromium") or shutil.which("google-chrome")
    if chromium is None:
        raise SystemExit("chromium not found")
    SCRATCH.mkdir(parents=True, exist_ok=True)  # not /tmp: tmpfs on this machine
    with tempfile.TemporaryDirectory(prefix="prooftrail-pages-", dir=SCRATCH) as tmp:
        folder = keep or Path(tmp)
        folder.mkdir(parents=True, exist_ok=True)
        text = config_text(folder / "prooftrail.db").replace("port = 8000", f"port = {PORT}", 1)
        application = start_application(parse_config(text))
        job_id, _ = analysed_job(application, folder)
        server = uvicorn.Server(uvicorn_config(application))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.05)
        browser = subprocess.Popen(
            [
                chromium,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                f"--remote-debugging-port={DEVTOOLS}",
                f"--user-data-dir={Path(tmp) / 'chromium'}",
                "--window-size=1440,900",
                *QUIET_FLAGS,
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=chromium_env(),  # TMPDIR not in /tmp (tmpfs)
        )
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{DEVTOOLS}/json/version").close()
                    break
                except OSError:
                    time.sleep(0.1)
            job = f"job={job_id}"
            pages = [
                ("Genel bakış", "/"),
                ("Olay grupları", "/olay-gruplari"),
                ("Olay grubu (174.761 olay)", f"/olay-grubu?{job}&no=1"),
                ("Analizler", "/analizler"),
                ("Bulgular", f"/bulgular?{job}"),
                ("Raporlar", f"/raporlar?{job}"),
                ("Ayarlar", "/ayarlar"),
                ("Yeni analiz", "/yeni-analiz"),
            ]
            open_page("/ayarlar")  # browser warm-up (fonts, modules); not reported
            print(f"job {job_id}; {runs} openings per page, ms from navigation start")
            print(f"{'page':28} {'first':>7} {'median':>7} {'max':>7}  API bytes (requests)")
            for name, path in pages:
                results = [open_page(path) for _ in range(runs)]
                ms = [r["ms"] for r in results]
                print(
                    f"{name:28} {ms[0]:7.0f} {statistics.median(ms):7.0f} {max(ms):7.0f}"
                    f"  {results[-1]['bytes']:,} ({results[-1]['requests']})"
                )
        finally:
            browser.terminate()
            browser.wait(10)
            server.should_exit = True
            thread.join(10)
            application.shutdown()


if __name__ == "__main__":
    main()
