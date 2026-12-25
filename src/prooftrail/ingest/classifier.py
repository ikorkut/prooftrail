"""Row classification against stored hashes (§6.1 steps 3-6; K-01…K-04, K-27, K-51).

The classifier does not know the database: stored hashes arrive as a mapping (K-51).
The result does not depend on row order (T-13).
"""

from collections import defaultdict
from collections.abc import Mapping

from prooftrail.domain import Counters, Event, RowIssue, RowIssueCode
from prooftrail.ingest.hashing import dataset_hash
from prooftrail.ingest.models import IngestResult, ParsedFile, ValidRow


def classify(parsed: ParsedFile, stored_hashes: Mapping[str, str]) -> IngestResult:
    groups: dict[str, list[ValidRow]] = defaultdict(list)
    for row in parsed.valid_rows:
        groups[row.event.event_id].append(row)

    new: list[Event] = []
    reused: list[Event] = []
    conflicts: list[RowIssue] = []
    duplicates = 0
    hashes: dict[str, str] = {}
    for event_id, rows in groups.items():
        digests = {row.content_hash for row in rows}
        stored = stored_hashes.get(event_id)
        if len(digests) > 1 or (stored is not None and stored not in digests):
            # K-03, K-27: every valid row of this id is a conflict; nothing is stored.
            conflicts.extend(
                RowIssue(r.line, event_id, None, RowIssueCode.ID_CONFLICT) for r in rows
            )
            continue
        first = min(rows, key=lambda r: r.line)
        (reused if stored is not None else new).append(first.event)
        hashes[event_id] = first.content_hash
        duplicates += len(rows) - 1

    counters = Counters(
        new_events=len(new),
        reused_events=len(reused),
        duplicate_rows=duplicates,
        invalid_rows=parsed.invalid_row_count,
        conflict_rows=len(conflicts),
    )
    assert counters.total == parsed.data_row_count, "every row is counted exactly once (K-27)"
    issues = sorted((*parsed.invalid_issues, *conflicts), key=lambda issue: issue.line)
    return IngestResult(
        counters=counters,
        new_events=tuple(sorted(new, key=lambda e: e.event_id)),
        reused_events=tuple(sorted(reused, key=lambda e: e.event_id)),
        row_issues=tuple(issues),
        warnings=parsed.warnings,
        converted_timestamp_count=parsed.converted_timestamp_count,
        content_hashes=hashes,
        dataset_hash=dataset_hash(hashes),
    )
