// K-123: başka içerikle kayıtlı kimlikler, dosya içi çakışmalar ve analize girmeyen severity 4
// satırlar. Sayı ve ilk 5 kimlik gösterilir; tam liste raporun doğrulama bölümündedir.

import { h } from "./dom.js";
import { integer } from "./format.js";
import { t } from "./sozluk.js";
import { hasInvisible, visible } from "./visible.js";

const CONFLICT = "ID_CONFLICT";
const CRITICAL = 4;
const LINES_SHOWN = 5;

/** "E01, E02" ya da "E01, E02 ve 3 tane daha". */
function idList(first, count, separator = ", ") {
  const shown = first.join(separator);
  const rest = count - first.length;
  return rest > 0 ? t("notice.andMore", { ids: shown, n: integer(rest) }) : shown;
}

/** "3. satır", "3. ve 9. satır", "3., 5. ve 9. satır". */
function lineList(lines) {
  const numbers = lines.slice(0, LINES_SHOWN).map((n) => t("notice.lineNo", { n: integer(n) }));
  const rest = lines.length - numbers.length;
  if (rest > 0) return t("notice.linesMore", { lines: numbers.join(", "), n: integer(rest) });
  const joined = numbers.length === 1 ? numbers[0] : t("notice.and", { a: numbers.slice(0, -1).join(", "), b: numbers.at(-1) });
  return t("notice.lines", { lines: joined });
}

function rowLine(row) {
  return t("notice.lines", { lines: t("notice.lineNo", { n: integer(row.line) }) });
}

/** "E20, 2. satır" (tek satırlı cümlede, parantez içinde). */
function rowName(row) {
  return row.event_id ? t("notice.rowWithId", { id: row.event_id, line: rowLine(row) }) : rowLine(row);
}

/** "E07 (5. satır)" ya da "E07 (5. satır, severity 4)": listede her satır kendi parantezinde. */
function rowItem(row, withSeverity = false) {
  const inner = withSeverity ? t("notice.rowWithSeverity", { row: rowLine(row), severity: row.severity ?? "?" }) : rowLine(row);
  return row.event_id ? t("notice.rowItem", { id: row.event_id, inner }) : inner;
}

/** Analizin uyarıları, önemliden önemsize: Dikkat (kritik satır), çakışma, kimlik yeniden kullanımı. */
export function noticeItems(notices) {
  if (!notices) return [];
  const items = [];
  const { critical, conflicts, id_reuses: reuses } = notices;
  if (critical.count === 1) {
    const row = critical.first[0];
    const why = row.code === CONFLICT ? t("notice.whyConflict") : t("notice.whyInvalid");
    items.push({ attention: true, text: t("notice.criticalOne", { row: rowName(row), why }) });
  } else if (critical.count > 1) {
    items.push({ attention: true, text: t("notice.criticalMany", { n: integer(critical.count), rows: idList(critical.first.map((r) => rowItem(r)), critical.count, "; ") }) });
  }
  if (conflicts.count === 1) {
    const { event_id: id, lines } = conflicts.first[0];
    items.push({ attention: false, text: t("notice.conflictOne", { id, lines: lineList(lines) }) });
  } else if (conflicts.count > 1) {
    items.push({ attention: false, text: t("notice.conflictMany", { n: integer(conflicts.count), ids: idList(conflicts.first.map((c) => c.event_id), conflicts.count) }) });
  }
  if (reuses.count === 1) {
    items.push({ attention: false, text: t("notice.reuseOne", { id: reuses.first[0] }) });
  } else if (reuses.count > 1) {
    items.push({ attention: false, text: t("notice.reuseMany", { n: integer(reuses.count), ids: idList(reuses.first, reuses.count) }) });
  }
  // K-137: görünmez karakter yalnızca bilgi (Dikkat değil). Değerler cümleye girmeden görünür
  // biçime çevrilir; böylece cümledeki "\x00" örneği değişmez.
  const invisible = notices.invisible ?? [];
  if (invisible.length) {
    const n = invisible.reduce((sum, w) => sum + w.count, 0);
    const fields = invisible
      .map((w) => t("notice.invisibleField", { field: t(`notice.field.${w.field}`, {}, w.field), values: idList(w.first.map(visible), w.count) }))
      .join("; ");
    items.push({ attention: false, text: t("notice.invisible", { n: integer(n), fields }) });
  }
  // Kesilen bir liste varsa tam listenin yeri söylenir.
  const cut = [critical, conflicts, reuses, ...invisible.map((w) => ({ count: w.count, first: w.first }))].some((part) => part.count > part.first.length);
  if (cut && items.length) items.push({ attention: false, foot: true, text: t("notice.fullList") });
  return items;
}

/** Uyarıların paragrafları; uyarı yoksa null. Dikkat satırı amber çizgiyle öne çıkar. */
export function noticeBlock(items, label = t("notice.label")) {
  if (!items.length) return null;
  return h(
    "div",
    { class: "notices", role: "group", "aria-label": label },
    items.map((item) =>
      h("p", { class: item.attention ? "notice notice-attention" : item.foot ? "notice notice-foot" : "notice" }, item.text),
    ),
  );
}

/** Olay grubu: aktörü ve varlığı bu grupla aynı olan, analize girmemiş satırlar (karar 3-A). */
export function groupNotice(excluded) {
  if (!excluded || excluded.total === 0) return null;
  const rows = idList(
    excluded.items.map((r) => rowItem(r, true)),
    excluded.total,
    "; ",
  );
  const attention = excluded.items.some((r) => r.severity === CRITICAL);
  const key = attention ? "notice.groupCritical" : "notice.groupExcluded";
  return noticeBlock([{ attention, text: t(key, { n: integer(excluded.total), rows }) }]);
}

/** Olay grubu (K-137): aktör ya da varlık adında görünmez karakter varsa bilgi; yoksa null. */
export function groupInvisible(actor, asset) {
  const inActor = hasInvisible(actor);
  const inAsset = hasInvisible(asset);
  if (!inActor && !inAsset) return null;
  const which = t(inActor && inAsset ? "notice.groupBoth" : inActor ? "notice.groupActor" : "notice.groupAsset");
  const value = [inActor ? visible(actor) : null, inAsset ? visible(asset) : null].filter(Boolean).join(" / ");
  return noticeBlock([{ attention: false, text: t("notice.groupInvisible", { which, value }) }]);
}

/** Kısa biçim (Genel bakış ve Analizler tabloları): "Dikkat: 1 kritik satır girmedi". */
export function shortNotices(notices) {
  if (!notices) return [];
  const parts = [];
  if (notices.critical.count) parts.push({ attention: true, text: t("notice.shortCritical", { n: integer(notices.critical.count) }) });
  if (notices.id_reuses.count) parts.push({ attention: false, text: t("notice.shortReuse", { n: integer(notices.id_reuses.count) }) });
  const invisible = (notices.invisible ?? []).reduce((sum, w) => sum + w.count, 0);
  if (invisible) parts.push({ attention: false, text: t("notice.shortInvisible", { n: integer(invisible) }) });
  return parts;
}
