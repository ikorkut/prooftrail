"""README.md (Turkish) and README.en.md (English) say the same thing.

If one is changed and the other forgotten, one of these breaks: the same headings at the
same levels in the same order; the same shell commands (comments aside); the same numbers,
those in shell comments too, read with each language's separators (Turkish 80,50 and 1.380;
English 80.50 and 1,380); the same files and pictures linked (an English picture is
``name.en.webp``); and every ``#anchor`` of a file leads to one of its own headings.
"""

import re
from collections import Counter
from pathlib import Path

from tests.support import ROOT

TR = ROOT / "README.md"
EN = ROOT / "README.en.md"

FENCE = re.compile(r"^```(\w*)\n(.*?)^```", re.M | re.S)
HEADING = re.compile(r"^(#{1,6}) (.+)$", re.M)
TARGET = re.compile(r"\]\(([^)\s]+)\)|(?:src|href)=\"([^\"]+)\"")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def headings(markdown: str) -> list[str]:
    outside = FENCE.sub("", markdown)
    return [level for level, _ in HEADING.findall(outside)]


def commands(markdown: str) -> list[list[str]]:
    """The ``sh`` blocks, line by line, without comments and trailing spaces."""
    blocks = []
    for language, body in FENCE.findall(markdown):
        if language == "sh":
            lines = [re.sub(r"\s+#.*$", "", line).rstrip() for line in body.splitlines()]
            blocks.append([line for line in lines if line and not line.startswith("#")])
    return blocks


def sh_comments(match: re.Match[str]) -> str:
    """Of an sh block only its comments: they are prose (the commands are compared apart)."""
    if match.group(1) != "sh":
        return match.group(2)
    return "\n".join(re.findall(r"\s#\s(.*)$", match.group(2), flags=re.M))


def numbers(markdown: str, language: str) -> Counter[str]:
    """Every number outside the commands and link targets, as one spelling."""
    prose = FENCE.sub(sh_comments, markdown)
    prose = TARGET.sub("", prose)
    thousands, decimal = (".", ",") if language == "tr" else (",", ".")
    found: Counter[str] = Counter()
    for token in NUMBER.findall(prose):
        if re.fullmatch(rf"\d{{1,3}}(?:{re.escape(thousands)}\d{{3}})+", token):
            token = token.replace(thousands, "")
        found[token.replace(decimal, ".") if decimal == "," else token] += 1
    return found


def targets(markdown: str) -> set[str]:
    found = set()
    for link, attribute in TARGET.findall(markdown):
        target = link or attribute
        if target.startswith("#") or target in ("README.md", "README.en.md"):
            continue
        found.add(target.replace(".en.webp", ".webp"))
    return found


def anchor(heading: str) -> str:
    """GitHub's anchor of a heading: lower case, punctuation dropped, spaces to hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def test_the_same_headings_in_the_same_order() -> None:
    assert headings(text(TR)) == headings(text(EN))
    assert len(headings(text(TR))) > 10


def test_the_same_commands() -> None:
    assert commands(text(TR)) == commands(text(EN))
    assert len(commands(text(TR))) >= 6


def test_the_same_numbers() -> None:
    tr, en = numbers(text(TR), "tr"), numbers(text(EN), "en")
    assert tr == en, {"only in README.md": tr - en, "only in README.en.md": en - tr}
    assert tr["80.50"] >= 3


def test_the_same_files_and_pictures() -> None:
    assert targets(text(TR)) == targets(text(EN))
    for target in targets(text(EN)) | {t for t in re.findall(r"docs/\S+?\.en\.webp", text(EN))}:
        assert (ROOT / target.split("#")[0]).exists(), target


def test_each_file_links_to_the_other_and_its_anchors_exist() -> None:
    for path, other in ((TR, "README.en.md"), (EN, "README.md")):
        markdown = text(path)
        assert f'href="{other}"' in markdown.split("\n## ", 1)[0], path.name
        own = {anchor(h) for _, h in HEADING.findall(FENCE.sub("", markdown))}
        for link, _ in TARGET.findall(markdown):
            if link.startswith("#"):
                assert link[1:] in own, (path.name, link)
