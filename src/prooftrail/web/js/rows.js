// Ortak satırlar: olay grubu satırı (Genel bakış, Olay grupları) ve analiz sayaç metinleri.
// İşaretler yalnız API'nin mark alanından (TASARIM §4.2); satırda en çok 6 işaret ve "+N".

import { h } from "./dom.js";
import { integer, score } from "./format.js";
import { t } from "./sozluk.js";

const ROW_MARKS = 6;
const MARKS = ["other", "sequence", "critical"];
const PART = { other: "rows.partOther", sequence: "rows.partSequence", critical: "rows.partCritical" };

export function incidentHref(item) {
  return `/olay-grubu?job=${encodeURIComponent(item.job_id)}&no=${item.incident_no}`;
}

/** Bir olay grubu satırı: puan, seviye, başlık, aktör / varlık, dosya ve kısa iz. */
export function incidentRow(item) {
  return h(
    "a",
    { class: "incident-row", href: incidentHref(item), "data-level": item.level },
    h(
      "span",
      { class: "row-score" },
      h("span", { class: "row-points" }, score(item.score)),
      h("span", { class: "row-level" }, t("risk", { level: t(`level.${item.level}`) })),
    ),
    h(
      "span",
      { class: "row-text" },
      h("span", { class: "row-title" }, item.headline),
      // Başlık bulgusunun kanıtında olmayan severity 4 olay (80,50 ile 91,00 aynı başlıkta).
      item.critical_not_in_headline ? h("span", { class: "row-note" }, t("rows.criticalToo")) : null,
      h("span", { class: "row-meta" }, `${item.actor} / ${item.asset_id}`, "\u00a0\u00a0 ", item.filename),
    ),
    miniTrail(item),
  );
}

/** İlk 3 ve son 3 işaret, arada gizli olay sayısı; metin karşılığı aria-label'da. */
export function miniTrail(item) {
  const events = item.trail.events;
  const half = ROW_MARKS / 2;
  let shown = events;
  let hidden = 0;
  if (item.event_count > ROW_MARKS) {
    shown = [...events.slice(0, half), null, ...events.slice(-half)];
    hidden = item.event_count - ROW_MARKS;
  }
  const counts = { other: 0, sequence: 0, critical: 0 };
  for (const e of shown) if (e) counts[MARKS.includes(e.mark) ? e.mark : "other"] += 1;
  const parts = MARKS.filter((m) => counts[m]).map((m) => t(PART[m], { n: counts[m] })).join(", ");
  const label = hidden
    ? t("rows.trailSome", { n: integer(item.event_count), shown: half, parts })
    : t("rows.trailAll", { n: integer(item.event_count), parts });
  const nodes = [];
  shown.forEach((e, i) => {
    if (i > 0) nodes.push(h("span", { class: "mini-line" }));
    nodes.push(
      e
        ? h("span", { class: "mini-mark", "data-mark": e.mark })
        : h("span", { class: "mini-more" }, t("rows.more", { n: integer(hidden) })),
    );
  });
  return h("span", { class: "mini-trail", role: "img", "aria-label": label }, nodes);
}

/** İşaretlerin açıklaması (karar 4: Diğer olay / Sıra bulgusunun kanıtı / Kritik olay). */
export function markLegend() {
  const text = { other: "incident.markOther", sequence: "incident.markSequence", critical: "incident.markCritical" };
  return h(
    "div",
    { class: "row-legend" },
    MARKS.map((m) => h("span", { class: "legend-item" }, h("span", { class: "mini-mark", "data-mark": m, "aria-hidden": "true" }), t(text[m]))),
  );
}

/** "5 yeni olay" / "5 olay, hepsi daha önce kayıtlı" / "3 yeni olay, 2 daha önce kayıtlı". */
export function eventsText(counters) {
  if (!counters) return t("recent.waiting");
  const fresh = counters.new_events;
  const reused = counters.reused_events;
  if (!fresh && !reused) return t("recent.noEvents");
  if (!reused) return t("recent.allNew", { n: integer(fresh) });
  if (!fresh) return t("recent.allReused", { n: integer(reused) });
  return t("recent.mixed", { new: integer(fresh), reused: integer(reused) });
}

/** "1 tekrar, 1 geçersiz satır" ya da "Sorunlu satır yok". */
export function issuesText(counters) {
  if (!counters) return "";
  const parts = [];
  if (counters.duplicate_rows) parts.push(t("recent.duplicates", { n: integer(counters.duplicate_rows) }));
  if (counters.conflict_rows) parts.push(t("recent.conflicts", { n: integer(counters.conflict_rows) }));
  if (counters.invalid_rows) parts.push(t("recent.invalid", { n: integer(counters.invalid_rows) }));
  return parts.length ? parts.join(", ") : t("recent.clean");
}

/** Analizin durum adı ve renk sınıfı (teal yalnız tamamlandı, kırmızı yalnız hata). */
export function statusLabel(status) {
  return h("span", { class: "status", "data-status": status }, h("span", { class: "status-mark", "aria-hidden": "true" }), t(`status.${status}`));
}
