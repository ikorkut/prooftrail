"""A plugin that holds a job in ``running`` until the test releases it (core and process tests).

The gate is a folder named by the PROOFTRAIL_TEST_GATE environment variable, so it works the
same in the test process and in a separate application process:

  <gate>/started   one line is appended each time a job reaches this plugin
  <gate>/release   created by the test; from then on every job passes

Without the variable the plugin passes at once. It never produces findings.
"""

import os
import time
from collections.abc import Sequence
from pathlib import Path

from prooftrail.domain import Event, Finding
from prooftrail.plugins.base import PluginConfig

GATE_ENV = "PROOFTRAIL_TEST_GATE"
TIMEOUT_SECONDS = 120.0  # a forgotten release fails the job instead of hanging the test run


class Blocking:
    name = "Blocking"
    version = "1.0.0"
    missing_context: tuple[str, ...] = ()
    importance = "i"

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        gate = os.environ.get(GATE_ENV)
        if gate:
            folder = Path(gate)
            with (folder / "started").open("a", encoding="utf-8") as fh:
                fh.write("x\n")
            deadline = time.monotonic() + TIMEOUT_SECONDS
            while not (folder / "release").exists():
                if time.monotonic() > deadline:
                    raise TimeoutError("gate was never released")
                time.sleep(0.01)
        return []


def started_count(gate: Path) -> int:
    path = gate / "started"
    return len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0


def release(gate: Path) -> None:
    (gate / "release").touch()
