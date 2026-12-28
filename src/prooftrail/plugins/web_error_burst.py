"""WebErrorBurst: many web_error for one actor and asset in a short time (K-128, §6.10).

The same window as MassFileChange, through the shared burst body. web_error is an HTTP 4xx
answer (the AIT-ADS converter takes Wazuh rule 31101, K-127). It is an observation, not an
attack claim: a broken page, removed content or a monitoring bot leave a similar trace.
"""

from collections.abc import Sequence

from prooftrail.domain import Event, Finding
from prooftrail.plugins.base import PluginConfig
from prooftrail.plugins.burst_rule import burst_findings, window_note


class WebErrorBurst:
    name = "WebErrorBurst"
    version = "1.0.0"
    importance = (
        "Kısa sürede çok sayıda web hatası, var olmayan adresleri deneyen otomatik bir "
        "taramadan da, bozuk bir sayfadan, silinmiş içerikten, bir izleme botundan ya da "
        "yanlış yapılandırılmış bir istemciden de kaynaklanabilir."
    )
    missing_context: tuple[str, ...] = (
        "İsteklerin bir tarama aracından mı yoksa olağan bir istemciden mi geldiği bilinmiyor.",
        "Hangi adreslerin istendiği ve sayfanın bozuk olup olmadığı veride yok.",
    )

    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]:
        window, threshold = config.web_error_window_seconds, config.web_error_threshold
        return burst_findings(self, events, "web_error", window, threshold, describe)


def describe(window_seconds: int, n: int, window_count: int) -> str:
    """A short title; actor and asset are in the report heading, the signal in the risk
    breakdown (K-113 note for chained windows)."""
    return window_note(f"{window_seconds} sn içinde {n} web hatası", window_count)
