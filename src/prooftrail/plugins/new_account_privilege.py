"""NewAccountPrivilege: a newly created account soon changes privilege (K-139, §6.13).

Ground: general knowledge, not a data set. An account created a short while ago that uses
administrator rights at once is worth a look: an attacker who has made an account for
himself uses it within minutes. The same order is ordinary too: a new employee is given an
account and sudo, an installation script (Ansible, cloud-init, image building) creates an
account and uses it in seconds. The rule cannot tell them apart; the texts say so.

For every ``account_created`` event C, the finding's evidence is the first ``privilege_change``
P of the same actor (the created account) and asset with t_C < t_P <= t_C + window
(``[analysis] new_account_window_seconds``). The same instant does not count: the order is not
known. A change before the creation, on another asset or after the window is not a finding.
``privilege_change`` is a successful change only: the converters write it only for su and sudo
success lines (K-130). If two creations of one account precede the same change, the later one
is its context: one finding per change.

Signal SEQUENCE (creation, then privilege): contributing = P, context = C. The score comes from
the highest severity of the evidence (K-30): Wazuh gives a new user (5902) level 8, severity 3,
so with Q the finding scores 81,00 (high), for an attacker's account and a new employee's alike.
The texts name no score (K-140): severity comes from the data, and a creation with severity 4
scores 88,00.
"""

from bisect import bisect_right
from collections.abc import Sequence
from datetime import timedelta

from prooftrail.domain import Event, Finding, Signal, SignalType, seconds_between
from prooftrail.plugins.base import PluginConfig
from prooftrail.plugins.windows import group_by_actor_asset

ACCOUNT_CREATED = "account_created"
PRIVILEGE_CHANGE = "privilege_change"


class NewAccountPrivilege:
    name = "NewAccountPrivilege"
    version = "1.1.0"  # 1.1.0: no score in the importance text (K-140)
    importance = (
        "Kısa süre önce açılmış bir hesabın hemen yönetici yetkisi kullanması kontrol "
        "edilmeye değer: yetkisiz biçimde açılan bir hesap çoğu zaman dakikalar içinde "
        "kullanılır. "
        "Yeni bir çalışana hesap açılıp sudo verilmesi ya da bir kurulum betiği de aynı sırayı "
        "üretir ve aynı puanı alır; puan niyeti değil, sırayı gösterir."
    )
    missing_context: tuple[str, ...] = (
        "Hesabı kimin açtığı bilinmiyor; kaynak satırı bunu yazmıyor.",
        "Hesabın yeni bir çalışan ya da bir kurulum betiği için açılıp açılmadığı bilinmiyor.",
    )

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        span = timedelta(seconds=config.new_account_window_seconds)
        changes = group_by_actor_asset(events, PRIVILEGE_CHANGE)
        findings: list[Finding] = []
        for key, created in group_by_actor_asset(events, ACCOUNT_CREATED).items():
            later = changes.get(key, [])
            times = [e.timestamp for e in later]
            context: dict[int, Event] = {}  # change index -> the latest creation before it
            for account in created:
                k = bisect_right(times, account.timestamp)  # strictly after the creation
                if k < len(later) and times[k] <= account.timestamp + span:
                    context[k] = account
            for k in sorted(context):
                findings.append(self._finding(context[k], later[k]))
        return findings

    def _finding(self, account: Event, change: Event) -> Finding:
        gap = seconds_between(account.timestamp, change.timestamp)
        gap_text = str(int(gap) if gap == gap.to_integral_value() else gap.normalize())
        gap_text = gap_text.replace(".", ",")  # Turkish decimal comma (K-111)
        return Finding(
            plugin_name=self.name,
            plugin_version=self.version,
            actor=change.actor,
            asset_id=change.asset_id,
            signal=Signal(SignalType.SEQUENCE),
            contributing_event_ids=(change.event_id,),
            context_event_ids=(account.event_id,),
            windows=(),
            description=f"Hesap açıldıktan {gap_text} sn sonra ilk yetki değişikliği.",
            missing_context=self.missing_context,
            importance=self.importance,
        )
