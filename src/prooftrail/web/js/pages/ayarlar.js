// Ayarlar: sayfa içeriği sonraki adımda (4. oturum, 2. parça).

import { h } from "../dom.js";
import { pageHead, shell } from "../shell.js";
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
  main.append(pageHead(t("page.ayarlar.heading"), lead));
}
