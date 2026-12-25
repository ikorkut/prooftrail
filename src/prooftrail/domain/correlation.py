"""Relations between findings and incidents (ARCHITECTURE §6.5, §7; K-09, K-29, K-55, K-58)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Context, Decimal
from enum import StrEnum

from prooftrail.domain.findings import Finding


class RelationType(StrEnum):
    """Declared in listing order: relations are sorted by (finding pair, this order)."""

    SHARED_EVIDENCE = "shared_evidence"
    BEHAVIORAL_SEQUENCE = "behavioral_sequence"
    REPEATED_CRITICAL_BEHAVIOR = "repeated_critical_behavior"
    TEMPORAL_PROXIMITY = "temporal_proximity"  # never merges (K-58)


MERGING_RELATIONS = frozenset(
    {
        RelationType.SHARED_EVIDENCE,
        RelationType.BEHAVIORAL_SEQUENCE,
        RelationType.REPEATED_CRITICAL_BEHAVIOR,
    }
)


_EXACT = Context(prec=40)


def seconds_between(earlier: datetime, later: datetime) -> Decimal:
    """Exact difference in seconds, microseconds kept (K-84): 120 s -> Decimal('120')."""
    delta: timedelta = later - earlier
    micro = (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds
    return _EXACT.divide(Decimal(micro), Decimal(1_000_000))  # independent of the global context


@dataclass(frozen=True, slots=True)
class FindingRelation:
    """A direct relation between two findings; finding_a < finding_b (finding numbers)."""

    finding_a: int
    finding_b: int
    type: RelationType
    merges: bool
    shared_event_ids: tuple[str, ...] = ()  # shared_evidence only
    gap_seconds: Decimal | None = None  # the other types


@dataclass(frozen=True, slots=True)
class Incident:
    incident_no: int  # 1-based within one analysis (K-55)
    actor: str
    asset_id: str
    finding_nos: tuple[int, ...]  # ascending
    first_ts: datetime  # context events included (K-59)
    last_ts: datetime
    event_count: int  # distinct contributing + context events of its findings

    @property
    def duration_seconds(self) -> Decimal:
        return seconds_between(self.first_ts, self.last_ts)


@dataclass(frozen=True, slots=True)
class CorrelationResult:
    findings: tuple[Finding, ...]  # findings[k - 1] has finding number k
    incident_of: tuple[int, ...]  # incident_of[k - 1] is the incident number of finding k
    incidents: tuple[Incident, ...]  # incidents[k - 1] has incident number k
    relations: tuple[FindingRelation, ...]

    def finding(self, finding_no: int) -> Finding:
        return self.findings[finding_no - 1]
