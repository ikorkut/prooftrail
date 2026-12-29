"""Row classification against stored hashes (§6.1 steps 3-6; K-01…K-04, K-27, K-51, K-123).

The classifier does not know the database: stored hashes arrive as a mapping (K-51), one set
of content hashes per event id (K-123: an id may be stored with several contents).
The result does not depend on row order (T-13), and the analysis' events do not depend on
what is stored (K-123, T-55): stored hashes only decide new versus reused.
"""

from collections import defaultdict
from collections.abc import Mapping, Set

from prooftrail.domain import (
    Counters,
    Event,
    ExcludedRow,
    IdReuse,
    RowIssue,
    RowIssueCode,
    invisible_warnings,
)
from prooftrail.ingest.hashing import dataset_hash
from prooftrail.ingest.models import IngestResult, ParsedFile, ValidRow


def classify(parsed: ParsedFile, stored_hashes: Mapping[str, Set[str]]) -> IngestResult:
    groups: dict[str, list[ValidRow]] = defaultdict(list)
    for row in parsed.valid_rows:
        groups[row.event.event_id].append(row)

    new: list[Event] = []
    reused: list[Event] = []
    conflicts: list[RowIssue] = []
    excluded: list[ExcludedRow] = list(parsed.critical_invalid)
    reuses: list[IdReuse] = []
    duplicates = 0
    hashes: dict[str, str] = {}
    for event_id, rows in groups.items():
        digests = {row.content_hash for row in rows}
        if len(digests) > 1:
            # K-27: in-file conflict; every valid row of this id is left out and kept visible.
            for r in rows:
                conflicts.append(RowIssue(r.line, event_id, None, RowIssueCode.ID_CONFLICT))
                excluded.append(
                    ExcludedRow(
                        r.line,
                        event_id,
                        RowIssueCode.ID_CONFLICT,
                        r.event.severity,
                        r.event.actor,
                        r.event.asset_id,
                    )
                )
            continue
        first = min(rows, key=lambda r: r.line)
        stored = stored_hashes.get(event_id, frozenset())
        if first.content_hash in stored:
            reused.append(first.event)  # K-02
        else:
            new.append(first.event)
            if stored:
                reuses.append(IdReuse(first.line, event_id))  # K-123: a new version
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
        # K-137: values with invisible characters, among the events the analysis reads
        warnings=(*parsed.warnings, *invisible_warnings((*new, *reused))),
        converted_timestamp_count=parsed.converted_timestamp_count,
        content_hashes=hashes,
        dataset_hash=dataset_hash(hashes),
        id_reuses=tuple(sorted(reuses, key=lambda r: r.line)),
        excluded_rows=tuple(sorted(excluded, key=lambda r: r.line)),
    )
