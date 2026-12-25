"""Fake plugins for Plugin Manager and Analysis Engine tests (importable by dotted path)."""

from collections.abc import Sequence
from dataclasses import replace

from prooftrail.domain import Event, Finding, Signal, SignalType
from prooftrail.plugins.base import PluginConfig

SECRET = "event-data-that-must-not-leak"


class Good:
    name = "Good"
    version = "1.0.0"
    missing_context: tuple[str, ...] = ("x",)
    importance = "i"

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        return [
            Finding(
                plugin_name=self.name,
                plugin_version=self.version,
                actor=e.actor,
                asset_id=e.asset_id,
                signal=Signal(SignalType.NONE),
                contributing_event_ids=(e.event_id,),
                context_event_ids=(),
                windows=(),
                description="d",
                missing_context=self.missing_context,
                importance=self.importance,
            )
            for e in events
        ]


class GoodTwin(Good):
    """Same name as Good: the manager must refuse the pair."""


class Raises(Good):
    name = "Raises"

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        raise ValueError(SECRET)


class Interrupts(Good):
    name = "Interrupts"

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        raise KeyboardInterrupt


class Mutates(Good):
    """Returns one finding changed by ``change`` (set per test)."""

    name = "Mutates"

    def __init__(self) -> None:
        self.change: dict[str, object] = {}

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        (first, *_) = super().analyze(events, config)
        return [replace(first, **self.change)]  # type: ignore[arg-type]


class ReturnsTuple(Good):
    name = "ReturnsTuple"

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        return tuple(super().analyze(events, config))  # type: ignore[return-value]


class NoName:
    version = "1.0.0"
    missing_context: tuple[str, ...] = ()
    importance = "i"

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        return []


class BadMissingContext(Good):
    name = "BadMissingContext"
    # Deliberately a list: the manager must refuse it.
    missing_context = ["list", "not", "tuple"]  # type: ignore[assignment]  # noqa: RUF012


class NoImportance(Good):
    name = "NoImportance"
    importance = "  "  # blank: the manager must refuse it (K-114)


class BrokenInit(Good):
    name = "BrokenInit"

    def __init__(self) -> None:
        raise RuntimeError(SECRET)


NOT_A_CLASS = 42
