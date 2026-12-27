// Yeni analiz: menüsüz tek sayfa. Yalnız gerçek durumlar (TASARIM §4.7): Sırada, Analiz
// ediliyor, Tamamlandı, Başarısız. Uydurma yüzde ya da adım yok; durum her saniye okunur.

import { ApiFailure, getJson, upload } from "../api.js";
import { h, replace } from "../dom.js";
import { integer, score } from "../format.js";
import { lamp } from "../lamp.js";
import { noticeBlock, noticeItems } from "../notices.js";
import { errorState, logo } from "../shell.js";
import { errorText, t } from "../sozluk.js";

const POLL_MS = 1000;
const SAMPLE = { url: "/static/ornek/guide_7rows.csv", name: "guide_7rows.csv" };
const STEPS = ["queued", "running", "completed"];

export function render(root) {
  document.title = `${t("page.yeni-analiz.title")} · ${t("app.name")}`;
  const area = h("div", { class: "upload-area" });
  const limits = h("span", { class: "drop-limits" });
  const stage = h(
    "div",
    { class: "stage" },
    h(
      "div",
      { class: "stage-top" },
      h("div", { class: "brand stage-brand" }, logo("brand-logo", 32), h("div", { class: "brand-name" }, t("app.name"))),
      h("a", { class: "stage-back", href: "/" }, t("upload.back")),
    ),
    h(
      "main",
      { class: "stage-main", id: "top" },
      h(
        "div",
        { class: "stage-head" },
        h("h1", {}, t("page.yeni-analiz.heading")),
        h("p", {}, t("page.yeni-analiz.lead")),
      ),
      area,
    ),
    h("p", { class: "stage-foot" }, t("upload.local")),
  );
  replace(root, stage);
  lamp(stage, "yeni-analiz");

  let timer = null;
  const stop = () => {
    if (timer !== null) clearTimeout(timer);
    timer = null;
  };

  function idle() {
    stop();
    const input = h("input", {
      type: "file",
      accept: ".csv,.json",
      "aria-label": t("upload.choose"),
      on: {
        change: () => {
          const file = input.files && input.files[0];
          if (file) start(file, file.name);
        },
      },
    });
    const drop = h(
      "label",
      {
        class: "drop",
        on: {
          dragenter: () => drop.classList.add("dragging"),
          dragleave: () => drop.classList.remove("dragging"),
          drop: () => drop.classList.remove("dragging"),
        },
      },
      h("span", { class: "drop-tab", "aria-hidden": "true" }),
      h("span", { class: "drop-title" }, t("upload.drop")),
      limits,
      input,
    );
    const sample = h(
      "button",
      { type: "button", class: "btn", on: { click: () => startSample() } },
      t("upload.sample"),
    );
    replace(area, h("div", { class: "upload-idle" }, drop, sample));
  }

  async function startSample() {
    let blob;
    try {
      const response = await fetch(SAMPLE.url, { cache: "no-store" });
      if (!response.ok) throw new ApiFailure(response.status, "NOT_FOUND", "");
      blob = await response.blob();
    } catch (failure) {
      showError(failure instanceof ApiFailure ? failure : new ApiFailure(0, "NETWORK", ""));
      return;
    }
    start(blob, SAMPLE.name);
  }

  function progress(name) {
    const steps = STEPS.map((status) =>
      h(
        "li",
        { "data-step": status },
        h("div", { class: "step-mark", "aria-hidden": "true" }, h("span", { class: "step-line" }), h("span", { class: "step-dot" })),
        h("span", { class: "step-name" }, t(`status.${status}`)),
      ),
    );
    const status = h("p", { class: "busy-status" });
    const after = h("div", { class: "busy-after" });
    const box = h(
      "div",
      { class: "busy", "aria-live": "polite" },
      h("div", { class: "busy-file" }, name),
      h("ol", { class: "steps", "aria-label": t("upload.steps") }, steps),
      status,
      after,
    );
    replace(area, box);
    return {
      box,
      status,
      after,
      set(current) {
        box.dataset.status = current;
        const at = current === "failed" ? 2 : STEPS.indexOf(current);
        steps.forEach((li, i) => {
          li.dataset.state = i < at ? "past" : i === at ? "now" : "next";
          if (i === 2) {
            li.lastChild.textContent = t(`status.${current === "failed" ? "failed" : "completed"}`);
          }
        });
      },
    };
  }

  async function start(file, name) {
    stop();
    const view = progress(name);
    view.status.textContent = t("upload.sending");
    let job;
    try {
      job = await upload(file, name);
    } catch (failure) {
      showError(failure);
      return;
    }
    view.status.textContent = "";
    view.set(job.status);
    poll(view, job.job_id);
  }

  async function poll(view, jobId) {
    let job;
    try {
      job = await getJson(`/analyses/${encodeURIComponent(jobId)}`);
    } catch (failure) {
      view.status.textContent = t("upload.pollLost");
      replace(view.after, errorState(failure, { retry: () => poll(view, jobId) }));
      return;
    }
    view.status.textContent = "";
    view.after.replaceChildren();
    view.set(job.status);
    if (job.status === "completed") {
      await finished(view, job);
    } else if (job.status === "failed") {
      failed(view, job);
    } else {
      timer = setTimeout(() => poll(view, jobId), POLL_MS);
    }
  }

  async function finished(view, job) {
    const lines = [];
    let link = h("a", { class: "btn btn-solid", href: `/analizler?job=${encodeURIComponent(job.job_id)}` }, t("upload.openAnalysis"));
    try {
      const page = await getJson("/incidents", { job_id: job.job_id, limit: 1, latest_only: false });
      if (page.total > 0) {
        const top = page.incidents[0];
        lines.push(
          t("upload.found", {
            n: integer(page.total),
            score: score(top.score),
            level: t(`levelLower.${top.level}`),
          }),
        );
        link = h(
          "a",
          {
            class: "btn btn-solid",
            href: `/olay-grubu?job=${encodeURIComponent(job.job_id)}&no=${top.incident_no}`,
          },
          t("upload.openIncident"),
        );
      } else {
        lines.push(t("upload.none"));
      }
    } catch {
      // Sonuç satırı yazılamadıysa yalnız sayaçlar ve analiz bağlantısı kalır.
    }
    const c = job.counters ?? {};
    lines.push(
      t("upload.counts", {
        new: integer(c.new_events ?? 0),
        duplicates: integer(c.duplicate_rows ?? 0),
        invalid: integer(c.invalid_rows ?? 0),
      }),
    );
    if (c.reused_events) lines.push(t("upload.reused", { n: integer(c.reused_events) }));
    if (c.conflict_rows) lines.push(t("upload.conflicts", { n: integer(c.conflict_rows) }));
    // K-123: grup çıkmasa da uyarılar burada görünür.
    const notices = noticeBlock(noticeItems(job.notices));
    replace(view.after, h("div", { class: "busy-done" }, h("p", {}, lines.join(" ")), notices, link));
    view.status.textContent = "";
  }

  function failed(view, job) {
    const code = job.error && job.error.code ? job.error.code : "other";
    const text = errorText("jobError", code);
    replace(
      view.after,
      h(
        "div",
        { class: "busy-failed", role: "alert" },
        h("h2", {}, text.title),
        h("p", {}, text.text),
        job.error && job.error.code ? h("p", { class: "state-code" }, job.error.code) : null,
        job.error && job.error.detail ? h("p", { class: "state-code" }, job.error.detail) : null,
        h("button", { type: "button", class: "btn", on: { click: idle } }, t("jobError.reupload")),
      ),
    );
  }

  function showError(failure) {
    stop();
    const again = h("button", { type: "button", class: "btn", on: { click: idle } }, t("upload.again"));
    replace(area, errorState(failure, { action: again }));
  }

  idle();
  getJson("/settings")
    .then((settings) => {
      limits.textContent = t("upload.limits", { mb: integer(settings.limits.max_upload_mb) });
      stage.dataset.ready = "true"; // ölçüm: scripts/measure_pages.py
    })
    .catch(() => {
      limits.textContent = t("upload.limits", { mb: "?" });
    });
}
