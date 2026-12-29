"""Shared codes and enumerations (ARCHITECTURE §8-9, K-34, K-67…K-69)."""

from enum import StrEnum


class FileFormat(StrEnum):
    CSV = "csv"
    JSON = "json"


class FileErrorCode(StrEnum):
    """Whole-file rejection before a job exists (HTTP 4xx, K-26)."""

    UNSUPPORTED_FORMAT = "UNSUPPORTED_FORMAT"
    EMPTY_FILE = "EMPTY_FILE"
    INVALID_FILE = "INVALID_FILE"
    MISSING_COLUMNS = "MISSING_COLUMNS"


class RowIssueCode(StrEnum):
    """Reason codes for invalid and conflicting rows (K-68)."""

    MISSING_VALUE = "MISSING_VALUE"
    INVALID_TIMESTAMP = "INVALID_TIMESTAMP"
    INVALID_SEVERITY = "INVALID_SEVERITY"
    INVALID_TYPE = "INVALID_TYPE"
    MALFORMED_ROW = "MALFORMED_ROW"
    ID_CONFLICT = "ID_CONFLICT"


class WarningCode(StrEnum):
    EXTRA_FIELD = "EXTRA_FIELD"  # K-67
    NO_EVENTS = "NO_EVENTS"  # K-69
    ID_REUSED_DIFFERENT_CONTENT = "ID_REUSED_DIFFERENT_CONTENT"  # K-123, one per IdReuse
    INVISIBLE_CHARACTER = "INVISIBLE_CHARACTER"  # K-137, one per field


class RiskLevel(StrEnum):
    """Risk level values in code and API; report text uses Turkish labels (K-34)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class JobStatus(StrEnum):
    """Job states (K-15). ``failed`` is the state; the error code says why (§9)."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


# Allowed state changes (K-95): anything else is refused and changes nothing.
JOB_TRANSITIONS = frozenset(
    {
        (JobStatus.QUEUED, JobStatus.RUNNING),
        (JobStatus.RUNNING, JobStatus.COMPLETED),
        (JobStatus.RUNNING, JobStatus.FAILED),
        (JobStatus.QUEUED, JobStatus.FAILED),
    }
)


class JobErrorCode(StrEnum):
    """Why a job failed (§9)."""

    PLUGIN_ERROR = "PLUGIN_ERROR"
    DATABASE_ERROR = "DATABASE_ERROR"
    INTERRUPTED = "INTERRUPTED"
    INTERNAL_ERROR = "INTERNAL_ERROR"
