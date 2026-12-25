"""FailedLoginBurst: at least ``threshold`` login_failed in ``window`` seconds (K-06, K-28)."""

from collections.abc import Sequence

from prooftrail.domain import Event, Finding, Signal, SignalType
from prooftrail.plugins.base import PluginConfig
from prooftrail.plugins.windows import find_bursts, group_by_actor_asset


class FailedLoginBurst:
    name = "FailedLoginBurst"
    version = "1.2.0"  # 1.1.0: texts (K-113); 1.2.0: importance (K-114)
    importance = (
        "Kısa sürede çok sayıda başarısız giriş, parola denemesine de unutulan bir parolaya da "
        "işaret edebilir."
    )
    missing_context: tuple[str, ...] = (
        "Denemelerin kaynağı (IP, cihaz) veride yok.",
        "Denemelerin kasıtlı mı, unutulan bir parola yüzünden mi olduğu bilinmiyor.",
    )

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        findings: list[Finding] = []
        groups = group_by_actor_asset(events, "login_failed")
        for (actor, asset_id), failed in groups.items():
            for burst in find_bursts(failed, config.window_seconds, config.failed_login_threshold):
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
                        description=describe(config.window_seconds, burst.n, len(burst.windows)),
                        missing_context=self.missing_context,
                        importance=self.importance,
                    )
                )
        return findings


def describe(window_seconds: int, n: int, window_count: int) -> str:
    """K-113; actor and asset are written by the report heading, not here."""
    text = f"{window_seconds} sn içinde {n} başarısız giriş"
    if window_count > 1:
        text += f" (en yoğun pencere; toplam {window_count:,} pencere)".replace(",", ".")
    return text + "."
