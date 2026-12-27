"""The local web interface, served from the same origin as the API (K-121, K-122).

* Every page address answers the same HTML shell (``web/app.html``); the JavaScript module
  chooses the page from the address. Plain HTML, CSS and JavaScript modules; no build step.
* Static files are read once at start from the package (``prooftrail/web``) into memory and
  served only by exact name: a request path is never joined to a file path, so ``..`` or an
  encoded separator cannot reach another file. Only known extensions are served.
* Caching (proje sahibinin kararı): HTML and the API stay ``no-store`` (the Guard's default).
  CSS and JavaScript are ``no-cache`` with a strong ETag (sha-256), so a changed file is used at
  once and an unchanged one is answered 304. Fonts are cached for a year (``immutable``), so a
  page change never shows a fallback font.
* The Content-Security-Policy and the other security headers are added by the Guard to every
  response (see ``guard.py``).
"""

import hashlib
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable

from fastapi import FastAPI, Request
from starlette.responses import Response

from prooftrail.api.errors import ApiCode, error_response

PAGES = (
    "/",
    "/yeni-analiz",
    "/analizler",
    "/olay-gruplari",
    "/olay-grubu",
    "/bulgular",
    "/raporlar",
    "/ayarlar",
)
SHELL = "app.html"
STATIC_PREFIX = "/static/"
TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".csv": "text/csv; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".svg": "image/svg+xml",
}
REVALIDATE = "no-cache"
LONG_CACHE = "public, max-age=31536000, immutable"
HTML_TYPE = "text/html; charset=utf-8"


@dataclass(frozen=True, slots=True)
class Asset:
    body: bytes
    media_type: str
    etag: str
    cache_control: str


def web_root() -> Traversable:
    return files("prooftrail").joinpath("web")


def load_assets(root: Traversable) -> tuple[bytes, dict[str, Asset]]:
    """The shell and every static file under ``root`` (except the shell), by served path."""
    shell = root.joinpath(SHELL).read_bytes()
    assets: dict[str, Asset] = {}

    def walk(folder: Traversable, prefix: str) -> None:
        for entry in sorted(folder.iterdir(), key=lambda e: e.name):
            name = prefix + entry.name
            if entry.is_dir():
                walk(entry, name + "/")
                continue
            suffix = "." + entry.name.rsplit(".", 1)[-1] if "." in entry.name else ""
            if name == SHELL or suffix not in TYPES:
                continue
            body = entry.read_bytes()
            assets[name] = Asset(
                body,
                TYPES[suffix],
                '"' + hashlib.sha256(body).hexdigest() + '"',
                LONG_CACHE if suffix == ".woff2" else REVALIDATE,
            )

    walk(root, "")
    return shell, assets


def add_web_routes(app: FastAPI, root: Traversable | None = None) -> None:
    shell, assets = load_assets(root or web_root())

    async def page() -> Response:
        return Response(shell, media_type=HTML_TYPE)

    for path in PAGES:
        app.add_api_route(path, page, methods=["GET"], include_in_schema=False)

    @app.get(STATIC_PREFIX + "{name:path}", include_in_schema=False)
    async def static(request: Request, name: str) -> Response:
        asset = assets.get(name)
        if asset is None:
            return error_response(404, ApiCode.NOT_FOUND, "Böyle bir adres yok.")
        headers = {"ETag": asset.etag, "Cache-Control": asset.cache_control}
        if asset.etag in _etags(request.headers.get("if-none-match", "")):
            return Response(status_code=304, headers=headers)
        return Response(asset.body, media_type=asset.media_type, headers=headers)


def _etags(header: str) -> set[str]:
    return {part.strip().removeprefix("W/") for part in header.split(",") if part.strip()}
