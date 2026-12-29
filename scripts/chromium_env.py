"""How the local check scripts start headless Chromium (ui_check.py, measure_pages.py).

On this machine ``/tmp`` is tmpfs, that is memory. Debian's ``/usr/bin/chromium`` adds
``--disable-dev-shm-usage`` when ``/dev/shm`` is smaller than 3.8 GB
(``/etc/chromium.d/dev-shm``); Chromium then puts its shared memory under ``$TMPDIR`` or
``/tmp``, as deleted files it keeps open (``.org.chromium.Chromium.*``). A long run filled
1.6 GB of ``/tmp`` with them and the 4 GB machine froze. So ``TMPDIR`` points to a folder on
disk (under ``data/external/tmp``, out of git), and the browser's own background work is
turned off: component updates, background networking (variations, safe-browsing lists, …),
sync, default apps, extensions and the first-run steps. None of it is needed for a page check.
"""

import atexit
import os
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / "data" / "external" / "tmp"

QUIET_FLAGS = (
    "--disable-component-update",
    "--disable-background-networking",
    "--disable-sync",
    "--disable-default-apps",
    "--disable-extensions",
    "--no-first-run",
)


# Chromium puts a Unix socket (``org.chromium.Chromium.XXXXXX/SingletonSocket``) in TMPDIR;
# such a path may be at most 107 bytes, so the folder is short and right under SCRATCH.
SOCKET_TAIL = len("/org.chromium.Chromium.XXXXXX/SingletonSocket")
SOCKET_MAX = 107


def chromium_env() -> dict[str, str]:
    """The environment for one Chromium: ``TMPDIR`` (and its spellings) in a new short folder
    under SCRATCH, removed when the script ends."""
    SCRATCH.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="cr", dir=SCRATCH)
    if len(os.fsencode(tmp)) + SOCKET_TAIL > SOCKET_MAX:
        raise SystemExit(f"Chromium's TMPDIR is too long for its socket: {tmp}")
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    return {**os.environ, "TMPDIR": tmp, "TMP": tmp, "TEMP": tmp}
