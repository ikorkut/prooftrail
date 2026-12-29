"""The three-layer report (K-110), built once from a ReportInput; nothing is computed again.

All three layers read the same input objects: scores, levels and counters are copied, never
derived. Decimal values become exact text, counts stay integers (K-112).
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import datetime
from decimal import Decimal
from typing import Any

from prooftrail.domain import (
    MAX_SEVERITY,
    MERGING_RELATIONS,
    ComponentEvidence,
    ComponentLevels,
    Event,
    ExcludedRow,
    FindingRelation,
    ImportWarning,
    Incident,
    IncidentRisk,
    RelationType,
    ReportInput,
    RiskLevel,
    RowIssueCode,
    SignalType,
    WarningCode,
    format_utc,
    invisible_entries,
    visible,
)
from prooftrail.reporting import text as t

LIST_LIMIT = 20  # lines per list in the technical analysis
TOP_INCIDENTS = 5  # incidents in the executive summary
TOP_DESCRIPTIONS = 5  # distinct finding descriptions per incident in the executive summary
SHOWN_IDS = 5  # K-123: ids named in the executive summary; the full list is in verification
LEVEL_ORDER = (RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW)
_ZERO = Decimal(0)

type Json = dict[str, Any]


def build_report(data: ReportInput) -> Json:
    view = _View(data)
    return {
        "job": {
            "job_id": data.job_id,
            "created_at": format_utc(data.created_at),
            "started_at": _utc_or_none(data.started_at),
            "finished_at": _utc_or_none(data.finished_at),
        },
        "executive_summary": view.executive(),
        "technical_analysis": {"incidents": [view.technical(no) for no in view.numbers]},
        "verification": view.verification(),
    }


def build_findings(data: ReportInput) -> Json:
    """``GET /findings`` (§8): the verification layer's incidents and relations, as in the report.

    Only these two parts are built; the summary and technical texts are not produced.
    """
    view = _View(data)
    return {
        "job_id": data.job_id,
        "incidents": [view.verified_incident(no) for no in view.numbers],
        "relations": view.relations(),
    }


class _View:
    def __init__(self, data: ReportInput) -> None:
        self.data = data
        self.corr = data.correlation
        self.events: Mapping[str, Event] = {e.event_id: e for e in data.events}
        self.numbers = [incident.incident_no for incident in self.corr.incidents]
        self.temporal: dict[int, list[tuple[int, FindingRelation]]] = {n: [] for n in self.numbers}
        self.merging: dict[int, list[FindingRelation]] = {n: [] for n in self.numbers}
        for relation in self.corr.relations:
            a = self.corr.incident_of[relation.finding_a - 1]
            b = self.corr.incident_of[relation.finding_b - 1]
            if relation.type in MERGING_RELATIONS:
                self.merging[a].append(relation)
            else:
                self.temporal[a].append((b, relation))
                self.temporal[b].append((a, relation))

    # --- shared pieces -----------------------------------------------------------------------

    def incident(self, no: int) -> Incident:
        return self.corr.incidents[no - 1]

    def risk(self, no: int) -> IncidentRisk:
        return self.data.risk.incidents[no - 1]

    def levels(self, no: int) -> ComponentLevels:
        return self.data.levels_without[no - 1]

    def evidence(self, no: int) -> list[Event]:
        ids = {
            event_id
            for k in self.incident(no).finding_nos
            for event_id in (
                *self.corr.finding(k).contributing_event_ids,
                *self.corr.finding(k).context_event_ids,
            )
        }
        return sorted((self.events[i] for i in ids), key=lambda e: (e.timestamp, e.event_id))

    def unknown(self, numbers: Iterable[int]) -> list[str]:
        return sorted(
            {
                item
                for no in numbers
                for k in self.incident(no).finding_nos
                for item in self.corr.finding(k).missing_context
            }
        )

    def counters(self) -> Json:
        c = self.data.counters
        return {
            "data_rows": c.total,
            "valid_unique_events": c.new_events + c.reused_events,
            "new_events": c.new_events,
            "reused_events": c.reused_events,
            "duplicate_rows": c.duplicate_rows,
            "invalid_rows": c.invalid_rows,
            "conflict_rows": c.conflict_rows,
            # K-123: new events whose id was stored with other content; not part of the sum
            "variant_events": len(self.data.id_reuses),
        }

    def by_level(self) -> Json:
        found = Counter(risk.level for risk in self.data.risk.incidents)
        return {str(level): found[level] for level in LEVEL_ORDER}

    # --- 1. executive summary ----------------------------------------------------------------

    def executive(self) -> Json:
        """K-117 order: result, groups, why it matters, to verify, record counts, score note."""
        counters, by_level = self.counters(), self.by_level()
        ranked = sorted(self.numbers, key=lambda no: (-self.risk(no).score, no))
        top = ranked[:TOP_INCIDENTS]
        highest = self.risk(ranked[0]) if ranked else None
        to_verify = self.unknown(self.numbers)
        attention = self.attention_lines()
        records = [
            f"Dosyada {t.integer(counters['data_rows'])} veri satırı var: "
            f"{t.integer(counters['valid_unique_events'])} benzersiz olay "
            f"({t.integer(counters['new_events'])} yeni, "
            f"{t.integer(counters['reused_events'])} daha önce kayıtlı), "
            f"{t.integer(counters['duplicate_rows'])} tekrar eden satır, "
            f"{t.integer(counters['invalid_rows'])} geçersiz satır, "
            f"{t.integer(counters['conflict_rows'])} çakışan satır.",
            *self.warning_lines(),
            *attention,  # K-123: the most important first, as in the interface
            *self.conflict_lines(),
            *self.id_reuse_lines(),
        ]
        top_items: list[Json] = []
        if highest is None:
            lines = [t.NO_FINDINGS, *records]
        else:
            lines = [
                f"İncelenecek {t.integer(len(self.numbers))} olay grubu bulundu: "
                f"{t.integer(by_level['high'])} yüksek, {t.integer(by_level['medium'])} orta, "
                f"{t.integer(by_level['low'])} düşük risk.",
                f"En yüksek risk puanı {t.scored(highest.score, highest.level)}.",
            ]
            for no in top:
                incident, risk = self.incident(no), self.risk(no)
                findings = [self.corr.finding(k) for k in incident.finding_nos]
                descriptions = list(dict.fromkeys(f.description for f in findings))
                shown = descriptions[:TOP_DESCRIPTIONS]
                top_items.append(
                    {
                        "incident_no": no,
                        "actor": incident.actor,
                        "asset_id": incident.asset_id,
                        "score": str(risk.score),
                        "level": str(risk.level),
                        "findings": shown,
                        "importance": list(dict.fromkeys(f.importance for f in findings)),
                    }
                )
                line = (
                    f"{t.group(no)} · aktör {visible(incident.actor)} · "
                    f"varlık {visible(incident.asset_id)} · "
                    f"{t.scored(risk.score, risk.level)}: {' '.join(shown)}"
                )
                if len(descriptions) > len(shown):
                    line += f" … ve {t.integer(len(descriptions) - len(shown))} farklı bulgu daha."
                lines.append(line)
            if len(ranked) > len(top):
                lines.append(
                    f"… ve {t.integer(len(ranked) - len(top))} olay grubu daha; ayrıntı teknik "
                    "analizde."
                )
            lines.append(t.WHY_HEADING)
            for item in top_items:
                lines.append(f"{t.group(item['incident_no'])}:")
                lines.extend(t.BULLET + sentence for sentence in item["importance"])
            if to_verify:
                lines.append(t.VERIFY_HEADING)
                lines.extend(t.BULLET + item for item in to_verify)
            lines.extend(records)
            lines.append(t.ENDEX)
        return {
            "source_file": self.data.filename,
            "counters": counters,
            "incident_count": len(self.numbers),
            "incidents_by_level": by_level,
            "highest_score": str(highest.score) if highest else None,
            "highest_level": str(highest.level) if highest else None,
            "top_incidents": top_items,
            "to_verify": to_verify,
            "id_reuses": {
                "count": len(self.data.id_reuses),
                "first": [r.event_id for r in self.data.id_reuses[:SHOWN_IDS]],
            },
            "attention": {
                "count": len(self.critical()),
                "first": [_excluded(r) for r in self.critical()[:SHOWN_IDS]],
            },
            # K-123: the row accounting and notice sentences of ``text`` on their own, so a
            # reader need not guess which lines they are; "Dikkat" lines are marked.
            "records": [{"text": line, "attention": line in attention} for line in records],
            "text": lines,
        }

    def warning_lines(self) -> list[str]:
        codes = Counter(w.code for w in self.data.warnings)
        lines = []
        if codes[WarningCode.NO_EVENTS]:
            lines.append("Dosyada veri satırı yok.")
        if codes[WarningCode.EXTRA_FIELD]:
            lines.append(
                f"Tanınmayan {t.integer(codes[WarningCode.EXTRA_FIELD])} alan yok sayıldı."
            )
        invisible = [
            (w.field or "", w.count, w.first)
            for w in self.data.warnings
            if w.code is WarningCode.INVISIBLE_CHARACTER
        ]
        if invisible:
            lines.append(t.invisible_line(invisible))  # K-137
        return lines

    def critical(self) -> list[Any]:
        """K-123: severity 4 rows left out of the analysis (conflict or invalid), by line."""
        return [r for r in self.data.excluded_rows if r.severity == MAX_SEVERITY]

    def id_reuse_lines(self) -> list[str]:
        reuses = self.data.id_reuses
        if not reuses:
            return []
        if len(reuses) == 1:
            return [t.id_reuse_one(reuses[0].event_id)]
        return [t.id_reuse_many(len(reuses), [r.event_id for r in reuses[:SHOWN_IDS]])]

    def conflict_lines(self) -> list[str]:
        lines_of: dict[str, list[int]] = {}
        for r in self.data.excluded_rows:
            if r.code is RowIssueCode.ID_CONFLICT and r.event_id is not None:
                lines_of.setdefault(r.event_id, []).append(r.line)
        if not lines_of:
            return []
        if len(lines_of) == 1:
            ((event_id, lines),) = lines_of.items()
            return [t.conflict_one(event_id, lines)]
        return [t.conflict_many(len(lines_of), list(lines_of)[:SHOWN_IDS])]

    def attention_lines(self) -> list[str]:
        critical = self.critical()
        if not critical:
            return []
        if len(critical) == 1:
            row = critical[0]
            return [t.attention_one(row.event_id, row.line, row.code is RowIssueCode.ID_CONFLICT)]
        return [
            t.attention_many(len(critical), [(r.event_id, r.line) for r in critical[:SHOWN_IDS]])
        ]

    # --- 2. technical analysis ---------------------------------------------------------------

    def technical(self, no: int) -> Json:
        incident, risk = self.incident(no), self.risk(no)
        return {
            "incident_no": no,
            "actor": incident.actor,
            "asset_id": incident.asset_id,
            "score": str(risk.score),
            "level": str(risk.level),
            "heading": (
                f"Incident {no} · aktör {visible(incident.actor)} · "
                f"varlık {visible(incident.asset_id)} · "
                f"puan {t.scored(risk.score, risk.level)}"
            ),
            "observed": self.observed(no),
            "inferred": self.inferred(no),
            "relations": self.relation_lines(no),
            "proximity": self.proximity_lines(no),
            "unknown": self.unknown([no]),
        }

    def observed(self, no: int) -> list[str]:
        incident, events = self.incident(no), self.evidence(no)
        lines = [
            f"{t.when(incident.first_ts)} {t.DASH} {t.when(incident.last_ts)} · "
            f"{t.value(incident.duration_seconds)} sn · {t.integer(incident.event_count)} olay."
        ]
        kinds = sorted(Counter((e.source, e.event_type, e.severity) for e in events).items())
        for (source, event_type, severity), count in kinds[:LIST_LIMIT]:
            lines.append(
                f"{visible(source)} / {visible(event_type)} / severity {severity}: "
                f"{t.integer(count)} olay."
            )
        if len(kinds) > LIST_LIMIT:
            lines.append(t.more(len(kinds) - LIST_LIMIT, "olay türü"))
        first, last = events[0], events[-1]
        if first is last:
            lines.append(f"Tek olay {visible(first.event_id)} ({t.when(first.timestamp)}).")
        else:
            lines.append(
                f"İlk olay {visible(first.event_id)} ({t.when(first.timestamp)}), "
                f"son olay {visible(last.event_id)} ({t.when(last.timestamp)})."
            )
        lines.append(t.FULL_LIST)
        return lines

    def inferred(self, no: int) -> list[str]:
        incident, risk, levels = self.incident(no), self.risk(no), self.levels(no)
        lines = []
        for k in incident.finding_nos[:LIST_LIMIT]:
            finding = self.corr.finding(k)
            line = (
                f"Bulgu {k} ({finding.plugin_name} {finding.plugin_version}): "
                f"{finding.description} Tek başına puanı "
                f"{t.score(self.data.risk.standalone_scores[k - 1])}."
            )
            if self.data.windows_truncated[k - 1]:
                total = t.integer(self.data.window_counts[k - 1])
                line += (
                    f" Pencere listesi kısaltıldı: toplam {total}"
                    f" pencere var, doğrulama bölümünde {t.integer(len(finding.windows))} pencere "
                    "gösteriliyor (zamanca ilk pencereler ve en yoğun pencere)."
                )
            lines.append(line)
        if len(incident.finding_nos) > LIST_LIMIT:
            lines.append(t.more(len(incident.finding_nos) - LIST_LIMIT, "bulgu"))
        lines.append(self.severity_line(risk.s))
        if risk.f.value:
            lines.append(
                f"Sıklık (F) = {t.value(risk.f.value)}: en yoğun pencerede "
                f"{t.integer(len(risk.f.contributing))} olay."
            )
        else:
            lines.append("Sıklık (F) = 0: sıklık sinyali yok.")
        if risk.q.value:
            lines.append(
                f"Sıra (Q) = {t.value(risk.q.value)}: sıra sinyali var; "
                f"{t.integer(len(risk.q.contributing))} kanıt olayı, "
                f"{t.integer(len(risk.q.context))} bağlam olayı."
            )
        else:
            lines.append("Sıra (Q) = 0: sıra sinyali yok.")
        lines.append(
            f"Olmasaydı: S olmasaydı {t.scored(risk.score_without_s, levels.without_s)} · "
            f"F olmasaydı {t.scored(risk.score_without_f, levels.without_f)} · "
            f"Q olmasaydı {t.scored(risk.score_without_q, levels.without_q)}."
        )
        lines.append(t.NOT_SUMMED)
        lines.append(t.ENDEX)
        return lines

    def severity_line(self, s: ComponentEvidence) -> str:
        if not s.contributing:
            return f"Şiddet (S) = {t.value(s.value)}."
        highest = self.events[s.contributing[0]].severity
        return (
            f"Şiddet (S) = {t.value(s.value)}: kanıtlardaki en yüksek severity "
            f"{highest} / {MAX_SEVERITY} ({t.integer(len(s.contributing))} olay)."
        )

    def relation_lines(self, no: int) -> list[str]:
        relations = self.merging[no]
        if not relations:
            return [t.SINGLE_FINDING, t.NOT_CAUSAL]
        lines = [
            t.relation_sentence(r.type, r.finding_a, r.finding_b, r.shared_event_ids, r.gap_seconds)
            for r in relations[:LIST_LIMIT]
        ]
        if len(relations) > LIST_LIMIT:
            lines.append(t.more(len(relations) - LIST_LIMIT, "ilişki"))
        lines.append(t.NOT_CAUSAL)
        return lines

    def proximity_lines(self, no: int) -> list[str]:
        near = sorted(self.temporal[no], key=lambda item: (item[0], item[1].finding_a))
        if not near:
            return [t.NO_PROXIMITY]
        return [t.proximity_sentence(other, r.gap_seconds or _ZERO) for other, r in near]

    # --- 3. verification ---------------------------------------------------------------------

    def verification(self) -> Json:
        data = self.data
        return {
            "source_file": {
                "filename": data.filename,
                "format": str(data.file_format),
                "size_bytes": data.size_bytes,
            },
            "versions": {
                "dataset_hash": data.dataset_hash,
                "rule_set_version": data.rule_set_version,
                "risk_model_version": data.risk_model_version,
                "config_hash": data.config_hash,
            },
            "counters": self.counters(),
            "converted_timestamp_count": data.converted_timestamp_count,
            "warnings": [_warning(w) for w in data.warnings],
            "invalid_rows": [
                {"line": i.line, "event_id": i.event_id, "field": i.field, "code": str(i.code)}
                for i in data.row_issues
                if i.code is not RowIssueCode.ID_CONFLICT
            ],
            "conflicts": [
                {"line": i.line, "event_id": i.event_id, "code": str(i.code)}
                for i in data.row_issues
                if i.code is RowIssueCode.ID_CONFLICT
            ],
            # K-123: the full lists; the summary shows the count and the first ids
            "id_reuses": [{"line": r.line, "event_id": r.event_id} for r in data.id_reuses],
            "excluded_rows": [_excluded(r) for r in data.excluded_rows],
            "incidents": [self.verified_incident(no) for no in self.numbers],
            "relations": self.relations(),
            **self.invisible_characters(),
        }

    def invisible_characters(self) -> Json:
        """K-137: the full list, only when there is one (other reports stay byte for byte)."""
        entries = invisible_entries(self.data.events)
        if not entries:
            return {}
        return {
            "invisible_characters": [
                {
                    "field": name,
                    "event_id": event.event_id,
                    "value": getattr(event, name),
                    "visible": visible(getattr(event, name)),
                }
                for name, event in entries
            ]
        }

    def relations(self) -> list[Json]:
        return [
            {
                "relation_no": number,
                "finding_a": r.finding_a,
                "finding_b": r.finding_b,
                "type": str(r.type),
                "merges": r.merges,
                "shared_event_ids": list(r.shared_event_ids)
                if r.type is RelationType.SHARED_EVIDENCE
                else None,
                "gap_seconds": None if r.gap_seconds is None else str(r.gap_seconds),
            }
            for number, r in enumerate(self.corr.relations, start=1)
        ]

    def verified_incident(self, no: int) -> Json:
        incident, risk, levels = self.incident(no), self.risk(no), self.levels(no)
        components = (
            ("S", risk.s, risk.score_without_s, levels.without_s),
            ("F", risk.f, risk.score_without_f, levels.without_f),
            ("Q", risk.q, risk.score_without_q, levels.without_q),
        )
        return {
            "incident_no": no,
            "actor": incident.actor,
            "asset_id": incident.asset_id,
            "first_ts": format_utc(incident.first_ts),
            "last_ts": format_utc(incident.last_ts),
            "duration_seconds": str(incident.duration_seconds),
            "event_count": incident.event_count,
            "score": str(risk.score),
            "level": str(risk.level),
            "components": {
                name: {
                    "value": str(component.value),
                    "contributing": list(component.contributing),
                    "context": list(component.context),
                    "score_without": str(without),
                    "level_without": str(level),
                }
                for name, component, without, level in components
            },
            "findings": [self.verified_finding(k) for k in incident.finding_nos],
            "events": [
                {
                    "event_id": e.event_id,
                    "timestamp": format_utc(e.timestamp),
                    "source": e.source,
                    "event_type": e.event_type,
                    "severity": e.severity,
                }
                for e in self.evidence(no)
            ],
        }

    def verified_finding(self, k: int) -> Json:
        finding = self.corr.finding(k)
        return {
            "finding_no": k,
            "plugin_name": finding.plugin_name,
            "plugin_version": finding.plugin_version,
            "signal_type": str(finding.signal.type),
            "signal_n": finding.signal.n if finding.signal.type is SignalType.FREQUENCY else None,
            "description": finding.description,
            "importance": finding.importance,
            "standalone_score": str(self.data.risk.standalone_scores[k - 1]),
            "contributing_event_ids": list(finding.contributing_event_ids),
            "context_event_ids": list(finding.context_event_ids),
            "window_count": self.data.window_counts[k - 1],
            "windows_truncated": self.data.windows_truncated[k - 1],
            "windows": [
                {
                    "first_event_id": w.first_event_id,
                    "last_event_id": w.last_event_id,
                    "first_ts": format_utc(w.first_ts),
                    "last_ts": format_utc(w.last_ts),
                    "count": w.count,
                }
                for w in finding.windows
            ],
        }


def _warning(w: ImportWarning) -> Json:
    """K-137: ``count`` and ``first`` (stored values) only for INVISIBLE_CHARACTER."""
    values: Json = {"code": str(w.code), "field": w.field}
    if w.code is WarningCode.INVISIBLE_CHARACTER:
        values |= {"count": w.count, "first": list(w.first)}
    return values


def _excluded(row: ExcludedRow) -> Json:
    return {
        "line": row.line,
        "event_id": row.event_id,
        "code": str(row.code),
        "severity": row.severity,
        "actor": row.actor,
        "asset_id": row.asset_id,
    }


def _utc_or_none(moment: datetime | None) -> str | None:
    return None if moment is None else format_utc(moment)
