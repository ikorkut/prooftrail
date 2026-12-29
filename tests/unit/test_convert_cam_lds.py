"""scripts/convert_cam_lds.py and the step reading of measure_cam_lds.py (K-134).

Hand-written records only, never the real data.
"""

import json
from pathlib import Path
from typing import Any

from scripts import convert_cam_lds as cam
from scripts import measure_cam_lds as m


def record(n: int, time: str, rule: str, groups: list[str], location: str, log: str = "",
           agent: tuple[str, str, str | None] = ("002", "videoserver", "172.17.100.121"),
           **data: str) -> dict[str, Any]:  # fmt: skip
    ident, name, ip = agent
    out: dict[str, Any] = {
        "timestamp": time,
        "rule": {"id": rule, "level": 3, "groups": groups, "description": "x"},
        "agent": {"id": ident, "name": name, **({"ip": ip} if ip else {})},
        "id": f"1758.{n}",
        "location": location,
        "full_log": log,
        "data": data,
    }
    return out


def run_dir(tmp: Path, records: list[dict[str, Any]], steps: list[dict[str, Any]]) -> Path:
    run = tmp / "scenario_x"
    day = run / "wazuh" / "logs" / "alerts" / "2025" / "Sep"
    day.mkdir(parents=True)
    (day / "ossec-alerts-22.json").write_text("".join(json.dumps(r) + "\n" for r in records))
    # alerts.json is a copy of the last day and must not be read
    (run / "wazuh" / "logs" / "alerts" / "alerts.json").write_text("not json\n")
    logs = run / "attacker" / "logs"
    logs.mkdir(parents=True)
    (logs / "attackmate.json").write_text("".join(json.dumps(s) + "\n" for s in steps))
    return run


AUTH = "/var/log/auth.log"
SUDO_AUTH = "Sep 22 06:46:54 videoserver sudo: webadmin : PWD=/home/w ; USER=root ; COMMAND=/x"
SUDO_JOURNALD = (
    "Sep 22 06:46:54 videoserver sudo[17000]: webadmin : PWD=/home/w ; USER=root ; COMMAND=/x"
)


def test_format_differences(tmp_path: Path) -> None:
    web = [
        record(
            k,
            f"2025-09-22T06:26:{k:02d}.000+0000",
            "31101",
            ["web", "accesslog"],
            "/var/www/default/log/access.log",
            "GET /x 404",
            srcip="192.42.1.174",
        )
        for k in range(3)
    ]
    sudo = record(10, "2025-09-22T06:46:55.545+0000", "5402", ["syslog", "sudo"], AUTH,
                  SUDO_AUTH, srcuser="webadmin", dstuser="root")  # fmt: skip
    copy = record(11, "2025-09-22T06:46:55.475+0000", "5402", ["syslog", "sudo"], "journald",
                  SUDO_JOURNALD, srcuser="webadmin", dstuser="root")  # fmt: skip
    session = record(12, "2025-09-22T06:46:09.530+0000", "5501",
                     ["pam", "syslog", "authentication_success"], AUTH,
                     "sshd: pam_unix(sshd:session): session opened for user webadmin(uid=1003)",
                     dstuser="webadmin(uid=1003)")  # fmt: skip
    status = record(13, "2025-09-22T06:10:00.000+0000", "503", ["wazuh"], "wazuh-agent",
                    agent=("002", "videoserver", None))  # fmt: skip
    mine = record(14, "2025-09-22T06:30:00.000+0000", "5402", ["syslog", "sudo"], AUTH,
                  "Sep 22 06:30:00 attacker sudo: kali : PWD=/ ; USER=root ; COMMAND=/x",
                  agent=("009", "attacker", "192.42.1.174"))  # fmt: skip
    run = run_dir(tmp_path, [*web, sudo, copy, session, status, mine], [])
    rows, summary = cam.converted(run)
    by_id = {r.event_id: r for r in rows}
    assert {by_id[f"wz-1758.{k}"].source for k in range(3)} == {"web"}  # (3)
    assert by_id["wz-1758.0"].event_type == "web_error"
    assert by_id["wz-1758.10"].event_type == "privilege_change"
    assert "wz-1758.11" not in by_id  # (4) the journald copy
    assert by_id["wz-1758.12"].actor == "webadmin"  # (7)
    assert by_id["wz-1758.13"].asset_id == "172.17.100.121"  # (2)
    assert "wz-1758.14" not in by_id  # (6)
    assert summary["dropped"] == {"attacker_host": 1, "journald_copy": 1}
    assert summary["sources"] == {"auth": 2, "other": 1, "web": 3}
    assert rows[0].timestamp.isoformat() == "2025-09-22T06:10:00+00:00"  # (1)


