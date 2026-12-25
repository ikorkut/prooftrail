"""Data Collector: read, validate, normalize, classify rows. Knows no database (K-51).

Use: ``precheck`` at POST, then in the worker ``parsed = parse_file(...)``; core reads the
stored hashes for ``parsed.event_ids`` and calls ``classify(parsed, stored_hashes)``.
"""

from prooftrail.ingest.classifier import classify
from prooftrail.ingest.errors import FileRejectedError
from prooftrail.ingest.hashing import content_hash, dataset_hash
from prooftrail.ingest.models import IngestResult, ParsedFile, ValidRow
from prooftrail.ingest.parser import parse_file, precheck

__all__ = [
    "FileRejectedError",
    "IngestResult",
    "ParsedFile",
    "ValidRow",
    "classify",
    "content_hash",
    "dataset_hash",
    "parse_file",
    "precheck",
]
