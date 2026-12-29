// Raporlar: üç katmanlı rapor önizlemesi (karar 2: küçük önizleme ucu, sunucuda sınırlı önbellek,
// ağır iş sınırına dahil), tam JSON ve CSV bağlantıları (beş tablo; altıncısı, K-137, yalnızca satırı
// varsa). Metinler raporun kendi cümleleridir. Rapor sınırı aşılırsa API'nin mesajı (K-138).

import { getJson, reportUrl } from "../api.js";
import { append, h, replace } from "../dom.js";
import { integer, localShort, score } from "../format.js";
import { noticeBlock } from "../notices.js";
import { completedJobs, picker } from "../picker.js";
import { errorState, load, notice, pageHead, shell } from "../shell.js";
import { t } from "../sozluk.js";

const TABLES = [
  ["summary", "reports.summary", false],
  ["findings", "reports.findings", true],
  ["evidence", "reports.evidence", true],
  ["relations", "reports.relationsTable", true],
  ["issues", "reports.issues", true],
  // K-137: yalnızca görünmez karakterli değer varsa gösterilir.
  ["invisible_characters", "reports.invisibleTable", true, true],
];

export function render(root, params) {
  const main = shell(root, "raporlar");
  append(main, [pageHead(t("page.raporlar.heading"), t("page.raporlar.lead"))]);
  load(
    main,
    () => completedJobs(params.get("job")),
    ({ jobs, current }) => {
      if (!current) {
        append(main, [notice(t("picker.none"), t("picker.noneText"))]);
        return;
      }
      const area = h("div", { class: "reports-area" });
      append(main, [picker(jobs, current, (job) => show(area, job)), area]);
      return show(area, current);
    },
  );
}

async function show(area, job) {
  replace(area);
  if (job.status !== "completed") {
    append(area, [errorState({ code: job.status === "failed" ? "JOB_FAILED" : "JOB_NOT_FINISHED" })]);
    return;
  }
  const waiting = h("p", { class: "loading", role: "status" }, t("reports.preparing"));
  append(area, [waiting]);
  let preview;
  try {
    preview = await getJson(`/analyses/${encodeURIComponent(job.job_id)}/report-preview`);
  } catch (failure) {
    // K-138: sınır aşıldıysa yeniden denemek aynı sonucu verir; düğme gösterilmez.
    const retry = failure.code === "REPORT_TOO_LARGE" ? null : () => show(area, job);
    replace(area, errorState(failure, { retry }));
    return;
  }
  const file = preview.verification.source_file.filename;
  const meta = h("div", { class: "report-meta" }, h("span", {}, file), h("span", {}, localShort(preview.job.created_at)));
  const panel = h("article", { class: "report-sheet", role: "tabpanel", id: "report-layer", tabindex: "0" });
  const layers = [
    ["summary", t("reports.tabSummary"), () => summary(preview)],
    ["technical", t("reports.tabTechnical"), () => technical(preview)],
    ["verification", t("reports.tabVerification"), () => verification(preview)],
  ];
  const tabs = layers.map(([key, label], i) =>
    h(
      "button",
      {
        type: "button",
        role: "tab",
        id: `report-tab-${key}`,
        "aria-controls": "report-layer",
        "aria-selected": "false",
        tabindex: "-1",
        on: {
          click: () => select(i),
          keydown: (event) => {
            const moves = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: layers.length - 1 };
            if (!(event.key in moves)) return;
            event.preventDefault();
            const target = (moves[event.key] + layers.length) % layers.length;
            select(target);
            tabs[target].focus();
          },
        },
      },
      label,
    ),
  );
  function select(index) {
    tabs.forEach((tab, i) => {
      tab.setAttribute("aria-selected", i === index ? "true" : "false");
      tab.setAttribute("tabindex", i === index ? "0" : "-1");
    });
    panel.dataset.layer = String(index + 1);
    panel.setAttribute("aria-labelledby", `report-tab-${layers[index][0]}`);
    replace(panel, meta, layers[index][2]());
  }
  select(0);
  replace(
    area,
    h(
      "div",
      { class: "reports-layout" },
      h("section", { class: "report-main" }, h("div", { class: "tablist report-tabs", role: "tablist", "aria-label": t("reports.tabs") }, tabs), panel),
      downloads(job.job_id, preview.csv_rows),
    ),
  );
}

function summary(preview) {
  const ex = preview.executive_summary;
  const lines = ex.text;
  const parts = [];
  if (ex.incident_count > 0) {
    parts.push(
      h(
        "h2",
        {},
        lines[0],
        " ",
        t("reports.highest"),
        " ",
        h("span", { class: "report-score" }, t("reports.highestValue", { score: score(ex.highest_score), level: t(`levelLower.${ex.highest_level}`) })),
        ".",
      ),
    );
    for (const item of ex.top_incidents) {
      parts.push(h("p", {}, t("reports.incidentLine", { actor: item.actor, asset: item.asset_id }), " ", item.findings.join(" ")));
    }
    const why = [...new Set(ex.top_incidents.flatMap((item) => item.importance))];
    if (why.length) parts.push(h("h3", {}, t("reports.why")), h("p", {}, why.join(" ")));
    if (ex.to_verify.length) parts.push(h("h3", {}, t("reports.verify")), h("p", {}, ex.to_verify.join(" ")));
  } else {
    parts.push(h("h2", {}, lines[0]));
  }
  // K-123: satır hesabından sonraki uyarılar (Dikkat öne çıkar); en altta satır sayaçları ve
  // varsa "Puan bir olasılık değil…" (raporun son cümlesi, yalnız olay grubu varken).
  const [count, ...notes] = ex.records;
  parts.push(noticeBlock(notes.map((r) => ({ attention: r.attention, text: r.text }))));
  const foot = ex.incident_count > 0 ? [count.text, lines.at(-1)] : [count.text];
  parts.push(h("p", { class: "report-foot" }, foot.join(" ")));
  return h("div", { class: "report-summary" }, parts);
}

