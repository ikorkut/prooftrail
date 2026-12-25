"""Whole-file rejection (K-26). Messages never contain raw file content (K-18, K-42)."""

from prooftrail.domain import FileErrorCode


class FileRejectedError(Exception):
    """The file cannot be processed at all; no job is created (HTTP 400)."""

    def __init__(self, code: FileErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
