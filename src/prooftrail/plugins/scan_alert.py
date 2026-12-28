"""ScanAlert: a sensor itself named the traffic a scan (K-129, §6.11).

The AIT-ADS converter writes ``scan_detected`` for Suricata's "ET SCAN" signatures and for
Wazuh's non-compound "recon" rules (K-129). One alert is enough: the threshold is the
sensor's own. All ``scan_detected`` events of one actor and asset are one finding, with no
window and no signal; the score comes only from the highest severity (K-30). It is an
observation, not an attack claim: an authorised scanner or an inventory tool looks the same.
"""

from collections.abc import Sequence

from prooftrail.domain import Event, Finding, Signal, SignalType
from prooftrail.plugins.base import PluginConfig
from prooftrail.plugins.windows import group_by_actor_asset

SCAN_DETECTED = "scan_detected"


class ScanAlert:
    name = "ScanAlert"
    version = "1.0.0"
    importance = (
        "Ağ ya da kayıt izleme aracı bu trafiği kendisi tarama olarak adlandırmış. Yetkili bir "
        "zafiyet taraması, bir envanter aracı ya da bir izleme sistemi de aynı uyarıyı üretir. "
        "İnternete açık bir sistem hemen her gün taranır; orada bu bulgu sık ve gürültülü olur."
    )
    missing_context: tuple[str, ...] = (
        "Taramanın yetkili olup olmadığı bilinmiyor.",
        "Taramanın ne bulduğu ve sonrasında ne olduğu veride yok.",
    )

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        return [
            Finding(
                plugin_name=self.name,
                plugin_version=self.version,
                actor=actor,
                asset_id=asset_id,
                signal=Signal(SignalType.NONE),
                contributing_event_ids=tuple(e.event_id for e in matching),
                context_event_ids=(),
                windows=(),
                description=describe(len(matching)),
                missing_context=self.missing_context,
                importance=self.importance,
            )
            for (actor, asset_id), matching in group_by_actor_asset(events, SCAN_DETECTED).items()
        ]


def describe(n: int) -> str:
    return f"{n:,} tarama uyarısı.".replace(",", ".")
