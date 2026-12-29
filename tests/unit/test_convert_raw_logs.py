"""scripts/convert_raw_logs.py (K-135) on hand-written lines, never real data."""

import gzip
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from scripts import convert_raw_logs as raw

UTC0 = raw.Clock(UTC, date(2026, 1, 22))

AUTH = """\
Dec 31 23:59:58 fw sshd[10]: Invalid user admin from 192.0.2.7 port 4001
Dec 31 23:59:58 fw sshd[10]: pam_unix(sshd:auth): authentication failure; rhost=192.0.2.7
Dec 31 23:59:59 fw sshd[10]: Failed password for invalid user admin from 192.0.2.7 port 4001 ssh2
Jan  1 00:00:01 fw sshd[11]: Failed password for john from 192.0.2.7 port 4002 ssh2
Jan  1 00:00:02 fw sshd[11]: Failed keyboard-interactive/pam for john from 192.0.2.7 port 4002 ssh2
Jan  1 00:00:03 fw sshd[12]: Failed publickey for john from 192.0.2.7 port 4003 ssh2
Jan  1 00:00:04 fw sshd[11]: Accepted password for john from 192.0.2.7 port 4002 ssh2
Jan  1 00:00:04 fw sshd[11]: pam_unix(sshd:session): session opened for user john by (uid=0)
Jan  1 00:00:05 fw sudo:  john : TTY=pts/0 ; PWD=/h ; USER=root ; COMMAND=/bin/bash
Jan  1 00:00:06 fw sudo:  john : 3 incorrect password attempts ; TTY=pts/0 ; COMMAND=/x
Jan  1 00:00:07 fw su[13]: + /dev/pts/1 www-data:jhall
Jan  1 00:00:08 fw su[14]: FAILED su for root by john

this line has no syslog header
2026-01-21T10:41:00.297386+00:00 d sshd[2]: Accepted publickey for root from 10.0.0.1 port 9 ssh2
"""

ACCESS = (
    '192.0.2.7 - - [22/Sep/2025:06:26:07 +0000] "GET / HTTP/1.1" 302 452 "-" "Nikto"\n'
    '192.0.2.7 - - [22/Sep/2025:06:26:08 +0000] "GET /x HTTP/1.1" 404 396 "-" "Nikto"\n'
    '192.0.2.7 - - [22/Sep/2025:08:26:09 +0200] "GET /a=\\\\\\"<s> HTTP/1.1" 400 0 "-" "-"\n'
    '192.0.2.7 - - [22/Sep/2025:06:26:10 +0000] "GET /y HTTP/1.1" 500 10 "-" "-"\n'
    '192.0.2.8 - - [22/Sep/2025:06:26:11 +0000] "GET /z HTTP/1.1" 499 0\n'  # common format
)


def write(tmp: Path, name: str, text: str) -> Path:
    path = tmp / name
    path.write_text(text, encoding="utf-8")
    return path


def test_auth_lines(tmp_path: Path) -> None:
    rows, summary = raw.convert([("fw", write(tmp_path, "auth.log", AUTH))], UTC0)
    got = [(r.timestamp.isoformat(), r.event_type, r.severity, r.actor) for r in rows]
    assert got == [
        # 31 December goes to 2025: the latest year not after 22 January 2026
        ("2025-12-31T23:59:59+00:00", "login_failed", 2, "admin"),
        ("2026-01-01T00:00:01+00:00", "login_failed", 2, "john"),
        ("2026-01-01T00:00:02+00:00", "login_failed", 2, "john"),
        ("2026-01-01T00:00:04+00:00", "login_success", 1, "john"),
        ("2026-01-01T00:00:05+00:00", "privilege_change", 1, "john"),
        ("2026-01-01T00:00:07+00:00", "privilege_change", 1, "www-data"),  # K-130 form
        ("2026-01-21T10:41:00.297386+00:00", "login_success", 1, "root"),  # RFC 3339
    ]
    assert {r.source for r in rows} == {"auth"} and {r.asset_id for r in rows} == {"fw"}
    file = summary["files"]["fw:auth.log"]  # type: ignore[index]
    # one event per attempt: Invalid user, PAM failure, publickey, session, refused sudo
    # and failed su are known lines but not events; nothing is dropped without a count
    assert file == {
        "lines": 15,
        "written": {"login_failed": 3, "login_success": 2, "privilege_change": 2},
        "not_events": {"sshd": 4, "sudo": 1, "su": 1},
        "not_understood": 1,
        "empty": 1,
        "mail_failed_attempts": 0,
    }


