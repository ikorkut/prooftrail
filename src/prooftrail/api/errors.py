"""The fixed error body of every API error (K-40, K-119).

``{"error": {"code", "message", "job_id"}}``. Messages are Turkish and never contain a path, a
stack trace, an exception message or event data (K-18); a failed job's detail is only the
plugin name and exception class (K-82).
"""

import json
from enum import StrEnum

from starlette.responses import Response

JSON_TYPE = "application/json"


class ApiCode(StrEnum):
    """Codes the API layer adds to §9 (K-119); file and service codes come from core."""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNSUPPORTED_MEDIA_TYPE = "UNSUPPORTED_MEDIA_TYPE"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    UNSUPPORTED_FORMAT = "UNSUPPORTED_FORMAT"
    TOO_MANY_UPLOADS = "TOO_MANY_UPLOADS"
    INVALID_FORMAT = "INVALID_FORMAT"
    INVALID_TABLE = "INVALID_TABLE"
    JOB_NOT_FOUND = "JOB_NOT_FOUND"
    JOB_NOT_FINISHED = "JOB_NOT_FINISHED"
    JOB_FAILED = "JOB_FAILED"
    REPORT_TOO_LARGE = "REPORT_TOO_LARGE"  # K-138
    INVALID_HOST = "INVALID_HOST"
    FORBIDDEN_ORIGIN = "FORBIDDEN_ORIGIN"
    NOT_FOUND = "NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, job_id: str | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.job_id = job_id


def error_body(code: str, message: str, job_id: str | None = None) -> bytes:
    error = {"code": code, "message": message, "job_id": job_id}
    return json.dumps({"error": error}, ensure_ascii=False).encode("utf-8")


def error_response(status: int, code: str, message: str, job_id: str | None = None) -> Response:
    return Response(error_body(code, message, job_id), status_code=status, media_type=JSON_TYPE)


INTERNAL_MESSAGE = "Beklenmeyen bir hata oluştu."
