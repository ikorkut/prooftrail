"""LatestBySource against a plain loop (K-125, §6.9); fixed seed, no new dependency."""

import random

from prooftrail.plugins.latest_by_source import LatestBySource


def plain(sources: list[str], used: set[int], lo: int, hi: int, limit: int) -> tuple[int, ...]:
    seen: set[str] = set()
    out: list[int] = []
    for i in range(hi - 1, lo - 1, -1):
        if i not in used and sources[i] not in seen:
            seen.add(sources[i])
            out.append(i)
    return tuple(out[:limit])


def test_matches_a_plain_loop_while_events_are_used() -> None:
    rng = random.Random(4)
    for _ in range(200):
        n = rng.randint(0, 40)
        sources = [rng.choice("abcdef"[: rng.randint(1, 6)]) for _ in range(n)]
        limit = rng.randint(1, 4)
        tree, used = LatestBySource(sources, limit), set[int]()
        for _ in range(30):
            lo = rng.randint(0, n)
            hi = rng.randint(lo, n)
            assert tree.latest(lo, hi) == plain(sources, used, lo, hi, limit)
            if n and rng.random() < 0.4:
                k = rng.randrange(n)
                used.add(k)
                tree.mark_used(k)


def test_two_sources_in_a_long_stretch() -> None:
    """The case that made walking back O(n·w): a, b, a, b, ... and one c at the start."""
    sources = ["c"] + ["a", "b"] * 50_000
    assert LatestBySource(sources, 4).latest(0, len(sources)) == (100_000, 99_999, 0)
