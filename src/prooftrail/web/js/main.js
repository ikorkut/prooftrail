// Giriş noktası: adrese göre sayfayı seçer. Bütün sayfalar aynı HTML kabuğunu kullanır.

import { append } from "./dom.js";
import * as analizler from "./pages/analizler.js";
import * as ayarlar from "./pages/ayarlar.js";
import * as bulgular from "./pages/bulgular.js";
import * as genelBakis from "./pages/genel-bakis.js";
import * as olayGrubu from "./pages/olay-grubu.js";
import * as olayGruplari from "./pages/olay-gruplari.js";
import * as raporlar from "./pages/raporlar.js";
import * as yeniAnaliz from "./pages/yeni-analiz.js";
import { errorState, shell } from "./shell.js";

const ROUTES = {
  "/": genelBakis,
  "/analizler": analizler,
  "/olay-gruplari": olayGruplari,
  "/olay-grubu": olayGrubu,
  "/bulgular": bulgular,
  "/raporlar": raporlar,
  "/ayarlar": ayarlar,
  "/yeni-analiz": yeniAnaliz,
};

const root = document.getElementById("app");
const page = Object.hasOwn(ROUTES, location.pathname) ? ROUTES[location.pathname] : null;
if (page) {
  page.render(root, new URLSearchParams(location.search));
} else {
  append(shell(root, "genel-bakis"), [errorState({ code: "NOT_FOUND" })]);
}
