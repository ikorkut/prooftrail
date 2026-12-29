"""Turkish report texts (K-43, K-111). Formatting only: no score or level is computed here.

Texts depend on the signal and relation type, never on a plugin's name. Finding descriptions
and unknowns come from the plugins.
"""

from collections.abc import Sequence
from datetime import datetime
from decimal import ROUND_HALF_UP, Context, Decimal

from prooftrail.domain import RelationType, RiskLevel, visible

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
        return ", ".join(map(visible, event_ids))
    shown = ", ".join(map(visible, event_ids[:TEXT_ID_LIMIT]))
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


# --- K-123: ids stored with other content, in-file conflicts, critical rows left out ------------


def _ids(event_ids: Sequence[str], total: int) -> str:
    """Ids in visible form (K-137); items of ``attention_many`` are already visible."""
    shown = ", ".join(event_ids)
    rest = total - len(event_ids)
    return f"{shown} ve {integer(rest)} tane daha" if rest > 0 else shown


def _lines(lines: Sequence[int]) -> str:
    numbers = [f"{integer(n)}." for n in lines]
    joined = numbers[0] if len(numbers) == 1 else ", ".join(numbers[:-1]) + " ve " + numbers[-1]
    return f"{joined} satır"


def id_reuse_one(event_id: str) -> str:
    return (
        f"{visible(event_id)} bu dosyada başka bir içerikle geldi; aynı kimlikle kayıtlı eski olay "
        "değişmedi, bu analizde dosyadaki kullanıldı."
    )


def id_reuse_many(count: int, first: Sequence[str]) -> str:
    return (
        f"{integer(count)} olay kimliği daha önce başka içerikle kaydedilmiş: "
        f"{_ids([visible(i) for i in first], count)}. Kayıtlı olaylar değişmedi; bu analizde "
        "dosyadakiler kullanıldı. Tam liste doğrulama bölümünde."
    )


def conflict_one(event_id: str, lines: Sequence[int]) -> str:
    return (
        f"{visible(event_id)} bu dosyada farklı içeriklerle geçiyor ({_lines(lines)}); "
        "hangisinin doğru olduğu bilinmediği için analize girmedi."
    )


def conflict_many(count: int, first: Sequence[str]) -> str:
    return (
        f"{integer(count)} olay kimliği bu dosyada farklı içeriklerle geçiyor: "
        f"{_ids([visible(i) for i in first], count)}. Hangisinin doğru olduğu bilinmediği için "
        "bu satırlar analize girmedi. Tam liste doğrulama bölümünde."
    )


def attention_one(event_id: str | None, line: int, conflict: bool) -> str:
    who = f"{visible(event_id)}, {integer(line)}. satır" if event_id else f"{integer(line)}. satır"
    why = "çakışma yüzünden" if conflict else "başka bir alanı geçersiz olduğu için"
    return f"Dikkat: severity 4 bir satır ({who}) {why} analize girmedi; sonuç bu olayı içermiyor."


def attention_many(count: int, first: Sequence[tuple[str | None, int]]) -> str:
    items = [
        f"{visible(event_id)} ({integer(line)}. satır)" if event_id else f"{integer(line)}. satır"
        for event_id, line in first
    ]
    return (
        f"Dikkat: severity 4 olan {integer(count)} satır analize girmedi (çakışma ya da geçersiz "
        f"alan): {_ids(items, count)}. Sonuç bu olayları içermiyor. Tam liste doğrulama bölümünde."
    )


# --- K-137: invisible characters ----------------------------------------------------------------

FIELD_NAMES = {
    "event_id": "olay kimliği",
    "source": "kaynak",
    "asset_id": "varlık",
    "event_type": "olay türü",
    "actor": "aktör",
}


def invisible_line(parts: Sequence[tuple[str, int, Sequence[str]]]) -> str:
    """(field, distinct values, first values as stored). Information, not an accusation."""
    total = sum(count for _, count, _ in parts)
    fields = "; ".join(
        f"{FIELD_NAMES.get(name, name)}: {_ids([visible(v) for v in first], count)}"
        for name, count, first in parts
    )
    return (
        f"Bilgi: {integer(total)} değerde görünmez karakter var ({fields}). Değerler dosyadaki "
        "gibi saklandı ve analize girdi; bu raporda görünür biçimde yazıldı (\\x00, \\u200b "
        "gibi). Bu karakterler bazı dillerde ve sistemlerde olağandır; tek başına bir sorun "
        "göstermez."
    )
