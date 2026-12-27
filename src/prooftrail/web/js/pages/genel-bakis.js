// Genel bakış: en yüksek riskli olay grupları (tekrarlanan analizler gizli, TASARIM §4.6)
// ve son analizler.

import { getJson } from "../api.js";
import { append, h } from "../dom.js";
import { integer, localDate } from "../format.js";
import { noticeBlock, noticeItems, shortNotices } from "../notices.js";
import { eventsText, incidentRow, issuesText, markLegend, statusLabel } from "../rows.js";
import { emptySystem, load, pageHead, shell } from "../shell.js";
import { t } from "../sozluk.js";

const TOP = 5;
const RECENT = 5;

export function render(root) {
  const main = shell(root, "genel-bakis");
  load(
    main,
    () =>
      Promise.all([
        getJson("/analyses", { limit: RECENT }),
        getJson("/incidents", { limit: TOP, latest_only: true }),
        getJson("/incidents", { limit: 1, latest_only: false }),
      ]),
    ([jobs, incidents, everything]) => {
      if (jobs.jobs.length === 0) {
        append(main, [emptySystem()]);
        return;
      }
      const hiddenRepeats = everything.total > incidents.total;
      const notices = latestNotices(jobs.jobs[0]);
      if (incidents.total === 0) {
        append(main, [pageHead(t("page.genel-bakis.headingNone"), t("page.genel-bakis.leadNone")), notices]);
      } else {
        append(main, [
          pageHead(t("page.genel-bakis.heading", { n: integer(incidents.total) }), t("page.genel-bakis.lead")),
          notices,
          h(
            "section",
            { class: "incident-list", "aria-label": t("rows.label") },
            incidents.incidents.map(incidentRow),
            h(
              "div",
              { class: "list-foot" },
              markLegend(),
              h(
                "span",
                { class: "list-links" },
                hiddenRepeats ? [t("rows.hidden"), " ", h("a", { href: "/analizler" }, t("rows.hiddenLink"))] : null,
                incidents.total > TOP
                  ? h("a", { href: "/olay-gruplari" }, t("rows.all", { n: integer(incidents.total) }))
                  : null,
              ),
            ),
          ),
        ]);
      }
      append(main, [recent(jobs.jobs)]);
    },
  );
}

/** K-123: son analizin uyarıları, grup çıkmasa da (ör. kritik satır çakışma yüzünden girmediyse). */
function latestNotices(job) {
  const items = noticeItems(job.notices);
  if (!items.length) return null;
  return h(
    "section",
    { class: "latest-notices", "aria-label": t("notice.label") },
    h("h2", {}, h("a", { href: `/analizler?job=${encodeURIComponent(job.job_id)}` }, t("notice.latest", { file: job.source_file ? job.source_file.filename : job.job_id }))),
    noticeBlock(items),
  );
}

function noticeSpan(part) {
  return h("span", { class: part.attention ? "short-notice short-notice-attention" : "short-notice" }, part.text);
}

function recent(jobs) {
  return h(
    "section",
    { class: "recent" },
    h("h2", {}, t("recent.title")),
    h(
      "div",
      { class: "table-scroll" },
      h(
        "table",
        { class: "recent-table" },
        h(
          "tbody",
          {},
          jobs.map((job) =>
            h(
              "tr",
              {},
              h(
                "th",
                { scope: "row" },
                h("a", { href: `/analizler?job=${encodeURIComponent(job.job_id)}` }, job.source_file ? job.source_file.filename : job.job_id),
              ),
              h("td", { class: "recent-when" }, localDate(job.created_at)),
              h("td", { class: "recent-events" }, eventsText(job.counters)),
              h("td", { class: "recent-issues" }, issuesText(job.counters), shortNotices(job.notices).map(noticeSpan)),
              h("td", { class: "recent-status" }, statusLabel(job.status)),
            ),
          ),
        ),
      ),
    ),
    h("p", { class: "section-link" }, h("a", { href: "/analizler" }, t("recent.all"))),
  );
}

