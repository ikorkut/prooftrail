"""Read services for the web interface (K-121): incidents, findings, row issues, settings and a
small report preview. They only read stored results; nothing is analysed or scored again.

* A job must be completed for its incidents and findings, as for ``/findings`` (K-40,
  ``require_completed``). Row issues are read once transaction 1 exists, also for a job that
  failed later (K-01).
* ``level_without`` comes from ``risk.level_for``, as in the report (K-109).
* The report preview is built from the full report (``build_report``) and cut by the
  Reporting Engine. A completed job's results never change (K-36, K-55), so the preview is
  kept in memory for the last ``PREVIEW_CACHE`` jobs.
"""

import threading
from collections import OrderedDict
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from prooftrail.config import Settings
from prooftrail.core.errors import JobNotFinishedError
from prooftrail.core.report import report_input
from prooftrail.domain import JobStatus, seconds_between
from prooftrail.persistence import Browse, Database, JobRecord, Page
from prooftrail.plugins.base import AnalysisPlugin
from prooftrail.reporting import build_preview, build_report, render_json
from prooftrail.risk import HIGH_FROM, MEDIUM_FROM, RISK_MODEL_VERSION, level_for

if TYPE_CHECKING:
    from prooftrail.core.service import JobService

PREVIEW_CACHE = 8


class BrowseService:
    def __init__(
        self,
        settings: Settings,
        plugins: Sequence[AnalysisPlugin],
        db: Database,
        jobs: JobService,
    ) -> None:
        self._settings = settings
        self._plugins = tuple(sorted((p.name, p.version) for p in plugins))
        self._db = db
        self._browse = Browse(db.engine)
        self._jobs = jobs
        self._lock = threading.Lock()
        self._previews: OrderedDict[str, bytes] = OrderedDict()

    def incidents(self, limit: int, offset: int, latest_only: bool, job_id: str | None) -> Page:
        if job_id is not None:
            self._jobs.require_completed(job_id)
        page = self._browse.incidents(limit, offset, latest_only, job_id)
        return Page(tuple(_with_duration(item) for item in page.items), page.total)

    def incident(self, job_id: str, incident_no: int) -> dict[str, Any]:
        self._jobs.require_completed(job_id)
        detail = self._browse.incident(job_id, incident_no)
        detail["incident"] = _with_duration(detail["incident"])
        for component in detail["components"].values():
            component["level_without"] = str(level_for(Decimal(component["score_without"])))
        return detail

    def findings(self, job_id: str, limit: int, offset: int) -> Page:
        self._jobs.require_completed(job_id)
        return self._browse.findings(job_id, limit, offset)

    def finding(
        self, job_id: str, finding_no: int, evidence_limit: int, evidence_offset: int
    ) -> dict[str, Any]:
        self._jobs.require_completed(job_id)
        return self._browse.finding(job_id, finding_no, evidence_limit, evidence_offset)

    def issues(self, job_id: str, limit: int, offset: int) -> Page:
        record = self._jobs.job_status(job_id)
        if record.batch_id is None:
            if record.status is JobStatus.FAILED:
                return Page((), 0)
            raise JobNotFinishedError(job_id)
        return self._browse.issues(record.batch_id, limit, offset)

    def settings(self) -> dict[str, Any]:
        """Only fields that are safe to show: no host, port, database path or plugin paths."""
        analysis, server = self._settings.analysis, self._settings.server
        return {
            "analysis": {
                "failed_login_threshold": analysis.failed_login_threshold,
                "window_seconds": analysis.window_seconds,
                "correlation_window_seconds": analysis.correlation_window_seconds,
                "file_change_threshold": analysis.file_change_threshold,
                "file_change_window_seconds": analysis.file_change_window_seconds,
                "escalation_min_sources": analysis.escalation_min_sources,
                "escalation_window_seconds": analysis.escalation_window_seconds,
                "web_error_threshold": analysis.web_error_threshold,
                "web_error_window_seconds": analysis.web_error_window_seconds,
                "service_accounts": list(analysis.service_accounts),
                "new_account_window_seconds": analysis.new_account_window_seconds,  # K-139
            },
            "limits": {
                "max_upload_mb": server.max_upload_mb,
                "max_queued_jobs": server.max_queued_jobs,
                "max_report_mb": server.max_report_mb,  # K-138
            },
            "plugins": [{"name": name, "version": version} for name, version in self._plugins],
            "risk": {
                "model_version": RISK_MODEL_VERSION,
                "medium_from": str(MEDIUM_FROM),
                "high_from": str(HIGH_FROM),
            },
            "config_hash": self._settings.config_hash,
            "rule_set_version": self._jobs.rule_set_version,
        }

    def report_preview(self, job_id: str) -> bytes:
        record: JobRecord = self._jobs.require_completed(job_id)
        with self._lock:
            cached = self._previews.get(job_id)
            if cached is not None:
                self._previews.move_to_end(job_id)
                return cached
        self._jobs.check_report_budget(job_id)  # K-138: the preview builds the full report
        body = render_json(build_preview(build_report(report_input(self._db, record))))
        with self._lock:
            self._previews[job_id] = body
            self._previews.move_to_end(job_id)
            while len(self._previews) > PREVIEW_CACHE:
                self._previews.popitem(last=False)
        return body


def _with_duration(item: dict[str, Any]) -> dict[str, Any]:
    first, last = datetime.fromisoformat(item["first_ts"]), datetime.fromisoformat(item["last_ts"])
    return {**item, "duration_seconds": str(seconds_between(first, last))}
