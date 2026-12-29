"""Helpers for the core tests: settings for a temporary database, waiting, row counts."""

import shutil
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from prooftrail.config import Settings, parse_config
from prooftrail.persistence import Database
from prooftrail.persistence.models import (
    FindingEvidenceRow,
    FindingRelationRow,
    FindingRow,
    IncidentRow,
    RiskBreakdownRow,
)
from tests.support import FIXTURES, ROOT

REAL_PLUGINS = (
    "prooftrail.plugins.failed_login_burst:FailedLoginBurst",
    "prooftrail.plugins.critical_severity:CriticalSeverity",
    "prooftrail.plugins.failed_then_success:FailedThenSuccessfulLogin",
    "prooftrail.plugins.mass_file_change:MassFileChange",
    "prooftrail.plugins.source_escalation:SourceEscalation",
    "prooftrail.plugins.web_error_burst:WebErrorBurst",
    "prooftrail.plugins.scan_alert:ScanAlert",
    "prooftrail.plugins.service_account_privilege:ServiceAccountPrivilege",
    "prooftrail.plugins.new_account_privilege:NewAccountPrivilege",
)  # the plugins of config.toml (test_core_startup checks they match)
BLOCKING = "tests.integration.blocking_plugin:Blocking"
RAISES = "tests.unit.fake_plugins:Raises"
GUIDE = FIXTURES / "inputs/guide_7rows.csv"
RESULT_TABLES = (IncidentRow, FindingRow, FindingEvidenceRow, FindingRelationRow, RiskBreakdownRow)


def config_text(
    db_path: Path,
    plugins: Sequence[str] = REAL_PLUGINS,
    max_queued_jobs: int = 10,
    port: int = 8000,
    max_upload_mb: int = 10,
    max_report_mb: int = 512,
) -> str:
    """The repository config.toml with another database, plugins, queue limit, port, upload
    and report limits."""
    text = (ROOT / "config.toml").read_text(encoding="utf-8")
    text = text.replace('"sqlite:///./data/prooftrail.db"', f'"sqlite:///{db_path}"', 1)
    text = text.replace("max_queued_jobs = 10", f"max_queued_jobs = {max_queued_jobs}", 1)
    text = text.replace("port = 8000", f"port = {port}", 1)
    text = text.replace("max_upload_mb = 10", f"max_upload_mb = {max_upload_mb}", 1)
    text = text.replace("max_report_mb = 512", f"max_report_mb = {max_report_mb}", 1)
    head = text[: text.index("enabled = [")]
    items = "".join(f'  "{p}",\n' for p in plugins)
    return f"{head}enabled = [\n{items}]\n"


def settings_for(db_path: Path, plugins: Sequence[str] = REAL_PLUGINS, **kw: Any) -> Settings:
    return parse_config(config_text(db_path, plugins, **kw))


def copy_upload(source: Path, target: Path) -> Path:
    shutil.copyfile(source, target)
    return target


def wait_until(condition: Callable[[], bool], timeout: float = 30.0, what: str = "") -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"timed out waiting for {what or condition}")
        time.sleep(0.01)


def count(db: Database, model: type[Any], **where: object) -> int:
    with db.engine.connect() as conn:
        query = select(func.count()).select_from(model)
        for column, value in where.items():
            query = query.where(getattr(model, column) == value)
        return int(conn.scalar(query) or 0)


def result_rows_of(db: Database, job_id: str) -> int:
    """Rows of the five result tables that belong to ``job_id`` (K-36)."""
    with db.engine.connect() as conn:
        total = 0
        for model in (IncidentRow, FindingRow, FindingRelationRow):
            total += int(
                conn.scalar(select(func.count()).select_from(model).where(model.job_id == job_id))
                or 0
            )
        total += int(
            conn.scalar(
                select(func.count())
                .select_from(FindingEvidenceRow)
                .join(FindingRow, FindingRow.id == FindingEvidenceRow.finding_id)
                .where(FindingRow.job_id == job_id)
            )
            or 0
        )
        total += int(
            conn.scalar(
                select(func.count())
                .select_from(RiskBreakdownRow)
                .join(IncidentRow, IncidentRow.id == RiskBreakdownRow.incident_id)
                .where(IncidentRow.job_id == job_id)
            )
            or 0
        )
        return total


def dense_csv(path: Path, rows: int) -> Path:
    """One actor and asset, a login_failed every second (like T-34 data set a)."""
    lines = ["event_id,timestamp,source,asset_id,event_type,severity,actor\n"]
    for k in range(rows):
        minute, second = divmod(k, 60)
        hour, minute = divmod(minute, 60)
        lines.append(
            f"D{k:07d},2026-01-01T{hour:02d}:{minute:02d}:{second:02d}Z,auth,LAB-01,"
            "login_failed,2,u1\n"
        )
    path.write_text("".join(lines), encoding="utf-8")
    return path
