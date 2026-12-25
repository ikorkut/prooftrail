"""CSV reading (K-24, K-25, K-70).

Physical line numbers: the header is line 1; a row's number is the line where it starts, so
quoted line breaks do not shift later rows. Blank lines are not data rows.
"""

import csv
import io

from prooftrail.domain import EVENT_FIELDS, FileErrorCode, FileFormat
from prooftrail.ingest.errors import FileRejectedError
from prooftrail.ingest.models import RawFile, RawRow

# K-70: the contract has no length limit; memory is bounded by the upload limit (K-37).
# This setting is process-wide by design of the csv module.
csv.field_size_limit(2**31 - 1)


def read_csv(text: str) -> RawFile:
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = [name.strip() for name in next(reader, [])]
        index = _check_header(header)
        rows: list[RawRow] = []
        while True:
            line = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            if not cells:
                continue  # blank line (K-70)
            if len(cells) != len(header):
                rows.append(RawRow(line=line, values={}, malformed=True))
                continue
            rows.append(RawRow(line=line, values={f: cells[i] for f, i in index.items()}))
    except csv.Error:
        raise FileRejectedError(FileErrorCode.INVALID_FILE, "CSV dosyası okunamadı.") from None
    extra = frozenset(header) - frozenset(EVENT_FIELDS)
    return RawFile(format=FileFormat.CSV, rows=tuple(rows), extra_fields=extra)


def _check_header(header: list[str]) -> dict[str, int]:
    missing = [f for f in EVENT_FIELDS if f not in header]
    if missing:
        raise FileRejectedError(
            FileErrorCode.MISSING_COLUMNS,
            "CSV başlığında zorunlu sütun eksik: " + ", ".join(missing),
        )
    repeated = [f for f in EVENT_FIELDS if header.count(f) > 1]
    if repeated:
        raise FileRejectedError(
            FileErrorCode.INVALID_FILE,
            "CSV başlığında zorunlu sütun birden fazla: " + ", ".join(repeated),
        )
    return {f: header.index(f) for f in EVENT_FIELDS}
