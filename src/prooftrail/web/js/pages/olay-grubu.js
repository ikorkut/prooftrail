// Olay grubu: iz, puan, sinyali çıkar ve Özet / Analiz / Kanıt katmanları.
// Hiçbir puan burada hesaplanmaz: score, score_without ve level_without API'den gelir
// (TASARIM §4.5); "X puan düşerdi" farkı bu iki metinden kesin olarak çıkarılır.
// İşaretler yalnız API'nin mark alanından (§4.2): olay türü yalnız okunur ad içindir.

import { getJson } from "../api.js";
import { append, h, replace, setVar } from "../dom.js";
import {
  difference,
  eventLabel,
  integer,
  percent,
  score,
  utcDateTime,
  utcTime,
  value,
} from "../format.js";
import { groupInvisible, groupNotice } from "../notices.js";
import { errorState, load, shell } from "../shell.js";
import { t } from "../sozluk.js";

const MAX_SEVERITY = 4;
const SIGNALS = ["S", "F", "Q"];
// Bir sinyal çıkarılınca soluklaşan bulgular (signal_type).
const SIGNAL_TYPE = { F: "frequency", Q: "sequence" };

export function render(root, params) {
  const main = shell(root, "olay-grubu");
  const jobId = params.get("job");
  const no = Number(params.get("no"));
  if (!jobId || !Number.isInteger(no) || no < 1) {
    append(main, [errorState({ code: "NOT_FOUND" })]);
    return;
  }
  load(
    main,
    () =>
      Promise.all([
        getJson(`/analyses/${encodeURIComponent(jobId)}/incidents/${no}`),
        getJson("/settings"),
      ]),
    ([detail, settings]) => draw(main, detail, settings),
  );
}

