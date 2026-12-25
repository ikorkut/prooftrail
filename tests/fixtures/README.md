# Test verisi ve beklenen sonuçlar (K-46, K-64)

Bu klasördeki beklenen sonuçlar analiz kodundan **önce** commit'lenmiştir. Bir test geçmezse
beklenen değer proje sahibi onaylamadan değiştirilmez (AI_GUIDELINES.md §3).

- `inputs/`: yüklenecek dosyalar. `guide_7rows.csv` rehberin 3. sayfasındaki 7 satırdır
  (PDF metniyle birebir karşılaştırıldı); `guide_7rows.json` aynı satırların JSON biçimidir.
- `expected/tNN.json`: her kabul testi (T-NN) için bir dosya.

## Ortak kurallar (K-64)

Belgenin belirlemediği girdi ayrıntıları: tarih 2026-01-01, zamanlar `Z`, aktör `u1`, varlık
`LAB-01`. Girişler `auth` kaynağından gelir; `login_failed` severity 2, `login_success` severity 1.
Kritik olay: kaynak `file`, tür `file_changed`, severity 4.

## Beklenen dosyanın biçimi

```
test, title, decisions        test numarası, kısa açıklama, dayandığı K maddeleri
cases[]                       bir testin alt durumları (örn. 300s / 301s)
  name, note                  durum adı, açıklama
  uploads[]                   sırayla, aynı veritabanına yapılan yüklemeler (T-02, T-11)
    file                      inputs/ altındaki dosya
    status                    completed | rejected
    error_code, job_created   yalnızca rejected: POST 400 kodu, iş oluşmaz
    counters                  5 sayaç (K-27); toplamı veri satırı sayısına eşittir
    converted_timestamp_count K-66
    warnings[]                {code, field?}: EXTRA_FIELD (K-67), NO_EVENTS (K-69)
    row_issues[]              {line, event_id, field, code} (K-25, K-68); ID_CONFLICT'te field null
    stored_events             yükleme sonrası saklanan olayların beklenen alanları
    analysis                  findings[], relations[], incidents[]
  provenance                  {yol: "doc" | "derived"}
```

- **Bulgular** numarayla değil etiketle anılır: `B` burst (FailedLoginBurst), `Q` sıra
  (FailedThenSuccessfulLogin), `K` kritik (CriticalSeverity). Analiz içi numaralar (K-55)
  3. oturumda sınanır. `plugin` alanı `config.toml`'daki sınıf adıdır. Testler bulguları
  eklenti, sinyal ve kanıt kimlikleriyle eşleştirir.
- **İlişkiler** `{a, b, type, merges, shared_event_ids | gap_seconds}`. Liste tamdır ve sırasız
  karşılaştırılır: listede olmayan doğrudan ilişki beklenmez (K-59).
- **Puanlar** iki ondalıklı metindir (`"80.50"`, Decimal, K-33). Seviyeler kod ve API değerleriyle
  yazılır: `low` / `medium` / `high`; rapor metnindeki karşılıkları düşük / orta / yüksek (K-34).
  `score_without` S, F, Q sırayla sıfırlanınca çıkan puanlardır.
- **risk_evidence** S, F, Q için `{value, contributing, context}`. S ve F'de context her zaman
  boştur (K-65). F'nin `value`'su F = 1 − 2^(−(n−1)/2) değeridir (n = 3 → 0.5).
- Bir alan yoksa o değer o testte beklenmiyor demektir; test yalnızca yazılan alanları karşılaştırır.

## doc / derived (K-64)

`provenance` her değerin kaynağını söyler. En uzun eşleşen yol geçerlidir.

- `doc`: değer belgede (REQUIREMENTS §3, §7; ARCHITECTURE §6) açıkça yazılı.
- `derived`: belgedeki kurallardan türetildi ve proje sahibine tabloyla onaylatıldı
  (25.12.2026). Puanlar depoya girmeyen ayrı bir Decimal betiğiyle hesaplandı.

`tests/unit/test_fixtures.py` bu klasörün kendi içinde tutarlı olduğunu denetler (her değer
işaretli mi, sayaç toplamı satır sayısına eşit mi, CSV ve JSON aynı mı). Analiz kodu sınamaz.

## Beklenen rapor (K-46, K-110…K-117)

`expected/reports/t04_e01_e04.report.json` E01-E04'ün (`inputs/t04_e01_e04.csv`) tam JSON
raporudur; `t04_e01_e04.{summary,findings,evidence,relations,issues}.csv` beş CSV tablosudur.
Hepsi rapor kodundan **önce**, proje sahibinin onayladığı metinden elle yazıldı. İşe bağlı
değerler maskelidir: `job_id` → `<job_id>`, iş zamanları (`created_at`, `started_at`,
`finished_at`) → `<time>`. Test, gerçek rapordaki bu değerleri aynı yer tutucularla değiştirip
JSON'u nesne olarak, CSV'yi bayt olarak (BOM ve CRLF dahil) karşılaştırır.

**Güncelleme gerekçesi (3. oturum, 2. parçanın son rapor değişikliği):** CSV tek tablodan beş
tabloya geçti (K-116): kimlik listesi hücreleri ve kısaltma kalktı, kanıtlar ve ortak olaylar satır
oldu, uzun metinler CSV'den çıktı, sürümler `v` önekli. JSON'a önem cümleleri (`importance`, K-114),
yeni özet sırası ve "Olay grubu 1 (Incident 1)" (K-117), ilişki numarası (`relation_no`) eklendi;
eklenti sürümleri 1.2.0. Önceki tek tablolu `t04_e01_e04.report.csv` kaldırıldı.
