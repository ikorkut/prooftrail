"""MassFileChange: many file_changed for one actor and asset in a short time (K-124, §6.8).

The same window as FailedLoginBurst (K-28), through the shared burst body (K-128). It is
an observation, not an attack claim: a backup, an update or a sync leaves the same trace.
"""

from collections.abc import Sequence

from prooftrail.domain import Event, Finding
from prooftrail.plugins.base import PluginConfig
from prooftrail.plugins.burst_rule import burst_findings, window_note


class MassFileChange:
    name = "MassFileChange"
    version = "1.0.0"
    importance = (
        "Kısa sürede çok sayıda dosya değişikliği planlı bir yedekleme, güncelleme veya "
        "eşitlemeden de, dosyaların izinsiz ya da zararlı bir yazılımla değiştirilmesinden de "
        "kaynaklanabilir."
    )
    missing_context: tuple[str, ...] = (
        "Değişikliklerin planlı bir yedekleme, güncelleme veya eşitleme olup olmadığı bilinmiyor.",
        "Hangi dosyaların değiştiği veride yok.",
    )

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        window, threshold = config.file_change_window_seconds, config.file_change_threshold
        return burst_findings(self, events, "file_changed", window, threshold, describe)


def describe(window_seconds: int, n: int, window_count: int) -> str:
    """A short title; actor and asset are in the report heading, the signal in the risk
    breakdown. Chained windows get FailedLoginBurst's note (K-113), so n is not read as the
    whole finding."""
    return window_note(f"{window_seconds} sn içinde {n} dosya değişikliği", window_count)
