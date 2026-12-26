"""Running the API in one process: ``python -m prooftrail`` (K-119).

Order: logging → ``start_or_exit`` (K-106; exit codes 2 and 3) → uvicorn → graceful shutdown
(K-101) → exit 0.

* One process, one worker: the startup lock (K-62) would stop a second process anyway.
* ``proxy_headers=False``: X-Forwarded-For/Proto are not trusted. ``server_header=False``.
  uvicorn's access log is off and its log configuration is not installed (``log_config=None``):
  the application's own log lines follow K-105. python-multipart's warnings, which may quote a
  byte of the body, are not shown.
* Signals: uvicorn restores the previous handlers after serving and raises the captured signal
  again (``uvicorn/server.py``, ``capture_signals``). With the default SIGTERM handler that
  would end the process before ``Application.shutdown`` runs, so a no-op handler is installed
  first. After uvicorn has stopped (it lets running requests finish), the job service shuts
  down: queued jobs -> INTERRUPTED, the running job closes at its next step, the lock is freed.
"""

import argparse
import logging
import signal
from pathlib import Path
from types import FrameType

import uvicorn

from prooftrail.api.app import create_app
from prooftrail.core import Application, configure_logging, get_logger, log_event, start_or_exit

GRACEFUL_SECONDS = 30  # how long uvicorn waits for open requests at shutdown

_log = get_logger("api")


def _after_serving(sig: int, frame: FrameType | None) -> None:
    """Receives the signal uvicorn raises again once it has stopped (see module doc)."""


def uvicorn_config(application: Application) -> uvicorn.Config:
    server = application.settings.server
    return uvicorn.Config(
        create_app(application),
        host=server.host,
        port=server.port,
        workers=1,
        lifespan="off",
        proxy_headers=False,
        server_header=False,
        access_log=False,
        log_config=None,
        timeout_graceful_shutdown=GRACEFUL_SECONDS,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m prooftrail")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    args = parser.parse_args(argv)
    configure_logging()
    logging.getLogger("python_multipart").setLevel(logging.CRITICAL)
    application = start_or_exit(args.config)
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, _after_serving)
        settings = application.settings.server
        log_event(
            _log, logging.INFO, "server_starting", host=settings.host, port=str(settings.port)
        )
        uvicorn.Server(uvicorn_config(application)).run()
    finally:
        application.shutdown()
        log_event(_log, logging.INFO, "server_stopped")
    return 0
