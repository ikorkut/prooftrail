// Analizler: bütün analizler (tekrarlar dahil); açılınca satır dökümü ve sorunlu satırlar.
// Satır kutuları en çok 60 satırda tek tek; daha fazlasında orantılı tek şerit (TASARIM §4.4).

import { getJson } from "../api.js";
import { append, h, replace, setVar } from "../dom.js";
import { integer, localDate, score } from "../format.js";
import { noticeBlock, noticeItems } from "../notices.js";
import { statusLabel } from "../rows.js";
import { emptySystem, errorState, load, pageHead, shell } from "../shell.js";
import { errorText, t } from "../sozluk.js";
import { visible } from "../visible.js";

const PAGE = 50;
const BOX_LIMIT = 60;
const ISSUE_PAGE = 20;
const CONCURRENT = 3;
// K-123: "Yeni sürüm" yeni olaydır (new_events içinde); kimliği başka içerikle kayıtlıydı.
const KINDS = [
  ["new", "plain_new", "New"],
  ["variant", "variant_events", "Variant"],
  ["reused", "reused_events", "Reused"],
  ["duplicate", "duplicate_rows", "Duplicate"],
  ["conflict", "conflict_rows", "Conflict"],
  ["invalid", "invalid_rows", "Invalid"],
];

export function render(root, params) {
  const main = shell(root, "analizler");
  const wanted = params.get("job");
  load(
    main,
    () => getJson("/analyses", { limit: PAGE }),
    (data) => {
      if (data.jobs.length === 0) {
        append(main, [emptySystem()]);
        return;
      }
      append(main, [pageHead(t("page.analizler.heading"), t("page.analizler.lead"))]);
      const list = h("section", { class: "job-list", "aria-label": t("analyses.list") });
      const more = h("div", { class: "list-more" });
      append(main, [list, more]);
      const results = resultLoader();
      let opened = false;
      const add = (page) => {
        for (const job of page.jobs) {
          const open = wanted ? job.job_id === wanted : !opened;
          append(list, [jobBlock(job, open, results)]);
          opened = opened || open;
        }
        replace(more);
        if (page.next_before) {
          const button = h(
            "button",
            {
              type: "button",
              class: "btn",
              on: {
                click: async () => {
                  button.disabled = true;
                  try {
                    add(await getJson("/analyses", { limit: PAGE, before: page.next_before }));
                  } catch (failure) {
                    replace(more, errorState(failure));
                  }
                },
              },
            },
            t("analyses.loadMore"),
          );
          append(more, [button]);
        }
      };
      add(data);
    },
  );
}

/** Tamamlanmış analizin sonuç metni ("1 olay grubu, 80,50"); en çok 3 istek aynı anda.
 *  Dönen söz grup sayısını verir (okunamazsa null); ayrıntıdaki düğme buna bakar. */
function resultLoader() {
  const queue = [];
  let running = 0;
  const next = () => {
    while (running < CONCURRENT && queue.length) {
      const [job, node, done] = queue.shift();
      running += 1;
      getJson("/incidents", { job_id: job.job_id, limit: 1, latest_only: false })
        .then((page) => {
          if (page.total === 0) node.textContent = t("analyses.noGroup");
          else {
            const key = page.total === 1 ? "analyses.oneGroup" : "analyses.manyGroups";
            node.textContent = t(key, { n: integer(page.total), score: score(page.incidents[0].score) });
          }
          done(page.total);
        })
        .catch(() => {
          node.textContent = "";
          done(null);
        })
        .finally(() => {
          running -= 1;
          next();
        });
    }
  };
  return (job, node) =>
    new Promise((done) => {
      queue.push([job, node, done]);
      next();
    });
}

function jobBlock(job, open, results) {
  const file = job.source_file ? job.source_file.filename : job.job_id;
  const result = h("span", { class: "job-result" });
  const groups = job.status === "completed" ? results(job, result) : Promise.resolve(0);
  if (job.status === "failed") result.textContent = t("analyses.noResult");
  const panelId = `job-${job.job_id}`;
  const mark = h("span", { class: "job-mark", "aria-hidden": "true" });
  const button = h(
    "button",
    { type: "button", class: "job-row", "aria-expanded": "false", "aria-controls": panelId },
    h(
      "span",
      { class: "job-name" },
      h("span", { class: "job-file" }, file),
      h("span", { class: "job-when" }, localDate(job.created_at)),
    ),
    statusLabel(job.status),
    result,
    mark,
  );
  const panel = h("div", { class: "job-panel", id: panelId, hidden: true });
  let built = false;
  const toggle = (state) => {
    button.setAttribute("aria-expanded", state ? "true" : "false");
    mark.textContent = state ? "\u2212" : "+";
    panel.hidden = !state;
    if (state && !built) {
      built = true;
      replace(panel, details(job, groups));
    }
  };
  button.addEventListener("click", () => toggle(button.getAttribute("aria-expanded") !== "true"));
  toggle(open);
  return h("div", { class: "job" }, button, panel);
}

