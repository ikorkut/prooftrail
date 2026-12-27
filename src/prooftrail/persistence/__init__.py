"""Database Manager: the only module that accesses the database."""

from prooftrail.persistence.browse import Browse, ItemNotFoundError, Page
from prooftrail.persistence.database import (
    DATABASE_ERRORS,
    HASH_CHUNK,
    SCHEMA_VERSION,
    WINDOW_LIMIT,
    BatchNotices,
    BatchRecord,
    BatchSummary,
    Database,
    InvalidTransitionError,
    JobNotFoundError,
    JobRecord,
    SchemaVersionError,
    StoredAnalysis,
    check_schema_version,
    stored_windows,
)

__all__ = [
    "DATABASE_ERRORS",
    "HASH_CHUNK",
    "SCHEMA_VERSION",
    "WINDOW_LIMIT",
    "BatchNotices",
    "BatchRecord",
    "BatchSummary",
    "Browse",
    "Database",
    "InvalidTransitionError",
    "ItemNotFoundError",
    "JobNotFoundError",
    "JobRecord",
    "Page",
    "SchemaVersionError",
    "StoredAnalysis",
    "check_schema_version",
    "stored_windows",
]
