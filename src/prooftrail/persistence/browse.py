"""Read-only queries for the local web interface (K-121).

The interface must open pages of a 10 MB analysis without loading the whole report, so these
queries read bounded slices straight from the stored results: pages of incidents and findings,
at most ``TRAIL_LIMIT`` trail events, at most ``LIST_LIMIT`` items of every inner list. Nothing
is recomputed: scores, levels, counts and texts are the stored values (K-12, K-55). Only
``level_without`` is missing here; core adds it with ``risk.level_for`` as the report does
(K-109), because persistence may import only the domain (§3.3).

Every query is parameterised. Stored database ids are used only inside a query and never
returned (K-55). Like ``Database``, every method opens its own connection and transaction and
returns plain values (K-47).

Ordering notes: timestamps are stored in the single K-50 form, so text order is time order;
scores are stored as exact two-decimal text (K-97) and are ordered as ``CAST(score AS REAL)``,
which keeps the order of two-decimal values between 0 and 100 exactly.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Connection, Engine, text

from prooftrail.domain import JobStatus, RelationType, SignalType, format_utc, seconds_between

TRAIL_LIMIT = 12  # TASARIM §4.3: a trail shows at most 12 events
TRAIL_HEAD = TRAIL_LIMIT // 2  # first 6 and last 6; the middle is a count
LIST_LIMIT = 20  # inner lists of a detail answer (findings, relations, shared ids)
_TYPE_ORDER = {str(t): n for n, t in enumerate(RelationType)}
_COMPLETED = str(JobStatus.COMPLETED)
_SEQUENCE = str(SignalType.SEQUENCE)
CRITICAL_SEVERITY = 4  # TASARIM §4.2: the marker reads severity, not the event type
GROUP_ABOVE = 50  # findings in an incident above which the trail rows are grouped in SQL
_FINDINGS_OF = "SELECT id FROM finding WHERE incident_id = :i"
EXCLUDED_SHOWN = 5  # K-123: rows left out named in a group; the full list is in the report
SAME_ASSET_SECONDS = 86_400  # K-131: other groups on the same asset within 24 h before or after
SAME_ASSET_SHOWN = 5  # K-131: rows shown; the rest is a count


def _evidence_event(job: str) -> str:
    """K-123: an id may be stored with several contents; the job's own version is the one its
    analysis_job_event row names. ``job`` is a constant subquery for the job of the incident
    or finding: the database guarantees that every evidence row's job_id is that job, and a
    constant lets SQLite read ``fe.event_id`` from the key index alone (one descent less per
    evidence row than reading ``fe.job_id``; measured on 175 thousand evidence events)."""
    return (
        f"JOIN analysis_job_event aje ON aje.job_id = ({job}) AND aje.event_id = fe.event_id "
        "JOIN event e ON e.event_id = aje.event_id AND e.content_hash = aje.content_hash"
    )


_INCIDENT_JOB = "SELECT job_id FROM incident WHERE id = :i"
_FINDING_JOB = "SELECT job_id FROM finding WHERE id = :f"


class ItemNotFoundError(Exception):
    """An incident or finding number that the analysis does not have."""


@dataclass(frozen=True, slots=True)
class Page:
    items: tuple[dict[str, Any], ...]
    total: int


@contextmanager
def _read(engine: Engine) -> Iterator[Connection]:
    with engine.connect() as connection, connection.begin():
        yield connection


# A completed job is "the latest of its kind" when no newer completed job has the same four
# values (TASARIM §4.6). Newest = list order: created_at desc, then job_id asc.
_JOBS = f"""
SELECT j.job_id, j.created_at, j.dataset_hash, j.config_hash, j.rule_set_version,
       j.risk_model_version, b.filename,
       ROW_NUMBER() OVER (
         PARTITION BY j.dataset_hash, j.config_hash, j.rule_set_version, j.risk_model_version
         ORDER BY j.created_at DESC, j.job_id ASC) AS rank_in_kind