function details(job, groups) {
  if (job.status === "failed") {
    const code = job.error && job.error.code ? job.error.code : "other";
    const text = errorText("jobError", code);
    return h(
      "div",
      { class: "job-failed" },
      h("h2", {}, text.title),
      h("p", {}, text.text),
      job.error && job.error.code ? h("p", { class: "state-code" }, t("analyses.errorCode", { code: job.error.code })) : null,
      job.error && job.error.detail ? h("p", { class: "state-code" }, job.error.detail) : null,
      h("a", { class: "btn", href: "/yeni-analiz" }, t("jobError.reupload")),
    );
  }
  if (job.status !== "completed" || !job.counters) {
    return h("p", { class: "job-pending" }, t("analyses.pending"));
  }
  const counters = { ...job.counters, plain_new: job.counters.new_events - (job.counters.variant_events ?? 0) };
  const issues = h("p", { class: "issue-text" });
  const more = h("div", {});
  loadIssues(job, issues, more, 0);
  return h(
    "div",
    { class: "job-details" },
    h("div", { class: "job-rows" }, h("h2", {}, t("analyses.dataRows", { n: integer(counters.data_rows) })), rowPicture(counters), legend(counters)),
    h(
      "div",
      { class: "job-issues" },
      noticeBlock(noticeItems(job.notices)),
      h("h2", {}, t("analyses.issues")),
      issues,
      more,
      groupsLink(job, groups),
    ),
  );
}

/** "Olay gruplarını aç" yalnız grup varsa (sayı okunamadıysa da gösterilir; sayfa kendisi söyler). */
function groupsLink(job, groups) {
  const node = h("p", { class: "job-link", hidden: true });
  groups.then((total) => {
    if (total === 0) return;
    replace(node, h("a", { class: "btn", href: `/olay-gruplari?job=${encodeURIComponent(job.job_id)}` }, t("analyses.openGroups")));
    node.hidden = false;
  });
  return node;
}

/** Satır başına kutu (en çok 60) ya da orantılı şerit; sıfır olmayan pay görünür kalır. */
function rowPicture(counters) {
  const total = counters.data_rows;
  const label = t("analyses.stripLabel", { n: integer(total) });
  if (total <= BOX_LIMIT) {
    const boxes = [];
    for (const [kind, field] of KINDS) {
      for (let i = 0; i < (counters[field] ?? 0); i += 1) boxes.push(h("span", { class: "row-box", "data-kind": kind }));
    }
    return h("div", { class: "row-boxes", role: "img", "aria-label": label }, boxes);
  }
  const strip = h("div", { class: "row-strip", role: "img", "aria-label": label });
  for (const [kind, field] of KINDS) {
    const n = counters[field] ?? 0;
    if (!n) continue;
    const part = h("span", { class: "row-part", "data-kind": kind });
    setVar(part, "--share", String(n / total));
    append(strip, [part]);
  }
  return strip;
}

function legend(counters) {
  return h(
    "div",
    { class: "row-kinds" },
    KINDS.filter(([, field]) => counters[field]).map(([kind, field, name]) =>
      h(
        "span",
        { class: "legend-item" },
        h("span", { class: "row-box row-box-small", "data-kind": kind, "aria-hidden": "true" }),
        t(`analyses.legend${name}`, { n: integer(counters[field]) }),
      ),
    ),
  );
}

async function loadIssues(job, node, more, offset) {
  let page;
  try {
    page = await getJson(`/analyses/${encodeURIComponent(job.job_id)}/issues`, { limit: ISSUE_PAGE, offset });
  } catch (failure) {
    replace(more, errorState(failure));
    return;
  }
  if (page.total === 0) {
    node.textContent = t("analyses.noIssues");
    return;
  }
  const blocks = [];
  let line = null;
  for (const issue of page.issues) {
    if (issue.line !== line) {
      line = issue.line;
      blocks.push(
        issue.event_id
          ? t("analyses.issueLine", { line: issue.line, id: issue.event_id })
          : t("analyses.issueLineNoId", { line: issue.line }),
      );
    }
    blocks.push(issue.field ? `${issue.field.padEnd(10)} ${issue.code}` : issue.code);
  }
  // Kimlikler görünür biçimde (K-137); satırlar arasındaki satır sonu bizim.
  node.textContent = (node.textContent ? node.textContent + "\n" : "") + blocks.map(visible).join("\n");
  replace(more);
  if (page.next_offset !== null) {
    append(more, [
      h(
        "button",
        { type: "button", class: "btn btn-small", on: { click: () => loadIssues(job, node, more, page.next_offset) } },
        t("analyses.moreIssues"),
      ),
    ]);
  }
}
