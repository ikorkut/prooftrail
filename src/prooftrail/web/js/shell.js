// Sayfa iskeleti: menü, içerik alanı ve ortak durumlar (yükleniyor, boş sistem, hata).

import { append, h, replace } from "./dom.js";
import { lamp } from "./lamp.js";
import { errorText, t } from "./sozluk.js";

export const MENU = [
  ["genel-bakis", "/", "nav.overview"],
  ["analizler", "/analizler", "nav.analyses"],
  ["olay-gruplari", "/olay-gruplari", "nav.incidents"],
  ["bulgular", "/bulgular", "nav.findings"],
  ["raporlar", "/raporlar", "nav.reports"],
  ["ayarlar", "/ayarlar", "nav.settings"],
];

// Olay grubu sayfası menüde "Olay grupları" altında görünür.
const MENU_PARENT = { "olay-grubu": "olay-gruplari" };

function nav(pageId) {
  const current = MENU_PARENT[pageId] ?? pageId;
  return h(
    "nav",
    { class: "nav", "aria-label": t("nav.label") },
    h(
      "div",
      { class: "brand" },
      logo("brand-logo", 40),
      h(
        "div",
        {},
        h("div", { class: "brand-name" }, t("app.name")),
        h("div", { class: "brand-motto" }, t("app.motto")),
      ),
    ),
    h("a", { class: "nav-new", href: "/yeni-analiz" }, t("nav.newAnalysis")),
    h(
      "div",
      { class: "nav-links" },
      MENU.map(([id, href, label]) =>
        h("a", { href, "aria-current": id === current ? "page" : null }, t(label)),
      ),
    ),
    // Adres ayardan değil tarayıcının adresinden gelir (Docker'da sunucu 0.0.0.0'a bağlıdır).
    h("div", { class: "nav-foot" }, location.host, h("br"), t("nav.local")),
  );
}

/** Logo: ad yanında yazdığı için ekran okuyucuda okunmaz (alt=""). */
export function logo(className, size) {
  return h("img", { class: className, src: "/static/logo.svg", alt: "", width: size, height: size });
}

/** Menülü sayfa: <div.shell><nav/><main/></div>; main döner. */
export function shell(root, pageId) {
  document.title = `${t(`page.${pageId}.title`)} · ${t("app.name")}`;
  const main = h("main", { class: "main", id: "top", "data-page": pageId });
  replace(root, h("div", { class: "shell" }, nav(pageId), main));
  lamp(main, pageId);
  return main;
}

/** Sayfa başlığı: h1 ve açıklama; metinler sözlükten. */
export function pageHead(title, lead, ...extra) {
  return h(
    "header",
    { class: "page-head" },
    h("h1", {}, title),
    lead ? h("p", { class: "lead" }, lead) : null,
    extra,
  );
}

/**
 * Yükleniyor durumu: kısa işlerde titreme olmasın diye metin 200 ms sonra görünür.
 * Dönen nesnenin done() çağrısı göstergeyi kaldırır.
 */
export function loading(container, text = t("common.loading")) {
  const node = h("p", { class: "loading", role: "status", hidden: true }, text);
  append(container, [node]);
  const timer = setTimeout(() => node.removeAttribute("hidden"), 200);
  return {
    node,
    done() {
      clearTimeout(timer);
      node.remove();
    },
  };
}

/** API hatası: ne olduğu, ne yapılacağı ve kod. retry verilirse "Yeniden dene" düğmesi. */
export function errorState(failure, { retry = null, action = null } = {}) {
  const code = failure && failure.code ? failure.code : "other";
  const text = errorText("error", code);
  // K-138: rapor sınırı aşıldığında API'nin mesajı (sayılarla) olduğu gibi gösterilir.
  const body = code === "REPORT_TOO_LARGE" && failure.serverMessage ? failure.serverMessage : text.text;
  return h(
    "section",
    { class: "state state-error", role: "alert" },
    h("h2", {}, text.title),
    h("p", {}, body),
    code !== "other" ? h("p", { class: "state-code" }, code) : null,
    retry ? h("button", { class: "btn", type: "button", on: { click: retry } }, t("common.retry")) : null,
    action,
  );
}

/** İlk açılış: hiç analiz yok. */
export function emptySystem() {
  return h(
    "section",
    { class: "state" },
    h("h2", {}, t("empty.title")),
    h("p", {}, t("empty.text")),
    h("a", { class: "btn", href: "/yeni-analiz" }, t("empty.action")),
  );
}

/** Basit bilgi kutusu (ör. bulgu yok). */
export function notice(title, text = null, action = null) {
  return h(
    "section",
    { class: "state" },
    h("h2", {}, title),
    text ? h("p", {}, text) : null,
    action,
  );
}

/** Bir sayfanın verisini yükler; hata olursa hata durumunu ve "Yeniden dene"yi gösterir. */
export async function load(container, fetcher, render) {
  const indicator = loading(container);
  try {
    const data = await fetcher();
    indicator.done();
    await render(data);
    container.dataset.ready = "true"; // sayfa verisi çizildi (ölçüm: scripts/measure_pages.py)
  } catch (failure) {
    indicator.done();
    container.dataset.ready = "error";
    if (!(failure && failure.code)) console.error(failure);
    append(container, [
      errorState(failure, {
        retry: () => {
          container.lastElementChild?.remove();
          load(container, fetcher, render);
        },
      }),
    ]);
  }
}