FROM analysis_job j JOIN import_batch b ON b.id = j.batch_id
WHERE j.status = '{_COMPLETED}'
"""


class Browse:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    # --- incidents across analyses -----------------------------------------------------------

    def incidents(self, limit: int, offset: int, latest_only: bool, job_id: str | None) -> Page:
        """Incidents of completed jobs, highest score first (then newer job, job_id, number)."""
        where = ["1 = 1"]
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if latest_only:
            where.append("jobs.rank_in_kind = 1")
        if job_id is not None:
            where.append("jobs.job_id = :job_id")
            params["job_id"] = job_id
        base = (
            f"FROM incident i JOIN ({_JOBS}) jobs ON jobs.job_id = i.job_id "
            f"WHERE {' AND '.join(where)}"
        )
        with _read(self.engine) as c:
            total = c.execute(text(f"SELECT COUNT(*) {base}"), params).scalar_one()
            rows = c.execute(
                text(
                    "SELECT i.id, i.incident_no, i.actor, i.asset_id, i.first_ts, i.last_ts, "
                    "i.event_count, i.score, i.level, jobs.job_id, jobs.created_at, "
                    f"jobs.filename {base} "
                    "ORDER BY CAST(i.score AS REAL) DESC, jobs.created_at DESC, jobs.job_id, "
                    "i.incident_no LIMIT :limit OFFSET :offset"
                ),
                params,
            ).all()
            items = []
            for row in rows:
                headline, finding_count = self._headline(c, row.id)
                critical_note = self._critical_not_in_headline(c, row.id)
                items.append(
                    {
                        "job_id": row.job_id,
                        "incident_no": row.incident_no,
                        "filename": row.filename,
                        "job_created_at": row.created_at,
                        **_incident_fields(row),
                        "headline": headline,
                        "finding_count": finding_count,
                        "critical_not_in_headline": critical_note,
                        "trail": self._trail(c, row.id, row.event_count, with_details=False),
                    }
                )
        return Page(tuple(items), total)

    def _headline(self, c: Connection, incident_id: int) -> tuple[str, int]:
        """TASARIM §4.1: the description of the finding with the highest standalone score
        (ties: the smaller finding number), and the number of findings."""
        row = c.execute(
            text(
                "SELECT description, (SELECT COUNT(*) FROM finding WHERE incident_id = :i) "
                "FROM finding WHERE incident_id = :i "
                "ORDER BY CAST(standalone_score AS REAL) DESC, finding_no LIMIT 1"
            ),
            {"i": incident_id},
        ).one()
        return row[0], row[1]

    def _critical_not_in_headline(self, c: Connection, incident_id: int) -> bool:
        """True when the group holds a severity 4 event that the headline finding does not
        carry as its own evidence (the interface adds "Severity 4 olay da var."; proje
        sahibinin kararı, 4. oturum; the report does not change).

        S's contributing events are the group's highest-severity events (K-30), so the first
        one tells whether a severity 4 event exists; the headline finding is the one
        ``_headline`` names. The search stops at the first S event the headline carries."""
        return bool(
            c.execute(
                text(
                    "WITH s AS (SELECT rb.contributing_event_ids AS ids, i.job_id AS job "
                    "  FROM risk_breakdown rb JOIN incident i ON i.id = rb.incident_id "
                    "  WHERE rb.incident_id = :i AND rb.component = 'S'), "
                    "head AS (SELECT id FROM finding WHERE incident_id = :i "
                    "  ORDER BY CAST(standalone_score AS REAL) DESC, finding_no LIMIT 1) "
                    "SELECT EXISTS (SELECT 1 FROM s JOIN analysis_job_event aje "
                    "  ON aje.job_id = s.job AND aje.event_id = json_extract(s.ids, '$[0]') "
                    "  JOIN event e ON e.event_id = aje.event_id "
                    "  AND e.content_hash = aje.content_hash WHERE e.severity = :critical) "
                    "AND NOT EXISTS (SELECT 1 FROM s, json_each(s.ids) x "
                    "  JOIN finding_evidence fe ON fe.finding_id = (SELECT id FROM head) "
                    "  AND fe.event_id = x.value WHERE fe.role = 'contributing')"
                ),
                {"i": incident_id, "critical": CRITICAL_SEVERITY},
            ).scalar_one()
        )

    def _trail(
        self, c: Connection, incident_id: int, event_count: int, *, with_details: bool
    ) -> dict[str, Any]:
        """The incident's distinct evidence events (contributing and context, K-59) in
        (timestamp, event_id) order: all of them up to 12, otherwise the first and last 6.

        mark: ``critical`` for severity 4; else ``sequence`` when the event is a contributing
        event of a SEQUENCE finding; else ``other`` (TASARIM §4.2). No event type is read.

        The evidence is read through ``finding_id IN (…)`` so that SQLite searches the
        primary key of ``finding_evidence`` instead of scanning the table (the cost stays with
        this incident, not with the database). An event appears at most once per finding, so
        the first ``n`` distinct events are among the first ``n * findings`` rows; with many
        findings the rows are grouped in SQL instead.
        """
        findings = c.execute(
            text("SELECT COUNT(*) FROM finding WHERE incident_id = :i"), {"i": incident_id}
        ).scalar_one()

        def first(order: str, n: int) -> list[Any]:
            group = findings > GROUP_ABOVE
            query = (
                "SELECT e.event_id, e.timestamp, e.source, e.event_type, e.severity "
                f"FROM finding_evidence fe {_evidence_event(_INCIDENT_JOB)} "
                f"WHERE fe.finding_id IN ({_FINDINGS_OF}) "
                f"{'GROUP BY e.event_id ' if group else ''}"
                f"ORDER BY e.timestamp {order}, e.event_id {order} LIMIT :n"
            )
            limit = n if group else n * max(findings, 1)
            seen: dict[str, Any] = {}
            for row in c.execute(text(query), {"i": incident_id, "n": limit}):
                seen.setdefault(row.event_id, row)
            return list(seen.values())[:n]

        if event_count <= TRAIL_LIMIT:
            rows = first("ASC", TRAIL_LIMIT)
            hidden, split = 0, None
        else:
            rows = first("ASC", TRAIL_HEAD) + first("DESC", TRAIL_HEAD)[::-1]
            hidden, split = event_count - TRAIL_LIMIT, TRAIL_HEAD - 1
        owners, sequence = self._owners(c, incident_id, [r.event_id for r in rows])
        events: list[dict[str, Any]] = []
        for row in rows:
            mark = (
                "critical"
                if row.severity == CRITICAL_SEVERITY
                else "sequence"
                if row.event_id in sequence
                else "other"
            )
            item: dict[str, Any] = {"event_id": row.event_id, "mark": mark}
            if with_details:
                item |= {
                    "timestamp": row.timestamp,
                    "source": row.source,
                    "event_type": row.event_type,
                    "severity": row.severity,
                    "finding_nos": owners[row.event_id][:LIST_LIMIT],
                }
            events.append(item)
        return {"events": events, "hidden_count": hidden, "split_after": split}

    def _owners(
        self, c: Connection, incident_id: int, event_ids: list[str]
    ) -> tuple[dict[str, list[int]], set[str]]:
        """For the trail's events: the incident's findings that hold them, and the events that
        are contributing evidence of a SEQUENCE finding."""
        owners: dict[str, list[int]] = {e: [] for e in event_ids}
        sequence: set[str] = set()
        if not event_ids:
            return owners, sequence
        names = {f"e{n}": event_id for n, event_id in enumerate(event_ids)}
        rows = c.execute(
            text(
                "SELECT fe.event_id, f.finding_no, fe.role, f.signal_type "
                "FROM finding_evidence fe JOIN finding f ON f.id = fe.finding_id "
                f"WHERE fe.finding_id IN ({_FINDINGS_OF}) "
                f"AND fe.event_id IN ({', '.join(':' + k for k in names)}) "
                "ORDER BY f.finding_no"
            ),
            {"i": incident_id, **names},
        )
        for event_id, finding_no, role, signal_type in rows:
            owners[event_id].append(finding_no)
            if role == "contributing" and signal_type == _SEQUENCE:
                sequence.add(event_id)
        return owners, sequence

    # --- one incident ------------------------------------------------------------------------

    def incident(self, job_id: str, incident_no: int) -> dict[str, Any]:
        with _read(self.engine) as c:
            row = c.execute(
                text(
                    "SELECT i.id, i.incident_no, i.actor, i.asset_id, i.first_ts, i.last_ts, "
                    "i.event_count, i.score, i.level FROM incident i "
                    "WHERE i.job_id = :j AND i.incident_no = :n"
                ),
                {"j": job_id, "n": incident_no},
            ).one_or_none()
            if row is None:
                raise ItemNotFoundError(incident_no)
            job = self._job(c, job_id)
            headline, finding_count = self._headline(c, row.id)
            findings = c.execute(
                text(
                    "SELECT finding_no, plugin_name, plugin_version, signal_type, signal_n, "
                    "description, standalone_score FROM finding WHERE incident_id = :i "
                    "ORDER BY finding_no LIMIT :n"
                ),
                {"i": row.id, "n": LIST_LIMIT},
            ).all()
            # Importance: highest standalone score first, tie -> smaller finding number (K-121,
            # proje sahibinin kararı; the report keeps finding order, K-117). Unknowns sorted.
            importance = c.execute(
                text(
                    "SELECT importance FROM finding WHERE incident_id = :i GROUP BY importance "
                    "ORDER BY MAX(CAST(standalone_score AS REAL)) DESC, MIN(finding_no) LIMIT :n"
                ),
                {"i": row.id, "n": LIST_LIMIT},
            ).scalars()
            unknown = c.execute(
                text(
                    "SELECT DISTINCT m.value FROM finding f, json_each(f.missing_context) m "
                    "WHERE f.incident_id = :i ORDER BY m.value LIMIT :n"
                ),
                {"i": row.id, "n": LIST_LIMIT},
            ).scalars()
            return {
                "job": job,
                "incident": {
                    "incident_no": row.incident_no,
                    **_incident_fields(row),
                    "headline": headline,
                    "finding_count": finding_count,
                },
                "components": self._components(c, row.id),
                "trail": self._trail(c, row.id, row.event_count, with_details=True),
                "findings": {
                    "items": [_finding_fields(f) for f in findings],
                    "total": finding_count,
                },
                "importance": list(importance),
                "unknown": list(unknown),
                "relations": self._relations(
                    c, "a.incident_id = :i AND r.merges = 1", {"i": row.id}
                ),
                "proximity": self._proximity(c, row.id),
                "excluded": self._excluded(c, job_id, row.actor, row.asset_id),
                "same_asset": self._same_asset(c, job_id, row),
            }

    def _same_asset(self, c: Connection, job_id: str, row: Any) -> dict[str, Any]:
        """K-131 (proje sahibinin kararı): groups of the same analysis on the same asset with
        another actor, at most 24 h before or after this group (the gap between the two time
        ranges; overlapping ranges have gap 0, both ends included). Shown only: no score,
        group or report changes, and no claim that they are related.

        Order: smallest gap, then incident number; at most ``SAME_ASSET_SHOWN`` rows."""
        first, last = datetime.fromisoformat(row.first_ts), datetime.fromisoformat(row.last_ts)
        span = timedelta(seconds=SAME_ASSET_SECONDS)
        rows = c.execute(
            text(
                "SELECT i.id, i.incident_no, i.actor, i.asset_id, i.first_ts, i.last_ts, "
                "i.event_count, i.score, i.level FROM incident i "
                "WHERE i.job_id = :j AND i.asset_id = :s AND i.actor <> :a "
                "AND i.first_ts <= :upper AND i.last_ts >= :lower"
            ),
            {
                "j": job_id,
                "s": row.asset_id,
                "a": row.actor,
                "upper": format_utc(last + span),
                "lower": format_utc(first - span),
            },
        ).all()
        near: list[tuple[Any, str, Any]] = []
        for other in rows:
            o_first = datetime.fromisoformat(other.first_ts)
            o_last = datetime.fromisoformat(other.last_ts)
            if o_last < first:
                near.append((seconds_between(o_last, first), "before", other))
            elif o_first > last:
                near.append((seconds_between(last, o_first), "after", other))
            else:
                near.append((Decimal(0), "overlap", other))
        near.sort(key=lambda item: (item[0], item[2].incident_no))
        items = []
        for gap, side, other in near[:SAME_ASSET_SHOWN]:
            headline, _ = self._headline(c, other.id)
            items.append(
                {
                    "incident_no": other.incident_no,
                    **_incident_fields(other),
                    "headline": headline,
                    "side": side,
                    "gap_seconds": str(gap),
                }
            )
        return {"items": items, "total": len(near)}

    def _excluded(self, c: Connection, job_id: str, actor: str, asset_id: str) -> dict[str, Any]:
        """K-123 (3-A, proje sahibinin kararı): rows left out of the analysis (in-file
        conflicts, severity 4 invalid rows) whose actor and asset are this group's."""
        rows = c.execute(
            text(
                "SELECT json_extract(x.value, '$.line') AS line, "
                "json_extract(x.value, '$.event_id') AS event_id, "
                "json_extract(x.value, '$.code') AS code, "
                "json_extract(x.value, '$.severity') AS severity, COUNT(*) OVER () AS total "
                "FROM analysis_job j JOIN import_batch b ON b.id = j.batch_id, "
                "json_each(b.excluded_rows) x WHERE j.job_id = :j "
                "AND json_extract(x.value, '$.actor') = :a "
                "AND json_extract(x.value, '$.asset_id') = :s ORDER BY line LIMIT :n"
            ),
            {"j": job_id, "a": actor, "s": asset_id, "n": EXCLUDED_SHOWN},
        ).all()
        return {
            "items": [
                {"line": r.line, "event_id": r.event_id, "code": r.code, "severity": r.severity}
                for r in rows
            ],
            "total": rows[0].total if rows else 0,
        }

    def _job(self, c: Connection, job_id: str) -> dict[str, Any]:
        row = c.execute(
            text(
                "SELECT j.job_id, j.created_at, j.dataset_hash, j.config_hash, "
                "j.rule_set_version, j.risk_model_version, b.filename "
                "FROM analysis_job j JOIN import_batch b ON b.id = j.batch_id "
                "WHERE j.job_id = :j"
            ),
            {"j": job_id},
        ).one()
        same = c.execute(
            text(
                "SELECT COUNT(*) FROM analysis_job WHERE job_id != :j AND status = :s "
                "AND dataset_hash = :d AND config_hash = :c AND rule_set_version = :r "
                "AND risk_model_version = :m"
            ),
            {
                "j": job_id,
                "s": _COMPLETED,
                "d": row.dataset_hash,
                "c": row.config_hash,
                "r": row.rule_set_version,
                "m": row.risk_model_version,
            },
        ).scalar_one()
        return {
            "job_id": row.job_id,
            "filename": row.filename,
            "created_at": row.created_at,
            "dataset_hash": row.dataset_hash,
            "config_hash": row.config_hash,
            "rule_set_version": row.rule_set_version,
            "risk_model_version": row.risk_model_version,
            "same_input_jobs": same,
        }

    def _components(self, c: Connection, incident_id: int) -> dict[str, Any]:
        """S, F and Q as stored (K-13, K-14). ``first_severity`` is the severity of the first
        S contributing event: every S contributing event has the highest severity (K-30)."""
        out: dict[str, Any] = {}
        for row in c.execute(
            text(
                "SELECT component, value, score_without_component, "
                "json_array_length(contributing_event_ids) AS n_contributing, "
                "json_array_length(context_event_ids) AS n_context, "
                "(SELECT e.severity FROM analysis_job_event aje JOIN event e "
                " ON e.event_id = aje.event_id AND e.content_hash = aje.content_hash "
                " WHERE aje.job_id = i.job_id "
                " AND aje.event_id = json_extract(rb.contributing_event_ids, '$[0]')) "
                "AS first_severity "
                "FROM risk_breakdown rb JOIN incident i ON i.id = rb.incident_id "
                "WHERE rb.incident_id = :i ORDER BY component"
            ),
            {"i": incident_id},
        ):
            out[row.component] = {
                "value": row.value,
                "score_without": row.score_without_component,
                "contributing_count": row.n_contributing,
                "context_count": row.n_context,
                "first_severity": row.first_severity,
            }
        return out

    def _relations(self, c: Connection, where: str, params: dict[str, Any]) -> dict[str, Any]:
        """Direct relations, at most 20, in the report's order (finding pair, type; K-89)."""
        rows = c.execute(
            text(
                "SELECT a.finding_no AS a_no, b.finding_no AS b_no, r.relation_type, r.merges, "
                "r.shared_event_ids, r.gap_seconds FROM finding_relation r "
                "JOIN finding a ON a.id = r.finding_a_id JOIN finding b ON b.id = r.finding_b_id "
                f"WHERE {where}"
            ),
            params,
        ).all()
        ordered = sorted(rows, key=lambda r: (r.a_no, r.b_no, _TYPE_ORDER[r.relation_type]))
        items = []
        for r in ordered[:LIST_LIMIT]:
            shared = _json_list(r.shared_event_ids)
            items.append(
                {
                    "finding_a": r.a_no,
                    "finding_b": r.b_no,
                    "type": r.relation_type,
                    "merges": bool(r.merges),
                    "shared_event_ids": shared[:LIST_LIMIT] if shared is not None else None,
                    "shared_count": len(shared) if shared is not None else None,
                    "gap_seconds": r.gap_seconds,
                }
            )
        return {"items": items, "total": len(ordered)}

    def _proximity(self, c: Connection, incident_id: int) -> list[dict[str, Any]]:
        """temporal_proximity notes (K-58): the other incident and the gap; at most two."""
        rows = c.execute(
            text(
                "SELECT CASE WHEN a.incident_id = :i THEN ib.incident_no ELSE ia.incident_no END, "
                "r.gap_seconds FROM finding_relation r "
                "JOIN finding a ON a.id = r.finding_a_id JOIN finding b ON b.id = r.finding_b_id "
                "JOIN incident ia ON ia.id = a.incident_id "
                "JOIN incident ib ON ib.id = b.incident_id "
                "WHERE r.merges = 0 AND (a.incident_id = :i OR b.incident_id = :i) "
                "ORDER BY 1"
            ),
            {"i": incident_id},
        ).all()
        return [{"incident_no": no, "gap_seconds": gap} for no, gap in rows]

    # --- findings ----------------------------------------------------------------------------

    def findings(self, job_id: str, limit: int, offset: int) -> Page:
        with _read(self.engine) as c:
            total = c.execute(
                text("SELECT COUNT(*) FROM finding WHERE job_id = :j"), {"j": job_id}
            ).scalar_one()
            rows = c.execute(
                text(
                    "SELECT f.id, f.finding_no, f.plugin_name, f.plugin_version, f.signal_type, "
                    "f.signal_n, f.description, f.standalone_score, i.incident_no "
                    "FROM finding f JOIN incident i ON i.id = f.incident_id "
                    "WHERE f.job_id = :j ORDER BY f.finding_no LIMIT :limit OFFSET :offset"
                ),
                {"j": job_id, "limit": limit, "offset": offset},
            ).all()
            items = [
                {
                    **_finding_fields(row),
                    "incident_no": row.incident_no,
                    **self._evidence_counts(c, row.id),
                }
                for row in rows
            ]
        return Page(tuple(items), total)

    def _evidence_counts(self, c: Connection, finding_id: int) -> dict[str, int]:
        rows = c.execute(
            text("SELECT role, COUNT(*) FROM finding_evidence WHERE finding_id = :f GROUP BY role"),
            {"f": finding_id},
        )
        counts: dict[str, int] = {role: count for role, count in rows}
        return {
            "contributing_count": counts.get("contributing", 0),
            "context_count": counts.get("context", 0),
        }

    def finding(
        self, job_id: str, finding_no: int, evidence_limit: int, evidence_offset: int
    ) -> dict[str, Any]:
        with _read(self.engine) as c:
            row = c.execute(
                text(
                    "SELECT f.id, f.finding_no, f.plugin_name, f.plugin_version, f.signal_type, "
                    "f.signal_n, f.description, f.standalone_score, f.importance, "
                    "f.missing_context, f.window_count, f.windows_truncated, i.incident_no "
                    "FROM finding f JOIN incident i ON i.id = f.incident_id "
                    "WHERE f.job_id = :j AND f.finding_no = :n"
                ),
                {"j": job_id, "n": finding_no},
            ).one_or_none()
            if row is None:
                raise ItemNotFoundError(finding_no)
            counts = self._evidence_counts(c, row.id)
            evidence = c.execute(
                text(
                    "SELECT fe.role, e.event_id, e.timestamp, e.source, e.event_type, e.severity "
                    f"FROM finding_evidence fe {_evidence_event(_FINDING_JOB)} "
                    "WHERE fe.finding_id = :f ORDER BY e.timestamp, e.event_id "
                    "LIMIT :limit OFFSET :offset"
                ),
                {"f": row.id, "limit": evidence_limit, "offset": evidence_offset},
            ).all()
            return {
                "finding": {
                    **_finding_fields(row),
                    "incident_no": row.incident_no,
                    **counts,
                    "importance": row.importance,
                    "missing_context": _json_list(row.missing_context) or [],
                    "window_count": row.window_count,
                    "windows_truncated": bool(row.windows_truncated),
                },
                "evidence": {
                    "items": [dict(e._mapping) for e in evidence],
                    "total": counts["contributing_count"] + counts["context_count"],
                },
                "relations": self._relations(
                    c, "(r.finding_a_id = :f OR r.finding_b_id = :f)", {"f": row.id}
                ),
            }

    # --- row issues --------------------------------------------------------------------------

    def issues(self, batch_id: int, limit: int, offset: int) -> Page:
        """Invalid and conflicting rows as stored (line, event_id, field, code, kind; K-42)."""
        with _read(self.engine) as c:
            total = c.execute(
                text("SELECT json_array_length(row_issues) FROM import_batch WHERE id = :b"),
                {"b": batch_id},
            ).scalar_one()
            rows = c.execute(
                text(
                    "SELECT m.value FROM import_batch b, json_each(b.row_issues) m "
                    "WHERE b.id = :b ORDER BY m.key LIMIT :limit OFFSET :offset"
                ),
                {"b": batch_id, "limit": limit, "offset": offset},
            ).scalars()
            items = tuple(_issue(value) for value in rows)
        return Page(items, total)


def _incident_fields(row: Any) -> dict[str, Any]:
    return {
        "actor": row.actor,
        "asset_id": row.asset_id,
        "first_ts": row.first_ts,
        "last_ts": row.last_ts,
        "event_count": row.event_count,
        "score": row.score,
        "level": row.level,
    }


def _finding_fields(row: Any) -> dict[str, Any]:
    return {
        "finding_no": row.finding_no,
        "plugin_name": row.plugin_name,
        "plugin_version": row.plugin_version,
        "signal_type": row.signal_type,
        "signal_n": row.signal_n,
        "description": row.description,
        "standalone_score": row.standalone_score,
    }


def _json_list(value: Any) -> list[Any] | None:
    if value is None:
        return None
    loaded = json.loads(value) if isinstance(value, str) else value
    return list(loaded) if loaded is not None else None


def _issue(value: Any) -> dict[str, Any]:
    item = json.loads(value) if isinstance(value, str) else value
    return {k: item[k] for k in ("kind", "line", "event_id", "field", "code")}
