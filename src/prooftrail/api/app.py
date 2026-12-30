"""The FastAPI application: §8 endpoints, error mapping (§9, K-40, K-119), resource gates.

* Precheck runs at most once at a time, and report/findings generation at most once at a time
  (K-119). A waiting request waits on an ``asyncio.Semaphore``: it holds neither the event
  loop nor a threadpool thread. The work itself runs in the threadpool (K-54).
* At most ``MAX_UPLOADS`` uploads stream at the same time; another gets 503 TOO_MANY_UPLOADS
  before its body is read. ``GET /health`` touches none of these.
* No ``/docs`` or ``/redoc``: FastAPI's pages load scripts from a CDN (``fastapi/openapi/
  docs.py``: cdn.jsdelivr.net, fonts.googleapis.com), which the "no external network" rule
  forbids. ``/openapi.json`` stays.
"""

import asyncio
import json
import logging
import re
from typing import Annotated, Any

from fastapi import FastAPI, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect
from starlette.responses import Response

from prooftrail import __version__
from prooftrail.api.errors import JSON_TYPE, ApiCode, ApiError, error_response
from prooftrail.api.guard import Guard
from prooftrail.api.upload import MIB, receive_upload
from prooftrail.api.web import add_web_routes
from prooftrail.core import (
    Application,
    BatchNotices,
    CsvTable,
    ExcludedRow,
    FileRejectedError,
    ItemNotFoundError,
    JobFailedError,
    JobNotFinishedError,
    JobNotFoundError,
    JobView,
    Page,
    ReportFormat,
    ReportTooLargeError,
    ServiceError,
    UnknownCursorError,
    format_utc,
    get_logger,
    log_event,
)

API = "/api/v1"
JOB_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
MAX_UPLOADS = 2  # uploads streaming at once (K-119); with the queue: ≤ (10 + 2) x 10 MB on disk
LIST_DEFAULT, LIST_MAX = 50, 500
PAGE_DEFAULT, PAGE_MAX = 20, 100  # pages of the web interface's reads (K-121)
EVIDENCE_DEFAULT, EVIDENCE_MAX = 50, 200
OFFSET_MAX = 10**9
CSV_TYPE = "text/csv; charset=utf-8"
REPORT_ERRORS = (JobNotFoundError, JobNotFinishedError, JobFailedError, ReportTooLargeError)

_log = get_logger("api")

UPLOAD_SCHEMA: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {"file": {"type": "string", "format": "binary"}},
                }
            }
        },
    }
}


def json_response(data: object, status: int = 200) -> Response:
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return Response(body, status_code=status, media_type=JSON_TYPE)


def job_json(view: JobView) -> dict[str, Any]:
    record, batch = view.record, view.batch
    counters = None
    if batch is not None:
        c = batch.counters
        counters = {
            "data_rows": c.total,
            "valid_unique_events": c.new_events + c.reused_events,
            "new_events": c.new_events,
            "reused_events": c.reused_events,
            "duplicate_rows": c.duplicate_rows,
            "invalid_rows": c.invalid_rows,
            "conflict_rows": c.conflict_rows,
            "variant_events": batch.notices.id_reuse_count,  # K-123, not part of data_rows
        }
    return {
        "job_id": record.job_id,
        "status": str(record.status),
        "created_at": format_utc(record.created_at),
        "started_at": format_utc(record.started_at) if record.started_at else None,
        "finished_at": format_utc(record.finished_at) if record.finished_at else None,
        "error": None
        if record.error_code is None
        else {"code": record.error_code, "detail": record.error_detail},
        "source_file": None
        if batch is None
        else {
            "filename": batch.filename,
            "format": str(batch.file_format),
            "size_bytes": batch.size_bytes,
        },
        "counters": counters,
        "notices": None if batch is None else notices_json(batch.notices),
    }


