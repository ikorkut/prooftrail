"""Risk Engine (ARCHITECTURE §6.6; K-12…K-14, K-30…K-34, K-48, K-91…K-94).

    R = 100 * [1 - (1 - 0.7*S) * (1 - 0.5*F) * (1 - 0.6*Q)]

Computed with Decimal in an explicit context (28 digits); only the score is rounded, to two
decimals with ROUND_HALF_UP. The Risk Engine reads signals, severities and windows, never
plugin names (K-32). Weights and level bounds are fixed here and versioned (K-94).
"""

from collections.abc import Iterable, Mapping, Sequence
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Context, Decimal, localcontext

from prooftrail.domain import (
    ComponentEvidence,
    CorrelationResult,
    Event,
    Finding,
    IncidentRisk,
    RiskLevel,
    RiskResult,
    SignalType,
    Window,
)

RISK_MODEL_VERSION = "1.0.0"
WEIGHT_S = Decimal("0.7")
WEIGHT_F = Decimal("0.5")
WEIGHT_Q = Decimal("0.6")
MAX_SEVERITY = 4
MEDIUM_FROM = Decimal("40")  # K-34: < 40 low, 40-69.99 medium, >= 70 high
HIGH_FROM = Decimal("70")
_CONTEXT = Context(prec=28, rounding=ROUND_HALF_EVEN)
_CENT = Decimal("0.01")
_ZERO, _ONE = Decimal(0), Decimal(1)


class RiskEvidenceError(Exception):
    """Risk evidence breaks K-13: a program error (INTERNAL_ERROR, session 3; T-53).

    The message names the component and the rule only, never an event id.
    """


def level_for(score: Decimal) -> RiskLevel:
    if score >= HIGH_FROM:
        return RiskLevel.HIGH
    if score >= MEDIUM_FROM:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


def frequency_value(n: int) -> Decimal:
    """F = 1 - 2^(-(n-1)/2); n = 0 (no FREQUENCY signal) gives 0."""
    if n <= 1:
        return _ZERO
    with localcontext(_CONTEXT):
        return (_ONE - Decimal(2) ** (-Decimal(n - 1) / 2)).normalize()


def risk_score(s: Decimal, f: Decimal, q: Decimal) -> Decimal:
    with localcontext(_CONTEXT):
        rest = (_ONE - WEIGHT_S * s) * (_ONE - WEIGHT_F * f) * (_ONE - WEIGHT_Q * q)
        raw = Decimal(100) * (_ONE - rest)
    return raw.quantize(_CENT, rounding=ROUND_HALF_UP, context=_CONTEXT)


def assess(events: Sequence[Event], correlation: CorrelationResult) -> RiskResult:
    index = {event.event_id: event for event in events}
    incidents = []
    for incident in correlation.incidents:
        findings = [correlation.finding(k) for k in incident.finding_nos]
        s, f, q = _s(findings, index), _f(findings, index), _q(findings, index)
        validate_evidence(_evidence_of(findings), index, {"S": s, "F": f, "Q": q})
        score = risk_score(s.value, f.value, q.value)
        incidents.append(
            IncidentRisk(
                incident_no=incident.incident_no,
                score=score,
                level=level_for(score),
                s=s,
                f=f,
                q=q,
                score_without_s=risk_score(_ZERO, f.value, q.value),
                score_without_f=risk_score(s.value, _ZERO, q.value),
                score_without_q=risk_score(s.value, f.value, _ZERO),
            )
        )
    return RiskResult(
        risk_model_version=RISK_MODEL_VERSION,
        incidents=tuple(incidents),
        standalone_scores=tuple(_standalone(f, index) for f in correlation.findings),
    )


