// analizler: sayfa içeriği sonraki adımda (4. oturum, 2. parça).

import { pageHead, shell } from "../shell.js";
import { t } from "../sozluk.js";

export function render(root) {
  const main = shell(root, "analizler");
  main.append(pageHead(t("page.analizler.heading"), t("page.analizler.lead")));
}