def notices_json(n: BatchNotices) -> dict[str, Any]:
    """K-123: counts and the first ids; the full lists are in the report's verification."""
    return {
        "id_reuses": {"count": n.id_reuse_count, "first": list(n.id_reuse_first)},
        "conflicts": {
            "count": n.conflict_id_count,
            "first": [{"event_id": e, "lines": list(lines)} for e, lines in n.conflict_first],
        },
        "critical": {
            "count": n.critical_count,
            "first": [excluded_json(r) for r in n.critical_first],
        },
        # K-137: stored values; the interface shows them in visible form
        "invisible": [
            {"field": w.field, "count": w.count, "first": list(w.first)} for w in n.invisible
        ],
    }


def excluded_json(row: ExcludedRow) -> dict[str, Any]:
    return {
        "line": row.line,
        "event_id": row.event_id,
        "code": str(row.code),
        "severity": row.severity,
        "actor": row.actor,
        "asset_id": row.asset_id,
    }


def job_error(exc: Exception, path_id: str) -> ApiError:
    # Only a well-formed job id is echoed in the body; other path text is not reflected.
    job_id = path_id if JOB_ID.fullmatch(path_id) else None
    if isinstance(exc, JobNotFoundError):
        return ApiError(404, ApiCode.JOB_NOT_FOUND, "Bu kimlikte bir analiz yok.", job_id)
    if isinstance(exc, JobNotFinishedError):
        return ApiError(409, ApiCode.JOB_NOT_FINISHED, "Analiz henüz bitmedi.", job_id)
    if isinstance(exc, JobFailedError):
        code = exc.error_code or "UNKNOWN"
        return ApiError(409, ApiCode.JOB_FAILED, f"Analiz başarısız oldu ({code}).", job_id)
    if isinstance(exc, ReportTooLargeError):  # K-138: only numbers in the message
        return ApiError(409, ApiCode.REPORT_TOO_LARGE, exc.message, job_id)
    raise exc


def page_json(key: str, page: Page, offset: int) -> dict[str, Any]:
    end = offset + len(page.items)
    return {
        key: list(page.items),
        "total": page.total,
        "next_offset": end if end < page.total else None,
    }


def item_error(exc: Exception, path_id: str) -> ApiError:
    if isinstance(exc, ItemNotFoundError):
        job_id = path_id if JOB_ID.fullmatch(path_id) else None
        return ApiError(404, ApiCode.NOT_FOUND, "Bu analizde bu numara yok.", job_id)
    return job_error(exc, path_id)


def single(request: Request, name: str) -> str | None:
    values = request.query_params.getlist(name)
    if len(values) > 1:
        raise ApiError(
            400,
            ApiCode.INVALID_TABLE if name == "table" else ApiCode.INVALID_FORMAT,
            f"{name} parametresi bir kez verilmeli.",
        )
    return values[0] if values else None


def report_choice(request: Request) -> tuple[ReportFormat, CsvTable]:
    fmt_text = single(request, "format")
    table_text = single(request, "table")
    try:
        fmt = ReportFormat(fmt_text or "json")
    except ValueError:
        raise ApiError(400, ApiCode.INVALID_FORMAT, "format json ya da csv olmalı.") from None
    if table_text is None:
        return fmt, CsvTable.FINDINGS
    tables = ", ".join(t.value for t in CsvTable)
    if fmt is not ReportFormat.CSV:
        raise ApiError(400, ApiCode.INVALID_TABLE, "table yalnızca format=csv ile verilir.")
    try:
        return fmt, CsvTable(table_text)
    except ValueError:
        raise ApiError(
            400, ApiCode.INVALID_TABLE, f"table şunlardan biri olmalı: {tables}."
        ) from None


