// olay-gruplari: sayfa içeriği sonraki adımda (4. oturum, 2. parça).

import { pageHead, shell } from "../shell.js";
import { t } from "../sozluk.js";

export function render(root) {
  const main = shell(root, "olay-gruplari");
  main.append(pageHead(t("page.olay-gruplari.heading"), t("page.olay-gruplari.lead")));
}
