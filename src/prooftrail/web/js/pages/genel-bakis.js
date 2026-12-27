// Genel bakış: boş sistem ve hata durumu bu adımda; olay grupları sonraki adımda.

import { getJson } from "../api.js";
import { emptySystem, load, shell } from "../shell.js";

export function render(root) {
  const main = shell(root, "genel-bakis");
  load(
    main,
    () => getJson("/analyses", { limit: 1 }),
    (data) => {
      if (data.jobs.length === 0) main.append(emptySystem());
    },
  );
}
