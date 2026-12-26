"""T-28 (US-07; K-32, K-39): a new plugin added only through config.toml is loaded, produces a
finding and its signal reaches the score. The plugin is defined here, in the test; nothing under
src/ knows it. The application is started exactly as the entry point starts it (start_or_exit).

Expected values were worked out by hand before the test was run (K-46):
  without the plugin: S = 2/4, F (n = 3) = 1 - 2^-1   = 0.5,      Q = 1 -> 80.50 (as T-04)
  with the plugin:    S = 2/4, F (n = 4) = 1 - 2^-1.5 ≈ 0.646447, Q = 1 -> 82.40
"""

from collections.abc import Callable, Iterator, Sequence
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from prooftrail.core.startup import Application, start_or_exit
from prooftrail.domain import (
    Event,
    FileFormat,
    Finding,
    JobStatus,
    ReportFormat,
    Signal,
    SignalType,
    Window,
)
from prooftrail.plugins.base import PluginConfig
from tests.integration.core_support import GUIDE, REAL_PLUGINS, config_text, wait_until
from tests.support import ROOT

ATTEMPTS = ("login_failed", "login_success")


class AuthAttemptBurst:
    """Every login attempt (failed or successful) of one actor on one asset. A window holds at
    least ``failed_login_threshold`` attempts within ``window_seconds``; one finding per
    (actor, asset) with FREQUENCY n = the densest window. A test plugin, not a product rule."""

    name = "AuthAttemptBurst"
    version = "0.1.0"
    importance = "Kısa sürede çok sayıda giriş denemesi yapılmıştır (T-28 deneme eklentisi)."
    missing_context: tuple[str, ...] = ("Denemelerin aynı kişiden gelip gelmediği bilinmiyor.",)

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        groups: dict[tuple[str, str], list[Event]] = {}
        for event in events:  # already sorted by (timestamp, event_id)
            if event.event_type in ATTEMPTS:
                groups.setdefault((event.actor, event.asset_id), []).append(event)
        span = timedelta(seconds=config.window_seconds)
        findings = []
        for (actor, asset_id), attempts in sorted(groups.items()):
            windows: list[Window] = []
            members: set[int] = set()
            last_j = -1
            for i, first in enumerate(attempts):
                j = i
                while j + 1 < len(attempts) and attempts[j + 1].timestamp <= first.timestamp + span:
                    j += 1
                if j - i + 1 >= config.failed_login_threshold and j > last_j:
                    last_j = j
                    members.update(range(i, j + 1))
                    end = attempts[j]
                    windows.append(
                        Window(
                            first.event_id, end.event_id, first.timestamp, end.timestamp, j - i + 1
                        )
                    )
            if not windows:
                continue
            findings.append(
                Finding(
                    plugin_name=self.name,
                    plugin_version=self.version,
                    actor=actor,
                    asset_id=asset_id,
                    signal=Signal(SignalType.FREQUENCY, max(w.count for w in windows)),
                    contributing_event_ids=tuple(attempts[k].event_id for k in sorted(members)),
                    context_event_ids=(),
                    windows=tuple(windows),
                    description=f"{len(members)} giriş denemesi.",
                    missing_context=self.missing_context,
                    importance=self.importance,
                )
            )
        return findings


NEW_PLUGIN = f"{__name__}:AuthAttemptBurst"


@pytest.fixture
def start(tmp_path: Path) -> Iterator[Callable[[str, Sequence[str]], Application]]:
    apps: list[Application] = []

    def run(folder: str, plugins: Sequence[str]) -> Application:
        """Writes only a config.toml (the repository one with another plugin list) and starts
        the application from it, as ``python -m prooftrail --config`` does."""
        config = tmp_path / folder / "config.toml"
        config.parent.mkdir()
        config.write_text(config_text(config.parent / "prooftrail.db", plugins), encoding="utf-8")
        app = start_or_exit(config)
        apps.append(app)
        return app

    yield run
    for app in apps:
        app.shutdown()


def analyse_guide(app: Application) -> str:
    upload = app.service.new_upload_path()
    upload.write_bytes(GUIDE.read_bytes())
    job_id = app.service.create_job(upload, GUIDE.name, FileFormat.CSV)
    finished = (JobStatus.COMPLETED, JobStatus.FAILED)
    wait_until(lambda: app.service.job_status(job_id).status in finished, what=job_id)
    assert app.service.job_status(job_id).status is JobStatus.COMPLETED
    return job_id


def test_t28_plugin_added_by_config_only_finds_and_scores(
    start: Callable[[str, Sequence[str]], Application],
) -> None:
    before = start("before", REAL_PLUGINS)
    after = start("after", (*REAL_PLUGINS, NEW_PLUGIN))

    old = before.db.load_analysis(analyse_guide(before))
    job_id = analyse_guide(after)
    new = after.db.load_analysis(job_id)

    # Loaded from the configuration and recorded in the job's versions (K-80) and config_hash.
    record = after.service.job_status(job_id)
    assert "AuthAttemptBurst@0.1.0" in (record.rule_set_version or "")
    assert after.settings.config_hash != before.settings.config_hash

    # It produces a finding ...
    ours = [f for f in new.correlation.findings if f.plugin_name == "AuthAttemptBurst"]
    assert len(ours) == 1
    assert ours[0].signal == Signal(SignalType.FREQUENCY, 4)
    assert ours[0].contributing_event_ids == ("E01", "E02", "E03", "E04")
    assert ours[0].context_event_ids == ()

    # ... that joins the existing incident (shared evidence) and raises its score through F.
    assert [r.score for r in old.risk.incidents] == [Decimal("80.50")]
    assert len(new.correlation.incidents) == 1
    assert len(new.correlation.incidents[0].finding_nos) == 3
    (risk,) = new.risk.incidents
    assert risk.score == Decimal("82.40")
    assert risk.f.contributing == ("E01", "E02", "E03", "E04")
    assert risk.score_without_f == Decimal("74.00")
    assert risk.s.value == old.risk.incidents[0].s.value
    assert risk.q.value == old.risk.incidents[0].q.value

    # The report shows it too (JSON, verification layer).
    report = after.service.report(job_id, ReportFormat.JSON)
    assert b"AuthAttemptBurst" in report


def test_t28_nothing_under_src_knows_the_new_plugin() -> None:
    """The plugin lives outside the package and no source file names it."""
    assert not Path(__file__).resolve().is_relative_to(ROOT / "src")
    for source in sorted((ROOT / "src").rglob("*.py")):
        text = source.read_text(encoding="utf-8")
        assert "AuthAttemptBurst" not in text, source
        assert "test_t28_config_plugin" not in text, source
