"""WebErrorBurst and the shared burst body (K-128, §6.10)."""

import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.domain import Event, Finding, Signal, SignalType
from prooftrail.plugins.mass_file_change import MassFileChange, describe
from prooftrail.plugins.web_error_burst import WebErrorBurst
from prooftrail.plugins.windows import find_bursts, group_by_actor_asset
from tests.support import ROOT

CONFIG = load_config(ROOT / "config.toml").analysis  # 60 s, 30 web_error
T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)


def ev(eid: str, second: float, etype: str = "web_error", actor: str = "u1") -> Event:
    return Event(eid, T0 + timedelta(seconds=second), "web", "LAB-01", etype, 2, actor)


def errors(count: int, step: float = 2, start: int = 0) -> list[Event]:
    return [ev(f"W{start + k:05d}", start + k * step) for k in range(count)]


def run(events: list[Event]) -> list[tuple[int | None, int]]:
    findings = run_analysis(events, [WebErrorBurst()], CONFIG)
    assert all(f.signal.type is SignalType.FREQUENCY and not f.context_event_ids for f in findings)
    return [(f.signal.n, len(f.contributing_event_ids)) for f in findings]


def test_threshold_29_30_31() -> None:
    assert run(errors(29)) == []
    assert run(errors(30)) == [(30, 30)]
    assert run(errors(31, step=1.9)) == [(31, 31)]


def test_window_end_is_included_one_second_later_is_not() -> None:
    assert run([*errors(29, step=1), ev("LAST", 60)]) == [(30, 30)]
    assert run([*errors(29, step=1), ev("LAST", 61)]) == []


def test_only_web_error_counts() -> None:
    for other in ("Web_Error", "web_error_x", "login_failed", "wazuh:31151", "file_changed"):
        assert run([replace(e, event_type=other) for e in errors(30)]) == []
    split = [replace(e, actor="u2") if k % 2 else e for k, e in enumerate(errors(40))]
    assert run(split) == []


def test_description_and_texts() -> None:
    (one,) = run_analysis(errors(30), [WebErrorBurst()], CONFIG)
    assert one.description == "60 sn içinde 30 web hatası."
    (chained,) = run_analysis(errors(120, step=1), [WebErrorBurst()], CONFIG)
    assert chained.description == (
        f"60 sn içinde 61 web hatası (en yoğun pencere; toplam {len(chained.windows)} pencere)."
    )
    text = one.importance + " ".join(one.missing_context)
    assert all(w in text for w in ("bozuk", "silinmiş", "izleme botu", "istemci"))


def test_row_order_does_not_change_the_result() -> None:
    events = [*errors(40, step=1), *errors(35, step=1.5, start=900)]
    expected = run(events)
    rng = random.Random(128)
    for _ in range(10):
        rng.shuffle(events)
        assert run(events) == expected


def _old_mass_file_change(events: list[Event]) -> list[Finding]:
    """MassFileChange.analyze as it was before the shared body (commit cab213d)."""
    plugin = MassFileChange()
    window, threshold = CONFIG.file_change_window_seconds, CONFIG.file_change_threshold
    findings: list[Finding] = []
    for (actor, asset_id), changed in group_by_actor_asset(events, "file_changed").items():
        for burst in find_bursts(changed, window, threshold):
            findings.append(
                Finding(
                    plugin_name=plugin.name,
                    plugin_version=plugin.version,
                    actor=actor,
                    asset_id=asset_id,
                    signal=Signal(SignalType.FREQUENCY, burst.n),
                    contributing_event_ids=tuple(e.event_id for e in burst.events),
                    context_event_ids=(),
                    windows=burst.windows,
                    description=describe(window, burst.n, len(burst.windows)),
                    missing_context=plugin.missing_context,
                    importance=plugin.importance,
                )
            )
    return findings


def test_mass_file_change_is_unchanged_by_the_shared_body() -> None:
    rng = random.Random(124)
    for _ in range(200):
        events = [
            Event(
                f"E{k}", T0 + timedelta(seconds=rng.randrange(400)), "file",
                rng.choice(("A", "B")), rng.choice(("file_changed", "file_changed", "x")),
                rng.randrange(5), rng.choice(("u1", "u2")),
            )
            for k in range(rng.randrange(10, 80))
        ]  # fmt: skip
        assert MassFileChange().analyze(events, CONFIG) == _old_mass_file_change(events)
    assert MassFileChange.version == "1.0.0"


def test_t63_ten_thousand_errors_one_finding(tmp_path: Path) -> None:
    """T-63 is generated here and never stored (K-128)."""
    events = [ev(f"W{k:05d}", k * 0.005) for k in range(10_000)]
    (finding,) = run_analysis(events, [WebErrorBurst()], CONFIG)
    assert len(finding.contributing_event_ids) == 10_000 and finding.signal.n == 10_000
