"""content_hash and dataset_hash (K-44, K-76)."""

import hashlib
import json
from collections.abc import Mapping

from prooftrail.domain import Event


def content_hash(event: Event) -> str:
    """SHA-256 of the canonical JSON of the seven normalized fields (K-44, K-76)."""
    canonical = json.dumps(
        event.canonical_fields(), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def dataset_hash(content_hashes: Mapping[str, str]) -> str:
    """SHA-256 of "event_id:content_hash" lines, sorted by event_id, joined by "\\n" (K-76)."""
    lines = (f"{event_id}:{digest}" for event_id, digest in sorted(content_hashes.items()))
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
