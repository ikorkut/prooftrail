"""T-67 (K-137): a row with invisible characters is kept and analysed as it is; the analysis,
the dataset hash and the scores do not change; the report and the API say so, as information.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.integration.api_support import API, Api, start_api

HEADER = "event_id,timestamp,source,asset_id,event_type,severity,actor\n"
ACTOR = "alice\x00ops"
ASSET = "LAB\u200b"
DATASET_HASH = "75e7a0e0a0522962ce60fdc26a7e0618da51fa3d5a950d4fc1a9f6290c7f5d46"
PLAIN_HASH = "a16cbdbbc38213c1f987359820db02d5bf31f41d29a449154621dc555182193f"


def rows(actor: str, asset: str) -> bytes:
    lines = "".join(
        f"E{i},2026-01-01T10:0{i}:00Z,auth,{asset},login_failed,2,{actor}\n" for i in range(3)
    )
    return (
        HEADER + lines + f"E9,2026-01-01T11:00:00Z,auth,{asset},login_success,1,{actor}\n"
    ).encode()


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    application, client = start_api(tmp_path)
    try:
        yield client
    finally:
        application.shutdown()


def analysed(api: Api, name: str, data: bytes) -> dict[str, Any]:
    response = api.upload(name, data)
    assert response.status_code == 202, response.text
    job = api.wait_finished(response.json()["job_id"])
    assert job["status"] == "completed"
    return job


def report(api: Api, job_id: str, **params: str) -> Any:
    response = api.client.get(f"{API}/analyses/{job_id}/report", params=params)
    assert response.status_code == 200
    return response


def test_value_is_kept_analysed_and_shown(api: Api) -> None:
    job = analysed(api, "x.csv", rows(ACTOR, ASSET))
    plain = analysed(api, "y.csv", rows("aliceops", "LAB"))
    assert job["counters"]["valid_unique_events"] == 4 and job["counters"]["invalid_rows"] == 0
    assert job["notices"]["invisible"] == [
        {"field": "asset_id", "count": 1, "first": [ASSET]},
        {"field": "actor", "count": 1, "first": [ACTOR]},
    ]
    assert plain["notices"]["invisible"] == []

    full = report(api, job["job_id"]).json()
    same = report(api, plain["job_id"]).json()
    # stored and analysed as it is: the incident carries the value itself
    (incident,) = full["verification"]["incidents"]
    assert (incident["actor"], incident["asset_id"]) == (ACTOR, ASSET)
    # the analysis is the same as with plain values: findings and scores
    (other,) = same["verification"]["incidents"]
    assert incident["score"] == other["score"]
    assert [f["plugin_name"] for f in incident["findings"]] == [
        f["plugin_name"] for f in other["findings"]
    ]
    # the dataset hash covers the value as it is; computed with the code before K-137 too
    assert full["verification"]["versions"]["dataset_hash"] == DATASET_HASH
    assert same["verification"]["versions"]["dataset_hash"] == PLAIN_HASH

    # the report: information line in visible form, the warning, the full list
    records = [r["text"] for r in full["executive_summary"]["records"]]
    (line,) = [r for r in records if r.startswith("Bilgi:")]
    assert "aktör: alice\\x00ops" in line and "varlık: LAB\\u200b" in line
    assert "olağandır" in line and "saldırı" not in line
    heading = full["technical_analysis"]["incidents"][0]["heading"]
    assert "aktör alice\\x00ops · varlık LAB\\u200b" in heading
    assert {"code": "INVISIBLE_CHARACTER", "field": "actor", "count": 1, "first": [ACTOR]} in (
        full["verification"]["warnings"]
    )
    listed = full["verification"]["invisible_characters"]
    assert len(listed) == 8 and listed[0] == {
        "field": "asset_id",
        "event_id": "E0",
        "value": ASSET,
        "visible": "LAB\\u200b",
    }
    # a report without such values has neither key (byte for byte as before K-137)
    assert "invisible_characters" not in same["verification"]
    assert not [r for r in same["executive_summary"]["records"] if r["text"].startswith("Bilgi:")]

    table = report(api, job["job_id"], format="csv", table="invisible_characters").content
    lines = table.decode("utf-8-sig").split("\r\n")
    assert lines[0] == "job_id,field,event_id,value,visible"
    assert lines[1] == f"{job['job_id']},asset_id,E0,{ASSET},LAB\\u200b"
    assert len([x for x in lines if x]) == 9


def test_ordinary_backslash_is_not_touched(api: Api) -> None:
    job = analysed(api, "z.csv", rows("SIRKET\\idil", "LAB"))
    assert job["notices"]["invisible"] == []
    full = report(api, job["job_id"]).json()
    assert (
        "aktör SIRKET\\idil · varlık LAB" in full["technical_analysis"]["incidents"][0]["heading"]
    )