def test_access_lines(tmp_path: Path) -> None:
    rows, summary = raw.convert([("web01", write(tmp_path, "access.log", ACCESS))], UTC0)
    assert [
        (r.timestamp.strftime("%H:%M:%S"), r.event_type, r.severity, r.actor) for r in rows
    ] == [
        ("06:26:08", "web_error", 2, "192.0.2.7"),
        ("06:26:09", "web_error", 2, "192.0.2.7"),  # +0200 read, escaped quote accepted
        ("06:26:11", "web_error", 2, "192.0.2.8"),
    ]
    assert {r.source for r in rows} == {"web"}
    file = summary["files"]["web01:access.log"]  # type: ignore[index]
    assert file["not_events"] == {"access_log": 2} and file["not_understood"] == 0


def test_classic_line_without_clock_stops(tmp_path: Path) -> None:
    path = write(tmp_path, "auth.log", AUTH)
    with pytest.raises(raw.TimeError):
        raw.convert([("fw", path)], raw.Clock())
    # RFC 3339 and access lines need no options
    rows, _ = raw.convert([("w", write(tmp_path, "access.log", ACCESS))], raw.Clock())
    assert len(rows) == 3


def test_offset_and_gzip(tmp_path: Path) -> None:
    line = "Sep 22 08:46:09 v sshd[1]: Accepted publickey for webadmin from 192.0.2.7 port 1 ssh2\n"
    path = tmp_path / "auth.log.2.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write(line + line)
    clock = raw.Clock(raw.parse_offset("+02:00"), date(2025, 9, 23))
    rows, _ = raw.convert([("v", path)], clock)
    assert [r.timestamp for r in rows] == [datetime(2025, 9, 22, 6, 46, 9, tzinfo=UTC)] * 2
    assert rows[0].event_id != rows[1].event_id  # the same text twice is two events
    assert raw.parse_offset("-0530").utcoffset(None) == -timedelta(hours=5, minutes=30)


def test_csv_has_the_seven_columns(tmp_path: Path) -> None:
    rows, _ = raw.convert([("web01", write(tmp_path, "access.log", ACCESS))], UTC0)
    lines = raw.csv_bytes(rows).decode().splitlines()
    assert lines[0] == "event_id,timestamp,source,asset_id,event_type,severity,actor"
    assert lines[1].endswith(",2025-09-22T06:26:08.000000Z,web,web01,web_error,2,192.0.2.7")


def test_measure_reads_victims_only(tmp_path: Path) -> None:
    from scripts import measure_raw_logs as measure

    for name in (
        "attacker/logs/log/auth.log",
        "videoserver/logs/log/auth.log",
        "videoserver/logs/access.log.1",
        "videoserver/logs/log/apache2/access.log",
        "videoserver/logs/log/syslog",
        "inetfw/logs/log/squid/access.log",
        "reposerver/logs/log/puppetlabs/puppetserver/puppetserver-access.log",
        "web01/logs/log/nginx/access.log.2.gz",
    ):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("")
    got = [f"{asset}:{path.relative_to(tmp_path)}" for asset, path in measure.inputs_of(tmp_path)]
    assert got == [
        "videoserver:videoserver/logs/log/auth.log",
        "videoserver:videoserver/logs/log/apache2/access.log",
        "videoserver:videoserver/logs/access.log.1",
        "web01:web01/logs/log/nginx/access.log.2.gz",
    ]


