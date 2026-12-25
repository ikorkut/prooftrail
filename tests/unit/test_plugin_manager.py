"""Plugin Manager (K-39, K-80)."""

import pytest

from prooftrail.plugins.manager import PluginLoadError, load_plugins, rule_set_version
from tests.unit.fake_plugins import SECRET

FAKE = "tests.unit.fake_plugins"
BUILTIN = [
    "prooftrail.plugins.failed_login_burst:FailedLoginBurst",
    "prooftrail.plugins.critical_severity:CriticalSeverity",
]


def test_builtin_plugins_load_sorted_by_name() -> None:
    plugins = load_plugins(BUILTIN)
    assert [p.name for p in plugins] == ["CriticalSeverity", "FailedLoginBurst"]
    reversed_names = [p.name for p in load_plugins(list(reversed(BUILTIN)))]
    assert reversed_names == ["CriticalSeverity", "FailedLoginBurst"]


def test_rule_set_version() -> None:
    assert (
        rule_set_version(load_plugins(BUILTIN)) == "CriticalSeverity@1.2.0,FailedLoginBurst@1.2.0"
    )


@pytest.mark.parametrize(
    "paths",
    [
        [f"{FAKE}:Good", f"{FAKE}:GoodTwin"],  # same name twice
        [f"{FAKE}:NoName"],
        [f"{FAKE}:BadMissingContext"],
        [f"{FAKE}:NoImportance"],
        [f"{FAKE}:BrokenInit"],
        [f"{FAKE}:NOT_A_CLASS"],
        [f"{FAKE}:Absent"],
        ["prooftrail.plugins.does_not_exist:X"],
    ],
)
def test_bad_plugins_stop_startup(paths: list[str]) -> None:
    with pytest.raises(PluginLoadError) as excinfo:
        load_plugins(paths)
    assert SECRET not in str(excinfo.value)
    assert excinfo.value.__cause__ is None
