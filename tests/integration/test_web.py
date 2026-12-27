"""The web interface's server side (K-122): pages, static files, CSP and cache headers.

The browser-side proof (CSP really enforced, untrusted text never code) is
``scripts/ui_check.py`` with headless Chromium; it is not part of pytest or CI.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from prooftrail.api.guard import CSP
from prooftrail.api.web import LONG_CACHE, PAGES, load_assets, web_root
from tests.integration.api_support import API, Api, error_of, start_api

EXPECTED_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
    "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'none'"
)


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    application, client = start_api(tmp_path)
    try:
        yield client
    finally:
        application.shutdown()


def test_csp_is_the_documented_policy() -> None:
    assert CSP == EXPECTED_CSP


@pytest.mark.parametrize("path", PAGES)
def test_every_page_is_the_shell_with_csp_and_no_store(api: Api, path: str) -> None:
    response = api.client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.headers["content-security-policy"] == EXPECTED_CSP
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.content == web_root().joinpath("app.html").read_bytes()


def test_api_and_errors_carry_the_same_headers(api: Api) -> None:
    for response in (
        api.client.get(f"{API}/health"),
        api.client.get(f"{API}/settings"),
        api.client.get("/does-not-exist"),
        api.client.get("/", headers={"Host": "evil.example"}),  # refused by the Guard itself
    ):
        assert response.headers["content-security-policy"] == EXPECTED_CSP
        assert response.headers.get_list("cache-control") == ["no-store"]


def test_css_and_js_revalidate_with_etag(api: Api) -> None:
    for path in ("/static/css/app.css", "/static/js/main.js", "/static/js/pages/olay-grubu.js"):
        response = api.client.get(path)
        assert response.status_code == 200, path
        assert response.headers.get_list("cache-control") == ["no-cache"]
        etag = response.headers["etag"]
        assert etag.startswith('"') and len(etag) == 66
        again = api.client.get(path, headers={"If-None-Match": etag})
        assert again.status_code == 304 and again.content == b""
        assert again.headers["etag"] == etag
        weak = api.client.get(path, headers={"If-None-Match": f'"x", W/{etag}'})
        assert weak.status_code == 304
        changed = api.client.get(path, headers={"If-None-Match": '"other"'})
        assert changed.status_code == 200
    css = api.client.get("/static/css/app.css")
    assert css.headers["content-type"] == "text/css; charset=utf-8"
    assert api.client.get("/static/js/main.js").headers["content-type"] == (
        "text/javascript; charset=utf-8"
    )


def test_fonts_are_cached_for_long(api: Api) -> None:
    response = api.client.get("/static/fonts/InstrumentSans-Regular.woff2")
    assert response.status_code == 200
    assert response.headers["content-type"] == "font/woff2"
    assert response.headers.get_list("cache-control") == [LONG_CACHE]
    assert response.content[:4] == b"wOF2"


@pytest.mark.parametrize(
    "path",
    [
        "/static/app.html",  # the shell is served only at page addresses
        "/static/../api/app.py",
        "/static/%2e%2e/api/app.py",
        "/static/..%2fapi%2fapp.py",
        "/static/js/../../api/app.py",
        "/static//etc/passwd",
        "/static/js/MAIN.JS",
        "/static/",
    ],
)
def test_static_serves_only_known_files(api: Api, path: str) -> None:
    assert error_of(api.client.get(path)) == (404, "NOT_FOUND")


def test_unknown_page_stays_a_json_404(api: Api) -> None:
    assert error_of(api.client.get("/olay-grubu/1")) == (404, "NOT_FOUND")


def test_every_packaged_file_is_served(api: Api) -> None:
    _, assets = load_assets(web_root())
    assert assets
    for name in assets:
        assert api.client.get(f"/static/{name}").status_code == 200, name


def test_package_data_patterns_cover_the_web_folder() -> None:
    """pyproject's package-data must list every file the interface needs (wheel, Docker)."""
    import fnmatch
    import tomllib

    root = Path(str(web_root()))
    project = tomllib.loads((Path(__file__).parents[2] / "pyproject.toml").read_text("utf-8"))
    patterns = project["tool"]["setuptools"]["package-data"]["prooftrail"]
    files = [p.relative_to(root.parent).as_posix() for p in root.rglob("*") if p.is_file()]
    files = [f for f in files if "__pycache__" not in f]
    missing = [f for f in files if not any(fnmatch.fnmatchcase(f, p) for p in patterns)]
    assert not missing, missing


def test_sample_file_is_the_guide_fixture(api: Api) -> None:
    """ "Örnek dosyayla dene" uploads exactly the guide's 7 rows (TASARIM §4.8)."""
    fixture = Path(__file__).parents[1] / "fixtures" / "inputs" / "guide_7rows.csv"
    response = api.client.get("/static/ornek/guide_7rows.csv")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.content == fixture.read_bytes()


def test_logo_is_a_plain_svg_without_a_spoken_name_in_the_menu(api: Api) -> None:
    response = api.client.get("/static/logo.svg")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/svg+xml"
    text = response.text
    assert "<script" not in text and "href" not in text and " on" not in text
    assert "<path" in text and "#E9BE6B" in text
    shell = api.client.get("/static/js/shell.js").text
    assert 'src: "/static/logo.svg", alt: ""' in shell


def test_favicon_is_a_plain_svg(api: Api) -> None:
    response = api.client.get("/static/favicon.svg")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/svg+xml"
    text = response.text
    assert "<script" not in text and "href" not in text and " on" not in text
    assert '<link rel="icon" href="/static/favicon.svg"' in api.client.get("/").text
