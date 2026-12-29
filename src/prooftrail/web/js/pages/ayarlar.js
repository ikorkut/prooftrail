// Ayarlar: yalnız okunur, güvenli alanlar (K-121). Karar 1 (b): eklenti açıklaması yok.

import { getJson } from "../api.js";
import { append, h, setVar } from "../dom.js";
import { integer, percent, value } from "../format.js";
import { load, pageHead, shell } from "../shell.js";
import { t } from "../sozluk.js";

export function render(root) {
  const main = shell(root, "ayarlar");
  const lead = h(
    "span",
    {},
    t("page.ayarlar.leadBefore"),
    h("span", { class: "mono" }, t("page.ayarlar.leadFile")),
    t("page.ayarlar.leadAfter"),
  );
  append(main, [pageHead(t("page.ayarlar.heading"), lead)]);
  load(
    main,
    () => getJson("/settings"),
    (s) => {
      append(main, [
        h(
          "div",
          { class: "settings-grid" },
          h(
            "section",
            {},
            h("h2", {}, t("settings.rules")),
            facts([
              ["threshold", t("settings.thresholdValue", { n: integer(s.analysis.failed_login_threshold) })],
              ["window", t("settings.seconds", { n: integer(s.analysis.window_seconds) })],
              ["correlation", t("settings.seconds", { n: integer(s.analysis.correlation_window_seconds) })],
              ["fileThreshold", t("settings.filesValue", { n: integer(s.analysis.file_change_threshold) })],
              ["fileWindow", t("settings.seconds", { n: integer(s.analysis.file_change_window_seconds) })],
              ["escalationSources", t("settings.sourcesValue", { n: integer(s.analysis.escalation_min_sources) })],
              ["escalationWindow", t("settings.seconds", { n: integer(s.analysis.escalation_window_seconds) })],
              ["webErrorThreshold", t("settings.webErrorsValue", { n: integer(s.analysis.web_error_threshold) })],
              ["webErrorWindow", t("settings.seconds", { n: integer(s.analysis.web_error_window_seconds) })],
              ["serviceAccounts", t("settings.accountsValue", { n: integer(s.analysis.service_accounts.length) })],
              ["newAccountWindow", t("settings.seconds", { n: integer(s.analysis.new_account_window_seconds) })],
              ["upload", t("settings.megabytes", { n: integer(s.limits.max_upload_mb) })],
              ["queue", integer(s.limits.max_queued_jobs)],
              ["report", t("settings.megabytes", { n: integer(s.limits.max_report_mb) })],
            ]),
          ),
          h(
            "section",
            {},
            h("h2", {}, t("settings.plugins")),
            h(
              "div",
              { class: "plugin-list" },
              s.plugins.map((p) =>
                h(
                  "div",
                  { class: "plugin" },
                  h("span", { class: "plugin-name" }, p.name),
                  h("span", { class: "plugin-state" }, h("span", { class: "plugin-dot", "aria-hidden": "true" }), t("settings.enabled", { version: p.version })),
                ),
              ),
            ),
          ),
          h("section", {}, h("h2", {}, t("settings.levels")), h("p", { class: "settings-note" }, t("settings.levelsNote")), levels(s.risk)),
          h(
            "section",
            {},
            h("h2", {}, t("settings.app")),
            facts([
              ["language", t("settings.languageValue")],
              ["address", location.host],
            ]),
            h(
              "dl",
              { class: "facts facts-long" },
              long(t("settings.fingerprint"), s.config_hash),
              long(t("settings.ruleSet"), s.rule_set_version.split(",").join(", ")),
              long(t("settings.riskModel"), s.risk.model_version),
            ),
          ),
        ),
      ]);
    },
  );
}

function facts(items) {
  return h(
    "dl",
    { class: "facts" },
    items.map(([key, text]) =>
      h(
        "div",
        { class: "fact" },
        h("dt", {}, h("span", { class: "fact-name" }, t(`settings.${key}`)), h("span", { class: "fact-note" }, t(`settings.${key}Note`))),
        h("dd", {}, text),
      ),
    ),
  );
}

function long(term, text) {
  return h("div", { class: "fact fact-long" }, h("dt", {}, term), h("dd", {}, text));
}

/** 0 - orta - yüksek - 100 çizgisi; sınırlar ayardan. */
function levels(risk) {
  const bar = h(
    "div",
    { class: "levels", role: "img", "aria-label": t("settings.levelsLabel", { medium: value(risk.medium_from), high: value(risk.high_from) }) },
    h("span", { class: "level-band level-low", "aria-hidden": "true" }),
    h("span", { class: "level-band level-medium", "aria-hidden": "true" }),
    h("span", { class: "level-band level-high", "aria-hidden": "true" }),
    [
      ["0", "0%"],
      [value(risk.medium_from), percent(risk.medium_from)],
      [value(risk.high_from), percent(risk.high_from)],
      ["100", "100%"],
    ].map(([label, at]) => {
      const tick = h("span", { class: "level-tick", "aria-hidden": "true" }, h("span", { class: "level-number" }, label));
      setVar(tick, "--at", at);
      return tick;
    }),
    h("span", { class: "level-name level-name-low", "aria-hidden": "true" }, t("level.low")),
    h("span", { class: "level-name level-name-medium", "aria-hidden": "true" }, t("level.medium")),
    h("span", { class: "level-name level-name-high", "aria-hidden": "true" }, t("level.high")),
  );
  setVar(bar, "--medium", percent(risk.medium_from));
  setVar(bar, "--high", percent(risk.high_from));
  return h("div", { class: "levels-wrap" }, bar);
}
