"""MassFileChange: many file_changed for one actor and asset in a short time (K-124, §6.8).

The same window as FailedLoginBurst (K-28): W_i = {e : t_i <= t_e <= t_i + window}. It is
an observation, not an attack claim: a backup, an update or a sync leaves the same trace.
"""

from collections.abc import Sequence

from prooftrail.domain import Event, Finding, Signal, SignalType
from prooftrail.plugins.base import PluginConfig
from prooftrail.plugins.windows import find_bursts, group_by_actor_asset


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
        findings: list[Finding] = []
        for (actor, asset_id), changed in group_by_actor_asset(events, "file_changed").items():
            for burst in find_bursts(changed, window, threshold):
                findings.append(
                    Finding(
                        plugin_name=self.name,
                        plugin_version=self.version,
                        actor=actor,
                        asset_id=asset_id,
                        signal=Signal(SignalType.FREQUENCY, burst.n),
                        contributing_event_ids=tuple(e.event_id for e in burst.events),
                        context_event_ids=(),
                        windows=burst.windows,
                        description=describe(window, burst.n),
                        missing_context=self.missing_context,
                        importance=self.importance,
                    )
                )
        return findings


def describe(window_seconds: int, n: int) -> str:
    """Says which behaviour the score comes from; actor and asset are in the report heading."""
    return (
        f"Toplu dosya değişikliği: en yoğun {window_seconds} sn'lik pencerede {n} dosya "
        "değişikliği. Bu yoğunluk sıklık sinyali (F) verir."
    )
