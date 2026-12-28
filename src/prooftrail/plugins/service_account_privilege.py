"""ServiceAccountPrivilege: a service account changed user or ran sudo (K-130, §6.12).

Ground: general knowledge, not a data set. Service accounts (www-data, nginx, mysql …) run
programs; nobody logs in as them, so an interactive su or sudo from one is not expected. The
list is ``[analysis] service_accounts`` (exact names). ``privilege_change`` is a successful
change: the AIT-ADS converter writes it only for su and sudo success lines (K-130).

All such events of one actor and asset are one finding, with no window and no signal; the
score comes only from the highest severity the source gave (K-30). Wazuh gives su and sudo
level 3, severity 1, so the finding scores 17,50 (low); this is a stated limit, not tuned.
"""

from collections.abc import Sequence

from prooftrail.domain import Event, Finding, Signal, SignalType
from prooftrail.plugins.base import PluginConfig
from prooftrail.plugins.windows import group_by_actor_asset

PRIVILEGE_CHANGE = "privilege_change"


class ServiceAccountPrivilege:
    name = "ServiceAccountPrivilege"
    version = "1.1.0"  # 1.1.0: "yetki değişikliği" in the title (K-132)
    importance = (
        "Servis hesapları bir programın çalışması için vardır, bir insanın oturum açması için "
        "değil; bu hesaplarla etkileşimli olarak kullanıcı değiştirilmesi ya da sudo "
        "kullanılması beklenmez. Bir bakım betiği, bir dağıtım aracı ya da bir yapılandırma "
        "yönetimi aracı da bu izi bırakabilir. Puan yalnızca kaynağın bu olaya verdiği "
        "severity'den gelir; kaynak düşük vermişse puan da düşük kalır."
    )
    missing_context: tuple[str, ...] = (
        "Değişikliği bir bakım betiğinin ya da dağıtım aracının yapıp yapmadığı bilinmiyor.",
        "Servis hesabı listesi ayardan gelir; listede olmayan bir servis hesabı görülmez.",
    )

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        accounts = frozenset(config.service_accounts)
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
            for (actor, asset_id), matching in group_by_actor_asset(
                events, PRIVILEGE_CHANGE
            ).items()
            if actor in accounts
        ]


def describe(n: int) -> str:
    return f"Servis hesabıyla {n:,} yetki değişikliği.".replace(",", ".")
