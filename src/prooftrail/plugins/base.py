"""The analysis plugin interface (ARCHITECTURE §5, K-32, K-39).

A plugin receives all events of one analysis, sorted by (timestamp, event_id), and returns
findings tied to evidence. Plugins never touch the database.
"""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from prooftrail.config import AnalysisSettings
from prooftrail.domain import Event, Finding

PluginConfig = AnalysisSettings  # K-78: the same settings for every plugin


@runtime_checkable
class AnalysisPlugin(Protocol):
    name: str
    version: str
    missing_context: tuple[str, ...]
    importance: str  # K-114: one non-empty sentence, copied into every finding

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]: ...
