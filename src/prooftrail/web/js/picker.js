// Analiz seçici (Bulgular, Raporlar): son tamamlanmış analizler düğme olarak; ?job= adreste.

import { getJson } from "./api.js";
import { h } from "./dom.js";
import { localDate } from "./format.js";
import { t } from "./sozluk.js";

const SHOWN = 6;
const SCAN = 50;

/**
 * Tamamlanmış analizleri getirir; adresteki ?job= listede yoksa o da eklenir.
 * Dönen { jobs, current } ; analiz yoksa jobs boş.
 */
export async function completedJobs(wanted) {
  const page = await getJson("/analyses", { limit: SCAN });
  let jobs = page.jobs.filter((job) => job.status === "completed").slice(0, SHOWN);
  let current = jobs.find((job) => job.job_id === wanted) ?? null;
  if (wanted && !current) {
    current = await getJson(`/analyses/${encodeURIComponent(wanted)}`);
    jobs = [current, ...jobs.slice(0, SHOWN - 1)];
  }
  return { jobs, current: current ?? jobs[0] ?? null };
}

/** Düğmeler; seçim değişince adres güncellenir ve onPick çağrılır. */
export function picker(jobs, current, onPick) {
  const buttons = jobs.map((job) =>
    h(
      "button",
      {
        type: "button",
        class: "opt opt-file",
        "aria-pressed": job.job_id === current.job_id ? "true" : "false",
        title: localDate(job.created_at),
        on: {
          click: () => {
            for (const b of buttons) b.setAttribute("aria-pressed", b === buttons[jobs.indexOf(job)] ? "true" : "false");
            const url = new URL(location.href);
            url.searchParams.set("job", job.job_id);
            history.replaceState(null, "", url.pathname + url.search);
            onPick(job);
          },
        },
      },
      job.source_file ? job.source_file.filename : job.job_id,
    ),
  );
  return h(
    "div",
    { class: "picker", role: "group", "aria-labelledby": "picker-label" },
    h("span", { class: "picker-label", id: "picker-label" }, t("picker.label")),
    buttons,
  );
}
