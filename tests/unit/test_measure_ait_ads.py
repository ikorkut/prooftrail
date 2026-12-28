"""scripts/measure_ait_ads.py (K-133) on hand-written records, never the real data."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from scripts import measure_ait_ads as m

DIRB = (1641117600, 1641117660)  # 2022-01-02 10:00:00-10:01:00 UTC
PRIV = (1641121200, 1641121230)  # 2022-01-02 11:00:00-11:00:30 UTC: own window
PRIV_NEAR = (1641118800, 1641118830)  # 10:20:00-10:20:30: merges with dirb's window


def wazuh(alert_id: int, time: str, rule: str, groups: list[str], log: str, **data: str) -> str:
    level = 3 if rule == "5304" else 5  # Wazuh's su success is level 3 (severity 1)
    record: dict[str, Any] = {
        "id": str(alert_id),
        "@timestamp": time,
        "agent": {"ip": "10.0.0.5"},
        "rule": {"id": rule, "level": level, "groups": groups},
        "location": "/var/log/apache2/site-access.log" if rule == "31101" else "/var/log/auth.log",
        "full_log": log,
        "data": data,
    }
    return json.dumps(record) + "\n"


def scenario(folder: Path, priv: tuple[int, int] = PRIV) -> tuple[Path, Path, Path]:
    lines = [wazuh(1, "2022-01-01T12:00:00.000000Z", "5715", ["sshd", "authentication_success"],
                   "Accepted password", srcuser="ann")]  # fmt: skip
    lines += [
        wazuh(
            10 + k,
            f"2022-01-02T10:00:{k:02d}.000000Z",
            "31101",
            ["web"],
            "GET /x 404",
            srcip="192.0.2.7",
        )
        for k in range(30)
    ]
    su = "Jan  2 11:00:05 h su[9]: + /dev/pts/1 www-data:jhall"
    moment = "2022-01-02T11:00:05.000000Z" if priv == PRIV else "2022-01-02T10:20:05.000000Z"
    lines.append(wazuh(50, moment, "5304", ["su", "authentication_success"], su))
    lines.append(wazuh(60, "2022-01-03T12:00:00.000000Z", "5715", ["sshd"], "x", srcuser="bo"))
    lines.append(wazuh(70, "2022-01-04T12:00:00.000000Z", "5715", ["sshd"], "x", srcuser="cy"))
    w, a, labels = folder / "w.json", folder / "a.json", folder / "labels.csv"
    w.write_text("".join(lines))
    a.write_text("")
    labels.write_text(
        "scenario,attack,start,end\n"
        f"demo,dirb,{DIRB[0]},{DIRB[1]}\n"
        f"demo,privilege_escalation,{priv[0]},{priv[1]}\n"
        f"other,dirb,0,{2_000_000_000}\n"
    )
    return w, a, labels


def test_method_on_a_tiny_scenario(tmp_path: Path) -> None:
    w, a, labels = scenario(tmp_path, PRIV_NEAR)
    result = m.measure("demo", w, a, labels)
    assert [p[0] for p in result["phases"]] == ["dirb", "privilege_escalation"]  # not "other"
    assert result["criterion"] == {"dirb": "caught", "privilege_escalation": "caught"}
    (window,) = result["attack"]  # 10:16 and 10:05 touch: one window, no extra analysis
    assert window["start"] == "2022-01-02T09:45:00+00:00" and result["span"] is None
    plugins = sorted(p for i in window["incidents"] for p in i["plugins"])
    assert plugins == ["ServiceAccountPrivilege", "WebErrorBurst"]
    sap = next(i for i in window["incidents"] if i["plugins"] == ["ServiceAccountPrivilege"])
    assert (sap["actor"], sap["score"], sap["near"][0][3]) == ("www-data", "17.50", "192.0.2.7")
    # 1 and 4 January are the partial first and last days; 2 January holds the attack
    assert result["calm_days"] == ["2022-01-03"]
    assert result["calm"]["2022-01-03"]["groups"] == 0


def test_separate_windows_get_one_more_analysis_for_k131(tmp_path: Path) -> None:
    w, a, labels = scenario(tmp_path, PRIV)
    result = m.measure("demo", w, a, labels)
    assert len(result["attack"]) == 2 and result["criterion"]["privilege_escalation"] == "caught"
    second = result["attack"][1]["incidents"]
    assert [i["near"] for i in second] == [[]]  # the web group is in the other analysis
    (sap,) = result["span"]["service_account"]
    assert sap["near"][0][3] == "192.0.2.7" and sap["near"][0][0] == 3576.0  # 10:00:29 -> 11:00:05


def test_windows_merge_only_when_they_touch() -> None:
    a = datetime(2022, 1, 1, 10, tzinfo=UTC)
    near = [
        ("x", a, a + timedelta(minutes=1)),
        ("y", a + timedelta(minutes=31), a + timedelta(minutes=32)),
    ]
    far = [
        ("x", a, a + timedelta(minutes=1)),
        ("y", a + timedelta(minutes=32), a + timedelta(minutes=33)),
    ]
    assert len(m.windows_of(near)) == 1
    assert len(m.windows_of(far)) == 2
