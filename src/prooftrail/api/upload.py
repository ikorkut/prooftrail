"""Streaming multipart upload into the application's own temp folder (K-16, K-37, K-53, K-119).

FastAPI's ``UploadFile`` is not used: FastAPI calls ``request.form()`` before the endpoint runs
(``fastapi/routing.py``) and Starlette spools every file part into a
``SpooledTemporaryFile(max_size=1 MB)`` without ``dir`` and without a total limit
(``starlette/formparsers.py``), so a large file would reach the system ``/tmp`` unchecked.

Here the body is read with ``request.stream()`` and fed to python-multipart's streaming
``MultipartParser``; the one ``file`` part is written straight to ``data/tmp/upload-*.tmp``.

* The limit is on the file content, counted as bytes actually read: ``max_upload_mb`` MiB is
  accepted, one byte more is refused (413 FILE_TOO_LARGE). Content-Length is only used to
  refuse early; a missing or false one changes nothing.
* Everything else in the body (part headers, boundaries) may take at most 64 KiB.
* Exactly one part, named ``file``, with a file name. Anything else: 422 VALIDATION_ERROR.
* Not ``multipart/form-data``: 415 UNSUPPORTED_MEDIA_TYPE; broken multipart: 422.
* On every refusal, error or disconnect the partial file is deleted.
"""

import contextlib
import os
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from python_multipart.exceptions import FormParserError
from python_multipart.multipart import MultipartParser, parse_options_header
from starlette.requests import Request

from prooftrail.api.errors import ApiCode, ApiError
from prooftrail.core import FileFormat

MIB = 1024 * 1024
OVERHEAD_LIMIT = 64 * 1024  # the body apart from the file content
MAX_FILENAME = 255  # characters shown and stored; the name is never used as a path
MAX_EXTENSION = 16
SUFFIXES = {".csv": FileFormat.CSV, ".json": FileFormat.JSON}
_DROPPED = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})  # control, format, separators


@dataclass(frozen=True, slots=True)
class Received:
    path: Path
    filename: str
    file_format: FileFormat


def display_name(raw: bytes) -> str:
    """The client's file name, for display only: last path segment, no control or format
    characters (no line breaks or bidi overrides in a report or log), at most 255 characters
    with the extension kept."""
    text = raw.decode("utf-8", errors="replace").replace("\\", "/").rsplit("/", 1)[-1]
    text = "".join(ch for ch in text if unicodedata.category(ch) not in _DROPPED).strip()
    if len(text) > MAX_FILENAME:
        stem, dot, extension = text.rpartition(".")
        keep = dot + extension if stem and len(extension) < MAX_EXTENSION else ""
        text = text[: MAX_FILENAME - len(keep)] + keep
    return text


def format_of(filename: str) -> FileFormat | None:
    return SUFFIXES.get(os.path.splitext(filename)[1].lower())


def too_large(max_bytes: int) -> ApiError:
    limit = max_bytes // MIB
    return ApiError(413, ApiCode.FILE_TOO_LARGE, f"Dosya {limit} MB sınırını aşıyor.")


def invalid(message: str) -> ApiError:
    return ApiError(422, ApiCode.VALIDATION_ERROR, message)


def check_request(request: Request, max_bytes: int) -> bytes:
    """Before any byte of the body is read: media type and the declared length.

    Returns the multipart boundary.
    """
    media, options = parse_options_header(request.headers.get("content-type", ""))
    if media != b"multipart/form-data":
        raise ApiError(
            415,
            ApiCode.UNSUPPORTED_MEDIA_TYPE,
            "İstek multipart/form-data olmalı (dosya alanı: file).",
        )
    boundary = options.get(b"boundary")
    if not boundary:
        raise invalid("multipart gövdesinde sınır (boundary) yok.")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > max_bytes + OVERHEAD_LIMIT:
        raise too_large(max_bytes)
    return boundary


class _Receiver:
    """Parser callbacks; any ApiError raised here stops the parser and the upload."""

    def __init__(self, new_path: Callable[[], Path], max_bytes: int) -> None:
        self.new_path = new_path
        self.max_bytes = max_bytes
        self.parts = 0
        self.header_field = bytearray()
        self.header_value = bytearray()
        self.disposition: bytes | None = None
        self.path: Path | None = None
        self.fd: int | None = None
        self.filename = ""
        self.file_format: FileFormat | None = None
        self.file_bytes = 0
        self.ended = False

    def callbacks(self) -> dict[str, Callable[..., None]]:
        return {
            "on_part_begin": self.part_begin,
            "on_header_field": lambda d, s, e: self.header_field.extend(d[s:e]),
            "on_header_value": lambda d, s, e: self.header_value.extend(d[s:e]),
            "on_header_end": self.header_end,
            "on_headers_finished": self.headers_finished,
            "on_part_data": self.part_data,
            "on_part_end": self.part_end,
            "on_end": self.end,
        }

    def part_begin(self) -> None:
        self.parts += 1
        if self.parts > 1:
            raise invalid("Gövdede yalnızca bir alan olmalı: file.")
        self.disposition = None

    def header_end(self) -> None:
        if bytes(self.header_field).lower() == b"content-disposition":
            self.disposition = bytes(self.header_value)
        self.header_field.clear()
        self.header_value.clear()

    def headers_finished(self) -> None:
        kind, options = parse_options_header(self.disposition)
        if kind != b"form-data" or options.get(b"name") != b"file":
            raise invalid("Beklenmeyen alan; yalnızca file alanı gönderilmeli.")
        if b"filename" not in options:
            raise invalid("file alanı bir dosya olmalı (dosya adı yok).")
        self.filename = display_name(options[b"filename"])
        self.file_format = format_of(self.filename)
        if self.file_format is None:
            raise ApiError(
                415,
                ApiCode.UNSUPPORTED_FORMAT,
                "Yalnızca .csv ve .json uzantılı dosyalar kabul edilir.",
            )
        self.path = self.new_path()
        self.fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)

    def part_data(self, data: bytes, start: int, end: int) -> None:
        assert self.fd is not None
        self.file_bytes += end - start
        if self.file_bytes > self.max_bytes:
            raise too_large(self.max_bytes)
        view = memoryview(data)[start:end]
        while view:
            view = view[os.write(self.fd, view) :]

    def part_end(self) -> None:
        self.close()

    def end(self) -> None:
        self.ended = True

    def close(self) -> None:
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def discard(self) -> None:
        self.close()
        if self.path is not None:
            with contextlib.suppress(FileNotFoundError):
                self.path.unlink()
            self.path = None


async def receive_upload(
    request: Request, new_path: Callable[[], Path], max_bytes: int
) -> Received:
    """Stream the body into one temp file. On any exception the file is gone."""
    boundary = check_request(request, max_bytes)
    receiver = _Receiver(new_path, max_bytes)
    try:
        parser = MultipartParser(boundary, receiver.callbacks())  # type: ignore[arg-type]
        total = 0
        async for chunk in request.stream():
            total += len(chunk)
            try:
                parser.write(chunk)
            except FormParserError:
                raise invalid("multipart gövdesi bozuk.") from None
            if total - receiver.file_bytes > OVERHEAD_LIMIT:
                raise too_large(max_bytes)
        if not receiver.ended:
            raise invalid("multipart gövdesi eksik ya da bozuk.")
        if receiver.path is None or receiver.file_format is None:
            raise invalid("file alanı eksik.")
        receiver.close()
        return Received(receiver.path, receiver.filename, receiver.file_format)
    except BaseException:
        receiver.discard()
        raise
