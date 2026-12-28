"""scripts/convert_ait_ads.py (K-126) on small hand-written records, never the real data."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from scripts import convert_ait_ads as c

from prooftrail.domain import FileFormat
from prooftrail.ingest import classify, parse_file, precheck

START = datetime(2022, 1, 1, tzinfo=UTC)
END = datetime(2022, 1, 2, tzinfo=UTC)


def wazuh(
    alert_id: str,
    level: int = 5,
    groups: tuple[str, ...] = ("syslog",),
    location: str = "/var/log/auth.log",
    data: dict[str, Any] | None = None,
    full_log: str = "line",
    time: str = "2022-01-01T10:00:00.000000Z",
    rule_id: str = "1000",
    compound: bool = False,
) -> str:
    rule: dict[str, Any] = {"id": rule_id, "level": level, "groups": list(groups)}
    if compound:
        rule["frequency"] = 8
    record: dict[str, Any] = {
        "id": alert_id,
        "@timestamp": time,
        "agent": {"ip": "10.0.0.1", "name": "client"},
        "rule": rule,
        "location": location,
        "full_log": full_log,
    }
    if data is not None:
        record["data"] = data
    return json.dumps(record) + "\n"


def suricata(
    alert_id: str,
    severity: str = "3",
    time: str = "2022-01-01T10:00:00.5+0000",
    signature: str | None = None,
) -> str:
    record = {
        "id": alert_id,
        "@timestamp": "2022-01-01T10:00:00.500000Z",
        "agent": {"ip": "10.0.0.9"},
        "rule": {"id": "86601", "level": 3, "groups": ["ids", "suricata"]},
        "location": "/var/log/suricata/eve.json",
        "data": {
            "timestamp": time,
            "src_ip": "192.0.2.7",
            "alert": {"severity": severity, "signature_id": "2024364"},
        },
    }
    if signature is not None:
        record["data"]["alert"]["signature"] = signature  # type: ignore[index]
    return json.dumps(record) + "\n"


def aminer(raw: str, path: str = "/var/log/apache2/site-access.log", ts: float = 1641031200) -> str:
    record = {
        "AnalysisComponent": {"AnalysisComponentType": "NewMatchPathDetector"},
        "LogData": {"RawLogData": [raw], "Timestamps": [ts], "LogResources": [path]},
        "AMiner": {"ID": "10.0.0.1"},
    }
    return json.dumps(record) + "\n"


def run(
    wz: list[str], am: Sequence[str] = (), start: datetime = START, end: datetime = END
) -> tuple[list[c.Row], c.Summary]:
    summary = c.new_summary()
    return c.convert(wz, wz, list(am), start, end, summary), summary


def one(line: str) -> c.Row:
    rows, _ = run([line])
    (row,) = rows
    return row


@pytest.mark.parametrize(
    ("level", "expected"),
    [(0, 0), (2, 0), (3, 1), (4, 1), (5, 2), (7, 2), (8, 3), (11, 3), (12, 4), (15, 4)],
)
def test_wazuh_severity_table_boundaries(level: int, expected: int) -> None:
    assert c.wazuh_severity(level) == expected
    assert one(wazuh("1", level=level)).severity == expected


@pytest.mark.parametrize("level", [-1, 16])
def test_wazuh_level_out_of_range_is_an_error(level: int) -> None:
    with pytest.raises(ValueError):
        c.wazuh_severity(level)


@pytest.mark.parametrize(("severity", "expected"), [("1", 3), ("2", 2), ("3", 1)])
def test_suricata_severity_and_fields(severity: str, expected: int) -> None:
    row = one(suricata("7", severity))
    assert (row.severity, row.source, row.event_type) == (expected, "network", "suricata:2024364")
    assert (row.actor, row.asset_id, row.event_id) == ("192.0.2.7", "10.0.0.9", "wz-7")
    # data.timestamp with a +0000 offset, kept to the microsecond
    assert c.utc_text(row.timestamp) == "2022-01-01T10:00:00.500000Z"


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("/var/log/auth.log", "auth"),
        ("/var/log/apache2/intranet-access.log", "web"),
        ("/var/log/horde/horde-access-access.log", "web"),
        ("/var/log/mail.log", "mail"),
        ("/var/log/mail.info", "mail"),
        ("/var/log/exim4/mainlog", "mail"),
        ("/var/log/suricata/eve.json", "network"),
        ("/var/log/openvpn.log", "network"),
        ("/var/log/dnsmasq.log", "dns"),
        ("/var/log/audit/audit.log", "audit"),
        ("/var/log/syslog", "system"),
        ("/var/log/messages", "system"),
        ("/var/log/user.log", "system"),
        ("/var/log/logstash/host/system.cpu.log", "system"),
        ("/var/log/auth.log.1", "other"),  # exact names do not match by prefix
        ("/var/log/apache2", "other"),
        ("/srv/app.log", "other"),
    ],
)
def test_source_is_the_kind_of_log_file(path: str, kind: str) -> None:
    assert c.source_kind(path) == kind


def test_unrecognised_files_are_counted() -> None:
    _, summary = run([wazuh("1", location="/srv/app.log")])
    assert summary.sources == {"other": 1} and summary.other_files == {"/srv/app.log": 1}


def test_actor_order_user_then_ip_then_unknown() -> None:
    both = {"srcuser": "<alice>", "dstuser": "root", "srcip": "192.0.2.1"}
    assert (one(wazuh("1", data=both)).actor, one(wazuh("1", data=both)).actor_from) == (
        "alice",
        "user",
    )
    assert one(wazuh("2", data={"dstuser": "bob", "srcip": "192.0.2.1"})).actor == "bob"
    assert one(wazuh("3", data={"srcip": "192.0.2.1"})).actor == "192.0.2.1"
    nobody = one(wazuh("4"))
    assert (nobody.actor, nobody.actor_from) == ("unknown:wz-4", "unknown")


def test_dovecot_user_comes_from_full_log_only_for_dovecot_rules() -> None:
    log = "imap-login: Login: user=<carol>, method=PLAIN"
    row = one(wazuh("1", groups=("dovecot", "authentication_success"), full_log=log))
    assert (row.actor, row.actor_from, row.event_type) == ("carol", "dovecot_user", "login_success")
    other = one(wazuh("2", groups=("syslog",), full_log=log, data={"srcip": "192.0.2.1"}))
    assert other.actor == "192.0.2.1"
    unmatched = one(wazuh("3", groups=("dovecot",), full_log="user=carol"))
    assert unmatched.actor == "unknown:wz-3"


def test_event_types_and_compound_rules() -> None:
    assert one(wazuh("1", groups=("pam", "authentication_failed"))).event_type == "login_failed"
    assert one(wazuh("2", groups=("sshd", "authentication_success"))).event_type == (
        "login_success"
    )
    brute = wazuh("3", groups=("authentication_failed",), compound=True, rule_id="9751")
    assert one(brute).event_type == "wazuh:9751"
    assert one(wazuh("4", rule_id="31100", groups=("web",))).event_type == "wazuh:31100"


def test_fast_log_copies_are_dropped() -> None:
    rows, summary = run([wazuh("1", location=c.FAST_LOG, groups=("ids",)), suricata("2")])
    assert [r.event_id for r in rows] == ["wz-2"]
    assert summary.dropped["fast_log_copy"] == 1


def test_one_copy_across_files_repeats_in_one_file_stay() -> None:
    mail = [
        wazuh("1", location="/var/log/syslog", full_log="same"),
        wazuh("2", location="/var/log/mail.info", full_log="same"),
        wazuh("3", location="/var/log/mail.log", full_log="same"),
        wazuh("4", location="/var/log/syslog", full_log="user"),
        wazuh("5", location="/var/log/user.log", full_log="user"),
        wazuh("6", location="/var/log/syslog", full_log="twice"),
        wazuh("7", location="/var/log/syslog", full_log="twice"),
        wazuh("8", location="/var/log/syslog", full_log="same", rule_id="2000"),
    ]
    rows, summary = run(mail)
    assert sorted(r.event_id for r in rows) == ["wz-3", "wz-5", "wz-6", "wz-7", "wz-8"]
    assert summary.dropped["copy_in_other_file"] == 3
    assert {r.event_id: r.source for r in rows}["wz-3"] == "mail"


def test_aminer_ip_only_from_apache_access_logs() -> None:
    access = '192.0.2.5 - - [01/Jan/2022:10:00:00 +0000] "GET / HTTP/1.1" 200 1'
    rows, summary = run(
        [],
        [
            aminer(access),
            aminer("www.example:443 " + access, "/var/log/apache2/other_vhosts_access.log"),
            aminer(access, "/var/log/apache2/site-error.log"),
            aminer(access, "/var/log/horde/horde-access-access.log"),
            aminer("Jan 1 10:00:00 host sshd: from 192.0.2.5", "/var/log/auth.log"),
        ],
    )
    actors = [r.actor for r in sorted(rows, key=lambda r: r.source)]
    assert actors.count("192.0.2.5") == 1 and sum(a.startswith("unknown:am-") for a in actors) == 4
    assert summary.actors == {"apache_ip": 1, "unknown": 4}
    assert all(r.severity == 2 and r.event_type == "aminer:NewMatchPathDetector" for r in rows)


def test_aminer_ids_do_not_depend_on_order_or_slice() -> None:
    lines = [aminer(f"line {k}", "/var/log/syslog", 1641031200 + k) for k in range(5)]
    forward, _ = run([], lines)
    backward, _ = run([], list(reversed(lines)))
    later, _ = run([], lines, start=datetime(2022, 1, 1, 10, 0, 2, tzinfo=UTC))
    ids = {r.timestamp: r.event_id for r in forward}
    assert [r.event_id for r in forward] == [r.event_id for r in backward]
    assert all(ids[r.timestamp] == r.event_id for r in later) and len(later) == 3


def test_range_start_is_inclusive_end_is_exclusive_and_rows_are_sorted() -> None:
    lines = [
        wazuh("b", time="2022-01-01T10:00:00Z"),
        wazuh("a", time="2022-01-01T10:00:00Z"),
        wazuh("c", time="2022-01-01T09:59:59.999999Z"),
        wazuh("d", time="2022-01-01T11:00:00Z"),
    ]
    start, end = datetime(2022, 1, 1, 10, tzinfo=UTC), datetime(2022, 1, 1, 11, tzinfo=UTC)
    rows, summary = run(lines, start=start, end=end)
    assert [r.event_id for r in rows] == ["wz-a", "wz-b"]
    assert summary.dropped["out_of_range"] == 2


def test_fractional_epoch_is_exact() -> None:
    (row,), _ = run([], [aminer("x", "/var/log/syslog", 1641031200.25)])
    assert c.utc_text(row.timestamp) == "2022-01-01T10:00:00.250000Z"


def test_prooftrail_accepts_the_output(tmp_path: Path) -> None:
    rows, _ = run(
        [
            wazuh("1", groups=("authentication_failed",), data={"srcuser": 'a,b "q"'}),
            suricata("2"),
        ],
        [aminer('192.0.2.5 - - "GET /" 200 1')],
    )
    path = tmp_path / "part.csv"
    path.write_bytes(c.csv_bytes(rows))
    precheck(path, FileFormat.CSV)
    result = classify(parse_file(path, FileFormat.CSV), {})
    assert len(result.events) == 3 and not result.row_issues and not result.warnings
    assert {e.actor for e in result.events} == {'a,b "q"', "192.0.2.7", "192.0.2.5"}


def test_main_writes_files_and_refuses_above_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wz, am = tmp_path / "w.json", tmp_path / "a.json"
    wz.write_text(wazuh("1") + suricata("2"))
    am.write_text(aminer("x", "/var/log/syslog") + "\n")
    out, summary = tmp_path / "out.csv", tmp_path / "out.json"
    args = ["--wazuh", str(wz), "--aminer", str(am), "--from", "2022-01-01T00:00:00Z"]
    args += ["--to", "2022-01-02T00:00:00Z", "--out", str(out), "--summary", str(summary)]
    assert c.main(args) == 0
    assert out.read_bytes().splitlines()[0] == b",".join(h.encode() for h in c.HEADER)
    counts = json.loads(summary.read_text())
    assert counts["written"] == 3 and counts["read"] == {"wazuh": 1, "suricata": 1, "aminer": 1}
    out.unlink()
    monkeypatch.setattr(c, "MAX_BYTES", 50)
    assert c.main(args) == 2 and not out.exists()


# --- K-127 ---------------------------------------------------------------------------------


def test_only_wazuh_31101_is_web_error() -> None:
    access = "/var/log/apache2/site-access.log"
    assert one(wazuh("1", rule_id="31101", groups=("web",), location=access)).event_type == (
        "web_error"
    )
    burst = wazuh("2", rule_id="31101", groups=("web",), location=access, compound=True)
    assert one(burst).event_type == "wazuh:31101"
    for other in ("31151", "30305", "30306", "31104", "31516", "31122"):
        line = wazuh("3", rule_id=other, groups=("web", "attack"), location=access)
        assert one(line).event_type == f"wazuh:{other}"
    assert one(suricata("4")).event_type != "web_error"


SUDO_OK = "Jan 24 04:37:58 host sudo:    admin : TTY=pts/1 ; PWD=/tmp ; USER=root ; COMMAND=list"


def test_sudo_and_su_are_privilege_change_not_login_success() -> None:
    """K-127; K-130: only a success form read from the line is privilege_change."""
    sudo = wazuh("1", rule_id="5402", groups=("syslog", "sudo"), data={"srcuser": "admin"},
                 full_log=SUDO_OK)  # fmt: skip
    su_log = "Jan 24 04:37:40 host su[27950]: + /dev/pts/1 alice:root"
    su = wazuh("2", rule_id="5304", groups=("syslog", "su", "authentication_success"),
               full_log=su_log)  # fmt: skip
    assert one(sudo).event_type == "privilege_change" and one(sudo).actor == "admin"
    assert (one(su).event_type, one(su).actor, one(su).actor_from) == (
        "privilege_change", "alice", "privilege_line",
    )  # fmt: skip
    failed_su = wazuh("3", rule_id="5301", groups=("syslog", "su", "authentication_failed"))
    assert one(failed_su).event_type == "login_failed"
    many_sudo = wazuh("4", rule_id="5401", groups=("syslog", "sudo"), compound=True)
    assert one(many_sudo).event_type == "wazuh:5401"


@pytest.mark.parametrize(
    ("line", "actor"),
    [
        # Wazuh's decoder gives srcuser "www", dstuser "data:jhall" for this line
        ("Jan 24 04:37:40 intranet-server su[27950]: + /dev/pts/1 www-data:jhall", "www-data"),
        ("Jan 24 04:37:40 h su[1]: + /dev/pts/1 list-admin:systemd-network", "list-admin"),
        ("Jan 24 04:37:40 h su[1]: + ??? www-data:root", "www-data"),
        ("Jan 24 04:37:40 h su: Successful su for jhall by www-data", "www-data"),
        ("Jan 24 04:37:40 h su[1]: (to jhall) www-data on pts/1", "www-data"),
        ("Jan 24 04:37:40 h sudo:  backup-user : TTY=pts/0 ; PWD=/ ; USER=root ; COMMAND=/bin/ls",
         "backup-user"),
        ("Jan 24 04:37:40 h sudo: www-data : PWD=/var/www ; USER=root ; COMMAND=/usr/bin/id",
         "www-data"),
    ],
)  # fmt: skip
def test_hyphenated_accounts_are_read_from_the_line(line: str, actor: str) -> None:
    data = {"srcuser": "www", "dstuser": "data:jhall"}
    row = one(wazuh("1", rule_id="5304", groups=("syslog", "su", "sudo"), full_log=line, data=data))
    assert (row.event_type, row.actor) == ("privilege_change", actor)


@pytest.mark.parametrize(
    "line",
    [
        "Jan 24 04:37:40 h su[1]: - /dev/pts/1 www-data:jhall",
        "Jan 24 04:37:40 h su: FAILED su for root by www-data",
        "Jan 24 04:37:40 h sudo: www-data : user NOT in sudoers ; TTY=pts/1 ; PWD=/ ; "
        "USER=root ; COMMAND=/bin/sh",
        "Jan 24 04:37:40 h sudo: jo : 3 incorrect password attempts ; TTY=pts/1 ; PWD=/ ; "
        "USER=root ; COMMAND=/bin/sh",
        "Jan 24 04:37:40 h sudo: jo : command not allowed ; TTY=pts/1 ; PWD=/ ; USER=root ; "
        "COMMAND=/bin/sh",
        "line",
    ],
)
def test_refused_or_unknown_su_and_sudo_lines_keep_their_own_type(line: str) -> None:
    row = one(wazuh("1", rule_id="5405", groups=("syslog", "sudo"), full_log=line,
                    data={"srcuser": "www-data"}))  # fmt: skip
    assert (row.event_type, row.actor) == ("wazuh:5405", "www-data")


def test_pam_session_lines_for_su_and_sudo_keep_their_own_type() -> None:
    groups = ("pam", "syslog", "authentication_success")
    for service in ("su", "sudo"):
        log = f"host {service}[1]: pam_unix({service}:session): session opened for user root"
        assert one(wazuh("1", rule_id="5501", groups=groups, full_log=log)).event_type == (
            "wazuh:5501"
        )
    ssh = "host sshd[1]: pam_unix(sshd:session): session opened for user jo"
    assert one(wazuh("2", rule_id="5501", groups=groups, full_log=ssh)).event_type == (
        "login_success"
    )


def pam_failure(alert_id: str, time: str, user: str = "ann", rhost: str = "10.0.0.1") -> str:
    log = (
        "host auth: pam_unix(dovecot:auth): authentication failure; logname= uid=0 euid=0 "
        f"tty=dovecot ruser={user} rhost={rhost}  user={user}"
    )
    return wazuh(
        alert_id, groups=("pam", "syslog", "authentication_failed"), full_log=log, time=time,
        rule_id="5503", data={"srcuser": user},
    )  # fmt: skip


def dovecot_summary(
    alert_id: str, time: str, n: int = 1, secs: int = 4, user: str = "ann", rip: str = "10.0.0.1"
) -> str:
    log = (
        f"host dovecot: imap-login: Disconnected (auth failed, {n} attempts in {secs} secs): "
        f"user=<{user}>, method=PLAIN, rip={rip}, lip=10.0.0.1, TLS, session=<x>"
    )
    return wazuh(
        alert_id, groups=("dovecot", "invalid_login", "authentication_failed"), full_log=log,
        time=time, rule_id="9705", location="/var/log/mail.log", data={"srcuser": f"<{user}>"},
    )  # fmt: skip


def failed_ids(rows: list[c.Row]) -> list[str]:
    return [r.event_id for r in rows if r.event_type == "login_failed"]


def test_a_dovecot_summary_counted_by_pam_lines_is_not_a_second_failure() -> None:
    rows, summary = run(
        [pam_failure("p1", "2022-01-01T10:00:00Z"), dovecot_summary("d1", "2022-01-01T10:00:04Z")]
    )
    assert failed_ids(rows) == ["wz-p1"]
    assert {r.event_id: r.event_type for r in rows}["wz-d1"] == "wazuh:9705"
    assert summary.pairing == {"dovecot_summary_paired": 1, "dovecot_summary_unpaired": 0}


def test_pairing_window_is_s_plus_one_second() -> None:
    inside = [
        pam_failure("p", "2022-01-01T10:00:00Z"),
        dovecot_summary("d", "2022-01-01T10:00:05Z"),
    ]
    outside = [
        pam_failure("p", "2022-01-01T10:00:00Z"),
        dovecot_summary("d", "2022-01-01T10:00:06Z"),
    ]
    after = [pam_failure("p", "2022-01-01T10:00:05Z"), dovecot_summary("d", "2022-01-01T10:00:04Z")]
    assert failed_ids(run(inside)[0]) == ["wz-p"]
    assert sorted(failed_ids(run(outside)[0])) == ["wz-d", "wz-p"]
    assert sorted(failed_ids(run(after)[0])) == ["wz-d", "wz-p"]


def test_summary_stays_when_its_attempt_count_does_not_match() -> None:
    three = dovecot_summary("d", "2022-01-01T10:00:10Z", n=3, secs=12)
    pams = [pam_failure("p1", "2022-01-01T10:00:00Z"), pam_failure("p2", "2022-01-01T10:00:05Z")]
    rows, summary = run([*pams, three])
    assert failed_ids(rows) == ["wz-p1", "wz-p2", "wz-d"]
    assert summary.pairing["dovecot_summary_unpaired"] == 1
    lone, _ = run([dovecot_summary("d", "2022-01-01T10:00:10Z", n=5, secs=18)])
    assert failed_ids(lone) == ["wz-d"]  # no PAM line: one event (counts low, K-127)


def test_pairing_needs_the_same_user_address_and_host() -> None:
    summary = dovecot_summary("d", "2022-01-01T10:00:04Z")
    for pam in (
        pam_failure("p", "2022-01-01T10:00:00Z", user="bob"),
        pam_failure("p", "2022-01-01T10:00:00Z", rhost="10.0.0.2"),
        pam_failure("p", "2022-01-01T10:00:00Z").replace(
            '"10.0.0.1", "name"', '"10.9.9.9", "name"'
        ),
    ):
        assert sorted(failed_ids(run([pam, summary])[0])) == ["wz-d", "wz-p"]


def test_pam_lines_are_never_merged_two_real_attempts_stay_two() -> None:
    """Overlapping connections: a summary whose window holds more than N PAM lines is not
    paired, so the attempt is counted twice (too many, never too few, K-127)."""
    lines = [
        pam_failure("p1", "2022-01-01T10:00:00Z"),
        pam_failure("p2", "2022-01-01T10:00:02Z"),
        dovecot_summary("d1", "2022-01-01T10:00:04Z", n=1, secs=4),
        dovecot_summary("d2", "2022-01-01T10:00:05Z", n=1, secs=4),
    ]
    rows, summary = run(lines)
    assert failed_ids(rows) == ["wz-p1", "wz-p2", "wz-d1", "wz-d2"]
    assert summary.pairing == {"dovecot_summary_paired": 0, "dovecot_summary_unpaired": 2}
    two = [pam_failure("p1", "2022-01-01T10:00:00Z"), pam_failure("p2", "2022-01-01T10:00:02Z")]
    paired, _ = run([*two, dovecot_summary("d", "2022-01-01T10:00:04Z", n=2, secs=4)])
    assert failed_ids(paired) == ["wz-p1", "wz-p2"]  # two attempts stay two


def test_pairing_uses_the_kept_copy_of_a_summary() -> None:
    log_copy = dovecot_summary("d2", "2022-01-01T10:00:04Z").replace(
        "/var/log/mail.log", "/var/log/syslog"
    )
    rows, _ = run(
        [
            pam_failure("p", "2022-01-01T10:00:00Z"),
            dovecot_summary("d1", "2022-01-01T10:00:04Z"),
            log_copy,
        ]
    )
    assert failed_ids(rows) == ["wz-p"] and [r.event_id for r in rows] == ["wz-p", "wz-d1"]


def test_scan_classes_are_scan_detected() -> None:
    """K-129: the sensor's own scan class, never a single signature or rule id."""
    for name in ("ET SCAN Possible Nmap User-Agent Observed", "ET SCAN Behavioral Unusual Port"):
        row = one(suricata("1", "1", signature=name))
        assert (row.event_type, row.severity, row.actor) == ("scan_detected", 3, "192.0.2.7")
    for name in (
        "ET POLICY APT User-Agent",
        "SURICATA TLS invalid record",
        "GPL SCAN x",
        "ET SCANNER",
    ):
        assert one(suricata("2", signature=name)).event_type == "suricata:2024364"
    sshd = wazuh("3", level=6, rule_id="5706", groups=("syslog", "sshd", "recon"))
    assert (one(sshd).event_type, one(sshd).severity) == ("scan_detected", 2)
    counted = wazuh("4", rule_id="31151", groups=("web", "web_scan", "recon"), compound=True)
    assert one(counted).event_type == "wazuh:31151"
    rows, summary = run([sshd, suricata("5", signature="ET SCAN x")])
    assert summary.as_dict()["scan_detected"] == 2 == len(rows)
