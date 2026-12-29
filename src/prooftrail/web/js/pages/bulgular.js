// Bulgular: seçilen analizin bulguları (sayfalı), kanıtı (sayfalı), eklentisi ve bağlantıları.
// Karar 1 (b): "Kural" yerine eklenti adı, sürümü ve Ayarlar'a bağlantı; kural cümlesi yok.

import { getJson } from "../api.js";
import { append, h, replace } from "../dom.js";
import { integer, score, utcDateTime, utcTime, value } from "../format.js";
import { completedJobs, picker } from "../picker.js";
import { errorState, load, notice, pageHead, shell } from "../shell.js";
import { t } from "../sozluk.js";

const PAGE = 20;
const EVIDENCE = 50;

export function render(root, params) {
  const main = shell(root, "bulgular");
  append(main, [pageHead(t("page.bulgular.heading"), t("page.bulgular.lead"))]);
  load(
    main,
    () => completedJobs(params.get("job")),
    ({ jobs, current }) => {
      if (!current) {
        append(main, [notice(t("picker.none"), t("picker.noneText"))]);
        return;
      }
      const area = h("div", { class: "findings-area" });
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
  const list = h("div", { class: "finding-list", role: "group", "aria-label": t("findings.list") });
  const more = h("div", { class: "list-more" });
  const detail = h("article", { class: "finding-detail", "aria-live": "polite" });
  let buttons = [];
  let first;
  try {
    first = await getJson(`/analyses/${encodeURIComponent(job.job_id)}/finding-list`, { limit: PAGE });
  } catch (failure) {
    append(area, [errorState(failure)]);
    return;
  }
  if (first.total === 0) {
    append(area, [notice(t("findings.none"), t("findings.noneText"))]);
    return;
  }
  const select = (button, finding) => {
    for (const b of buttons) b.setAttribute("aria-pressed", b === button ? "true" : "false");
    openFinding(detail, job, finding.finding_no);
  };
  const add = (page) => {
    for (const finding of page.findings) {
      const button = h(
        "button",
        { type: "button", class: "finding-item", "aria-pressed": "false" },
        h(
          "span",
          { class: "finding-item-head" },
          h("span", {}, t("findings.finding", { n: finding.finding_no })),
          h("span", {}, score(finding.standalone_score)),
        ),
        h("span", { class: "finding-item-text" }, finding.description),
      );
      button.addEventListener("click", () => select(button, finding));
      buttons.push(button);
      append(list, [button]);
    }
    replace(more);
    if (page.next_offset !== null) {
      const button = h(
        "button",
        {
          type: "button",
          class: "btn btn-small",
          on: {
            click: async () => {
              button.disabled = true;
              try {
                add(await getJson(`/analyses/${encodeURIComponent(job.job_id)}/finding-list`, { limit: PAGE, offset: page.next_offset }));
              } catch (failure) {
                replace(more, errorState(failure));
              }
            },
          },
        },
        t("common.more"),
        " ",
        h("span", { class: "mono" }, `${integer(buttons.length)} / ${integer(page.total)}`),
      );
      append(more, [button]);
    }
  };
  add(first);
  append(area, [h("div", { class: "findings-layout" }, h("div", { class: "finding-column" }, list, more), detail)]);
  buttons[0].setAttribute("aria-pressed", "true");
  await openFinding(detail, job, first.findings[0].finding_no);
}

async function openFinding(detail, job, no) {
  let data;
  try {
    data = await getJson(`/analyses/${encodeURIComponent(job.job_id)}/findings/${no}`, { evidence_limit: EVIDENCE });
  } catch (failure) {
    replace(detail, errorState(failure));
    return;
  }
  const { finding, evidence, relations } = data;
  const rows = h("tbody", {});
  const times = evidence.items.length && sameDay(evidence.items) ? utcTime : utcDateTime;
  const addRows = (items) => append(rows, [...items.map((e) => evidenceRow(e, times))]);
  addRows(evidence.items);
  const more = h("div", { class: "list-more" });
  const moreButton = (page) => {
    replace(more);
    if (page.next_offset === null) return;
    const button = h(
      "button",
      {
        type: "button",
        class: "btn btn-small",
        on: {
          click: async () => {
            button.disabled = true;
            try {
              const next = await getJson(`/analyses/${encodeURIComponent(job.job_id)}/findings/${no}`, {
                evidence_limit: EVIDENCE,
                evidence_offset: page.next_offset,
              });
              addRows(next.evidence.items);
              moreButton(next.evidence);
            } catch (failure) {
              replace(more, errorState(failure));
            }
          },
        },
      },
      t("findings.moreEvidence"),
      " ",
      h("span", { class: "mono" }, `${integer(rows.children.length)} / ${integer(page.total)}`),
    );
    append(more, [button]);
  };
  moreButton(evidence);

  replace(
    detail,
    h(
      "div",
      { class: "finding-top" },
      h(
        "div",
        { class: "finding-title" },
        h(
          "a",
          { class: "finding-group", href: `/olay-grubu?job=${encodeURIComponent(job.job_id)}&no=${finding.incident_no}` },
          t("findings.group", { n: finding.incident_no }),
        ),
        h("h2", {}, finding.description),
      ),
      h(
        "div",
        { class: "finding-score" },
        h("div", { class: "finding-points" }, score(finding.standalone_score)),
        h("div", { class: "finding-points-label" }, t("findings.standalone")),
      ),
    ),
    finding.importance ? h("p", { class: "finding-why" }, finding.importance) : null,
    h(
      "div",
      { class: "table-scroll finding-evidence" },
      h(
        "table",
        { class: "evidence-table" },
        h(
          "thead",
          {},
          h(
            "tr",
            {},
            ["role", "event", "time", "type", "severity"].map((key) => h("th", { scope: "col" }, t(`findings.${key}`))),
          ),
        ),
        rows,
      ),
    ),
    more,
    h(
      "div",
      { class: "finding-foot" },
      h(
        "div",
        {},
        h("h3", {}, t("findings.plugin")),
        h("p", { class: "finding-plugin" }, `${finding.plugin_name} ${finding.plugin_version}`),
        h("p", {}, h("a", { href: "/ayarlar" }, t("findings.pluginLink"))),
      ),
      h("div", {}, h("h3", {}, t("findings.relations")), h("p", { class: "finding-relations" }, relationText(finding.finding_no, relations))),
    ),
  );
}

function sameDay(items) {
  return items.every((e) => e.timestamp.slice(0, 10) === items[0].timestamp.slice(0, 10));
}

function evidenceRow(e, time) {
  const role = e.role === "contributing" ? "contributing" : "context";
  return h(
    "tr",
    {},
    h(
      "td",
      { class: "evidence-role", "data-role": role },
      h("span", { class: "role-mark", "aria-hidden": "true" }),
      t(`findings.${role}`),
    ),
    h("th", { scope: "row" }, e.event_id),
    h("td", {}, time(e.timestamp)),
    h("td", {}, e.event_type),
    h("td", {}, String(e.severity)),
  );
}

function relationText(no, relations) {
  if (!relations.items.length) return t("findings.noRelations");
  const lines = relations.items.map((r) => {
    const other = r.finding_a === no ? r.finding_b : r.finding_a;
    const gap = value(r.gap_seconds ?? "0");
    switch (r.type) {
      case "shared_evidence": {
        const rest = (r.shared_count ?? 0) - (r.shared_event_ids ?? []).length;
        const ids = (r.shared_event_ids ?? []).join(", ") + (rest > 0 ? ` +${integer(rest)}` : "");
        return t("findings.shared", { n: other, ids });
      }
      case "behavioral_sequence":
        return t("findings.sequence", { n: other, gap });
      case "repeated_critical_behavior":
        return t("findings.repeated", { n: other, gap });
      default:
        return t("findings.proximity", { n: other, gap });
    }
  });
  if (relations.total > relations.items.length) {
    lines.push(t("findings.moreRelations", { n: integer(relations.total - relations.items.length) }));
  }
  // Satırlar ayrı text node; aradaki satır sonu bizim, değerlerdeki görünmez karakter görünür (K-137).
  return lines.flatMap((line, i) => (i ? [document.createTextNode("\n"), line] : [line]));
}
