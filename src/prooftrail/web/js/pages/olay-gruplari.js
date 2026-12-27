// Olay grupları: bütün gruplar, puana göre, sayfalı. Tekrarlanan analizler gizli (karar 6);
// ?job= ile yalnız bir analizin grupları (hepsi).

import { getJson } from "../api.js";
import { append, h, replace } from "../dom.js";
import { integer } from "../format.js";
import { incidentRow, markLegend } from "../rows.js";
import { errorState, load, notice, pageHead, shell } from "../shell.js";
import { t } from "../sozluk.js";

const PAGE = 20;

export function render(root, params) {
  const main = shell(root, "olay-gruplari");
  const jobId = params.get("job");
  const query = jobId ? { job_id: jobId, latest_only: false } : { latest_only: true };
  load(
    main,
    () =>
      Promise.all([
        getJson("/incidents", { ...query, limit: PAGE, offset: 0 }),
        jobId ? getJson(`/analyses/${encodeURIComponent(jobId)}`) : getJson("/incidents", { limit: 1, latest_only: false }),
      ]),
    ([first, other]) => {
      if (jobId) {
        const file = other.source_file ? other.source_file.filename : jobId;
        append(main, [
          pageHead(
            t("groups.ofJob", { file }),
            t("groups.ofJobLead"),
            h("p", { class: "lead-link" }, h("a", { href: "/olay-gruplari" }, t("groups.allGroups"))),
          ),
        ]);
      } else {
        const hidden = other.total > first.total;
        append(main, [
          pageHead(
            t("page.olay-gruplari.heading"),
            t("page.olay-gruplari.lead"),
            hidden
              ? h("p", { class: "lead-link" }, t("rows.hidden"), " ", h("a", { href: "/analizler" }, t("rows.hiddenLink")))
              : null,
          ),
        ]);
      }
      if (first.total === 0) {
        append(main, [notice(t("rows.none"), t("rows.noneText"))]);
        return;
      }
      const list = h("section", { class: "incident-list", "aria-label": t("rows.label") });
      const foot = h("div", { class: "list-foot" }, markLegend());
      const more = h("div", { class: "list-more" });
      append(main, [list, foot, more]);
      const add = (page) => {
        append(list, [...page.incidents.map(incidentRow)]);
        replace(more);
        if (page.next_offset !== null) {
          const button = h(
            "button",
            {
              type: "button",
              class: "btn",
              on: {
                click: async () => {
                  button.disabled = true;
                  try {
                    add(await getJson("/incidents", { ...query, limit: PAGE, offset: page.next_offset }));
                  } catch (failure) {
                    replace(more, errorState(failure));
                  }
                },
              },
            },
            t("rows.showMore"),
            " ",
            h("span", { class: "mono" }, `${integer(list.children.length)} / ${integer(page.total)}`),
          );
          append(more, [button]);
        }
      };
      add(first);
    },
  );
}
