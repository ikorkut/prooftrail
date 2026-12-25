"""Risk results (ARCHITECTURE §6.6, §7; K-12…K-14, K-30…K-34, K-91…)."""

from dataclasses import dataclass
from decimal import Decimal

from prooftrail.domain.codes import RiskLevel


@dataclass(frozen=True, slots=True)
class ComponentEvidence:
    """One score component (S, F or Q): its value and its evidence (K-13)."""

    value: Decimal  # normalized: Decimal("0.5"), Decimal("1"), Decimal("0")
    contributing: tuple[str, ...]  # sorted by (timestamp, event_id)
    context: tuple[str, ...]  # always empty for S and F (K-65)


@dataclass(frozen=True, slots=True)
class IncidentRisk:
    incident_no: int
    score: Decimal  # two decimals, ROUND_HALF_UP (K-33)
    level: RiskLevel
    s: ComponentEvidence
    f: ComponentEvidence
    q: ComponentEvidence
    score_without_s: Decimal  # "had it not been" scores (K-14)
    score_without_f: Decimal
    score_without_q: Decimal


@dataclass(frozen=True, slots=True)
class RiskResult:
    risk_model_version: str
    incidents: tuple[IncidentRisk, ...]  # incidents[k - 1] is incident number k
    standalone_scores: tuple[Decimal, ...]  # standalone_scores[k - 1] is finding number k (K-31)
