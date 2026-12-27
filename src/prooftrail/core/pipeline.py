"""The analysis pipeline: §4 steps 5-12 for one running job (K-01, K-36, K-51, K-95, K-107).

Every failure leaves as a ``JobFailure`` with its job error code; the worker writes it. Between
steps the pipeline checks the stop flag: on a graceful shutdown the running job ends as
INTERRUPTED at the next step boundary; a step itself is never cut short (K-101).
"""

import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from prooftrail.analysis import PluginError, run_analysis
from prooftrail.config import Settings
from prooftrail.core.errors import JobFailure
from prooftrail.correlation import correlate
from prooftrail.domain import FileFormat, ImportRecord, JobErrorCode
from prooftrail.ingest import IngestResult, classify, parse_file
from prooftrail.persistence import DATABASE_ERRORS, Database
from prooftrail.plugins.base import AnalysisPlugin
from prooftrail.risk import assess


@dataclass(frozen=True, slots=True)
class Upload:
    path: Path  # in the application's temp folder (K-53)
    filename: str  # the client's file name, stored in ImportBatch; never logged
    file_format: FileFormat


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        plugins: Sequence[AnalysisPlugin],
        db: Database,
        stop: threading.Event,
    ) -> None:
        self._settings = settings
        self._plugins = tuple(plugins)
        self._db = db
        self._stop = stop

    def run(self, job_id: str, upload: Upload) -> None:
        """Steps 5-12; ``completed`` is written inside transaction 2 (K-95)."""
        analysis = self._settings.analysis
        parsed = self._step(lambda: parse_file(upload.path, upload.file_format))
        stored = self._step(lambda: self._db.stored_hashes(parsed.event_ids))
        result = self._step(lambda: classify(parsed, stored))
        self._step(lambda: self._db.save_import(job_id, _import_record(upload, result)))
        events = result.events
        findings = self._step(lambda: run_analysis(events, self._plugins, analysis))
        correlation = self._step(
            lambda: correlate(events, findings, analysis.correlation_window_seconds)
        )
        risk = self._step(lambda: assess(events, correlation))
        # No stop check after this point: transaction 2 either completes the job or not at all.
        self._step(lambda: self._db.save_results(job_id, correlation, risk), check_stop=False)

    def _step[T](self, action: Callable[[], T], check_stop: bool = True) -> T:
        if check_stop and self._stop.is_set():
            raise JobFailure(JobErrorCode.INTERRUPTED, None)
        try:
            return action()
        except PluginError as exc:
            # name, version and exception class only (K-82); built by the Analysis Engine.
            raise JobFailure(JobErrorCode.PLUGIN_ERROR, str(exc), exc) from None
        except DATABASE_ERRORS as exc:
            raise JobFailure(JobErrorCode.DATABASE_ERROR, type(exc).__name__, exc) from None
        except Exception as exc:  # not BaseException: Ctrl+C and SystemExit pass through
            raise JobFailure(JobErrorCode.INTERNAL_ERROR, type(exc).__name__, exc) from None


def _import_record(upload: Upload, result: IngestResult) -> ImportRecord:
    """The domain record persistence stores in transaction 1 (K-96)."""
    return ImportRecord(
        filename=upload.filename,
        file_format=upload.file_format,
        size_bytes=upload.path.stat().st_size,
        counters=result.counters,
        row_issues=result.row_issues,
        warnings=result.warnings,
        converted_timestamp_count=result.converted_timestamp_count,
        dataset_hash=result.dataset_hash,
        new_events=result.new_events,
        content_hashes=result.content_hashes,
        event_ids=tuple(e.event_id for e in result.events),
        id_reuses=result.id_reuses,
        excluded_rows=result.excluded_rows,
    )
