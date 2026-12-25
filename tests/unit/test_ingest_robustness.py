"""Broken input never escapes as an unexpected exception (K-04, K-26).

For every input, ingest either returns a result or raises FileRejectedError. Inputs are
derived from the fixtures with a fixed seed, so the test is deterministic.
"""

import random
from pathlib import Path

import pytest

from prooftrail.domain import FileFormat
from prooftrail.ingest import FileRejectedError, classify, parse_file, precheck

INPUTS = Path(__file__).resolve().parents[1] / "fixtures" / "inputs"
SEEDS = [p for p in sorted(INPUTS.iterdir()) if p.suffix in {".csv", ".json"}]
TOKENS = [
    b'"',
    b",",
    b"\n",
    b"\r\n",
    b"[",
    b"]",
    b"{",
    b"}",
    b":",
    b"\\",
    b"\\ud800",
    b"\\u0000",
    b"\x00",
    b"\xff",
    b"\xed\xa0\x80",
    b"\xef\xbb\xbf",
    b"9" * 5000,
    b"NaN",
    b"1e999",
    b"null",
    b"true",
    b"-",
    b"+03:00",
    b"24:00:00",
    b'"a\nb"',
    b"[" * 40,
    b"x" * 200_000,
]


def mutate(data: bytes, rng: random.Random) -> bytes:
    buf = bytearray(data)
    for _ in range(rng.randint(1, 4)):
        choice = rng.random()
        pos = rng.randint(0, len(buf)) if buf else 0
        if choice < 0.3 and buf:
            buf[min(pos, len(buf) - 1)] = rng.randrange(256)
        elif choice < 0.5:
            del buf[pos : pos + rng.randint(1, 20)]
        elif choice < 0.6:
            del buf[pos:]
        else:
            buf[pos:pos] = rng.choice(TOKENS)
    return bytes(buf)


def run(path: Path, fmt: FileFormat) -> None:
    try:
        precheck(path, fmt)
        parsed = parse_file(path, fmt)
    except FileRejectedError:
        return
    result = classify(parsed, {})
    assert result.counters.total == parsed.data_row_count
    for issue in result.row_issues:  # K-74: nothing un-encodable reaches the report
        if issue.event_id is not None:
            issue.event_id.encode("utf-8")
    for warning in result.warnings:
        if warning.field is not None:
            warning.field.encode("utf-8")


@pytest.mark.parametrize("seed", SEEDS, ids=lambda p: p.name)
def test_mutated_fixtures_never_crash(seed: Path, tmp_path: Path) -> None:
    rng = random.Random(seed.name)
    data = seed.read_bytes()
    for fmt in FileFormat:
        for i in range(40):
            target = tmp_path / f"m{i}.{fmt.value}"
            target.write_bytes(mutate(data, rng))
            run(target, fmt)


def test_random_bytes_never_crash(tmp_path: Path) -> None:
    rng = random.Random(2026)
    for i in range(200):
        data = bytes(rng.randrange(256) for _ in range(rng.randint(0, 300)))
        for fmt in FileFormat:
            target = tmp_path / f"r{i}.{fmt.value}"
            target.write_bytes(data)
            run(target, fmt)
