"""AIT Alert Data Set (AIT-ADS) alerts to ProofTrail's seven-column CSV (K-126).

Reads one scenario's ``<scenario>_wazuh.json`` (Wazuh and Suricata) and
``<scenario>_aminer.json`` line by line, never the whole file, and writes the alerts whose
time falls in [--from, --to) as a CSV that ProofTrail accepts. Every table below was fixed
before the first run (K-126) and is not tuned to results. Standard library only.

Usage::

    python scripts/convert_ait_ads.py --wazuh W.json --aminer A.json \\
        --from 2022-01-24T02:46:00Z --to 2022-01-24T04:53:13Z --out part.csv --summary part.json

The summary counts what was read, dropped (copies, out of range) and where each actor came
from; it holds no alert content.
"""

import argparse
import csv
import hashlib
import io
import ipaddress
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

HEADER = ("event_id", "timestamp", "source", "asset_id", "event_type", "severity", "actor")
MAX_BYTES = 10 * 1024 * 1024  # server.max_upload_mb = 10 (K-37)

# Log file -> kind of record (K-126). First matching rule wins; anything else is "other".
SOURCE_RULES: tuple[tuple[str, str], ...] = (
    ("/var/log/auth.log", "auth"),
    ("/var/log/apache2/", "web"),
    ("/var/log/horde/", "web"),
    ("/var/log/mail.log", "mail"),
    ("/var/log/mail.info", "mail"),
    ("/var/log/exim4/", "mail"),
    ("/var/log/suricata/", "network"),
    ("/var/log/openvpn.log", "network"),
    ("/var/log/dnsmasq.log", "dns"),
    ("/var/log/audit/", "audit"),
    ("/var/log/syslog", "system"),
    ("/var/log/messages", "system"),
    ("/var/log/user.log", "system"),
    ("/var/log/logstash/", "system"),
)
OTHER = "other"

# Wazuh's Suricata copies (K-126): the same alerts come from eve.json as Suricata records.
FAST_LOG = "/var/log/suricata/fast.log"
# When one Wazuh alert is written from several files, the lowest rank is kept.
COPY_RANK = {"/var/log/syslog": 2, "/var/log/messages": 2, "/var/log/mail.info": 1}

DOVECOT_USER = re.compile(r"user=<([^>]+)>")

# K-127 (1): Wazuh's "Web server 400 error code" (access log, status 4xx).
WEB_ERROR_RULES = frozenset({"31101"})
# K-129: what a sensor itself names a scan. Suricata signatures of the Emerging Threats
# "SCAN" class, and Wazuh rules in its "recon" group that are not compound (31151 counts
# 400 errors and stays wazuh:31151, like every compound rule).
SCAN_SIGNATURE_PREFIX = "ET SCAN "
SCAN_GROUP = "recon"
SCAN_DETECTED = "scan_detected"
# K-130: su and sudo lines are read from the line itself. Wazuh's decoder cuts "+ /dev/pts/1
# www-data:jhall" at the first hyphen ("www", "data:jhall"); a Linux user name may hold a
# hyphen but never a colon. Only these success forms are privilege_change; any other su or
# sudo line (refused, not in sudoers, wrong password, an unknown form) keeps its own type.
SU_PLUS = re.compile(r"\bsu(?:\[\d+\])?: \+ \S+ ([^\s:]+):([^\s:]+)\s*$")
SU_SUCCESSFUL = re.compile(r"\bSuccessful su for ([^\s:]+) by ([^\s:]+)\s*$")
SU_TO = re.compile(r"\bsu(?:\[\d+\])?: \(to ([^\s:)]+)\) ([^\s:]+) on \S+\s*$")
SUDO_RAN = re.compile(r"\bsudo(?:\[\d+\])?:\s+([^\s:]+) : (?:TTY|PWD)=.*; COMMAND=")
# K-127 (2): PAM's own session line for su or sudo is a second record of the same change.
PAM_PRIVILEGE_SESSION = re.compile(r"pam_unix\((?:su|su-l|sudo|sudo-i):session\)")
# K-127 (3): one PAM line per password check, one imap-login summary per connection.
PAM_DOVECOT_FAILURE = re.compile(
    r"pam_unix\(dovecot:auth\): authentication failure;.*\brhost=(\S*)\s+user=(\S+)"
)
DOVECOT_SUMMARY = re.compile(
    r"\b(?:imap|pop3|managesieve)-login: Disconnected \(auth failed, (\d+) attempts? in "
    r"(\d+) secs?\): user=<([^>]*)>.*?\brip=([^,\s]+)"
)


def source_kind(path: str) -> str:
    for prefix, kind in SOURCE_RULES:
        if path.startswith(prefix) if prefix.endswith("/") else path == prefix:
            return kind
    return OTHER


