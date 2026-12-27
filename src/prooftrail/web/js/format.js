// Biçimlendirme. Sayılar API'deki metinden biçimlenir; arayüz hiçbir puanı hesaplamaz.
// Rapordaki kurallar (K-111): ondalık virgül, binlik nokta, 4 basamaktan uzun kesir "≈ " ile.

import { eventTypeLabel, t } from "./sozluk.js";

const FRACTION_DIGITS = 4;

/** 174461 -> "174.461" */
export function integer(value) {
  const text = String(Math.trunc(Number(value)));
  const sign = text.startsWith("-") ? "-" : "";
  const digits = sign ? text.slice(1) : text;
  return sign + digits.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}

/** "80.50" -> "80,50", "174760" -> "174.760"; metin olduğu gibi, yuvarlama yok. */
export function decimal(text) {
  const value = String(text);
  const sign = value.startsWith("-") ? "-" : "";
  const [whole, fraction] = (sign ? value.slice(1) : value).split(".");
  return sign + integer(whole) + (fraction ? "," + fraction : "");
}

/** Bileşen değeri ve süre: sondaki sıfırlar atılır, uzun kesir ≈ ile 4 basamak (ROUND_HALF_UP). */
export function value(text) {
  const raw = String(text);
  if (!raw.includes(".")) return decimal(raw);
  let [whole, fraction] = raw.split(".");
  fraction = fraction.replace(/0+$/, "");
  if (!fraction) return decimal(whole);
  if (fraction.length <= FRACTION_DIGITS) return decimal(`${whole}.${fraction}`);
  const digits = (whole + fraction.slice(0, FRACTION_DIGITS)).split("").map(Number);
  if (Number(fraction[FRACTION_DIGITS]) >= 5) {
    let i = digits.length - 1;
    while (i >= 0) {
      if (digits[i] < 9) {
        digits[i] += 1;
        break;
      }
      digits[i] = 0;
      i -= 1;
    }
    if (i < 0) digits.unshift(1);
  }
  const joined = digits.join("");
  const cut = joined.length - FRACTION_DIGITS;
  return "≈ " + decimal(`${joined.slice(0, cut) || "0"}.${joined.slice(cut)}`);
}

/** Puan: "80.50" -> "80,50" */
export function score(text) {
  return decimal(text);
}

export function level(code) {
  return t(`level.${code}`);
}

/** "2026-01-01T10:00:00.000000Z" -> "10:00:00" (UTC; kesir yalnız sıfır değilse). */
export function utcTime(iso) {
  const match = /T(\d{2}:\d{2}:\d{2})\.?(\d*)Z$/.exec(iso);
  if (!match) return iso;
  return match[2] && /[1-9]/.test(match[2]) ? `${match[1]}.${match[2]}` : match[1];
}

/** "2026-01-01T10:00:00.000000Z" -> "2026-01-01 10:00:00" */
export function utcDateTime(iso) {
  const match = /^(\d{4}-\d{2}-\d{2})T/.exec(iso);
  return match ? `${match[1]} ${utcTime(iso)}` : iso;
}

/** Analiz zamanı tarayıcının yerel saatiyle: "26 Aralık 2026, 14:16". */
export function localDate(iso, withSeconds = false) {
  const moment = new Date(iso);
  if (Number.isNaN(moment.getTime())) return iso;
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("tr-TR", {
      day: "numeric",
      month: "long",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: withSeconds ? "2-digit" : undefined,
    })
      .formatToParts(moment)
      .map((p) => [p.type, p.value]),
  );
  const time = withSeconds ? `${parts.hour}:${parts.minute}:${parts.second}` : `${parts.hour}:${parts.minute}`;
  return `${parts.day} ${parts.month} ${parts.year}, ${time}`;
}

/** Kısa yerel zaman: "26.12.2026 13:51" (Raporlar). */
export function localShort(iso) {
  const moment = new Date(iso);
  if (Number.isNaN(moment.getTime())) return iso;
  const two = (n) => String(n).padStart(2, "0");
  return (
    `${two(moment.getDate())}.${two(moment.getMonth() + 1)}.${moment.getFullYear()} ` +
    `${two(moment.getHours())}:${two(moment.getMinutes())}`
  );
}

/** Olay türünün okunur adı: sözlükte varsa çeviri, yoksa ham değer (yalnız çeviri). */
export function eventLabel(eventType) {
  return eventTypeLabel(eventType);
}

/** Kesin fark a - b, metin olarak ("80.50", "70.00" -> "10.50"); kayan nokta yok. */
export function difference(a, b) {
  const parse = (text) => {
    const raw = String(text);
    const negative = raw.startsWith("-");
    const [whole, fraction = ""] = (negative ? raw.slice(1) : raw).split(".");
    return { negative, whole, fraction };
  };
  const x = parse(a);
  const y = parse(b);
  const digits = Math.max(x.fraction.length, y.fraction.length);
  const scaled = (p) => {
    const n = BigInt(p.whole + p.fraction.padEnd(digits, "0"));
    return p.negative ? -n : n;
  };
  const result = scaled(x) - scaled(y);
  const negative = result < 0n;
  const text = (negative ? -result : result).toString().padStart(digits + 1, "0");
  const cut = text.length - digits;
  return (negative ? "-" : "") + text.slice(0, cut) + (digits ? "." + text.slice(cut) : "");
}

/** Puan çubuğunun genişliği (0-100 arası puan, yalnız çizim için). */
export function percent(text) {
  const n = Number(text);
  return `${Math.min(100, Math.max(0, Number.isFinite(n) ? n : 0))}%`;
}