def create_app(application: Application) -> FastAPI:
    service = application.service
    max_bytes = application.settings.server.max_upload_mb * MIB
    precheck_gate = asyncio.Semaphore(1)
    report_gate = asyncio.Semaphore(1)
    uploads = 0

    app = FastAPI(
        title="ProofTrail",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url="/openapi.json",
    )
    app.add_middleware(Guard)

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError) -> Response:
        return error_response(exc.status, exc.code, exc.message, exc.job_id)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> Response:
        fields = sorted({".".join(str(p) for p in e.get("loc", ())) for e in exc.errors()})
        message = "İstek geçersiz: " + ", ".join(fields) if fields else "İstek geçersiz."
        return error_response(422, ApiCode.VALIDATION_ERROR, message)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        if exc.status_code == 404:
            return error_response(404, ApiCode.NOT_FOUND, "Böyle bir adres yok.")
        if exc.status_code == 405:
            return error_response(
                405, ApiCode.METHOD_NOT_ALLOWED, "Bu adres bu yöntemi desteklemez."
            )
        return error_response(exc.status_code, ApiCode.VALIDATION_ERROR, "İstek geçersiz.")

    @app.get(f"{API}/health")
    async def health() -> Response:
        return json_response({"status": "ok"})

    @app.post(f"{API}/analyses", status_code=202, openapi_extra=UPLOAD_SCHEMA)
    async def create_analysis(request: Request) -> Response:
        nonlocal uploads
        try:
            service.check_accepting()
        except ServiceError as exc:
            raise ApiError(503, exc.code, exc.message) from None
        if uploads >= MAX_UPLOADS:
            raise ApiError(
                503,
                ApiCode.TOO_MANY_UPLOADS,
                f"Aynı anda en fazla {MAX_UPLOADS} dosya yüklenebilir. "
                "Biraz sonra yeniden deneyin.",
            )
        uploads += 1
        try:
            received = await receive_upload(request, service.new_upload_path, max_bytes)
        except ClientDisconnect:
            # The partial file is already deleted; nobody is left to read an answer.
            log_event(_log, logging.INFO, "upload_disconnected")
            raise ApiError(
                400, ApiCode.VALIDATION_ERROR, "Bağlantı yükleme sırasında koptu."
            ) from None
        finally:
            uploads -= 1
        handed_over = False
        try:
            async with precheck_gate:
                handed_over = True  # create_job deletes the upload on every refusal
                job_id = await run_in_threadpool(
                    service.create_job, received.path, received.filename, received.file_format
                )
        except FileRejectedError as exc:
            raise ApiError(400, exc.code, exc.message) from None
        except ServiceError as exc:
            raise ApiError(503, exc.code, exc.message) from None
        finally:
            if not handed_over:
                received.path.unlink(missing_ok=True)
        return json_response({"job_id": job_id, "status": "queued"}, 202)

    @app.get(f"{API}/analyses")
    def list_analyses(
        limit: Annotated[int, Query(ge=1, le=LIST_MAX)] = LIST_DEFAULT,
        before: Annotated[str | None, Query(max_length=64)] = None,
    ) -> Response:
        try:
            views, next_before = service.list_page(limit, before)
        except UnknownCursorError:
            raise ApiError(422, ApiCode.VALIDATION_ERROR, "before bilinen bir iş değil.") from None
        return json_response({"jobs": [job_json(v) for v in views], "next_before": next_before})

    @app.get(f"{API}/analyses/{{job_id}}")
    def get_analysis(job_id: str) -> Response:
        try:
            return json_response(job_json(service.job_view(job_id)))
        except JobNotFoundError as exc:
            raise job_error(exc, job_id) from None

    @app.get(f"{API}/analyses/{{job_id}}/findings")
    async def get_findings(job_id: str) -> Response:
        async with report_gate:
            try:
                body = await run_in_threadpool(service.findings, job_id)
            except REPORT_ERRORS as exc:
                raise job_error(exc, job_id) from None
        return Response(body, media_type=JSON_TYPE)

    @app.get(f"{API}/analyses/{{job_id}}/report")
    async def get_report(request: Request, job_id: str) -> Response:
        fmt, table = report_choice(request)
        async with report_gate:
            try:
                body = await run_in_threadpool(service.report, job_id, fmt, table)
            except REPORT_ERRORS as exc:
                raise job_error(exc, job_id) from None
        if fmt is ReportFormat.JSON:
            return Response(body, media_type=JSON_TYPE)
        # The download name comes from the job id, never from the client's file name.
        disposition = f'attachment; filename="prooftrail-{job_id}-{table}.csv"'
        return Response(body, media_type=CSV_TYPE, headers={"Content-Disposition": disposition})

    # --- reads for the web interface (K-121) ---------------------------------------------------

    browse = service.browse
    Limit = Annotated[int, Query(ge=1, le=PAGE_MAX)]
    Offset = Annotated[int, Query(ge=0, le=OFFSET_MAX)]
    JOB_ERRORS = (*REPORT_ERRORS, ItemNotFoundError)

    @app.get(f"{API}/incidents")
    def list_incidents(
        limit: Limit = PAGE_DEFAULT,
        offset: Offset = 0,
        latest_only: bool = True,
        job_id: Annotated[str | None, Query(max_length=64)] = None,
    ) -> Response:
        try:
            page = browse.incidents(limit, offset, latest_only, job_id)
        except JOB_ERRORS as exc:
            raise item_error(exc, job_id or "") from None
        return json_response(page_json("incidents", page, offset))

    @app.get(f"{API}/analyses/{{job_id}}/incidents/{{incident_no}}")
    def get_incident(job_id: str, incident_no: Annotated[int, Path(ge=1)]) -> Response:
        try:
            return json_response(browse.incident(job_id, incident_no))
        except JOB_ERRORS as exc:
            raise item_error(exc, job_id) from None

    @app.get(f"{API}/analyses/{{job_id}}/finding-list")
    def list_findings(job_id: str, limit: Limit = PAGE_DEFAULT, offset: Offset = 0) -> Response:
        try:
            page = browse.findings(job_id, limit, offset)
        except JOB_ERRORS as exc:
            raise item_error(exc, job_id) from None
        return json_response({"job_id": job_id, **page_json("findings", page, offset)})

    @app.get(f"{API}/analyses/{{job_id}}/findings/{{finding_no}}")
    def get_finding(
        job_id: str,
        finding_no: Annotated[int, Path(ge=1)],
        evidence_limit: Annotated[int, Query(ge=1, le=EVIDENCE_MAX)] = EVIDENCE_DEFAULT,
        evidence_offset: Offset = 0,
    ) -> Response:
        try:
            detail = browse.finding(job_id, finding_no, evidence_limit, evidence_offset)
        except JOB_ERRORS as exc:
            raise item_error(exc, job_id) from None
        evidence = detail["evidence"]
        end = evidence_offset + len(evidence["items"])
        evidence["next_offset"] = end if end < evidence["total"] else None
        return json_response(detail)

    @app.get(f"{API}/analyses/{{job_id}}/issues")
    def list_issues(job_id: str, limit: Limit = PAGE_DEFAULT, offset: Offset = 0) -> Response:
        try:
            page = browse.issues(job_id, limit, offset)
        except JOB_ERRORS as exc:
            raise item_error(exc, job_id) from None
        return json_response({"job_id": job_id, **page_json("issues", page, offset)})

    @app.get(f"{API}/analyses/{{job_id}}/report-preview")
    async def get_report_preview(job_id: str) -> Response:
        async with report_gate:  # builds the full report once; the same limit as /report
            try:
                body = await run_in_threadpool(browse.report_preview, job_id)
            except JOB_ERRORS as exc:
                raise item_error(exc, job_id) from None
        return Response(body, media_type=JSON_TYPE)

    @app.get(f"{API}/settings")
    def get_settings() -> Response:
        return json_response(browse.settings())

    add_web_routes(app)  # the local web interface (K-122)
    log_event(_log, logging.INFO, "api_ready")
    return app
