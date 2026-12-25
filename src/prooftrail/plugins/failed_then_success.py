"""FailedThenSuccessfulLogin (K-08 v0.3, ARCHITECTURE §6.4).

For a login_success s: a candidate is a login_failed L with t_s - window <= t_L < t_s (the same
second does not count). L qualifies if [t_L - window, t_L] holds at least ``threshold``
login_failed. The latest qualifying L is taken. Each burst chain yields at most one finding:
the first qualifying success is its evidence. Context = the failed logins in [t_L - window, t_L].
"""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from datetime import timedelta

from prooftrail.domain import Event, Finding, Signal, SignalType, seconds_between
from prooftrail.plugins.base import PluginConfig
from prooftrail.plugins.windows import find_bursts, group_by_actor_asset


class FailedThenSuccessfulLogin:
    name = "FailedThenSuccessfulLogin"
    version = "1.2.0"  # 1.1.0: texts (K-113); 1.2.0: importance (K-114)
    importance = (
        "Başarısız denemelerin ardından gelen başarılı giriş, hesaba yetkisiz erişilmiş "
        "olabileceği için öncelikle kontrol edilmelidir."
    )
    missing_context: tuple[str, ...] = (
        "Başarılı girişin aynı kişi tarafından yapılıp yapılmadığı bilinmiyor.",
    )

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        span = timedelta(seconds=config.window_seconds)
        threshold = config.failed_login_threshold
        failed_groups = group_by_actor_asset(events, "login_failed")
        findings: list[Finding] = []
        for key, successes in group_by_actor_asset(events, "login_success").items():
            failed = failed_groups.get(key, [])
            times = [e.timestamp for e in failed]
            chain_of = {
                e.event_id: number
                for number, burst in enumerate(
                    find_bursts(failed, config.window_seconds, threshold)
                )
                for e in burst.events
            }
            used_chains: set[int] = set()
            for success in successes:
                low = bisect_left(times, success.timestamp - span)
                high = bisect_left(times, success.timestamp)  # strictly before s
                for k in range(high - 1, low - 1, -1):  # latest candidate first
                    t_l = times[k]
                    start = bisect_left(times, t_l - span)
                    end = bisect_right(times, t_l)
                    if end - start < threshold:
                        continue
                    chain = chain_of[failed[k].event_id]  # a qualifying L is always in a chain
                    if chain not in used_chains:
                        used_chains.add(chain)
                        findings.append(self._finding(success, failed[k], tuple(failed[start:end])))
                    break
        return findings

    def _finding(self, success: Event, latest: Event, context: tuple[Event, ...]) -> Finding:
        gap = seconds_between(latest.timestamp, success.timestamp)
        gap_text = str(int(gap) if gap == gap.to_integral_value() else gap.normalize())
        gap_text = gap_text.replace(".", ",")  # Turkish decimal comma (K-111)
        return Finding(
            plugin_name=self.name,
            plugin_version=self.version,
            actor=success.actor,
            asset_id=success.asset_id,
            signal=Signal(SignalType.SEQUENCE),
            contributing_event_ids=(success.event_id,),
            context_event_ids=tuple(e.event_id for e in context),
            windows=(),
            description=f"Başarısız girişlerin ardından {gap_text} sn içinde başarılı giriş.",
            missing_context=self.missing_context,
            importance=self.importance,
        )
