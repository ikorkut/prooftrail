"""Turkish report texts (K-43, K-111). Formatting only: no score or level is computed here.

Texts depend on the signal and relation type, never on a plugin's name. Finding descriptions
and unknowns come from the plugins.
"""

from collections.abc import Sequence
from datetime import datetime
from decimal import ROUND_HALF_UP, Context, Decimal

from prooftrail.domain import RelationType, RiskLevel

LEVEL_TEXT = {RiskLevel.LOW: "düşük", RiskLevel.MEDIUM: "orta", RiskLevel.HIGH: "yüksek"}
TEXT_FRACTION_DIGITS = 4  # longer fractions are shown as "≈ 0,6464" (exact value: verification)
TEXT_ID_LIMIT = 10  # event ids written into one sentence

ENDEX = "Puan bir olasılık değil, açıklanabilir bir risk endeksidir."
NOT_SUMMED = (
    "Bulguların tek başına puanları toplanmaz; incident puanı tüm sinyallerden formülle bir kez "
    "hesaplanır."
)
NOT_CAUSAL = "İlişkiler kanıta dayalı bağlantılardır; nedensellik iddia etmez."
NO_FINDINGS = "Tanımlı kurallara uyan bulgu yok."
NO_PROXIMITY = "Zamanca yakın başka incident yok."
SINGLE_FINDING = "Tek bulgu; bulgular arası ilişki yok."
FULL_LIST = "Olayların tam listesi doğrulama bölümünde."
VERIFY_HEADING = "Doğrulanmalı:"
WHY_HEADING = "Neden önemli?"
DASH = "\u2013"  # en dash between two numbers or times
BULLET = "• "  # not "-": a cell starting with "-" would be neutralized in CSV (K-49)

_CONTEXT = Context(prec=40)


def integer(value: int) -> str:
    """174461 -> '174.461'."""
    return f"{value:,}".replace(",", ".")


def decimal(value: Decimal) -> str:
    """Decimal('80.50') -> '80,50'; Decimal('174760') -> '174.760'; exponent never shown."""
    sign, digits, exponent = value.as_tuple()
    assert isinstance(exponent, int)
    text = "".join(map(str, digits))
    if exponent >= 0:
        whole, fraction = text + "0" * exponent, ""
    else:
        text = text.rjust(-exponent + 1, "0")
        whole, fraction = text[:exponent], text[exponent:]
    out = integer(int(whole)) + ("," + fraction if fraction else "")
    return ("-" if sign else "") + out


def value(number: Decimal) -> str:
    """A component value or a gap without trailing zeros; long fractions shortened with ≈."""
    if number == number.to_integral_value():
        return decimal(number.quantize(Decimal(1)))
    reduced = number.normalize(_CONTEXT)
    exponent = reduced.as_tuple().exponent
    assert isinstance(exponent, int)
    if -exponent <= TEXT_FRACTION_DIGITS:
        return decimal(reduced)
    step = Decimal(1).scaleb(-TEXT_FRACTION_DIGITS)
    return "≈ " + decimal(number.quantize(step, rounding=ROUND_HALF_UP, context=_CONTEXT))


def score(number: Decimal) -> str:
    return decimal(number)


def scored(number: Decimal, level: RiskLevel) -> str:
    return f"{score(number)} ({LEVEL_TEXT[level]})"


def when(moment: datetime) -> str:
    """2026-01-01 10:00:00 UTC (microseconds only when not zero)."""
    text = moment.strftime("%Y-%m-%d %H:%M:%S")
    if moment.microsecond:
        text += f".{moment.microsecond:06d}"
    return text + " UTC"


def id_list(event_ids: Sequence[str]) -> str:
    if len(event_ids) <= TEXT_ID_LIMIT:
        return ", ".join(event_ids)
    shown = ", ".join(event_ids[:TEXT_ID_LIMIT])
    return f"{integer(len(event_ids))} olay; ilk {TEXT_ID_LIMIT}: {shown}"


def group(incident_no: int) -> str:
    """K-117: "Olay grubu 1 (Incident 1)"."""
    return f"Olay grubu {incident_no} (Incident {incident_no})"


def more(count: int, what: str) -> str:
    return f"… ve {integer(count)} {what} daha; tam liste doğrulama bölümünde."


def relation_sentence(
    kind: RelationType,
    finding_a: int,
    finding_b: int,
    shared_event_ids: Sequence[str],
    gap_seconds: Decimal | None,
) -> str:
    """A merging relation; temporal proximity is written per incident (proximity_sentence)."""
    pair = f"Bulgu {finding_a} {DASH} Bulgu {finding_b}"
    gap = value(gap_seconds) if gap_seconds is not None else ""
    match kind:
        case RelationType.SHARED_EVIDENCE:
            return f"{pair}: ortak kanıt {id_list(shared_event_ids)}."
        case RelationType.BEHAVIORAL_SEQUENCE:
            return f"{pair}: sıra sinyalinin son kanıtından {gap} sn sonra kritik kanıt."
        case RelationType.REPEATED_CRITICAL_BEHAVIOR:
            return f"{pair}: aynı türde kritik kanıtlar arasında {gap} sn."
        case RelationType.TEMPORAL_PROXIMITY:
            raise ValueError("temporal proximity does not merge; use proximity_sentence")


def proximity_sentence(other_incident: int, gap_seconds: Decimal) -> str:
    return (
        f"Incident {other_incident} ile yakın zamanda oldu ({value(gap_seconds)} sn), "
        "ilişkisi kanıtlanmadı."
    )
