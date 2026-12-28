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
                        description=describe(window, burst.n, len(burst.windows)),
                        missing_context=self.missing_context,
                        importance=self.importance,
                    )
                )
        return findings


def describe(window_seconds: int, n: int, window_count: int) -> str:
    """A short title; actor and asset are in the report heading, the signal in the risk
    breakdown. Chained windows get FailedLoginBurst's note (K-113), so n is not read as the
    whole finding."""
    text = f"{window_seconds} sn içinde {n} dosya değişikliği"
    if window_count > 1:
        text += f" (en yoğun pencere; toplam {window_count:,} pencere)".replace(",", ".")
    return text + "."
