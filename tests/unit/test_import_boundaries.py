"""T-36: module dependency rules of ARCHITECTURE §3.3, checked with `ast` (K-51, K-56).

Every `.py` file under `src/prooftrail` is parsed; every `import` and `from … import` of a
`prooftrail` module (absolute or relative, at any depth, also inside functions and
`if TYPE_CHECKING:` blocks) is mapped to its unit and checked against ALLOWED. A unit may
always import itself. Database libraries may only be imported by `persistence` ("DB'ye erişen
tek modül", §1, §3.1).

Not visible to `ast`: `importlib.import_module` with a run-time string. Only the Plugin Manager
does that, with the dotted paths of `config.toml` (K-39).
"""

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

PACKAGE = "prooftrail"
SRC = Path(__file__).resolve().parents[2] / "src" / PACKAGE

ROOT = "prooftrail"  # the package's own __init__ (only __version__)
UNITS = (
    "domain",
    "ingest",
    "plugins",
    "analysis",
    "correlation",
    "risk",
    "reporting",
    "persistence",
    "core",
    "api",
    "config",
    "logging_setup",
)
LEAF = frozenset({"domain", "config"})

# §3.3, one row per unit: the other units it may import.
ALLOWED: dict[str, frozenset[str]] = {
    ROOT: frozenset(),
    "domain": frozenset(),
    "config": frozenset(),
    "ingest": LEAF,
    "plugins": LEAF,
    "analysis": LEAF,
    "correlation": LEAF,
    "risk": LEAF,
    "reporting": frozenset({"domain"}),  # K-109: only the domain
    "persistence": frozenset({"domain"}),
    # "core tüm modülleri birleştirir" — every unit except the API above it.
    "core": frozenset(UNITS) - {"core", "api"},
    # "api yalnızca core'daki uygulama servislerini çağırır"
    "api": frozenset({"core"}),
    # Central logging (K-105): reads the package path for code positions.
    "logging_setup": frozenset({ROOT}),
}

# Exceptions to the table, each one named exactly (importing module, imported module).
EXCEPTIONS: frozenset[tuple[str, str]] = frozenset(
    {
        # K-108: Analysis Engine runs plugins, so it may import their interface only
        # (AnalysisPlugin, PluginConfig); not the Plugin Manager or a plugin.
        ("prooftrail.analysis.engine", "prooftrail.plugins.base"),
        # K-119: the entry point `python -m prooftrail` starts the API server, nothing else.
        ("prooftrail.__main__", "prooftrail.api.server"),
        # The OpenAPI version is the package version, kept in one place.
        ("prooftrail.api.app", "prooftrail.__version__"),
    }
)

DATABASE_LIBRARIES = frozenset({"sqlalchemy", "sqlite3"})


