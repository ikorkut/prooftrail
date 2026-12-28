"""SourceEscalation details beyond the fixtures (K-125, §6.9).

Besides the rules and their boundaries, the chain choice is compared with a plain brute
force on small random files (fixed seed, no new dependency): every chain is listed, the
same rule picks from them, and afterwards no chain may be left among the unused events.
"""

import itertools
import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from prooftrail.analysis import run_analysis
from prooftrail.config import load_config
from prooftrail.domain import Event, SignalType
from prooftrail.plugins.latest_by_source import LatestBySource
from prooftrail.plugins.source_escalation import CANDIDATES, SourceEscalation, find_chains

CONFIG = load_config(__import__("tests.support").support.ROOT / "config.toml").analysis
WINDOW = timedelta(seconds=CONFIG.escalation_window_seconds)  # 300 s, 3 sources
T0 = datetime(2026, 1, 1, 10, tzinfo=UTC)


def ev(eid: str, second: float, sev: int, source: str, actor: str = "u1") -> Event:
    return Event(eid, T0 + timedelta(seconds=second), source, "LAB-01", "app_event", sev, actor)


def run(*events: Event) -> list[tuple[str, ...]]:
    findings = run_analysis(events, [SourceEscalation()], CONFIG)
    assert all(f.signal.type is SignalType.SEQUENCE and not f.context_event_ids for f in findings)
    return [f.contributing_event_ids for f in findings]


BASIC = (ev("A", 0, 1, "auth"), ev("B", 60, 2, "app"), ev("C", 120, 3, "file"))


def test_basic_chain_and_description() -> None:
    (finding,) = run_analysis(BASIC, [SourceEscalation()], CONFIG)
    assert finding.contributing_event_ids == ("A", "B", "C")
    # a short title; the duration is the chain's own (first to last event), not the window
    assert finding.description == "120 sn içinde auth → app → file, severity 1 → 2 → 3."
    assert "doğrulandığı anlamına gelmez" in finding.importance


def test_source_order_is_free() -> None:
    assert run(ev("A", 0, 1, "file"), ev("B", 60, 2, "auth"), ev("C", 120, 3, "app")) == [
        ("A", "B", "C")
    ]


def test_window_end_is_included() -> None:
    assert run(ev("A", 0, 1, "auth"), ev("B", 150, 2, "app"), ev("C", 300, 3, "file")) == [
        ("A", "B", "C")
    ]
    assert run(ev("A", 0, 1, "auth"), ev("B", 150, 2, "app"), ev("C", 301, 3, "file")) == []


def test_steps_in_the_same_second_do_not_count() -> None:
    assert run(ev("A", 0, 1, "auth"), ev("B", 60, 2, "app"), ev("C", 60, 3, "file")) == []
    # a fraction of a second later is a step
    assert run(ev("A", 0, 1, "auth"), ev("B", 60, 2, "app"), ev("C", 60.5, 3, "file")) == [
        ("A", "B", "C")
    ]


def test_two_sources_or_a_repeated_source_is_no_finding() -> None:
    """t39's shape (auth 2 -> file 4) has two sources only."""
    assert run(ev("A", 0, 2, "auth"), ev("B", 120, 4, "file")) == []
    assert run(ev("A", 0, 1, "auth"), ev("B", 60, 2, "auth"), ev("C", 120, 3, "auth")) == []
    assert run(ev("A", 0, 1, "auth"), ev("B", 60, 2, "app"), ev("C", 120, 3, "auth")) == []


def test_sources_are_compared_with_casefold_and_kept_as_written() -> None:
    assert run(ev("A", 0, 1, "AUTH"), ev("B", 60, 2, "auth"), ev("C", 120, 3, "app")) == []
    (finding,) = run_analysis(
        (ev("A", 0, 1, "AUTH"), ev("B", 60, 2, "App"), ev("C", 120, 3, "file")),
        [SourceEscalation()],
        CONFIG,
    )
    assert "AUTH → App → file" in finding.description


def test_severity_must_rise_strictly() -> None:
    assert run(ev("A", 0, 1, "auth"), ev("B", 60, 2, "app"), ev("C", 120, 2, "file")) == []
    assert run(ev("A", 0, 3, "auth"), ev("B", 60, 2, "app"), ev("C", 120, 1, "file")) == []


def test_levels_may_be_skipped() -> None:
    assert run(ev("A", 0, 1, "auth"), ev("B", 60, 3, "app"), ev("C", 120, 4, "file")) == [
        ("A", "B", "C")
    ]


def test_severity_0_is_not_a_step() -> None:
    assert run(ev("Z", 0, 0, "dns"), ev("A", 30, 1, "auth"), ev("B", 60, 2, "app")) == []
    events = (ev("Z", 0, 0, "dns"), *BASIC)
    assert run(*events) == [("A", "B", "C")]  # 0 -> 1 -> 2 -> 3 starts at 1
    # known limit: 0 -> 2 -> 3 is not caught
    assert run(ev("Z", 0, 0, "dns"), ev("B", 60, 2, "app"), ev("C", 120, 3, "file")) == []


def test_other_actor_or_asset_breaks_the_chain() -> None:
    assert run(BASIC[0], BASIC[1], replace(BASIC[2], actor="u2")) == []
    assert run(BASIC[0], BASIC[1], replace(BASIC[2], asset_id="LAB-02")) == []


def test_events_in_between_are_neither_evidence_nor_context() -> None:
    noise = (ev("N1", 30, 1, "app"), ev("N2", 90, 4, "dns", actor="u2"), ev("N3", 100, 0, "x"))
    assert run(*BASIC, *noise) == [("A", "B", "C")]


