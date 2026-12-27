// Genel bakış: en yüksek riskli olay grupları (tekrarlanan analizler gizli, TASARIM §4.6)
// ve son analizler.

import { getJson } from "../api.js";
import { h } from "../dom.js";
import { integer, localDate } from "../format.js";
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
        main.append(emptySystem());
        return;
      }
      const hiddenRepeats = everything.total > incidents.total;
      if (incidents.total === 0) {
        main.append(pageHead(t("page.genel-bakis.headingNone"), t("page.genel-bakis.leadNone")));
      } else {
        main.append(
          pageHead(t("page.genel-bakis.heading", { n: integer(incidents.total) }), t("page.genel-bakis.lead")),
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
        );
      }
      main.append(recent(jobs.jobs));
    },
  );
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
              h("td", { class: "recent-issues" }, issuesText(job.counters)),
              h("td", { class: "recent-status" }, statusLabel(job.status)),
            ),
          ),
        ),
      ),
    ),
    h("p", { class: "section-link" }, h("a", { href: "/analizler" }, t("recent.all"))),
  );
}