def module_name(path: Path) -> str:
    parts = path.relative_to(SRC.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def unit_of(module: str) -> str:
    """`prooftrail.x…` → `x` if x is a unit; anything else of the package → its root."""
    parts = module.split(".")
    return parts[1] if len(parts) > 1 and parts[1] in UNITS else ROOT


def imported_modules(path: Path) -> Iterator[tuple[int, str]]:
    """(line, absolute module name) for every import in the file."""
    this = module_name(path)
    package = this if path.name == "__init__.py" else this.rpartition(".")[0]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")
                base = base[: len(base) - (node.level - 1)]
                target = ".".join([*base, node.module] if node.module else base)
            else:
                target = node.module or ""
            if target == PACKAGE:
                # `from prooftrail import domain` imports the unit `prooftrail.domain`;
                # `from prooftrail import __version__` imports the root.
                for alias in node.names:
                    yield node.lineno, f"{PACKAGE}.{alias.name}"
            else:
                yield node.lineno, target


def internal(module: str) -> bool:
    return module == PACKAGE or module.startswith(PACKAGE + ".")


def source_files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def violations(files: list[Path]) -> list[str]:
    found: list[str] = []
    for path in files:
        this = module_name(path)
        unit = unit_of(this)
        for line, target in imported_modules(path):
            where = f"{path.relative_to(SRC.parent)}:{line}"
            if target.split(".")[0] in DATABASE_LIBRARIES and unit != "persistence":
                found.append(f"{where}: {unit} → {target} (veritabanı yalnızca persistence'ta)")
            if not internal(target):
                continue
            other = unit_of(target)
            if other == unit or other in ALLOWED[unit] or (this, target) in EXCEPTIONS:
                continue
            found.append(f"{where}: {unit} → {target}")
    return found


def test_every_source_file_belongs_to_a_known_unit() -> None:
    files = source_files()
    assert len(files) > 10
    for path in files:
        parts = path.relative_to(SRC).with_suffix("").parts
        # The root: the package's __init__ and the entry point (K-119).
        assert parts in {("__init__",), ("__main__",)} or parts[0] in UNITS, path
    assert set(ALLOWED) == {ROOT, *UNITS}


def test_imports_follow_the_dependency_table() -> None:
    assert violations(source_files()) == []


def test_exceptions_still_exist() -> None:
    """An exception that is no longer in the code must be removed from EXCEPTIONS."""
    seen = {(module_name(p), t) for p in source_files() for _, t in imported_modules(p)}
    assert seen >= EXCEPTIONS


# --- the checker itself finds what §3.3 forbids --------------------------------------------

FORBIDDEN = [
    (
        "ingest/x.py",
        "from prooftrail.persistence import Database",
        "ingest → prooftrail.persistence",
    ),
    ("ingest/x.py", "from ..persistence import Database", "ingest → prooftrail.persistence"),
    ("ingest/x.py", "from .. import persistence", "ingest → prooftrail.persistence"),
    ("ingest/x.py", "from prooftrail import persistence", "ingest → prooftrail.persistence"),
    ("ingest/x.py", "def f():\n    import prooftrail.persistence.database", "ingest → prooftrail."),
    (
        "plugins/x.py",
        "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n"
        "    from prooftrail.risk import assess",
        "plugins → prooftrail.risk",
    ),
    (
        "analysis/x.py",
        "from prooftrail.plugins.manager import load",
        "analysis → prooftrail.plugins",
    ),
    ("risk/x.py", "from prooftrail.correlation import correlate", "risk → prooftrail.correlation"),
    ("reporting/x.py", "from prooftrail.persistence import Database", "reporting → prooftrail."),
    ("reporting/x.py", "from prooftrail.core import JobService", "reporting → prooftrail.core"),
    ("reporting/x.py", "from prooftrail.config import Settings", "reporting → prooftrail.config"),
    ("reporting/x.py", "from prooftrail.risk import level_for", "reporting → prooftrail.risk"),
    (
        "persistence/x.py",
        "from prooftrail.config import Settings",
        "persistence → prooftrail.config",
    ),
    ("domain/x.py", "from prooftrail.config import Settings", "domain → prooftrail.config"),
    ("domain/x.py", "from prooftrail import __version__", "domain → prooftrail.__version__"),
    ("api/x.py", "from prooftrail.risk import assess", "api → prooftrail.risk"),
    ("core/x.py", "from prooftrail.api import app", "core → prooftrail.api"),
    ("correlation/x.py", "import sqlite3", "correlation → sqlite3"),
    ("core/x.py", "from sqlalchemy import select", "core → sqlalchemy"),
]


@pytest.fixture
def fake_src(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    fake = tmp_path / PACKAGE
    for unit in UNITS:
        (fake / unit).mkdir(parents=True)
    monkeypatch.setattr(sys.modules[__name__], "SRC", fake)
    return fake


@pytest.mark.parametrize(("relative", "code", "expected"), FORBIDDEN)
def test_checker_reports_forbidden_imports(
    fake_src: Path, relative: str, code: str, expected: str
) -> None:
    path = fake_src / relative
    path.write_text(code + "\n", encoding="utf-8")
    found = violations([path])
    assert len(found) == 1 and expected in found[0], found


def test_checker_accepts_allowed_imports(fake_src: Path) -> None:
    path = fake_src / "reporting" / "x.py"
    path.write_text(
        "import json\nfrom prooftrail.domain import Finding\n"
        "from . import y\nfrom .y import z\nfrom prooftrail.reporting.y import w\n",
        encoding="utf-8",
    )
    assert violations([path]) == []