MAIL = """\
2026-01-21T10:10:28.507215+00:00 mx postfix/smtpd[104]: NOQUEUE: reject: VRFY from [192.0.2.7]
2026-01-21T10:11:31.397576+00:00 mx dovecot: imap-login: Disconnected: Connection closed \
(auth failed, 3 attempts in 17 secs): user=<alice>, method=LOGIN, rip=192.0.2.7, lip=10.0.0.4
2026-01-21T10:11:40.000000+00:00 mx dovecot: auth: pam_unix(dovecot:auth): authentication \
failure; logname= uid=0 euid=0 tty=dovecot ruser=alice rhost=192.0.2.7  user=alice
Jan 21 10:12:00 mx dovecot: pop3-login: Aborted login (auth failed, 1 attempts in 2 secs): \
user=<bob>, method=PLAIN, rip=192.0.2.8
Jan 21 10:12:05 mx dovecot[77]: imap-login: Disconnected (auth failed, 2 attempts in 9 secs): \
user=<carol>, method=PLAIN, rip=192.0.2.9
Jan 21 10:12:06 mx imap-login: Disconnected (auth failed, 1 attempts in 3 secs): \
user=<dave>, rip=192.0.2.9
Jan 21 10:12:07 mx dovecot: imap-login: Disconnected (no auth attempts in 0 secs): user=<>, \
rip=192.0.2.9
Jan 21 10:12:08 mx dovecot: imap-login: Disconnected (auth failed, 1 attempts in 1 secs): \
user=<>, rip=192.0.2.9
2026-01-21T10:31:01.776508+00:00 mx dovecot: imap-login: Login: user=<alice>, method=LOGIN, \
rip=192.0.2.7, lip=10.0.0.4, mpid=139, session=<c+W6aeNIpJPAKgGu>
"""


def test_dovecot_lines(tmp_path: Path) -> None:
    rows, summary = raw.convert([("mx", write(tmp_path, "mail.log", MAIL))], UTC0)
    got = [
        (r.timestamp.strftime("%H:%M:%S"), r.source, r.event_type, r.severity, r.actor)
        for r in rows
    ]
    assert got == [
        ("10:11:31", "mail", "login_failed", 2, "alice"),  # one line, three attempts
        ("10:12:00", "mail", "login_failed", 2, "bob"),  # pop3, Aborted login
        ("10:12:05", "mail", "login_failed", 2, "carol"),  # program with a pid
        ("10:12:06", "mail", "login_failed", 2, "dave"),  # imap-login as the program
        ("10:31:01", "mail", "login_success", 1, "alice"),
    ]
    file = summary["files"]["mx:mail.log"]  # type: ignore[index]
    # the attempts are counted, not invented as events; PAM's own line, postfix, a
    # connection without attempts and a failure without a user are known, not events
    assert file["mail_failed_attempts"] == 7
    assert file["not_events"] == {"dovecot": 3, "postfix/smtpd": 1}
    assert file["not_understood"] == 0


USERADD = """\
Sep 22 06:44:01 vs useradd[16933]: new group: name=webadmin, GID=1003
Sep 22 06:44:01 vs useradd[16933]: new user: name=webadmin, UID=1003, GID=1003, home=/home/webadmin, shell=/bin/bash, from=/dev/pts/1
Sep 22 06:44:02 vs useradd[16934]: failed adding user 'x', exit code: 9
Sep 22 06:44:03 vs usermod[17000]: add 'webadmin' to group 'sudo'
Sep 22 06:46:39 vs sudo: webadmin : TTY=pts/2 ; PWD=/home/webadmin ; USER=root ; COMMAND=/usr/bin/cat /etc/shadow
"""  # noqa: E501


def test_useradd_new_user_is_account_created(tmp_path: Path) -> None:
    """K-139: only ``new user: name=U,``; the actor is the new account, severity 3 (5902)."""
    clock = raw.Clock(UTC, date(2025, 9, 29))
    rows, summary = raw.convert([("vs", write(tmp_path, "auth.log", USERADD))], clock)
    got = [(r.timestamp.isoformat(), r.event_type, r.severity, r.actor) for r in rows]
    assert got == [
        ("2025-09-22T06:44:01+00:00", "account_created", 3, "webadmin"),
        ("2025-09-22T06:46:39+00:00", "privilege_change", 1, "webadmin"),
    ]
    file = summary["files"]["vs:auth.log"]  # type: ignore[index]
    assert file["written"] == {"account_created": 1, "privilege_change": 1}
    assert file["not_events"] == {"useradd": 2, "usermod": 1}
    assert raw.SEVERITY["account_created"] == 3
