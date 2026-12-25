"""CriticalSeverity: one observation per severity 4 event (K-07). Not an attack claim."""

from collections.abc import Sequence

from prooftrail.domain import Event, Finding, Signal, SignalType
from prooftrail.plugins.base import PluginConfig

CRITICAL = 4


class CriticalSeverity:
    name = "CriticalSeverity"
    version = "1.2.0"  # 1.1.0: texts (K-113); 1.2.0: importance (K-114)
    importance = (
        "En yüksek önem derecesiyle kaydedilmiş bir olaydır; yetkili bir işlem olup olmadığı "
        "kontrol edilmelidir."
    )
    missing_context: tuple[str, ...] = ("Olayın yetkili bir işlem olup olmadığı bilinmiyor.",)

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        return [
            Finding(
                plugin_name=self.name,
                plugin_version=self.version,
                actor=event.actor,
                asset_id=event.asset_id,
                signal=Signal(SignalType.NONE),
                contributing_event_ids=(event.event_id,),
                context_event_ids=(),
                windows=(),
                description=f"Severity {event.severity} olay ({event.event_type}).",  # K-115
                missing_context=self.missing_context,
                importance=self.importance,
            )
            for event in events
            if event.severity == CRITICAL
        ]