function draw(main, detail, settings) {
  const { job, incident, components, trail, findings, relations } = detail;
  document.title = `${t("incident.title", { n: incident.incident_no })} · ${t("app.name")}`;
  const sameDay = incident.first_ts.slice(0, 10) === incident.last_ts.slice(0, 10);
  const time = sameDay ? utcTime : utcDateTime;

  // --- üst satır ve başlık --------------------------------------------------------------------
  const meta = h(
    "div",
    { class: "incident-meta" },
    h("span", {}, t("incident.title", { n: incident.incident_no })),
    h("span", {}, job.filename),
    h("span", {}, `${incident.actor} / ${incident.asset_id}`),
    h(
      "span",
      {},
      t("incident.range", {
        from: utcDateTime(incident.first_ts),
        to: sameDay ? utcTime(incident.last_ts) : utcDateTime(incident.last_ts),
      }),
    ),
  );
  const scoreValue = h("span", { class: "score-value" });
  const scoreLevel = h("span", { class: "score-level" });
  const fill = h("div", { class: "score-fill" });
  const note = h("div", { class: "score-note" });
  const bar = h(
    "div",
    { class: "score-bar", "aria-hidden": "true" },
    h("div", { class: "score-track" }),
    h("div", { class: "score-tick score-tick-medium" }),
    h("div", { class: "score-tick score-tick-high" }),
    fill,
  );
  setVar(bar, "--medium-from", percent(settings.risk.medium_from));
  setVar(bar, "--high-from", percent(settings.risk.high_from));
  const head = h(
    "header",
    { class: "incident-head" },
    h("h1", { class: "title" }, incident.headline),
    h(
      "div",
      { class: "score-box", "aria-live": "polite" },
      h("div", { class: "score-line" }, scoreValue, scoreLevel),
      bar,
      note,
      // K-132: aşağıdaki "Aynı makinede başka gruplar" bölümüne kısa yol (yalnızca gösterim)
      detail.same_asset.total
        ? h("a", { class: "score-near", href: "#near" }, t("incident.nearLink", { n: integer(detail.same_asset.total) }))
        : null,
    ),
  );

  // --- iz -------------------------------------------------------------------------------------
  const columns = trailColumns(trail);
  const grid = h("div", { class: "trail-events", "data-days": sameDay ? "one" : "many" });
  columns.forEach((column, i) => {
    const next = columns[i + 1];
    const last = i === columns.length - 1;
    if (column.hidden) {
      append(grid, [
        h(
          "div",
          { class: "ev ev-hidden" },
          h("div", { class: "ev-time" }, "\u00a0"),
          h("div", { class: "ev-mark", "aria-hidden": "true" }, h("span", { class: "ev-line" })),
          h("div", { class: "ev-label ev-more" }, t("incident.moreEvents", { n: integer(column.hidden) })),
        ),
      ]);
      return;
    }
    const e = column.event;
    append(grid, [
      h(
        "div",
        {
          class: "ev",
          "data-mark": e.mark,
          "data-next": next && !next.hidden ? next.event.mark : null,
          "data-last": last ? "true" : null,
        },
        h("div", { class: "ev-time" }, time(e.timestamp)),
        h(
          "div",
          { class: "ev-mark", "aria-hidden": "true" },
          h("span", { class: "ev-line" }),
          h("span", { class: "ev-dot" }),
        ),
        h("span", { class: "visually-hidden" }, markText(e.mark)),
        h("div", { class: "ev-label" }, eventLabel(e.event_type)),
        h(
          "div",
          { class: "ev-ids" },
          `${e.event_id} ${e.source}`,
          h("br"),
          e.event_type,
          h("br"),
          h("span", { class: "ev-sev" }, t("incident.severity", { n: e.severity })),
        ),
      ),
    ]);
  });

  const bars = h("div", { class: "trail-findings" });
  for (const finding of findings.items) {
    const span = findingSpan(columns, finding.finding_no);
    const shared = relations.items.filter(
      (r) => r.type === "shared_evidence" && r.finding_b === finding.finding_no,
    );
    const barNode = h(
      "div",
      { class: "finding-bar", "data-signal": finding.signal_type },
      h("span", { class: "finding-no" }, t("incident.finding", { n: finding.finding_no })),
      " ",
      finding.description,
      shared.map((r) => [
        " ",
        t("incident.sharedWith", { n: r.finding_a }),
        " ",
        h("span", { class: "mono" }, sharedIds(r)),
      ]),
    );
    setVar(barNode, "--from", String(span.from + 1));
    setVar(barNode, "--to", String(span.to + 2));
    if (span.to === columns.length - 1) barNode.dataset.toEnd = "true";
    append(bars, [barNode]);
  }
  const scroll = h("div", { class: "trail-scroll" }, h("div", { class: "trail-inner" }, grid, bars));
  setVar(scroll, "--cols", String(columns.length));

  const extra = [];
  if (findings.total > findings.items.length) {
    extra.push(
      h(
        "a",
        { href: `/bulgular?job=${encodeURIComponent(job.job_id)}` },
        t("incident.moreFindings", { n: integer(findings.total - findings.items.length) }),
      ),
    );
  }
  const legend = h(
    "div",
    { class: "trail-legend" },
    ["other", "sequence", "critical"].map((mark) =>
      h(
        "span",
        { class: "legend-item", "data-mark": mark },
        h("span", { class: "ev-dot", "aria-hidden": "true" }),
        markText(mark),
      ),
    ),
    extra,
  );

  const options = [["none", "incident.removeNone"], ...SIGNALS.map((k) => [k, `incident.remove${k}`])];
  const buttons = options.map(([key, label]) =>
    h(
      "button",
      {
        type: "button",
        class: "opt",
        "aria-pressed": key === "none" ? "true" : "false",
        on: { click: () => pick(key) },
      },
      t(label),
    ),
  );
  const remove = h(
    "div",
    { class: "remove-bar", role: "group", "aria-labelledby": "remove-label" },
    h("span", { class: "remove-label", id: "remove-label" }, t("incident.removeLabel")),
    buttons,
  );

  const trailSection = h(
    "section",
    { class: "trail", "aria-label": t("incident.trail") },
    remove,
    scroll,
    legend,
  );

  // --- katmanlar --------------------------------------------------------------------------------
  const layers = tabs(
    [
      ["summary", t("incident.tabSummary"), () => summary(detail)],
      ["analysis", t("incident.tabAnalysis"), () => analysis(components)],
      ["evidence", t("incident.tabEvidence"), () => evidence(detail)],
    ],
    t("incident.tabs"),
  );

  // K-123 (karar 3-A): bu grubun aktörü ve varlığıyla eşleşen, analize girmemiş satırlar.
  // K-137: aktör ya da varlık adında görünmez karakter varsa bilgi.
  append(main, [meta, head, groupNotice(detail.excluded), groupInvisible(incident.actor, incident.asset_id), trailSection, layers, sameAsset(detail)]);

  function pick(key) {
    buttons.forEach((b, i) => b.setAttribute("aria-pressed", options[i][0] === key ? "true" : "false"));
    if (key === "none") {
      delete main.dataset.without;
      show(incident.score, incident.level, levelNote(incident.level, settings));
      return;
    }
    main.dataset.without = key;
    const c = components[key];
    const drop = difference(incident.score, c.score_without);
    const same = /^-?0(\.0*)?$/.test(drop);
    show(
      c.score_without,
      c.level_without,
      same ? t(`incident.same${key}`) : t(`incident.drop${key}`, { n: score(drop) }),
    );
  }

  function show(points, levelCode, text) {
    scoreValue.textContent = score(points);
    scoreLevel.textContent = t("risk", { level: t(`level.${levelCode}`) });
    main.dataset.level = levelCode;
    setVar(fill, "--score-pct", percent(points));
    note.textContent = text;
  }

  pick("none");
}