def test_four_sources_make_one_longer_chain() -> None:
    four = (*BASIC, ev("D", 180, 4, "db"))
    assert run(*four) == [("A", "B", "C", "D")]


def test_owner_example_gives_two_disjoint_chains() -> None:
    """auth1 0, auth1 10, app2 20, app2 30, file3 40, file3 50 (project owner's example)."""
    events = (
        ev("E1", 0, 1, "auth"),
        ev("E2", 10, 1, "auth"),
        ev("E3", 20, 2, "app"),
        ev("E4", 30, 2, "app"),
        ev("E5", 40, 3, "file"),
        ev("E6", 50, 3, "file"),
    )
    assert run(*events) == [("E1", "E3", "E6"), ("E2", "E4", "E5")]


def test_four_candidates_are_needed() -> None:
    """K-125's counter example: with 3 candidates only B -> C -> D would be found."""
    events = (
        ev("D", 100, 4, "x"),
        ev("C", 90, 3, "y"),
        ev("B", 80, 2, "z"),
        ev("A1", 70, 1, "x"),
        ev("A2", 69, 1, "y"),
        ev("A3", 68, 1, "z"),
        ev("A4", 10, 1, "w"),
    )
    assert run(*events) == [("A4", "B", "C", "D")]


def test_row_order_does_not_change_the_result() -> None:
    rng = random.Random(125)
    events = random_events(rng, 40, ["auth", "AUTH", "app", "file", "db"], span=600)
    expected = run(*events)
    for _ in range(20):
        rng.shuffle(events)
        assert run(*events) == expected


# --- brute force ------------------------------------------------------------------------


def random_events(rng: random.Random, n: int, sources: list[str], span: int) -> list[Event]:
    return [
        ev(f"E{k:02d}", rng.randint(0, span), rng.randint(0, 4), rng.choice(sources))
        for k in range(n)
    ]


def valid(chain: tuple[Event, ...]) -> bool:
    return (
        len(chain) >= CONFIG.escalation_min_sources
        and chain[0].severity >= 1
        and len({e.source.casefold() for e in chain}) == len(chain)
        and all(
            a.timestamp < b.timestamp and a.severity < b.severity
            for a, b in itertools.pairwise(chain)
        )
        and chain[-1].timestamp - chain[0].timestamp <= WINDOW
    )


def every_chain(events: list[Event]) -> list[tuple[Event, ...]]:
    ordered = sorted(events, key=lambda e: (e.timestamp, e.event_id))
    return [c for r in (3, 4) for c in itertools.combinations(ordered, r) if valid(c)]


def brute_force(events: list[Event]) -> list[tuple[Event, ...]]:
    """The same rule, picking from the full list of chains."""
    chains, used, picked = every_chain(events), set[str](), []
    for end in sorted(events, key=lambda e: (-e.severity, e.timestamp, e.event_id)):
        if end.event_id in used:
            continue
        options = [c for c in chains if c[-1] is end and not used & {e.event_id for e in c}]
        if options:
            best = max(
                options, key=lambda c: (len(c), [(e.timestamp, e.event_id) for e in reversed(c)])
            )
            picked.append(best)
            used |= {e.event_id for e in best}
    return sorted(picked, key=lambda c: (c[0].timestamp, c[0].event_id))


def test_choice_matches_brute_force_and_leaves_no_chain() -> None:
    rng = random.Random(20261227)
    sources = ["auth", "AUTH", "app", "file", "db", "vpn"]
    for _ in range(1500):
        events = random_events(rng, rng.randint(3, 10), sources[: rng.randint(3, 6)], span=400)
        ordered = sorted(events, key=lambda e: (e.timestamp, e.event_id))
        chains = find_chains(ordered, WINDOW, CONFIG.escalation_min_sources)
        assert chains == brute_force(events)
        used = {e.event_id for c in chains for e in c}
        assert every_chain([e for e in events if e.event_id not in used]) == []  # the guarantee


def candidate_chains(events: list[Event], end: Event) -> tuple[int, int]:
    """Chains and range questions the search could meet for ``end`` with no early stop."""
    levels = {s: [e for e in events if e.severity == s] for s in (1, 2, 3, 4)}
    trees = {
        s: LatestBySource([e.source.casefold() for e in v], CANDIDATES) for s, v in levels.items()
    }
    chains = questions = 0

    def walk(back: list[Event]) -> None:
        nonlocal chains, questions
        chains += len(back) >= 3
        taken = {e.source.casefold() for e in back}
        for s in range(back[-1].severity - 1, 0, -1):
            items = levels[s]
            lo = sum(e.timestamp < end.timestamp - WINDOW for e in items)
            hi = sum(e.timestamp < back[-1].timestamp for e in items)
            questions += 1
            for k in trees[s].latest(lo, hi):
                if items[k].source.casefold() not in taken:
                    walk([*back, items[k]])

    walk([end])
    return chains, questions


def test_at_most_112_chains_and_31_questions_per_end() -> None:
    """§6.9: 64 four-event chains + 3 x 16 three-event chains (levels may be skipped)."""
    worst = [ev(f"L{s}{k}", s * 10 + k, s, f"src{s}{k}") for s in (1, 2, 3) for k in range(4)] + [
        ev("END", 100, 4, "end")
    ]
    assert candidate_chains(worst, worst[-1]) == (112, 31)
    rng = random.Random(64)
    for _ in range(300):
        events = random_events(rng, 30, [f"s{k}" for k in range(8)], span=200)
        for end in (e for e in events if e.severity == 4):
            chains, questions = candidate_chains(events, end)
            assert chains <= 112 and questions <= 31
