"""CAM-LDS v2 Wazuh alerts through the AIT-ADS converter, format differences only (K-134).

CAM-LDS (Landauer et al., 2026; Zenodo 18861762, CC BY 4.0) records the same kind of Wazuh
alerts as AIT-ADS, with Suricata's eve.json alerts inside them. The meaning of every column
(event_type, severity, source, actor, asset_id) comes unchanged from
``scripts/convert_ait_ads.py`` (K-126, K-127, K-129, K-130): this module only presents
CAM-LDS records in the shape that converter reads. The differences, found on
scenario_1_pwnkit_localaccount before any other run was opened, are:

1. **Time field.** CAM-LDS writes ``timestamp`` (``2025-09-22T06:09:21.546+0000``), AIT-ADS
   ``@timestamp``. The value is copied to ``@timestamp``.
2. **Agent address.** Agent status and SCA records may lack ``agent.ip``. The address that
   the same agent id carries in its other records is used; the Wazuh manager (which has none)
   keeps its name.
3. **Apache path.** The video server writes Apache's logs to ``/var/www/default/log/``,
   not ``/var/log/apache2/``. Records from there count as source ``web``, as Apache logs do.
4. **journald copies.** Agents read the same auth lines from ``/var/log/auth.log`` and from
   ``journald``; the journald copy differs only by the process id (``sudo[17000]:`` against
   ``sudo:``) and, on some hosts, by the day written ``Oct 01`` against ``Oct  1`` (added
   after the first CAM-LDS measurement, which counted those copies twice in scenario_2
   and scenario_5 without changing a finding). A journald record is a copy, and dropped,
   if a record of another file has the same agent, rule and line once the process id is
   removed and the day is read as a number (matched one to one).
5. **Daily files.** Wazuh writes one ``ossec-alerts-DD.json`` per day; ``alerts.json`` is a
   second copy of the last day and is not read.
6. **Attacker host.** Records of the attacker's own agent (name ``attacker``) are dropped;
   the attacker's logs never enter the analysis. Suricata alerts stay: they are the sensor's.
7. **Account with uid.** Newer PAM lines name the account ``webadmin(uid=1003)``, which
   Wazuh copies into ``dstuser``; the account is ``webadmin``. The suffix is removed from
   ``srcuser`` and ``dstuser`` only when it is exactly ``(uid=<digits>)``.

Standard library only.
"""

import json
import re
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts import convert_ait_ads as ait  # noqa: E402

WEB_PATHS = ("/var/www/default/log/",)  # (3) Apache's logs on the video server
JOURNALD = "journald"
ATTACKER = "attacker"
PROCESS_ID = re.compile(r"^(\w{3} +\d+ [\d:]{8} \S+ [^\s\[:]+)\[\d+\]:")
SYSLOG_DAY = re.compile(r"^(\w{3}) +0?(\d{1,2}) ")  # (4) "Oct 01" and "Oct  1" are one day
UID_SUFFIX = re.compile(r"^([^\s()]+)\(uid=\d+\)$")  # (7) "webadmin(uid=1003)" -> "webadmin"
USER_FIELDS = ("srcuser", "dstuser")


def daily_files(run: Path) -> list[Path]:
    """(5) The run's Wazuh day files, in name order; ``alerts.json`` is left out."""
    return sorted((run / "wazuh" / "logs" / "alerts").glob("*/*/ossec-alerts-*.json"))


def _records(files: Sequence[Path]) -> Iterator[dict[str, Any]]:
    for path in files:
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    yield json.loads(line)


def _agent(record: dict[str, Any]) -> tuple[str, str]:
    agent = record["agent"]
    return (str(agent.get("id")), str(agent.get("name")))


def _plain_line(record: dict[str, Any]) -> tuple[str, str, str, str]:
    text = PROCESS_ID.sub(r"\1:", SYSLOG_DAY.sub(r"\1 \2 ", str(record.get("full_log", ""))))
    return (*_agent(record), str(record["rule"]["id"]), text)


def plain_account(value: object) -> object:
    """(7) Newer PAM writes the account as ``name(uid=N)``; the name is the account."""
    if isinstance(value, str) and (match := UID_SUFFIX.match(value.strip())):
        return match.group(1)
    return value


class Adapter:
    """Two passes over the day files: addresses and journald copies first, then records."""

    def __init__(self, files: Sequence[Path]) -> None:
        self.files = list(files)
        self.addresses: dict[tuple[str, str], str] = {}
        self.others: Counter[tuple[str, str, str, str]] = Counter()
        for record in _records(self.files):
            agent = record["agent"]
            if agent.get("ip"):
                self.addresses.setdefault(_agent(record), str(agent["ip"]))
            if record.get("location") != JOURNALD:
                self.others[_plain_line(record)] += 1
        self.dropped: Counter[str] = Counter()

    def records(self) -> Iterator[dict[str, Any]]:
        """Records in the AIT-ADS shape; attacker records and journald copies left out."""
        left = Counter(self.others)
        for record in _records(self.files):
            agent = dict(record["agent"])
            if agent.get("name") == ATTACKER:
                self.dropped["attacker_host"] += 1
                continue
            if record.get("location") == JOURNALD:
                key = _plain_line(record)
                if left[key] > 0:
                    left[key] -= 1
                    self.dropped["journald_copy"] += 1
                    continue
            if not agent.get("ip"):
                agent["ip"] = self.addresses.get(_agent(record), str(agent.get("name")))
            shaped = {**record, "agent": agent, "@timestamp": record["timestamp"]}
            data = record.get("data")
            if isinstance(data, dict) and any(k in data for k in USER_FIELDS):
                shaped["data"] = {
                    k: plain_account(v) if k in USER_FIELDS else v for k, v in data.items()
                }
            yield shaped

    def lines(self) -> Iterator[str]:
        for record in self.records():
            yield json.dumps(record, ensure_ascii=False)


def is_web_path(location: str) -> bool:
    return location.startswith(WEB_PATHS)


def convert(
    adapter: Adapter, start: datetime, end: datetime, summary: ait.Summary
) -> list[ait.Row]:
    """The AIT-ADS conversion of the adapted records; (3) only sets the source of web paths."""
    web_ids = {
        f"wz-{r['id']}" for r in adapter.records() if is_web_path(str(r.get("location", "")))
    }
    adapter.dropped.clear()
    rows = ait.convert(adapter.lines(), adapter.lines(), iter(()), start, end, summary)
    for key in ("attacker_host", "journald_copy"):
        summary.dropped[key] = adapter.dropped[key] // 2  # the records were read twice
    out: list[ait.Row] = []
    for row in rows:
        if row.event_id in web_ids and row.source == ait.OTHER:
            summary.sources[ait.OTHER] -= 1
            summary.sources["web"] += 1
            row = replace(row, source="web")
        out.append(row)
    summary.other_files = Counter(
        {p: n for p, n in summary.other_files.items() if not is_web_path(p)}
    )
    return out


def converted(run: Path) -> tuple[list[ait.Row], dict[str, object]]:
    """Every alert of one run, duplicate event ids kept once (as measure_ait_ads does)."""
    summary = ait.new_summary()
    rows = convert(Adapter(daily_files(run)), *_FAR, summary)
    seen: set[str] = set()
    kept: list[ait.Row] = []
    for row in rows:
        if row.event_id not in seen:
            seen.add(row.event_id)
            kept.append(row)
    return kept, summary.as_dict()


_FAR = (
    datetime.fromisoformat("1970-01-01T00:00:00+00:00"),
    datetime.fromisoformat("2100-01-01T00:00:00+00:00"),
)
