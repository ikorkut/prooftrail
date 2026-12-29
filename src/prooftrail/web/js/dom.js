// DOM yardımcıları: yalnız createElement, textContent ve izinli öznitelikler (TASARIM §6).
// Güvenilmez metin (dosya adı, aktör, varlık, olay türü, kimlik) hiçbir zaman HTML olarak
// yorumlanmaz: innerHTML ve benzerleri bu projede kullanılmaz. Metin, text node olurken
// görünür biçime çevrilir (K-137): görünmez karakteri olmayan metin hiç değişmez.

import { visible } from "./visible.js";

const ALLOWED_ATTRIBUTES = new Set([
  "id",
  "class",
  "href",
  "type",
  "role",
  "for",
  "name",
  "accept",
  "tabindex",
  "hidden",
  "disabled",
  "title",
  "lang",
  "scope",
  "colspan",
  "datetime",
  "download",
  "value",
  "src",
  "alt",
  "width",
  "height",
]);

function allowed(name) {
  return ALLOWED_ATTRIBUTES.has(name) || name.startsWith("aria-") || name.startsWith("data-");
}

/**
 * h("a", { class: "x", href: "/y", on: { click: fn } }, "metin", child)
 * Çocuklar: metin (text node olur), Node, dizi; null, undefined ve false atlanır.
 */
export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (name === "on") {
      for (const [event, handler] of Object.entries(value)) node.addEventListener(event, handler);
      continue;
    }
    if (!allowed(name)) throw new Error(`attribute not allowed: ${name}`);
    if (name === "href" && !safeHref(String(value))) throw new Error("href must be same-origin");
    if (name === "src" && !sameOrigin(String(value))) throw new Error("src must be same-origin");
    node.setAttribute(name, value === true ? "" : String(value));
  }
  append(node, children);
  return node;
}

/** SVG değil, yalnız HTML. Bağlantılar yalnız kendi kökenine: "/..." ya da "#...". */
function safeHref(value) {
  return sameOrigin(value) || value.startsWith("#");
}

/** Yalnız kendi kökeninden yol: "/..." (görsel kaynağı da; CSP img-src 'self'). */
function sameOrigin(value) {
  return value.startsWith("/") && !value.startsWith("//");
}

export function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(visible(child)));
  }
  return node;
}

export function clear(node) {
  node.replaceChildren();
  return node;
}

export function replace(node, ...children) {
  node.replaceChildren();
  return append(node, children);
}

/** Değişen ölçü (yüzde, genişlik) CSS değişkeni olarak; CSSOM, CSP'ye uygun. */
export function setVar(node, name, value) {
  node.style.setProperty(name, value);
  return node;
}