/** İzin sütunları: görünen olaylar ve gizli olayların özeti (split_after'dan sonra). */
function trailColumns(trail) {
  const columns = [];
  trail.events.forEach((event, i) => {
    columns.push({ event });
    if (trail.hidden_count > 0 && trail.split_after === i) columns.push({ hidden: trail.hidden_count });
  });
  return columns;
}

/** Bulgunun izdeki ilk ve son sütunu; görünen olayı yoksa gizli sütun. */
function findingSpan(columns, findingNo) {
  let from = -1;
  let to = -1;
  columns.forEach((column, i) => {
    if (column.event && column.event.finding_nos.includes(findingNo)) {
      if (from < 0) from = i;
      to = i;
    }
  });
  if (from < 0) {
    const hidden = columns.findIndex((column) => column.hidden);
    from = to = hidden >= 0 ? hidden : 0;
  }
  return { from, to };
}

function sharedIds(relation) {
  const ids = relation.shared_event_ids.join(", ");
  const rest = relation.shared_count - relation.shared_event_ids.length;
  return rest > 0 ? `${ids} ${t("incident.relationMore", { n: integer(rest) })}` : ids;
}

function markText(mark) {
  return t({ other: "incident.markOther", sequence: "incident.markSequence", critical: "incident.markCritical" }[mark] ?? "incident.markOther");
}

function levelNote(levelCode, settings) {
  if (levelCode === "high") {
    return t("incident.levelFrom", { level: t("level.high"), from: value(settings.risk.high_from) });
  }
  if (levelCode === "medium") {
    return t("incident.levelFrom", { level: t("level.medium"), from: value(settings.risk.medium_from) });
  }
  return t("incident.lowBelow", { from: value(settings.risk.medium_from) });
}

/** Erişilebilir sekmeler: ok tuşları, Home/End; panel yalnız açılınca kurulur. */
function tabs(items, label) {
  const panel = h("div", { class: "layer", role: "tabpanel", tabindex: "0" });
  const list = h("div", { class: "tablist", role: "tablist", "aria-label": label });
  const buttons = items.map(([key, text], i) =>
    h(
      "button",
      {
        type: "button",
        role: "tab",
        id: `tab-${key}`,
        "aria-controls": "layer",
        "aria-selected": i === 0 ? "true" : "false",
        tabindex: i === 0 ? "0" : "-1",
        on: {
          click: () => select(i),
          keydown: (event) => {
            const moves = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: items.length - 1 };
            if (!(event.key in moves)) return;
            event.preventDefault();
            const target = (moves[event.key] + items.length) % items.length;
            select(target);
            buttons[target].focus();
          },
        },
      },
      text,
    ),
  );
  panel.id = "layer";
  append(list, [...buttons]);
  function select(index) {
    buttons.forEach((b, i) => {
      b.setAttribute("aria-selected", i === index ? "true" : "false");
      b.setAttribute("tabindex", i === index ? "0" : "-1");
    });
    panel.dataset.layer = String(index + 1);
    panel.setAttribute("aria-labelledby", `tab-${items[index][0]}`);
    replace(panel, items[index][2]());
  }
  select(0);
  return h("section", { class: "layers" }, list, panel);
}

function summary(detail) {
  const why = detail.importance.length
    ? detail.importance.map((text, i) => h("p", { class: i === 0 ? "first" : null }, text))
    : [h("p", { class: "first" }, t("incident.noWhy"))];
  const unknown = detail.unknown.length
    ? h("ul", {}, detail.unknown.map((text) => h("li", {}, text)))
    : h("p", { class: "first" }, t("incident.noUnknown"));
  return h(
    "div",
    { class: "summary" },
    h("div", {}, h("h2", {}, t("incident.why")), why),
    h("div", {}, h("h2", {}, t("incident.unknown")), unknown),
  );
}

