// Analiz seçici (Bulgular, Raporlar): tamamlanmış analizler tek bir açılır listede, en yeni
// üstte; ?job= adreste. Aynı ad ve dakika çakışırsa saniye de yazılır (proje sahibinin isteği).

import { getJson } from "./api.js";
import { h } from "./dom.js";
import { localDate } from "./format.js";
import { t } from "./sozluk.js";

const SCAN = 50;

/**
 * Tamamlanmış analizleri getirir (en yeni üstte); adresteki ?job= listede yoksa o da eklenir.
 * Dönen { jobs, current } ; analiz yoksa jobs boş.
 */
export async function completedJobs(wanted) {
  const page = await getJson("/analyses", { limit: SCAN });
  let jobs = page.jobs.filter((job) => job.status === "completed");
  let current = jobs.find((job) => job.job_id === wanted) ?? null;
  if (wanted && !current) {
    current = await getJson(`/analyses/${encodeURIComponent(wanted)}`);
    jobs = [current, ...jobs];
  }
  jobs.sort((a, b) => (a.created_at < b.created_at ? 1 : a.created_at > b.created_at ? -1 : 0));
  return { jobs, current: current ?? jobs[0] ?? null };
}

function fileName(job) {
  return job.source_file ? job.source_file.filename : job.job_id;
}

/** "guide_7rows.csv, 27 Aralık 2026, 18:00"; ad ve dakika başka bir analizle aynıysa saniyeyle. */
export function jobLabels(jobs) {
  const short = jobs.map((job) => `${fileName(job)}, ${localDate(job.created_at)}`);
  const seen = new Map();
  for (const label of short) seen.set(label, (seen.get(label) ?? 0) + 1);
  return jobs.map((job, i) =>
    seen.get(short[i]) > 1 ? `${fileName(job)}, ${localDate(job.created_at, true)}` : short[i],
  );
}

/** Açılır liste; seçim değişince adres güncellenir ve onPick çağrılır. */
export function picker(jobs, current, onPick) {
  const labels = jobLabels(jobs);
  const select = h(
    "select",
    {
      id: "picker-select",
      class: "picker-select",
      on: {
        change: () => {
          const job = jobs.find((j) => j.job_id === select.value);
          if (!job) return;
          const url = new URL(location.href);
          url.searchParams.set("job", job.job_id);
          history.replaceState(null, "", url.pathname + url.search);
          onPick(job);
        },
      },
    },
    jobs.map((job, i) => h("option", { value: job.job_id }, labels[i])),
  );
  select.value = current.job_id;
  return h(
    "div",
    { class: "picker" },
    h("label", { class: "picker-label", for: "picker-select" }, t("picker.label")),
    select,
  );
}
