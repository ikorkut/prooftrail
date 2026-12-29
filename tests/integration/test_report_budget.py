"""T-68 (K-138): a report above ``[server] max_report_mb`` is refused before anything is read;
the paged reads of the web interface go on working for the same analysis."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from prooftrail.core.report import estimate_mb
from tests.integration.api_support import API, Api, error_of, start_api

HEADER = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"
PAIRS = 40  # 40 x (24 events + 25 findings + 48 evidence rows + 47 relations) = 5,760 rows


def groups(pairs: int = PAIRS) -> bytes:
    rows = "".join(
        f"P{p:02d}-{i:02d},2026-01-01T10:00:{i:02d}Z,file,A{p:02d},file_changed,4,u{p:02d}\n"
        for p in range(pairs)
        for i in range(24)
    )
    return (HEADER + rows).encode()


def test_estimate_is_8_mib_and_1_1_kib_per_row_rounded_up() -> None:
    assert estimate_mb(0) == 8
    assert estimate_mb(1) == 9
    assert estimate_mb(930) == 9  # 1,023 KiB
    assert estimate_mb(931) == 10  # 1,024.1 KiB
    assert estimate_mb(5_760) == 15  # 6,336 KiB = 6.2 MiB
    # measured peaks (olcumler.md) stay below: 100 groups 19.0, 1,500 groups 221.5 MiB
    assert estimate_mb(14_400) == 24
    assert estimate_mb(216_000) == 241


@pytest.fixture
def small(tmp_path: Path) -> Iterator[Api]:
    application, api = start_api(tmp_path, max_report_mb=14)
    try:
        yield api
    finally:
        application.shutdown()


def test_reports_above_the_budget_are_refused_and_pages_still_work(small: Api) -> None:
    job_id = small.upload("g.csv", groups()).json()["job_id"]
    assert small.wait_finished(job_id)["status"] == "completed"
    assert small.application.db.report_rows(job_id) == 5_760
    base = f"{API}/analyses/{job_id}"
    refused = [
        f"{base}/report",
        *(f"{base}/report?format=csv&table={t}" for t in ("summary", "findings", "issues")),
        f"{base}/findings",
        f"{base}/report-preview",
    ]
    for path in refused:
        response = small.client.get(path)
        assert error_of(response) == (409, "REPORT_TOO_LARGE"), path
        body = response.json()["error"]
        assert body["job_id"] == job_id
        assert body["message"] == (
            "Bu analizin raporu bu sunucunun rapor sınırını aşıyor: tahmini 15 MB bellek "
            "gerekiyor, sınır 14 MB (config.toml, [server] max_report_mb). CSV tabloları da aynı "
            "veriyi okuduğu için aynı sınıra takılır. Olay grupları ve bulgular sayfaları bu "
            "analiz için çalışır. Raporu almak için makinenin belleği yetiyorsa sınırı artırın "
            "ya da dosyayı parçalara bölüp ayrı ayrı analiz edin."
        )
    # the paged reads do not build the report (K-121)
    for path in (
        f"{API}/incidents?job_id={job_id}",
        f"{base}/incidents/1",
        f"{base}/finding-list",
        f"{base}/findings/1",
        f"{base}/issues",
        f"{base}",
        f"{API}/settings",
    ):
        assert small.client.get(path).status_code == 200, path
    # a smaller analysis on the same server is not refused
    other = small.upload("h.csv", groups(4)).json()["job_id"]
    small.wait_finished(other)
    assert small.client.get(f"{API}/analyses/{other}/report").status_code == 200
    assert small.client.get(f"{API}/analyses/{other}/report-preview").status_code == 200


def test_the_same_analysis_within_the_budget(tmp_path: Path) -> None:
    application, api = start_api(tmp_path, max_report_mb=15)
    try:
        job_id = api.upload("g.csv", groups()).json()["job_id"]
        api.wait_finished(job_id)
        assert api.client.get(f"{API}/analyses/{job_id}/report").status_code == 200
    finally:
        application.shutdown()


def test_unfinished_job_answers_its_own_error_first(small: Api) -> None:
    response = small.client.get(f"{API}/analyses/00000000-0000-4000-8000-000000000000/report")
    assert error_of(response) == (404, "JOB_NOT_FOUND")
