"""Pure data types (Event, Finding, Incident, Signal, ...). No I/O, no internal imports."""

from prooftrail.domain.codes import (
    FileErrorCode,
    FileFormat,
    RiskLevel,
    RowIssueCode,
    WarningCode,
)
from prooftrail.domain.correlation import (
    MERGING_RELATIONS,
    CorrelationResult,
    FindingRelation,
    Incident,
    RelationType,
    seconds_between,
)
from prooftrail.domain.events import EVENT_FIELDS, TEXT_FIELDS, Event, format_utc
from prooftrail.domain.findings import Finding, Signal, SignalType, Window
from prooftrail.domain.imports import Counters, ImportWarning, RowIssue
from prooftrail.domain.risk import ComponentEvidence, IncidentRisk, RiskResult

__all__ = [
    "EVENT_FIELDS",
    "MERGING_RELATIONS",
    "TEXT_FIELDS",
    "ComponentEvidence",
    "CorrelationResult",
    "Counters",
    "Event",
    "FileErrorCode",
    "FileFormat",
    "Finding",
    "FindingRelation",
    "ImportWarning",
    "Incident",
    "IncidentRisk",
    "RelationType",
    "RiskLevel",
    "RiskResult",
    "RowIssue",
    "RowIssueCode",
    "Signal",
    "SignalType",
    "WarningCode",
    "Window",
    "format_utc",
    "seconds_between",
]