function analysis(components) {
  const source = {
    S: (c) => t("incident.whyS", { n: c.first_severity ?? 0, max: MAX_SEVERITY }),
    F: (c) =>
      c.contributing_count ? t("incident.whyF", { n: integer(c.contributing_count) }) : t("incident.whyFNone"),
    Q: (c) =>
      c.contributing_count
        ? t("incident.whyQ", { n: integer(c.contributing_count), context: integer(c.context_count) })
        : t("incident.whyQNone"),
  };
  const rows = SIGNALS.map((key) => {
    const c = components[key];
    return h(
      "tr",
      {},
      h("th", { scope: "row" }, t(`incident.name${key}`)),
      h("td", { class: "why" }, source[key](c)),
      h("td", { class: "mono" }, value(c.value)),
      h(
        "td",
        { class: "mono" },
        t("incident.scored", { score: score(c.score_without), level: t(`levelLower.${c.level_without}`) }),
      ),
    );
  });
  return [
    h(
      "div",
      { class: "table-scroll" },
      h(
        "table",
        { class: "components" },
        h(
          "thead",
          {},
          h(
            "tr",
            {},
            ["component", "source", "value", "without"].map((key) =>
              h("th", { scope: "col" }, t(`incident.${key}`)),
            ),
          ),
        ),
        h("tbody", {}, rows),
      ),
    ),
    h("p", { class: "layer-note" }, t("incident.notProbability")),
  ];
}

// K-131: aynı analizde, aynı makinede, 24 saat içindeki başka actor'lu gruplar. Yalnızca
// gösterilir; puan, grup ve rapor değişmez. Sıra ve sayılar API'den gelir.
function sameAsset(detail) {
  const { items, total } = detail.same_asset;
  if (!total) return null;
  const sameDay = items.every((o) => o.first_ts.slice(0, 10) === detail.incident.first_ts.slice(0, 10));
  const rows = items.map((o) =>
    h(
      "a",
      {
        class: "near-row",
        href: `/olay-grubu?job=${encodeURIComponent(detail.job.job_id)}&no=${o.incident_no}`,
        "data-level": o.level,
      },
      h("span", { class: "near-time" }, sameDay ? utcTime(o.first_ts) : utcDateTime(o.first_ts)),
      h(
        "span",
        { class: "near-text" },
        h("span", { class: "near-title" }, o.headline),
        h("span", { class: "near-meta" }, `${o.actor} · ${t("incident.title", { n: o.incident_no })}`),
      ),
      h("span", { class: "near-gap" }, gapText(o.side, o.gap_seconds)),
      h("span", { class: "near-score" }, score(o.score)),
    ),
  );
  const more = total > items.length ? h("p", { class: "near-more" }, t("incident.nearMore", { n: integer(total - items.length) })) : null;
  return h(
    "section",
    { class: "near", id: "near", "aria-labelledby": "near-title", tabindex: "-1" },
    h("h2", { id: "near-title" }, t("incident.nearTitle")),
    h("p", { class: "near-note" }, t("incident.nearNote")),
    h("div", { class: "near-list" }, rows),
    more,
  );
}

/** "2340" ve "before" -> "39 dk önce"; saniye aşağı yuvarlanır (yalnızca gösterim). */
function gapText(side, seconds) {
  if (side === "overlap") return t("incident.nearOverlap");
  const whole = Math.floor(Number(seconds));
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const span =
    whole < 60
      ? t("incident.nearSeconds", { n: whole })
      : hours === 0
        ? t("incident.nearMinutes", { n: minutes })
        : t("incident.nearHours", { h: hours, m: minutes });
  return t(side === "before" ? "incident.nearBefore" : "incident.nearAfter", { span });
}

function evidence(detail) {
  const { job, relations, proximity } = detail;
  const pairs = [
    ["job_id", job.job_id],
    ["dataset_hash", job.dataset_hash],
    ["config_hash", job.config_hash],
    ["rule_set", job.rule_set_version.split(",").join(", ")],
    ["risk_model", job.risk_model_version],
  ];
  for (const r of relations.items) {
    const tail =
      r.type === "shared_evidence" ? sharedIds(r).replaceAll(", ", " ") : t("incident.relationGap", { n: value(r.gap_seconds ?? "0") });
    pairs.push(["relation", `${r.type}, ${t("incident.relationFindings", { a: r.finding_a, b: r.finding_b })}, ${tail}`]);
  }
  if (relations.total > relations.items.length) {
    pairs.push(["relation", t("incident.moreRelations", { n: integer(relations.total - relations.items.length) })]);
  }
  for (const p of proximity) {
    pairs.push(["proximity", t("incident.proximity", { n: p.incident_no, gap: value(p.gap_seconds) })]);
  }
  const list = h(
    "dl",
    { class: "evidence-list" },
    pairs.map(([term, text]) => [h("dt", {}, term), h("dd", {}, text)]),
  );
  const same =
    job.same_input_jobs > 0
      ? h(
          "p",
          { class: "layer-note same-input" },
          t("incident.sameInput", { n: integer(job.same_input_jobs) }),
          " ",
          h("a", { href: "/analizler" }, t("incident.analyses")),
        )
      : null;
  return [list, same];
}
