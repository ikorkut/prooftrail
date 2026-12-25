"""CriticalSeverity: one observation per severity 4 event (K-07). Not an attack claim."""

from collections.abc import Sequence

from prooftrail.domain import Event, Finding, Signal, SignalType
from prooftrail.plugins.base import PluginConfig

CRITICAL = 4


class CriticalSeverity:
    name = "CriticalSeverity"
    version = "1.0.0"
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
                description=(
                    f"{event.actor} / {event.asset_id}: severity 4 olay ({event.event_type}). "
                    "Saldırı iddiası değil, kritik olay gözlemi."
                ),
                missing_context=self.missing_context,
            )
            for event in events
            if event.severity == CRITICAL
        ]
