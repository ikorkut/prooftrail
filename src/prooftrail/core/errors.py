"""Error types of the Core Engine (ARCHITECTURE §8-9; K-101…K-107).

Messages are Turkish and user-facing (K-43); they never contain event data (K-18).
"""

from enum import StrEnum

from prooftrail.domain import JobErrorCode


class ServiceErrorCode(StrEnum):
    """Why a new job was refused; the API answers 503 for both (K-102, K-103)."""

    QUEUE_FULL = "QUEUE_FULL"
    SHUTTING_DOWN = "SHUTTING_DOWN"


class ServiceError(Exception):
    def __init__(self, code: ServiceErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class QueueFullError(ServiceError):
    def __init__(self, limit: int) -> None:
        super().__init__(
            ServiceErrorCode.QUEUE_FULL,
            f"Kuyrukta en fazla {limit} iş bekleyebilir. Biraz sonra yeniden deneyin.",
        )


class ShuttingDownError(ServiceError):
    def __init__(self) -> None:
        super().__init__(
            ServiceErrorCode.SHUTTING_DOWN, "Uygulama kapanıyor; yeni iş kabul edilmiyor."
        )


class JobNotFinishedError(Exception):
    """Results were asked for a queued or running job (409 JOB_NOT_FINISHED, K-40)."""


class JobFailedError(Exception):
    """Results were asked for a failed job (409 JOB_FAILED); carries the job's own code."""

    def __init__(self, job_id: str, error_code: str | None) -> None:
        super().__init__(f"{job_id}: {error_code}")
        self.error_code = error_code


class UnknownCursorError(Exception):
    """``before`` in the job listing is not a job (API: 422 VALIDATION_ERROR)."""


class StartupError(Exception):
    """The application cannot start; nothing was changed (K-106). Exit code 2."""


class AlreadyRunningError(StartupError):
    """Another copy holds the startup lock of this database (K-62). Exit code 3."""

    def __init__(self, lock_path: str) -> None:
        super().__init__(f"Bu veritabanını başka bir ProofTrail kopyası kullanıyor: {lock_path}")


class JobFailure(Exception):
    """Internal to the worker: the job ends as failed with ``code`` (K-107).

    ``detail`` is stored in error_detail; it holds names and class names only (K-82, K-105).
    ``cause`` is the original exception, kept only to log its class and location.
    """

    def __init__(
        self, code: JobErrorCode, detail: str | None, cause: BaseException | None = None
    ) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.cause = cause
