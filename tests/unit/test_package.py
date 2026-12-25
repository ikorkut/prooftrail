"""Skeleton smoke test: the package and every module of ARCHITECTURE §3.2 import."""

import importlib

import pytest

import prooftrail

MODULES = [
    "prooftrail.domain",
    "prooftrail.ingest",
    "prooftrail.plugins",
    "prooftrail.analysis",
    "prooftrail.correlation",
    "prooftrail.risk",
    "prooftrail.reporting",
    "prooftrail.persistence",
    "prooftrail.core",
    "prooftrail.api",
    "prooftrail.config",
    "prooftrail.logging_setup",
]


def test_version_is_set() -> None:
    assert prooftrail.__version__ == "0.1.0.dev0"


@pytest.mark.parametrize("name", MODULES)
def test_module_imports(name: str) -> None:
    assert importlib.import_module(name).__name__ == name