def wazuh_severity(level: int) -> int:
    """Wazuh 0-15 -> 0-4 by Wazuh's own level definitions (K-126)."""
    if not 0 <= level <= 15:
        raise ValueError(f"Wazuh level out of range: {level}")
    return 0 if level <= 2 else 1 if level <= 4 else 2 if level <= 7 else 3 if level <= 11 else 4


SURICATA_SEVERITY = {1: 3, 2: 2, 3: 1}
AMINER_SEVERITY = 2


def utc_text(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def iso_time(text: str) -> datetime:
    """Wazuh ``@timestamp`` (…Z) and Suricata ``data.timestamp`` (…+0000)."""
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError(f"timestamp without offset: {text}")
    return moment.astimezone(UTC)


def epoch_time(value: object) -> datetime:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"not an epoch: {value!r}")
    seconds = Decimal(str(value))
    whole = int(seconds)
    micro = int(((seconds - whole) * 1_000_000).to_integral_value())
    return datetime.fromtimestamp(whole, UTC).replace(microsecond=micro)


def plain_user(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.startswith("<") and text.endswith(">"):
        text = text[1:-1].strip()
    return text or None


@dataclass(frozen=True, slots=True)
class Row:
    event_id: str
    timestamp: datetime
    source: str
    asset_id: str
    event_type: str
    severity: int
    actor: str
    actor_from: str  # summary only: user, privilege_line, dovecot_user, ip, apache_ip, unknown

    def cells(self) -> tuple[str, ...]:
        return (
            self.event_id,
            utc_text(self.timestamp),
            self.source,
            self.asset_id,
            self.event_type,
            str(self.severity),
            self.actor,
        )


def _actor(user: str | None, user_from: str, ip: object, event_id: str) -> tuple[str, str]:
    if user:
        return user, user_from
    if isinstance(ip, str) and ip.strip():
        return ip.strip(), "ip"
    return f"unknown:{event_id}", "unknown"


def is_compound(rule: dict[str, Any]) -> bool:
    """A Wazuh rule that fires on several earlier alerts (``frequency``), e.g. brute force."""
    return "frequency" in rule


def wazuh_row(record: dict[str, Any], paired_summary: bool = False) -> Row:
    """One Wazuh or Suricata record from ``<scenario>_wazuh.json`` (fast.log already dropped).

    ``paired_summary``: a Dovecot summary whose attempts are all counted by PAM lines (K-127).
    """
    rule = record["rule"]
    raw_data = record.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
    event_id = f"wz-{record['id']}"
    asset = str(record["agent"]["ip"])
    source = source_kind(str(record["location"]))
    groups = rule.get("groups") or []
    if "suricata" in groups:
        alert = data["alert"]
        actor, actor_from = _actor(None, "", data.get("src_ip"), event_id)
        return Row(
            event_id=event_id,
            timestamp=iso_time(str(data["timestamp"])),
            source=source,
            asset_id=asset,
            event_type=suricata_event_type(alert),
            severity=SURICATA_SEVERITY[int(alert["severity"])],
            actor=actor,
            actor_from=actor_from,
        )
    user = plain_user(data.get("srcuser")) or plain_user(data.get("dstuser"))
    user_from = "user"
    if not user and "dovecot" in groups:
        match = DOVECOT_USER.search(str(record.get("full_log", "")))
        user = plain_user(match.group(1)) if match else None
        user_from = "dovecot_user"
    full_log = str(record.get("full_log", ""))
    acting = privilege_actor(full_log) if "sudo" in groups or "su" in groups else None
    if acting is not None:
        user, user_from = acting, "privilege_line"  # K-130: the account that changed
    event_type = event_type_of(rule, groups, full_log, paired_summary, acting is not None)
    actor, actor_from = _actor(user, user_from, data.get("srcip"), event_id)
    return Row(
        event_id=event_id,
        timestamp=iso_time(str(record["@timestamp"])),
        source=source,
        asset_id=asset,
        event_type=event_type,
        severity=wazuh_severity(int(rule["level"])),
        actor=actor,
        actor_from=actor_from,
    )


def suricata_event_type(alert: dict[str, Any]) -> str:
    """K-129: an "ET SCAN" signature is scan_detected; every other one keeps its id."""
    if str(alert.get("signature", "")).startswith(SCAN_SIGNATURE_PREFIX):
        return SCAN_DETECTED
    return f"suricata:{alert['signature_id']}"


def privilege_actor(full_log: str) -> str | None:
    """K-130: the account that ran a successful su or sudo, from the line; None otherwise."""
    if match := SU_PLUS.search(full_log):
        return match.group(1)
    if match := SU_SUCCESSFUL.search(full_log) or SU_TO.search(full_log):
        return match.group(2)
    if match := SUDO_RAN.search(full_log):
        return match.group(1)
    return None


def event_type_of(
    rule: dict[str, Any],
    groups: list[str],
    full_log: str,
    paired_summary: bool,
    privilege_success: bool = False,
) -> str:
    """K-126, K-127, K-129 and K-130: a compound rule (``frequency``) always keeps its own type."""
    own = f"wazuh:{rule['id']}"
    if is_compound(rule):
        return own
    if str(rule["id"]) in WEB_ERROR_RULES:
        return "web_error"
    if SCAN_GROUP in groups:
        return SCAN_DETECTED  # K-129
    if "authentication_failed" in groups:
        return own if paired_summary else "login_failed"
    if "sudo" in groups or "su" in groups:
        # K-130: only a success form read from the line; PAM's su/sudo session lines have no
        # sudo or su group and are handled below (K-127)
        return "privilege_change" if privilege_success else own
    if "authentication_success" in groups:
        return own if PAM_PRIVILEGE_SESSION.search(full_log) else "login_success"
    return own


def apache_client_ip(path: str, raw: object) -> str | None:
    """First field of an Apache access log line, only if it is an IP address (K-126)."""
    name = path.rsplit("/", 1)[-1]
    if not path.startswith("/var/log/apache2/") or "access" not in name:
        return None
    if not isinstance(raw, str):
        return None
    first = raw.split(" ", 1)[0]
    try:
        return str(ipaddress.ip_address(first))
    except ValueError:
        return None


def aminer_row(line: str, record: dict[str, Any]) -> Row:
    log = record["LogData"]
    component = record["AnalysisComponent"]
    event_id = "am-" + hashlib.sha256(line.rstrip("\r\n").encode()).hexdigest()[:16]
    path = str((log.get("LogResources") or [""])[0])
    raw = (log.get("RawLogData") or [None])[0]
    ip = apache_client_ip(path, raw)
    actor, actor_from = _actor(None, "", ip, event_id)
    return Row(
        event_id=event_id,
        timestamp=epoch_time(log["Timestamps"][0]),
        source=source_kind(path),
        asset_id=str(record["AMiner"]["ID"]),
        event_type=f"aminer:{component['AnalysisComponentType']}",
        severity=AMINER_SEVERITY,
        actor=actor,
        actor_from="apache_ip" if actor_from == "ip" else actor_from,
    )


def _copy_key(record: dict[str, Any]) -> bytes:
    text = json.dumps(
        [record["agent"]["ip"], record["rule"]["id"], record.get("full_log")], ensure_ascii=False
    )
    return hashlib.sha256(text.encode()).digest()[:16]


def _rank(location: str) -> tuple[int, str]:
    return (COPY_RANK.get(location, 0), location)


@dataclass(frozen=True, slots=True)
class _Attempt:
    key: bytes
    rank: tuple[int, str]
    host: str
    user: str
    address: str
    time: datetime
    attempts: int = 0  # summaries only
    seconds: int = 0


@dataclass(frozen=True, slots=True)
class FirstPass:
    best: dict[bytes, tuple[int, str]]  # the file whose copy of an alert stays
    paired: frozenset[bytes]  # Dovecot summaries whose attempts PAM already counts
    unpaired: int


def first_pass(lines: Iterable[str]) -> FirstPass:
    """Copies across files (K-126) and PAM-Dovecot pairs (K-127), without keeping records."""
    best: dict[bytes, tuple[int, str]] = {}
    pam: list[_Attempt] = []
    summaries: list[_Attempt] = []
    for line in lines:
        record = json.loads(line)
        location = str(record["location"])
        groups = record["rule"].get("groups") or []
        if location == FAST_LOG or "suricata" in groups:
            continue
        key = _copy_key(record)
        rank = _rank(location)
        if key not in best or rank < best[key]:
            best[key] = rank
        if "authentication_failed" not in groups or is_compound(record["rule"]):
            continue
        full_log = str(record.get("full_log", ""))
        host, moment = str(record["agent"]["ip"]), iso_time(str(record["@timestamp"]))
        if found := PAM_DOVECOT_FAILURE.search(full_log):
            pam.append(_Attempt(key, rank, host, found.group(2), found.group(1), moment))
        elif found := DOVECOT_SUMMARY.search(full_log):
            n, secs, user, address = found.groups()
            summaries.append(_Attempt(key, rank, host, user, address, moment, int(n), int(secs)))
    kept_pam = sorted((a for a in pam if best[a.key] == a.rank), key=lambda a: (a.time, a.key))
    used: set[int] = set()
    paired: set[bytes] = set()
    unpaired = 0
    kept = (a for a in summaries if best[a.key] == a.rank)
    for summary in sorted(kept, key=lambda a: (a.time, a.key)):
        earliest = summary.time - timedelta(seconds=summary.seconds + 1)
        found_pam = [
            k
            for k, a in enumerate(kept_pam)
            if k not in used
            and (a.host, a.user, a.address) == (summary.host, summary.user, summary.address)
            and earliest <= a.time <= summary.time
        ]
        if len(found_pam) == summary.attempts:
            used.update(found_pam)
            paired.add(summary.key)
        else:
            unpaired += 1
    return FirstPass(best, frozenset(paired), unpaired)


@dataclass
class Summary:
    read: Counter[str]
    dropped: Counter[str]
    sources: Counter[str]
    actors: Counter[str]
    event_types: Counter[str]
    severities: Counter[str]
    other_files: Counter[str]
    pairing: Counter[str] = field(default_factory=Counter)
    written: int = 0
    bytes: int = 0

    def as_dict(self) -> dict[str, object]:
        return {
            "read": dict(self.read),
            "dropped": dict(self.dropped),
            "written": self.written,
            "bytes": self.bytes,
            "sources": dict(sorted(self.sources.items())),
            "other_files": dict(sorted(self.other_files.items())),
            "actor_from": dict(sorted(self.actors.items())),
            "severity": dict(sorted(self.severities.items())),
            "event_types": len(self.event_types),
            "pairing": dict(self.pairing),
            "web_error": self.event_types["web_error"],
            "scan_detected": self.event_types[SCAN_DETECTED],
            "privilege_change": self.event_types["privilege_change"],
            "login_failed": self.event_types["login_failed"],
            "login_success": self.event_types["login_success"],
        }


def new_summary() -> Summary:
    return Summary(Counter(), Counter(), Counter(), Counter(), Counter(), Counter(), Counter())


def convert(
    wazuh_lines: Iterable[str],
    wazuh_lines_again: Iterable[str],
    aminer_lines: Iterable[str],
    start: datetime,
    end: datetime,
    summary: Summary,
) -> list[Row]:
    """Rows with start <= timestamp < end, in (timestamp, event_id) order.

    The Wazuh file is read twice (two iterables) so that copies across files can be resolved
    without holding the file in memory.
    """
    first = first_pass(wazuh_lines)
    best = first.best
    summary.pairing["dovecot_summary_paired"] = len(first.paired)
    summary.pairing["dovecot_summary_unpaired"] = first.unpaired
    rows: list[Row] = []

    def keep(row: Row, path: str) -> None:
        if not start <= row.timestamp < end:
            summary.dropped["out_of_range"] += 1
            return
        rows.append(row)
        summary.sources[row.source] += 1
        if row.source == OTHER:
            summary.other_files[path] += 1
        summary.actors[row.actor_from] += 1
        summary.event_types[row.event_type] += 1
        summary.severities[str(row.severity)] += 1

    for line in wazuh_lines_again:
        record = json.loads(line)
        location = str(record["location"])
        suricata = "suricata" in (record["rule"].get("groups") or [])
        summary.read["suricata" if suricata else "wazuh"] += 1
        if location == FAST_LOG:
            summary.dropped["fast_log_copy"] += 1
            continue
        if not suricata and best[_copy_key(record)] != _rank(location):
            summary.dropped["copy_in_other_file"] += 1
            continue
        keep(wazuh_row(record, _copy_key(record) in first.paired), location)
    for line in aminer_lines:
        if not line.strip():
            continue
        record = json.loads(line)
        summary.read["aminer"] += 1
        keep(aminer_row(line, record), str((record["LogData"].get("LogResources") or [""])[0]))
    rows.sort(key=lambda r: (r.timestamp, r.event_id))
    return rows


def csv_bytes(rows: Iterable[Row]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADER)
    for row in rows:
        writer.writerow(row.cells())
    return buffer.getvalue().encode("utf-8")


def _lines(path: Path) -> Iterator[str]:
    with path.open(encoding="utf-8") as handle:
        yield from handle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--wazuh", type=Path, required=True)
    parser.add_argument("--aminer", type=Path, required=True)
    parser.add_argument("--from", dest="start", required=True, help="UTC, inclusive")
    parser.add_argument("--to", dest="end", required=True, help="UTC, exclusive")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args(argv)
    start, end = iso_time(args.start), iso_time(args.end)
    if not start < end:
        parser.error("--from must be before --to")
    summary = new_summary()
    rows = convert(_lines(args.wazuh), _lines(args.wazuh), _lines(args.aminer), start, end, summary)
    data = csv_bytes(rows)
    summary.written, summary.bytes = len(rows), len(data)
    if len(data) > MAX_BYTES:
        print(f"output is {len(data)} bytes, above the {MAX_BYTES} byte limit", file=sys.stderr)
        return 2
    args.out.write_bytes(data)
    args.summary.write_text(json.dumps(summary.as_dict(), indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
