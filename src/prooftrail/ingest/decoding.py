"""Byte-level checks shared by both formats (K-25, K-26)."""

from pathlib import Path

from prooftrail.domain import FileErrorCode
from prooftrail.ingest.errors import FileRejectedError


def read_text(path: Path) -> str:
    """Read the whole file as UTF-8 (BOM tolerated). Size is bounded by the upload limit (K-37)."""
    data = path.read_bytes()
    if not data:
        raise FileRejectedError(FileErrorCode.EMPTY_FILE, "Dosya boş (0 bayt).")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise FileRejectedError(FileErrorCode.INVALID_FILE, "Dosya geçerli UTF-8 değil.") from None
