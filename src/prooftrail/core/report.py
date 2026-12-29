"""Report input from stored records (K-109): core reads persistence, reporting only the domain.

K-138: before a report is built its memory is estimated from the rows it reads; above the
budget (``[server] max_report_mb``) it is refused and nothing is read. The cost per row is the
highest measured on the 4 GB machine (1,500 and 3,000 groups of 24 severity 4 events: about
1.05 KiB per row at the peak of the JSON report, olcumler.md), rounded up to 1.1 KiB, plus a
fixed 8 MiB (small reports measured up to about 4 MiB above the rows). T-34's dense data (a),
another shape, needed half its estimate. Every kind (JSON, each CSV table, findings, preview)
is estimated alike: all of them read the same rows, and a CSV table needed 82-87 % of the
JSON's peak.
"""

from prooftrail.core.errors import ReportTooLargeError
from prooftrail.domain import ComponentLevels, CsvTable, ReportFormat, ReportInput
from prooftrail.persistence import Database, JobRecord
from prooftrail.reporting import build_findings, build_report, render_csv, render_json
from prooftrail.risk import level_for

KIB_PER_ROW_TENTHS = 11  # 1.1 KiB per row read (K-138)
FIXED_MB = 8


def estimate_mb(rows: int) -> int:
    """Estimated peak memory of building one report, in MiB (rounded up)."""
    return FIXED_MB + -(-rows * KIB_PER_ROW_TENTHS // (10 * 1024))


def check_budget(db: Database, job_id: str, budget_mb: int) -> None:
    estimate = estimate_mb(db.report_rows(job_id))
    if estimate > budget_mb:
        raise ReportTooLargeError(estimate, budget_mb)


def report_input(db: Database, record: JobRecord) -> ReportInput:
    """For a completed job; the levels of the "had it not been" scores come from the Risk Engine."""
    if record.batch_id is None or record.started_at is None:
        raise ValueError("report_input needs a completed job")
    assert record.dataset_hash and record.rule_set_version
    assert record.risk_model_version and record.config_hash
    batch = db.get_batch(record.batch_id)
    stored = db.load_analysis(record.job_id)
    return ReportInput(
        job_id=record.job_id,
        created_at=record.created_at,
        started_at=record.started_at,
        finished_at=record.finished_at,
        dataset_hash=record.dataset_hash,
        rule_set_version=record.rule_set_version,
        risk_model_version=record.risk_model_version,
        config_hash=record.config_hash,
        filename=batch.filename,
        file_format=batch.file_format,
        size_bytes=batch.size_bytes,
        counters=batch.counters,
        row_issues=batch.row_issues,
        warnings=batch.warnings,
        converted_timestamp_count=batch.converted_timestamp_count,
        events=db.load_events(record.job_id),
        correlation=stored.correlation,
        risk=stored.risk,
        window_counts=stored.window_counts,
        windows_truncated=stored.windows_truncated,
        levels_without=tuple(
            ComponentLevels(
                level_for(risk.score_without_s),
                level_for(risk.score_without_f),
                level_for(risk.score_without_q),
            )
            for risk in stored.risk.incidents
        ),
        id_reuses=batch.id_reuses,
        excluded_rows=batch.excluded_rows,
    )


def render_findings(data: ReportInput) -> bytes:
    return render_json(build_findings(data))


def render_report(
    data: ReportInput, report_format: ReportFormat, table: CsvTable = CsvTable.FINDINGS
) -> bytes:
    """``table`` is used only for CSV (K-116; the API's default is ``findings``)."""
    report = build_report(data)
    return render_json(report) if report_format is ReportFormat.JSON else render_csv(report, table)
