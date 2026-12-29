"""Raw Linux logs to ProofTrail's seven-column CSV, without Wazuh (K-135).

Reads plain log files line by line (``.gz`` too) and writes the lines it knows as events:

* **auth** (syslog, any file such as ``auth.log`` or ``secure``):

  * sshd ``Failed password`` / ``Failed keyboard-interactive/pam`` -> ``login_failed``;
  * sshd ``Accepted <method> for <user>`` -> ``login_success``;
  * a successful sudo or su, read with the K-130 forms of ``convert_ait_ads.py`` ->
    ``privilege_change`` (actor: the account that changed);
  * useradd ``new user: name=<U>,`` -> ``account_created`` (actor: the new account U; who
    created it is not in the line; K-139). useradd's other lines (``new group``) are known but
    not events.

* **mail** (Dovecot, any syslog file such as ``mail.log``; K-136): ``imap-login`` or
  ``pop3-login`` ``Login: user=<U>`` -> ``login_success``; ``Disconnected`` or ``Aborted
  login`` ``(auth failed, N attempts in S secs): user=<U>`` -> one ``login_failed`` (N goes
  to the summary). A line without a user (``user=<>``) is not an event.

* **web** (Apache or Nginx access log, common or combined format): status 400-499 ->
  ``web_error`` (actor: the client address, the first field).

Severity is fixed before any run (K-135) and equals what the Wazuh conversion (K-126)
gives the same line: login_failed 2 (Wazuh 5760, level 5), login_success 1 (5715, level 3),
privilege_change 1 (5402 / 5304, level 3), web_error 2 (31101, level 5); Dovecot's
login_failed 2 (9705, level 5) and login_success 1 (9701, level 3); account_created 3
(5902 "New user added to the system", level 8, checked on CAM-LDS scenario_1's own Wazuh
alerts; K-139). Only this converter writes ``account_created``: ``convert_ait_ads.py`` is
frozen (K-133), and AIT-ADS's alerts hold no 5901-5909 at all. One event is
written per attempt: the other lines of the same attempt (``Invalid user``, PAM's
``authentication failure``, session opened/closed) are known but not events.

**Time.** RFC 3339 syslog lines and access log lines carry their year and offset. Classic
syslog lines (``Sep 22 06:46:09``) carry neither: they need ``--offset`` (for example
``+00:00``) and ``--yearless-before`` (a date). Such a line is put in the latest year in
which it does not fall after that date. Without the two options a classic line stops the
conversion with an error; it is never guessed.

**Nothing is dropped silently.** The summary counts, per file, the lines written, the lines
that are known but are not events (per program), the lines whose header was not understood,
and the empty ones.

Standard library only. Usage::

    python scripts/convert_raw_logs.py --input reposerver:auth.log --input web01:access.log \\
        --offset +00:00 --yearless-before 2025-12-13 --out part.csv --summary part.json
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.convert_ait_ads import privilege_actor  # noqa: E402  (K-130 forms, unchanged)

HEADER = ("event_id", "timestamp", "source", "asset_id", "event_type", "severity", "actor")
SEVERITY = {
    "login_failed": 2,
    "login_success": 1,
    "privilege_change": 1,
    "web_error": 2,
    "account_created": 3,  # K-139
}
USERADD = re.compile(r"^new user: name=(?P<user>[^,\s]+),")
MONTHS = {
    m: i
    for i, m in enumerate(
        ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1
    )
}

CLASSIC = re.compile(
    r"^(?P<mon>[A-Z][a-z]{2}) +(?P<day>\d{1,2}) (?P<time>\d{2}:\d{2}:\d{2})"
    r" (?P<host>\S+) (?P<prog>[^\s:\[]+)(?:\[\d+\])?: (?P<msg>.*)$"
)
RFC3339 = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:?\d{2}))"
    r" (?P<host>\S+) (?P<prog>[^\s:\[]+)(?:\[\d+\])?: (?P<msg>.*)$"
)
ACCESS = re.compile(
    r"^(?P<client>\S+) \S+ \S+ \[(?P<ts>\d{2}/[A-Z][a-z]{2}/\d{4}:\d{2}:\d{2}:\d{2} [+-]\d{4})\]"
    r' "(?P<request>(?:[^"\\]|\\.)*)" (?P<status>\d{3}) \S+.*$'  # Apache escapes " as \"
)
SSH_FAILED = re.compile(
    r"^Failed (?:password|keyboard-interactive/pam) for (?:invalid user )?(?P<user>\S+)"
    r" from \S+ port \d+"
)
SSH_ACCEPTED = re.compile(r"^Accepted \S+ for (?P<user>\S+) from \S+ port \d+")
# Dovecot's login processes (K-136): one line per connection. A failed connection's line
# says how many passwords it tried; the line is one event (it has one time), and the
# attempts are added up in the summary, never written as invented events (as K-127 does for
# a summary without PAM lines).
DOVECOT_LOGIN = re.compile(r"^(?:dovecot: )?(?:imap|pop3)-login: (?P<rest>.*)$")
DOVECOT_SUCCESS = re.compile(r"^Login: user=<(?P<user>[^>]+)>")
DOVECOT_FAILED = re.compile(
    r"^(?:Disconnected|Aborted login)(?:: [^(]*)? \(auth failed, (?P<n>\d+) attempts? in "
    r"\d+ secs?\): user=<(?P<user>[^>]+)>"
)
DOVECOT_PROGRAMS = frozenset({"dovecot", "imap-login", "pop3-login"})


class TimeError(ValueError):
    """A classic syslog line without the options that place it in time."""


@dataclass(frozen=True, slots=True)
class Row:
    event_id: str
    timestamp: datetime
    source: str
    asset_id: str
    event_type: str
    severity: int
    actor: str

    def cells(self) -> tuple[str, ...]:
        moment = self.timestamp.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        return (
            self.event_id,
            moment,
            self.source,
            self.asset_id,
            self.event_type,
            str(self.severity),
            self.actor,
        )


@dataclass
class FileSummary:
    lines: int = 0
    written: Counter[str] = field(default_factory=Counter)
    not_events: Counter[str] = field(default_factory=Counter)  # known header, per program
    not_understood: int = 0
    empty: int = 0
    mail_failed_attempts: int = 0  # Dovecot: attempts named by the login_failed lines

    def as_dict(self) -> dict[str, object]:
        return {
            "lines": self.lines,
            "written": dict(sorted(self.written.items())),
            "not_events": dict(self.not_events.most_common()),
            "not_understood": self.not_understood,
            "empty": self.empty,
            "mail_failed_attempts": self.mail_failed_attempts,
        }


@dataclass(frozen=True, slots=True)
class Clock:
    """How a classic syslog line is placed in time; both parts are given by the user."""

    offset: timezone | None = None
    yearless_before: date | None = None

    def classic(self, month: str, day: str, clock: str) -> datetime:
        if self.offset is None or self.yearless_before is None:
            raise TimeError(
                "a syslog line without year and offset needs --offset and --yearless-before"
            )
        hour, minute, second = (int(x) for x in clock.split(":"))
        for year in range(self.yearless_before.year, self.yearless_before.year - 2, -1):
            try:
                moment = datetime(
                    year, MONTHS[month], int(day), hour, minute, second, tzinfo=self.offset
                )
            except ValueError:  # 29 February in a year without it
                continue
            if moment.date() <= self.yearless_before:
                return moment.astimezone(UTC)
        raise TimeError(f"cannot place {month} {day} before {self.yearless_before}")


def parse_offset(text: str) -> timezone:
    match = re.fullmatch(r"([+-])(\d{2}):?(\d{2})", text.strip())
    if not match:
        raise argparse.ArgumentTypeError(f"offset must look like +00:00, not {text!r}")
    sign = 1 if match.group(1) == "+" else -1
    return timezone(sign * timedelta(hours=int(match.group(2)), minutes=int(match.group(3))))


def _event_id(asset: str, name: str, number: int, line: str) -> str:
    key = "\0".join((asset, name, str(number), line))
    return "raw-" + hashlib.sha256(key.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def auth_event(message: str) -> tuple[str, str] | None:
    """(event_type, actor) for a known auth message, None for any other."""
    if match := SSH_FAILED.match(message):
        return "login_failed", match.group("user")
    if match := SSH_ACCEPTED.match(message):
        return "login_success", match.group("user")
    return None


def dovecot_event(program: str, message: str) -> tuple[str, str, int] | None:
    """(event_type, actor, attempts) for a Dovecot login line, None for any other."""
    login = DOVECOT_LOGIN.match(message if program == "dovecot" else f"{program}: {message}")
    if not login:
        return None
    if match := DOVECOT_SUCCESS.match(login.group("rest")):
        return "login_success", match.group("user"), 0
    if match := DOVECOT_FAILED.match(login.group("rest")):
        return "login_failed", match.group("user"), int(match.group("n"))
    return None


def read_line(line: str, clock: Clock) -> tuple[datetime, str, str, str] | str | None:
    """(time, source, event_type, actor) for an event; a program name for a known header
    that is not an event; None for a line whose header is not understood."""
    if match := ACCESS.match(line):
        moment = datetime.strptime(match.group("ts"), "%d/%b/%Y:%H:%M:%S %z").astimezone(UTC)
        if 400 <= int(match.group("status")) <= 499:
            return moment, "web", "web_error", match.group("client")
        return "access_log"
    syslog = RFC3339.match(line) or CLASSIC.match(line)
    if not syslog:
        return None
    program, message = syslog.group("prog"), syslog.group("msg")
    found: tuple[str, str] | None = None
    source = "auth"
    if program in DOVECOT_PROGRAMS:
        if (mail := dovecot_event(program, message)) is not None:
            found, source = (mail[0], mail[1]), "mail"
    elif program == "sshd":
        found = auth_event(message)
    elif program in ("sudo", "su") and (acting := privilege_actor(line)) is not None:
        found = ("privilege_change", acting)
    elif program == "useradd" and (created := USERADD.match(message)):
        found = ("account_created", created.group("user"))
    if found is None:
        return program
    if "ts" in syslog.groupdict():
        moment = datetime.fromisoformat(syslog.group("ts").replace("Z", "+00:00"))
        moment = moment.astimezone(UTC)
    else:
        moment = clock.classic(syslog.group("mon"), syslog.group("day"), syslog.group("time"))
    return moment, source, found[0], found[1]


def _lines(path: Path) -> Iterator[str]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", errors="surrogateescape", newline="") as handle:
        for line in handle:
            yield line.rstrip("\r\n")


def convert_file(asset: str, path: Path, clock: Clock, summary: FileSummary) -> list[Row]:
    rows: list[Row] = []
    for number, line in enumerate(_lines(path), 1):
        summary.lines += 1
        if not line.strip():
            summary.empty += 1
            continue
        found = read_line(line, clock)
        if found is None:
            summary.not_understood += 1
            continue
        if isinstance(found, str):
            summary.not_events[found] += 1
            continue
        moment, source, event_type, actor = found
        rows.append(
            Row(
                _event_id(asset, path.name, number, line),
                moment,
                source,
                asset,
                event_type,
                SEVERITY[event_type],
                actor,
            )
        )
        summary.written[event_type] += 1
        if source == "mail" and event_type == "login_failed":
            syslog = RFC3339.match(line) or CLASSIC.match(line)
            mail = dovecot_event(syslog.group("prog"), syslog.group("msg")) if syslog else None
            summary.mail_failed_attempts += mail[2] if mail else 0
    return rows


def convert(
    inputs: Sequence[tuple[str, Path]], clock: Clock
) -> tuple[list[Row], dict[str, object]]:
    """All files, rows in (timestamp, event_id) order, and a summary per file."""
    rows: list[Row] = []
    files: dict[str, object] = {}
    totals: Counter[str] = Counter()
    for asset, path in inputs:
        summary = FileSummary()
        rows.extend(convert_file(asset, path, clock, summary))
        files[f"{asset}:{path.name}"] = summary.as_dict()
        totals.update(summary.written)
        totals["lines"] += summary.lines
        totals["not_understood"] += summary.not_understood
        totals["not_events"] += sum(summary.not_events.values())
    rows.sort(key=lambda r: (r.timestamp, r.event_id))
    return rows, {"totals": dict(totals), "files": files}


def csv_bytes(rows: Iterable[Row]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADER)
    for row in rows:
        writer.writerow(row.cells())
    return buffer.getvalue().encode("utf-8", "surrogateescape")


def _input(text: str) -> tuple[str, Path]:
    asset, sep, path = text.partition(":")
    if not sep or not asset or not path:
        raise argparse.ArgumentTypeError("--input must be ASSET:PATH")
    return asset, Path(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--input", type=_input, action="append", required=True)
    parser.add_argument("--offset", type=parse_offset)
    parser.add_argument("--yearless-before", type=date.fromisoformat)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        rows, summary = convert(args.input, Clock(args.offset, args.yearless_before))
    except TimeError as error:
        parser.error(str(error))
    data = csv_bytes(rows)
    args.out.write_bytes(data)
    summary["written"], summary["bytes"] = len(rows), len(data)
    args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(rows), "rows,", len(data), "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