def test_journald_line_without_a_twin_stays(tmp_path: Path) -> None:
    promisc = "Sep 22 06:10:34 inetfw kernel: device ens5 entered promiscuous mode"
    alone = record(1, "2025-09-22T06:10:36.433+0000", "5104", ["syslog"], "journald", promisc)
    twice = [
        record(
            n,
            "2025-09-22T06:46:55.475+0000",
            "5402",
            ["syslog", "sudo"],
            "journald",
            SUDO_JOURNALD,
            srcuser="webadmin",
        )
        for n in (2, 3)
    ]
    one_auth = record(4, "2025-09-22T06:46:55.545+0000", "5402", ["syslog", "sudo"], AUTH,
                      SUDO_AUTH, srcuser="webadmin")  # fmt: skip
    rows, summary = cam.converted(run_dir(tmp_path, [alone, *twice, one_auth], []))
    # matched one to one: one journald sudo line has a twin, the other does not
    assert sorted(r.event_id for r in rows) == ["wz-1758.1", "wz-1758.3", "wz-1758.4"]
    assert summary["dropped"] == {"attacker_host": 0, "journald_copy": 1}


def test_uid_suffix_only_when_exact() -> None:
    assert cam.plain_account("webadmin(uid=1003)") == "webadmin"
    assert cam.plain_account("web admin(uid=1)") == "web admin(uid=1)"
    assert cam.plain_account("x(uid=abc)") == "x(uid=abc)"
    assert cam.plain_account(None) is None


def step(time: str, kind: str, cmd: str, techniques: str | None = None,
         seconds: str | None = None) -> dict[str, Any]:  # fmt: skip
    metadata = {"techniques": techniques, "tactics": "T"} if techniques else None
    return {"start-datetime": time, "type": kind, "cmd": cmd,
            "parameters": {"metadata": metadata, "seconds": seconds}}  # fmt: skip


def test_steps_take_the_following_sleep_and_stop_at_the_next_command() -> None:
    steps = m.steps_of(
        [
            step("2025-09-22T06:25:00", "shell", "echo"),
            step("2025-09-22T06:26:06", "shell", "nikto -host v", "T1595.002"),
            step("2025-09-22T06:26:20", "sleep", "sleep", seconds="30"),
            step("2025-09-22T06:27:05", "shell", "sudo nmap -sT v", "T1595"),
            step("2025-09-22T06:27:10", "msf-session", "shell"),
            step("2025-09-22T06:28:00", "msf-module", "exploit/unix/webapp/zm", "T1190"),
            step("2025-09-22T06:28:30", "sleep", "sleep", seconds="30"),
            step("2025-09-22T06:29:30", "ssh", "./PwnKit", "T1068"),
        ]
    )
    assert [(s.name, s.start.strftime("%M:%S"), s.end.strftime("%M:%S")) for s in steps] == [
        ("01 nikto", "26:06", "27:05"),  # the sleep belongs to it
        ("02 nmap", "27:05", "27:10"),  # an unlabelled command ends it
        ("03 zm", "28:00", "29:30"),
        ("04 PwnKit", "29:30", "30:30"),  # nothing follows: 60 s
    ]
    assert steps[0].start.tzinfo is not None


def test_last_sleeps_end_the_last_step() -> None:
    (only,) = m.steps_of(
        [
            step("2025-09-22T06:47:39", "ssh", "sudo find /usr", "T1497.001"),
            step("2025-09-22T06:47:40", "sleep", "sleep", seconds="30"),
        ]
    )
    assert only.end.strftime("%M:%S") == "48:10"


def test_records_are_read_in_start_order() -> None:
    # AttackMate writes an "include" record after the commands it holds
    steps = m.steps_of(
        [
            step("2025-12-12T10:45:39", "msf-session", "shell", "T1059"),
            step("2025-12-12T10:47:01", "msf-session", "export PS1", "T1059"),
            step("2025-12-12T10:45:24", "include", "include commands"),
            step("2025-12-12T10:47:18", "msf-session", "curl x", "T1486"),
        ]
    )
    assert [(s.name, s.end.strftime("%M:%S")) for s in steps] == [
        ("01 shell", "47:01"),
        ("02 export", "47:18"),
        ("03 curl", "48:18"),
    ]


def test_journald_copy_with_zero_padded_day(tmp_path: Path) -> None:
    auth = "Oct  1 11:39:41 videoserver sudo:     root : PWD=/z ; USER=www-data ; COMMAND=/x"
    journal = (
        "Oct 01 11:39:41 videoserver sudo[3054]:     root : PWD=/z ; USER=www-data ; COMMAND=/x"
    )
    later = "Oct 10 11:39:41 videoserver sudo:     root : PWD=/z ; USER=www-data ; COMMAND=/x"
    records = [
        record(1, "2025-10-01T11:39:41.000+0000", "5402", ["syslog", "sudo"], AUTH, auth),
        record(2, "2025-10-01T11:39:42.000+0000", "5402", ["syslog", "sudo"], "journald", journal),
        record(
            3,
            "2025-10-10T11:39:42.000+0000",
            "5402",
            ["syslog", "sudo"],
            "journald",
            later.replace("sudo:", "sudo[9]:"),
        ),
    ]
    rows, summary = cam.converted(run_dir(tmp_path, records, []))
    # 1 October in both spellings is one line; 10 October has no twin and stays
    assert sorted(r.event_id for r in rows) == ["wz-1758.1", "wz-1758.3"]
    assert summary["dropped"] == {"attacker_host": 0, "journald_copy": 1}
