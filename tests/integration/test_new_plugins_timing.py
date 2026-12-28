"""K-124, K-125 time targets on ~10 MB data (§6.9); slow, like T-34.

The data sets come from scripts/measure_plugins.py, generated during the test and never
stored: (a) is T-34's data; two-sources, ten-sources and files are the prepared worst cases.
SourceEscalation alone stays within 10 s (median of 3); on (a) the job with the five plugins
takes at most 10 % longer than with the three old plugins (median of 3 each).

Run alone: .venv/bin/pytest -m slow
"""

import pytest
from scripts.measure_plugins import JOB_INCREASE, PLUGIN_LIMIT, measure

RUNS = 3


def median(result: dict[str, object], *path: str) -> float:
    value: object = result
    for key in path:
        assert isinstance(value, dict)
        value = value[key]
    assert isinstance(value, float | int)
    return float(value)


@pytest.mark.slow
@pytest.mark.parametrize("kind", ["two-sources", "ten-sources", "files"])
def test_source_escalation_alone_within_the_limit(kind: str) -> None:
    result = measure(kind, RUNS, with_jobs=False)
    print(f"\n{kind}: {result['alone']}")
    assert median(result, "alone", "SourceEscalation", "median") <= PLUGIN_LIMIT


@pytest.mark.slow
def test_job_on_dense_data_is_at_most_10_percent_longer() -> None:
    result = measure("a", RUNS)
    five = median(result, "jobs", "five plugins", "median")
    three = median(result, "jobs", "three old plugins", "median")
    print(f"\na: five plugins {five} s, three old plugins {three} s")
    assert (five - three) / three <= JOB_INCREASE
