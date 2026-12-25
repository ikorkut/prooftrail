"""JSON reading (K-24, K-25, K-54, K-71).

The root must be an array of records; record numbers start at 1. Nesting deeper than 32 is
rejected before parsing, so the json module never recurses that far.
"""

import json
import re
from dataclasses import dataclass

from prooftrail.domain import EVENT_FIELDS, FileErrorCode, FileFormat
from prooftrail.ingest.errors import FileRejectedError
from prooftrail.ingest.models import RawFile, RawRow

MAX_DEPTH = 32  # K-54
MAX_INT_DIGITS = 4300  # Python's default int/str conversion limit
_TOKENS = re.compile(r'"(?:[^"\\]|\\.)*"|[\[\]{}]', re.DOTALL)


@dataclass(frozen=True, slots=True)
class OversizedNumber:
    """An integer literal too long to convert; never valid in a contract field (K-71)."""

    digits: int


class JsonObject(dict[str, object]):
    """A JSON object that remembers which keys appeared more than once (K-71)."""

    duplicate_keys: frozenset[str] = frozenset()


def _object_pairs(pairs: list[tuple[str, object]]) -> JsonObject:
    obj = JsonObject()
    duplicates: set[str] = set()
    for key, value in pairs:
        if key in obj:
            duplicates.add(key)
        obj[key] = value
    obj.duplicate_keys = frozenset(duplicates)
    return obj


def _parse_int(literal: str) -> int | OversizedNumber:
    digits = len(literal.lstrip("-"))
    if digits > MAX_INT_DIGITS:
        return OversizedNumber(digits)
    return int(literal)


def nesting_depth(text: str) -> int:
    """Deepest [ / { nesting outside strings (K-54)."""
    depth = deepest = 0
    for match in _TOKENS.finditer(text):
        token = match.group()
        if token in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif token in "]}":
            depth -= 1
    return deepest


def read_json(text: str) -> RawFile:
    if nesting_depth(text) > MAX_DEPTH:
        raise FileRejectedError(
            FileErrorCode.INVALID_FILE, f"JSON iç içelik derinliği {MAX_DEPTH}'yi aşıyor."
        )
    try:
        root = json.loads(text, object_pairs_hook=_object_pairs, parse_int=_parse_int)
    except ValueError, RecursionError:
        raise FileRejectedError(FileErrorCode.INVALID_FILE, "JSON sözdizimi bozuk.") from None
    if not isinstance(root, list):
        raise FileRejectedError(FileErrorCode.INVALID_FILE, "JSON kökü bir dizi değil.")
    rows: list[RawRow] = []
    extra: set[str] = set()
    required = frozenset(EVENT_FIELDS)
    for number, record in enumerate(root, start=1):
        if not isinstance(record, JsonObject):
            rows.append(RawRow(line=number, values={}, malformed=True))
            continue
        extra.update(record.keys() - required)
        if record.duplicate_keys & required:
            rows.append(RawRow(line=number, values={}, malformed=True))
            continue
        rows.append(RawRow(line=number, values={f: record[f] for f in EVENT_FIELDS if f in record}))
    return RawFile(format=FileFormat.JSON, rows=tuple(rows), extra_fields=frozenset(extra))
