// Görünmez karakterlerin görünür biçimi (K-137): prooftrail.domain.visible ile aynı kural,
// ortak vektörler tests/fixtures/visible_vectors.json. Değer değiştirilmez; yalnız gösterilir.
// Görünmez karakter yoksa metin hiç değişmez (SIRKET\idil olduğu gibi kalır).

const INVISIBLE = /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/u;

export function hasInvisible(text) {
  return INVISIBLE.test(String(text));
}

export function visible(text) {
  const value = String(text);
  if (!INVISIBLE.test(value)) return value;
  let out = "";
  for (const char of value) {
    const code = char.codePointAt(0);
    if (char === "\\") out += "\\\\";
    else if (!INVISIBLE.test(char)) out += char;
    else if (code <= 0x7f) out += "\\x" + code.toString(16).padStart(2, "0");
    else if (code <= 0xffff) out += "\\u" + code.toString(16).padStart(4, "0");
    else out += "\\U" + code.toString(16).padStart(8, "0");
  }
  return out;
}