function technical(preview) {
  const ta = preview.technical_analysis;
  if (!ta.incidents.length) return h("div", { class: "report-technical" }, h("p", {}, preview.executive_summary.text[0]));
  const many = ta.incidents.length > 1;
  const blocks = ta.incidents.map((item) =>
    h(
      "div",
      { class: "report-incident" },
      many ? h("h2", { class: "report-incident-head" }, item.heading) : null,
      section(t("reports.observed"), item.observed),
      section(t("reports.inferred"), item.inferred),
      section(t("reports.relations"), item.relations),
      section(t("reports.proximity"), item.proximity),
      section(t("reports.unknown"), item.unknown),
    ),
  );
  const rest = ta.total - ta.incidents.length;
  return h("div", { class: "report-technical" }, blocks, rest > 0 ? h("p", { class: "report-foot" }, t("reports.moreGroups", { n: integer(rest) })) : null);
}

function section(title, lines) {
  if (!lines || !lines.length) return null;
  return h("div", {}, h("h3", {}, title), lines.map((line) => h("p", {}, line)));
}

function verification(preview) {
  const v = preview.verification;
  const pairs = [
    ["dataset_hash", v.versions.dataset_hash],
    ["config_hash", v.versions.config_hash],
    ["rule_set", v.versions.rule_set_version.split(",").join(", ")],
    ["risk_model", v.versions.risk_model_version],
  ];
  const many = v.incidents.length > 1;
  for (const item of v.incidents) {
    for (const key of ["S", "F", "Q"]) {
      const c = item.components[key];
      const ids = (list, count) => {
        if (!list.length) return t("reports.noEvidence");
        const rest = count - list.length;
        return list.join(" ") + (rest > 0 ? ` +${integer(rest)}` : "");
      };
      pairs.push([
        many ? `${item.incident_no} · ${key}` : key,
        t("reports.component", {
          value: c.value,
          ids: ids(c.contributing, c.contributing_count),
          context: c.context.length ? t("reports.componentContext", { ids: ids(c.context, c.context_count) }) : "",
          without: c.score_without,
        }),
      ]);
    }
  }
  for (const [term, items, count, shown] of [
    [t("reports.invalid"), groupByLine(v.invalid_rows), v.invalid_rows_count, rowsOf(v.invalid_rows)],
    [t("reports.conflict"), groupByLine(v.conflicts), v.conflicts_count, rowsOf(v.conflicts)],
    [t("reports.warning"), v.warnings.map((w) => Object.values(w).join(", ")), v.warnings_count, v.warnings.length],
    // K-123: başka içerikle kayıtlı kimlikler ve analize girmeyen satırlar (severity'leriyle)
    [t("reports.idReuse"), v.id_reuses.map((r) => t("analyses.issueLine", { line: r.line, id: r.event_id })), v.id_reuses_count, v.id_reuses.length],
    [
      t("reports.excluded"),
      v.excluded_rows.map((r) => [t("analyses.issueLine", { line: r.line, id: r.event_id ?? "" }), r.code, t("reports.severity", { n: r.severity ?? "?" })].join(", ")),
      v.excluded_rows_count,
      v.excluded_rows.length,
    ],
  ]) {
    for (const text of items) pairs.push([term, text]);
    if (count > shown) pairs.push([term, t("reports.moreItems", { n: integer(count - shown) })]);
  }
  if (v.converted_timestamp_count) pairs.push([t("reports.converted"), integer(v.converted_timestamp_count)]);
  const rest = v.incident_count - v.incidents.length;
  return [
    h("dl", { class: "evidence-list report-verification" }, pairs.map(([term, text]) => [h("dt", {}, term), h("dd", {}, text)])),
    rest > 0 ? h("p", { class: "report-foot" }, t("reports.moreGroups", { n: integer(rest) })) : null,
  ];
}

/** "8. satır, E06, INVALID_TIMESTAMP, INVALID_SEVERITY": aynı satırın kodları bir arada. */
function groupByLine(items) {
  const lines = new Map();
  for (const item of items) {
    const key = item.line;
    if (!lines.has(key)) lines.set(key, [t("analyses.issueLine", { line: item.line, id: item.event_id ?? "" })]);
    lines.get(key).push(item.code);
  }
  return [...lines.values()].map((parts) => parts.join(", "));
}

function rowsOf(items) {
  return items.length;
}

function downloads(jobId, csvRows) {
  return h(
    "aside",
    { class: "report-downloads" },
    h("h2", {}, t("reports.download")),
    h("a", { class: "btn btn-solid report-full", href: reportUrl(jobId, "json"), download: "" }, t("reports.full")),
    h("p", { class: "report-note" }, t("reports.fullNote")),
    h("h3", {}, t("reports.tables")),
    h(
      "div",
      { class: "report-tables" },
      TABLES.filter(([table, , , onlyIfRows]) => !onlyIfRows || (csvRows[table] ?? 0) > 0).map(([table, note, counted]) =>
        h(
          "a",
          { class: "report-table", href: reportUrl(jobId, "csv", table), download: "" },
          h("span", {}, h("span", { class: "report-table-name" }, table), h("span", { class: "report-table-note" }, t(note))),
          h("span", { class: "report-table-rows" }, counted ? t("reports.rows", { n: integer(csvRows[table] ?? 0) }) : ""),
        ),
      ),
    ),
  );
}
