# ProofTrail — Ölçümler (TEST_REPORT.md için)

Bu dosya, TEST_REPORT.md yazılırken kullanılacak gerçek ölçümleri saklar.

## 4. oturum, 1. parça B: hız (26 Aralık 2026)

**Değişiklikler:** (B1) `load_events` ORM nesneleri yerine düz sütun sorgusuyla okuyor.
(B2) `UtcText` okuması `strptime` yerine biçim denetimi (regex) + `fromisoformat` kullanıyor.
(B3) `save_import`'taki olay ve bağlantı satırları ile `save_results`'taki `finding_evidence`
satırları ORM toplu ekleme yerine Core `insert` ile yazılıyor.

**Koşul:** Aynı makine (2 çekirdek, 4 GB RAM; ölçüm sırasında swap 953/953 MiB doluydu),
Python 3.14.7, (a) verisi: 10 MiB, 174.761 satır, tek aktör ve varlık, saniyede bir
`login_failed`. Her ölçüm ayrı bir süreçte, boş bir veritabanıyla: iş (`create_job`'dan
COMPLETED'a), ardından JSON rapor, CSV kanıt tablosu ve `/findings` çıktısı. Önce ve sonra
3'er ölçüm aynı oturumda arka arkaya alındı; tablodaki değerler ortancadır. `job_id` ve saat
ölçüm betiğinde sabitlendi, böylece çıktılar bayt bayt karşılaştırılabildi. Ölçüm betiği
depoya alınmadı (geçici klasörde).

| Ölçüm | Önce (3 ölçüm) | Önce ortanca | Sonra (3 ölçüm) | Sonra ortanca |
|---|---|---|---|---|
| İş, içe aktarım dahil analiz | 31,60 / 21,49 / 22,06 | 22,06 sn | 19,03 / 16,95 / 17,15 | 17,15 sn |
| ↳ `save_import` | 11,60 / 6,73 / 6,60 | 6,73 sn | 4,53 / 3,97 / 3,39 | 3,97 sn |
| ↳ `save_results` | 4,31 / 3,71 / 3,21 | 3,71 sn | 2,62 / 1,85 / 1,60 | 1,85 sn |
| JSON rapor | 8,53 / 7,41 / 7,82 | 7,82 sn | 4,96 / 4,56 / 4,51 | 4,56 sn |
| CSV kanıt tablosu | 9,36 / 10,40 / 8,35 | 9,36 sn | 5,31 / 5,04 / 5,05 | 5,05 sn |
| `/findings` | 6,42 / 6,89 / 6,33 | 6,42 sn | 4,16 / 4,39 / 3,34 | 4,16 sn |
| `load_events`, istek başına | 5,24 / 5,19 / 4,83 | 5,19 sn | 1,46 / 1,44 / 1,37 | 1,44 sn |
| En yüksek RSS (süreç) | 444 / 444 / 443 | 444 MiB | 366 / 370 / 371 | 370 MiB |

**Çıktıların aynılığı:** Altı ölçümün hepsinde SHA-256 aynı: JSON rapor `11b5c633…`, CSV kanıt
tablosu `b69d4b79…`, `/findings` `5dcd192b…`; sonuç tablolarının (`event`, `incident`,
`finding`, `finding_evidence`, `finding_relation`, `risk_breakdown`) özeti `aa27b458…`.
Ayrıca önce ve sonra dosyaları `cmp` ile karşılaştırıldı: aynı.

**T-34 (`.venv/bin/pytest -m slow`), aynı koşulda arka arkaya:**

| | Ölçümler | En düşük | Ortanca | En yüksek |
|---|---|---|---|---|
| Önce (commit `fa80fb6`, ayrı worktree) | 24,58 / 22,83 / 23,02 | 22,83 sn | 23,02 sn | 24,58 sn |
| Sonra | 19,76 / 18,45 / 17,90 | 17,90 sn | 18,45 sn | 19,76 sn |

Not: T-34'ün ilk ölçümü (aynı gün, daha erken; makine daha yüklüydü) 25,69 / 29,62 / 34,43 sn
idi, ortanca 29,62 sn. Değişiklikten hemen sonraki ilk T-34 ölçümü 17,85 / 19,00 / 18,10 sn.
30 sn sınırı değişmedi.

**Ön denemeler (değişiklikten önce, `src`'ye dokunmadan, aynı veritabanında):** `load_events`
ORM 5,60 sn → düz sorgu + `strptime` 2,58 sn → düz sorgu + `fromisoformat` 1,27 sn (ortanca).
`save_import` ORM 5,42 / 9,26 / 8,56 sn → Core 3,48 / 3,61 / 3,14 sn. `save_results` (yalnızca
`finding_evidence` Core) 3,09 / 2,88 / 2,46 sn → 1,61 / 1,29 / 0,94 sn; kazanç belirgin olduğu
için uygulandı.
