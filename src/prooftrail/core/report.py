"""Report input from stored records (K-109): core reads persistence, reporting only the domain."""

from prooftrail.domain import ComponentLevels, CsvTable, ReportFormat, ReportInput
from prooftrail.persistence import Database, JobRecord
from prooftrail.reporting import build_findings, build_report, render_csv, render_json
from prooftrail.risk import level_for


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
