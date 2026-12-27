// Her sayfadaki tek ışık (iki katman, aynı merkez): merkez bir öğeye göre CSS değişkeniyle
// (CSSOM, CSP'ye uygun) konur; ölçüler değişince yeniden hesaplanır. Öğe yoksa CSS'teki
// varsayılan merkez kalır. Proje sahibinin isteği (4. oturum, aydınlatma).

const AIM = {
  "genel-bakis": heading,
  "olay-gruplari": heading,
  ayarlar: heading,
  analizler: openAnalysis,
  bulgular: () => corner(document.querySelector(".finding-points"), 0.5, 0.5),
  raporlar: () => corner(document.querySelector(".report-sheet"), 0.5, 0),
  "olay-grubu": scoreToLastEvent,
  "yeni-analiz": () => corner(document.querySelector(".drop"), 0.5, 0),
};

function corner(node, fx, fy) {
  if (!node) return null;
  const r = node.getBoundingClientRect();
  if (r.width === 0 && r.height === 0) return null;
  return { x: r.left + r.width * fx, y: r.top + r.height * fy };
}

/** Başlığın yazısının ortası (h1 kutusu yazıdan geniş olabilir). */
function heading() {
  const h1 = document.querySelector(".page-head h1");
  if (!h1) return null;
  const range = document.createRange();
  range.selectNodeContents(h1);
  const r = range.getBoundingClientRect();
  return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
}

/** Açık analizin üst kenarı; yatayda içerik alanının %70'i (sağ köşede ışığın yarısı taşıyordu). */
function openAnalysis() {
  const row = document.querySelector('.job-row[aria-expanded="true"]');
  const main = document.querySelector(".main");
  if (!row || !main) return null;
  const box = main.getBoundingClientRect();
  const style = getComputedStyle(main);
  const left = box.left + parseFloat(style.paddingLeft);
  const width = box.width - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
  return { x: left + width * 0.7, y: row.getBoundingClientRect().top };
}

/** Puan ile izdeki son olayın arası. */
function scoreToLastEvent() {
  const a = corner(document.querySelector(".score-value"), 0.5, 0.5);
  const dots = document.querySelectorAll(".trail-events .ev-dot");
  const b = dots.length ? corner(dots[dots.length - 1], 0.5, 0.5) : null;
  if (!a || !b) return a;
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}

/** surface: ışığın zemini (.main ya da .stage); pageId: hangi öğeye göre. */
export function lamp(surface, pageId) {
  const locate = AIM[pageId];
  if (!locate) return;
  const aim = () => {
    const point = locate();
    if (!point) return;
    const box = surface.getBoundingClientRect();
    surface.style.setProperty("--lamp-x", `${Math.round(point.x - box.left)}px`);
    surface.style.setProperty("--lamp-y", `${Math.round(point.y - box.top)}px`);
  };
  let pending = false;
  const later = () => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      aim();
    });
  };
  new ResizeObserver(later).observe(surface);
  new MutationObserver(later).observe(surface, {
    subtree: true,
    childList: true,
    attributes: true,
    attributeFilter: ["aria-expanded", "hidden", "data-layer"],
  });
  addEventListener("resize", later);
  document.fonts.ready.then(later);
  later();
}