def validate_evidence(
    incident_evidence: set[str],
    index: Mapping[str, Event],
    components: Mapping[str, ComponentEvidence],
) -> None:
    """K-13: checked before anything is written; any breach is a program error."""
    for name, component in components.items():
        ids = component.contributing + component.context
        if len(set(ids)) != len(ids):
            raise RiskEvidenceError(f"{name}: event repeated or both contributing and context")
        if any(event_id not in index for event_id in ids):
            raise RiskEvidenceError(f"{name}: event outside this analysis")
        if any(event_id not in incident_evidence for event_id in ids):
            raise RiskEvidenceError(f"{name}: event not in this incident's findings")
        if name in ("S", "F") and component.context:
            raise RiskEvidenceError(f"{name}: context must be empty")


def _key(event: Event) -> tuple[object, ...]:
    return (event.timestamp, event.event_id)


def _sorted_ids(event_ids: Iterable[str], index: Mapping[str, Event]) -> tuple[str, ...]:
    return tuple(e.event_id for e in sorted((index[e] for e in set(event_ids)), key=_key))


def _evidence_of(findings: Iterable[Finding]) -> set[str]:
    return {e for f in findings for e in (*f.contributing_event_ids, *f.context_event_ids)}


def _s(findings: list[Finding], index: Mapping[str, Event]) -> ComponentEvidence:
    """K-30: highest severity of all evidence (context included); contributing = those events."""
    evidence = _evidence_of(findings)
    top = max(index[e].severity for e in evidence)
    with localcontext(_CONTEXT):
        value = (Decimal(top) / MAX_SEVERITY).normalize()
    holders = (e for e in evidence if index[e].severity == top)
    return ComponentEvidence(value, _sorted_ids(holders, index), ())


def _f(findings: list[Finding], index: Mapping[str, Event]) -> ComponentEvidence:
    """Densest window; ties: earliest window (time, id), then the finding with the smaller number.

    Contributing = the finding's contributing events from the window's first to its last event.
    The Analysis Engine already checks this (K-90); this is the last safeguard (K-92).
    """
    best: tuple[tuple[object, ...], Finding, Window] | None = None
    for number, finding in enumerate(findings):
        if finding.signal.type is not SignalType.FREQUENCY:
            continue
        for window in finding.windows:
            key = (-window.count, window.first_ts, window.first_event_id, number)
            if best is None or key < best[0]:
                best = (key, finding, window)
    if best is None:
        return ComponentEvidence(_ZERO, (), ())
    _, finding, window = best
    ids = finding.contributing_event_ids
    try:
        start, end = ids.index(window.first_event_id), ids.index(window.last_event_id)
    except ValueError:
        raise RiskEvidenceError("F: window end is not a contributing event") from None
    if end - start + 1 != window.count:
        raise RiskEvidenceError("F: window count does not match its evidence")
    return ComponentEvidence(frequency_value(window.count), ids[start : end + 1], ())


def _q(findings: list[Finding], index: Mapping[str, Event]) -> ComponentEvidence:
    """All SEQUENCE findings: their contributing events; context = their context minus those."""
    sequences = [f for f in findings if f.signal.type is SignalType.SEQUENCE]
    if not sequences:
        return ComponentEvidence(_ZERO, (), ())
    contributing = {e for f in sequences for e in f.contributing_event_ids}
    context = {e for f in sequences for e in f.context_event_ids} - contributing  # K-93
    return ComponentEvidence(_ONE, _sorted_ids(contributing, index), _sorted_ids(context, index))


def _standalone(finding: Finding, index: Mapping[str, Event]) -> Decimal:
    """K-31: the same formula with the finding's own signal and own events."""
    evidence = (*finding.contributing_event_ids, *finding.context_event_ids)
    with localcontext(_CONTEXT):
        s = Decimal(max(index[e].severity for e in evidence)) / MAX_SEVERITY
    n = finding.signal.n if finding.signal.type is SignalType.FREQUENCY else 0
    q = _ONE if finding.signal.type is SignalType.SEQUENCE else _ZERO
    return risk_score(s, frequency_value(n or 0), q)
