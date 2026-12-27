"""Static checks of the web interface's files (K-122, TASARIM §6, §7).

* No HTML-parsing sinks (``innerHTML`` and the like), no ``eval``, no inline event handlers,
  no inline styles or scripts: untrusted text is written only with ``textContent``.
* Nothing is loaded from another address: no ``http://`` or ``https://`` in HTML, CSS or JS.
* Every user-facing text is in the dictionary (``sozluk.js``): other modules hold no Turkish
  letters in string literals.
* Fonts are present as woff2 with their licenses and source note.
"""

import re
from pathlib import Path

import pytest

from prooftrail.api.web import web_root

ROOT = Path(str(web_root()))
CODE = sorted(p for p in ROOT.rglob("*") if p.suffix in {".html", ".css", ".js"})
SCRIPTS = [p for p in CODE if p.suffix == ".js"]
DICTIONARY = ROOT / "js" / "sozluk.js"

FORBIDDEN_JS = [
    r"\.innerHTML\b",
    r"\.outerHTML\b",
    r"insertAdjacentHTML",
    r"document\.write",
    r"\beval\s*\(",
    r"new\s+Function\b",
    r"\bsetTimeout\s*\(\s*['\"`]",
    r"\bsetInterval\s*\(\s*['\"`]",
    r"createContextualFragment",
    r"DOMParser",
    r"\.srcdoc\b",
    r"setAttribute\(\s*['\"](on\w+|style)['\"]",
    r"\.style\.cssText",
    r"javascript:",
    r"\bimport\s*\(",  # no dynamic import: every module is listed statically
]


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def test_files_exist() -> None:
    names = {rel(p) for p in CODE}
    assert {"app.html", "css/app.css", "js/main.js", "js/dom.js", "js/sozluk.js"} <= names


@pytest.mark.parametrize("path", SCRIPTS, ids=rel)
def test_no_html_sinks_or_eval(path: Path) -> None:
    text = path.read_text("utf-8")
    found = [pattern for pattern in FORBIDDEN_JS if re.search(pattern, text)]
    assert not found, found


@pytest.mark.parametrize("path", SCRIPTS, ids=rel)
def test_nodes_are_added_only_through_the_dom_helper(path: Path) -> None:
    """The browser's own append()/prepend()/before()/after() turn null into the text "null"
    (found in real Chrome: "null" under the heading when there was no notice). Only dom.js
    calls them, inside append(), which skips null, undefined and false. api.js appends to a
    FormData, not to the page."""
    if rel(path) == "js/dom.js":
        return
    text = path.read_text("utf-8")
    if rel(path) == "js/api.js":
        text = text.replace('form.append("file", file, name)', "")
    found = re.findall(r"\.(append|prepend|before|after|replaceWith|replaceChildren)\(", text)
    assert not found, found


@pytest.mark.parametrize("path", CODE, ids=rel)
def test_no_external_address(path: Path) -> None:
    assert not re.search(r"https?://", path.read_text("utf-8"), re.IGNORECASE)


def test_shell_has_no_inline_script_style_or_handler() -> None:
    html = (ROOT / "app.html").read_text("utf-8")
    assert not re.search(r"\sstyle\s*=", html, re.IGNORECASE)
    assert not re.search(r"\son\w+\s*=", html, re.IGNORECASE)
    assert not re.search(r"<style", html, re.IGNORECASE)
    scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", html, re.IGNORECASE | re.DOTALL)
    assert scripts, "the shell loads its module"
    for attributes, body in scripts:
        assert body.strip() == "", "inline script"
        assert re.search(r'src="/static/', attributes)
    for href in re.findall(r'(?:href|src)="([^"]+)"', html):
        assert href.startswith("/static/"), href


def test_dom_helper_refuses_handlers_and_style() -> None:
    dom = (ROOT / "js" / "dom.js").read_text("utf-8")
    allowed = re.search(r"ALLOWED_ATTRIBUTES = new Set\(\[(.*?)\]\)", dom, re.DOTALL)
    assert allowed is not None
    names = re.findall(r'"([^"]+)"', allowed.group(1))
    assert names and not [n for n in names if n.startswith("on") or n in {"style", "srcdoc"}]


TURKISH = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
STRING = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`")
COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)


@pytest.mark.parametrize("path", [p for p in SCRIPTS if p != DICTIONARY], ids=rel)
def test_texts_live_in_the_dictionary(path: Path) -> None:
    code = COMMENT.sub("", path.read_text("utf-8"))
    texts = [s for s in STRING.findall(code) if TURKISH.search(s)]
    assert not texts, texts


def test_fonts_and_licenses() -> None:
    fonts = ROOT / "fonts"
    woff2 = sorted(p.name for p in fonts.glob("*.woff2"))
    assert woff2 == [
        "InstrumentSans-Medium.woff2",
        "InstrumentSans-Regular.woff2",
        "InstrumentSans-SemiBold.woff2",
        "JetBrainsMono-Medium.woff2",
        "JetBrainsMono-Regular.woff2",
    ]
    for name in woff2:
        assert (fonts / name).read_bytes()[:4] == b"wOF2"
    for license_name in ("OFL-InstrumentSans.txt", "OFL-JetBrainsMono.txt"):
        assert "SIL OPEN FONT LICENSE Version 1.1" in (fonts / license_name).read_text("utf-8")
    source = (fonts / "KAYNAK.txt").read_text("utf-8")
    import hashlib

    for name in woff2:
        assert hashlib.sha256((fonts / name).read_bytes()).hexdigest() in source, name


def test_approved_colours_and_no_glow_in_print() -> None:
    """The base colours are the approved TASARIM values (the 4. oturum lightening was a
    misunderstanding: only the amber light grows). Thin separators are translucent on screen so
    they stay visible under the light; printing shows solid lines and no light or glow."""
    css = (ROOT / "css" / "app.css").read_text("utf-8")
    root = re.search(r":root \{(.*?)\n\}", css, re.DOTALL)
    assert root is not None
    for name, value in [
        ("--bg", "#17181a"),
        ("--nav-bg", "#121315"),
        ("--surface", "#202122"),
        ("--line", "rgba(237, 230, 214, 0.13)"),
        ("--muted", "#a8a194"),
        ("--text", "#ede6d6"),
        ("--amber", "#d2a24c"),
        ("--teal", "#82b8b1"),
        ("--red", "#de8175"),
    ]:
        assert f"{name}: {value};" in root.group(1), name
    assert "lamp-gain" not in css
    prints = re.findall(r"@media print \{(.*?)\n\}", css, re.DOTALL)
    assert prints, "print rules missing"
    block = "".join(prints)
    assert "--line: #34332f;" in block  # printed separators stay visible
    assert "background: var(--bg);" in block
    assert "background: var(--surface);" in block  # no light inside boxes when printed
    assert "text-shadow: none;" in block
    assert "box-shadow: none;" in block
