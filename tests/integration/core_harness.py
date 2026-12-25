"""Run the core as a real, separate application process for the lock and crash tests.

  python -m tests.integration.core_harness <config.toml> <ready.json> [upload ...]

Starts the application exactly as the entry point will (``start_or_exit``: message on stderr
and exit code 2 or 3 on failure), submits the given files as jobs, writes the job ids to
<ready.json> (atomically) and waits. SIGTERM -> graceful shutdown, exit code 0. SIGKILL is the
crash. The API is not involved (later part of session 3).
"""

import json
import os
import shutil
import signal
import sys
import threading
from pathlib import Path

from prooftrail.core.startup import start_or_exit
from prooftrail.domain import FileFormat
from prooftrail.logging_setup import configure_logging


def main(argv: list[str]) -> int:
    config, ready, sources = Path(argv[0]), Path(argv[1]), [Path(a) for a in argv[2:]]
    configure_logging()
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda signum, frame: stop.set())
    app = start_or_exit(config)
    job_ids = []
    for source in sources:
        target = app.service.new_upload_path()
        shutil.copyfile(source, target)
        fmt = FileFormat(source.suffix.lstrip("."))
        job_ids.append(app.service.create_job(target, source.name, fmt))
    partial = ready.with_suffix(".partial")
    partial.write_text(json.dumps({"pid": os.getpid(), "job_ids": job_ids}), encoding="utf-8")
    partial.replace(ready)
    while not stop.wait(0.05):
        pass
    app.shutdown()
    print("stopped", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
