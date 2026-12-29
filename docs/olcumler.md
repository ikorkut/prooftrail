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
ölçüm betiğinde sabitlendi, böylece çıktılar bayt bayt karşılaştırılabildi.

**Yeniden üretmek:** `.venv/bin/python scripts/measure_job_report.py 3 --save <klasör>`
(3 ölçüm, her biri ayrı süreçte; ortancaları, adım sürelerini ve çıktıların SHA-256'sını yazar;
`--save` çıktıları `cmp` için saklar). "Önce" sayıları için betik eski koda karşı çalıştırılır:
`git worktree add --detach <klasör> fa80fb6`, ardından o klasörde
`PYTHONPATH=<klasör>/src <depo>/.venv/bin/python <depo>/scripts/measure_job_report.py 3`.
Tablodaki sayılar bu betiğin geçici klasördeki ilk halinden alındı. Depoya alınan temiz hali
aynı yöntemi kullanıyor ve aynı dört SHA-256'yı üretti (aşağıda).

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

**Betiğin depodaki haliyle doğrulama (aynı gün, commit `8b80ea1` üzerinde):** Dört SHA-256 da
yukarıdakilerle aynı çıktı, `--save` çıktıları "sonra" çıktılarıyla `cmp` ile aynı. Süreler
makinenin o anki yüküyle daha yüksekti: iş 31,14 / 26,65 / 26,24 sn (ortanca 26,65), JSON rapor
6,00, CSV kanıt 6,39, `/findings` 5,16 sn (ortancalar), `parse_file` 10,03 sn. Kod aynı
olduğundan fark makineden geliyor; önce/sonra karşılaştırması bu yüzden yalnızca arka arkaya
alınan ölçümlerle yapılır.


## 4. oturum, 2. parça: arayüzün okuma uçları (27 Aralık 2026)

Komut: `PYTHONPATH=src:scripts .venv/bin/python scripts/measure_ui.py 3 --keep DIR`. Veri (a)
(10 MiB, 174.761 satır); tek olay grubu, tek bulgu, 174.761 kanıt olayı. Uçlar gerçek uygulamayla
(TestClient: yönlendirme, JSON, başlıklar) üçer kez çağrıldı; süre saniye. Analiz 24,65 sn.
Makinede 4 GB bellek, ölçüm sırasında swap kullanımdaydı.

| Uç | En düşük | Ortanca | En yüksek | Gövde (bayt) |
|---|---|---|---|---|
| `GET /incidents` (20'lik sayfa) | 0,234 | 0,456 | 0,571 | 1.014 |
| `GET /incidents?job_id=…&limit=1` | 0,284 | 0,341 | 0,387 | 1.014 |
| `GET /analyses/{id}/incidents/1` | 0,424 | 0,461 | 0,548 | 3.704 |
| `GET /analyses/{id}/finding-list` | 0,192 | 0,222 | 0,313 | 396 |
| `GET …/findings/1` (ilk 50 kanıt) | 0,236 | 0,239 | 0,245 | 7.981 |
| `GET …/findings/1` (son 50 kanıt) | 0,280 | 0,367 | 0,503 | 7.983 |
| `GET …/issues` | 0,011 | 0,012 | 0,025 | 90 |
| `GET /settings` | 0,011 | 0,014 | 0,023 | 554 |
| `GET …/report-preview`, ilk çağrı (tam rapor kurulur) | 4,087 | | | 5.141 |
| `GET …/report-preview`, bellekten | 0,006 | 0,010 | 0,019 | 5.141 |
| Karşılaştırma: `GET …/report` (JSON) | 4,445 | | | 25.363.716 |
| Karşılaştırma: `GET …/findings` | 4,480 | | | 25.359.758 |

**Sorgu düzeltmesi (ölçümle bulundu):** İzin ilk sorgusu `finding` ile `finding_evidence`'ı
birleştirirken SQLite `finding_evidence`'ın tamamını tarıyordu (`EXPLAIN QUERY PLAN`: `SCAN fe
USING COVERING INDEX`). Süre veritabanındaki bütün kanıtlarla büyürdü. `fe.finding_id IN (SELECT id
FROM finding WHERE incident_id = :i)` ile birincil anahtar araması oldu (`SEARCH fe … (finding_id=?)`);
tek sorgu 0,298 → 0,132 sn. Uçlarda önce/sonra (ortanca): olay grupları sayfası 0,919 → 0,456,
olay grubu ayrıntısı 0,747 → 0,461 sn. Yeni dizin eklenmedi (şema sürümü değişmedi, K-118).

## 4. oturum, 2. parça: sayfaların açılış süreleri (27 Aralık 2026)

`PYTHONPATH=src:scripts .venv/bin/python scripts/measure_pages.py 3 --keep DIR`: (a) veri kümesinin
10 MiB analizi (`measure_ui.py` ile aynı veritabanı), gerçek uvicorn yapılandırması, headless
Chromium 1440x900, bu makine (4 GB). Süre: gezinmenin başından sayfanın ilk verisi çizilene kadar
(`data-ready`), sayfanın içinde `performance.now()` ile. Her sayfa yeni bir sekmede 3 kez açıldı.
Bayt: sayfanın o ana kadar indirdiği API yanıtları. Hiçbir sayfa büyük raporu indirmez.

| Sayfa | İlk açılış | Ortanca | En çok | API bayt (istek) |
|---|---:|---:|---:|---:|
| Genel bakış | 3460 ms | 1413 ms | 3460 ms | 2.496 (3) |
| Olay grupları | 1014 ms | 1014 ms | 1215 ms | 2.028 (2) |
| Olay grubu (174.761 olay) | 1142 ms | 979 ms | 1142 ms | 4.258 (2) |
| Analizler | 442 ms | 446 ms | 638 ms | 468 (1) |
| Bulgular | 2501 ms | 1793 ms | 2501 ms | 8.845 (3) |
| Raporlar | 10376 ms | 763 ms | 10376 ms | 5.609 (2) |
| Ayarlar | 454 ms | 463 ms | 636 ms | 554 (1) |
| Yeni analiz | 603 ms | 554 ms | 603 ms | 554 (1) |

- Yaklaşık 0,45 sn'lik taban süre, modüllerin ETag ile yeniden doğrulanması ve sayfanın kurulmasıdır
  (Ayarlar'ın tek isteği 14 ms).
- Raporlar'ın ilk açılışı rapor önizlemesini tam rapordan üretir (karar 2); bu sırada "Rapor
  önizlemesi hazırlanıyor…" görünür. Sonraki açılışlar sunucudaki önbellekten gelir (0,76 sn).
  Uç tek başına ölçüldüğünde 4,1 sn idi (yukarıda); tarayıcıyla aynı anda çalışan 4 GB'lık
  makinede 10,4 sn sürdü.
- Genel bakış'ın ilk açılışı (3,5 sn) üç isteği aynı anda gönderir; biri yalnızca tekrarlanan
  analizlerin gizlenip gizlenmediğini anlamak içindir.

## 4. oturum, 3. parça: K-123 (olay kimliği event_id + content_hash) (27 Aralık 2026)

Aynı makine (2 çekirdek, 4 GB). Bu makinede süreler bir çalıştırmadan ötekine %30'a kadar oynuyor;
karşılaştırmalar aynı oturumda arka arkaya alındı. "Eski", K-123'ten önceki commit (`f23e12f`)
geçici bir worktree'de çalıştırılarak ölçüldü.

**En kötü durum: 10 MiB dosyanın her kimliği daha önce başka içerikle kayıtlı.**
`PYTHONPATH=src:scripts .venv/bin/python scripts/measure_variants.py 3`: önce (a) verisi (174.761
satır), sonra aynı kimlikler severity 3 ile. Her olay yeni sürümdür: `new_events` 174.761,
`variant_events` 174.761, `conflict_rows` 0. Arayüz ve yönetici özeti sayıyı ve ilk 5 kimliği
gösterir ("… ve 174.756 tane daha"). Tam liste doğrulama bölümünde (174.761 öğe).

| Ölçüm | Değer |
|---|---|
| İlk yükleme (boş veritabanı), işçiyle | 18,73 sn; veritabanı 114,5 MiB (WAL dahil) |
| İkinci yükleme (bütün kimlikler başka içerikle) | 21,85 sn; veritabanı 212,5 MiB |
| `GET /analyses` (liste) / `GET /analyses/{id}` | 0,071 / 0,075 sn (sayılar ve ilk 5 SQLite JSON işlevleriyle okunur) |
| `GET /analyses/{id}/incidents/1` | 0,567 sn |
| `GET …/report` (JSON) | 5,33 sn, 31.894.488 bayt (tek yüklemenin raporu 25.364.060 bayt; fark tam `id_reuses` listesi) |
| `GET …/report?format=csv&table=issues` | 5,19 sn, 16.141.723 bayt (174.761 `id_reuse` satırı) |
| `GET …/report-preview` (ilk / bellekten) | 4,53 / 0,018 sn, 6.821 bayt |
| İlk işin raporu, ikinci yüklemeden sonra | 4,26 sn, 25.364.060 bayt (değişmedi, T-56) |

**Okuma uçları, eski ve yeni (`measure_ui.py 3`, (a) verisi, 174.761 kanıt olayı; ortanca, sn):**

| Uç | Eski | Yeni |
|---|---:|---:|
| `GET /incidents` (20'lik sayfa) | 0,281 | 0,544 |
| `GET /incidents?job_id=…` | 0,385 | 0,605 |
| `GET …/incidents/1` | 0,277 | 0,560 |
| `GET …/findings/1` (ilk / son 50 kanıt) | 0,220 / 0,342 | 0,379 / 0,630 |
| `GET …/report-preview` ilk çağrı | 4,768 | 5,542 |
| `GET …/report` (JSON) | 3,672 | 5,004 |

Çekirdek akışı (`measure_core.py 10 a`): toplam 17,58 → 15,43 sn (fark oynaklık içinde),
veritabanı 58,0 → 65,8 MiB (+%13: `analysis_job_event.content_hash` ve `finding_evidence.job_id`).

**Ölçümle bulunan düzeltme:** İlk sürümde `event` ve `analysis_job_event` rowid'li tablolardı. İki
sütunlu anahtarla yapılan her arama önce anahtar dizinine, sonra tabloya iniyordu. Olay grupları
sayfası 0,30 → 0,68 sn, rapor kurulumu 4,2 → 7,8 sn olmuştu. İki tablo `WITHOUT ROWID` yapıldı;
anahtar araması satırın kendisini verir. Rapor eski süresine döndü, veritabanı da küçüldü
(ikinci ölçümde ilk yükleme 159,5 → 114,5 MiB). Kanıt sorguları iş kimliğini
`finding_evidence.job_id`'den değil, olay grubunun ya da bulgunun kendisinden sabit olarak alıyor.
Veritabanı ikisinin aynı olmasını zorunlu kılıyor.

**Kalan maliyet:** Kanıt okuyan uçlar bu uç durumda hâlâ yaklaşık iki kat yavaş (0,28 → 0,55 sn).
Nedeni, her kanıt satırı için job'un sürümünü bulan bir arama daha yapılması. Bunu kapatmak için
`finding_evidence`'a içerik hash'i de yazılabilir (fe → event doğrudan). Bunun bedeli kanıt satırı
başına 64 bayt ve `analysis_job_event` üzerinde ek bir benzersizlik dizini, yani bu veride yaklaşık
25 MiB. Yapılmadı; proje sahibinin kararına bırakıldı.

**Sayfalar (`measure_pages.py 3`, Chromium 1440x900; ortanca, ms):** Genel bakış 1.952, Olay
grupları 1.847, Olay grubu 1.297, Analizler 803, Bulgular 1.295, Raporlar 1.946 (ilk açılış 8.282),
Ayarlar 685, Yeni analiz 590. Taban süre (Ayarlar, tek küçük istek) önceki ölçümde 463 ms, bu
ölçümde 685 ms idi; makine bu oturumda yaklaşık 1,5 kat yavaştı. Olay grupları'ndaki artışın bir
kısmı yukarıdaki kanıt sorgusundan geliyor.

## 4. oturum, 3. parça: iki yeni eklenti (K-124, K-125) (28 Aralık 2026)

Betik: `scripts/measure_plugins.py` (veriyi geçici klasörde üretir, siler; depoya girmez).
Python 3.14.7, 4 GB'lık makine. Her veri seti ayrı süreçte; her değer 3 ölçümün
en düşük / ortanca / en yüksek değeri, saniye. "Tek başına": eklenti, içe aktarılmış olaylar
üzerinde (Analysis Engine dahil). "İş": gerçek işçiyle, içe aktarımdan ikinci işleme kadar.

| Veri seti | Satır | MassFileChange tek başına | SourceEscalation tek başına | İş, beş eklenti | İş, eski üç eklenti |
|---|---|---|---|---|---|
| (a) T-34'ün verisi | 174.761 | 0,08 / 0,09 / 0,13 | 0,21 / 0,21 / 0,30 | 20,39 / 20,93 / 21,34 | 18,10 / 20,97 / 21,12 |
| İki kaynak, tek pencere | 171.896 | 0,09 / 0,12 / 0,13 | 2,01 / 2,13 / 2,46 (1 zincir) | 21,75 / 23,19 / 24,77 | — |
| On kaynak, tek pencere | 190.649 | 0,23 / 0,25 / 0,25 | 7,67 / 8,24 / 8,50 (47.662 zincir) | 59,19 / 61,88 / 62,48 | — |
| Hepsi `file_changed` | 174.761 | 0,77 / 0,79 / 0,87 (1 bulgu) | 0,20 / 0,23 / 0,35 | 17,76 / 18,87 / 20,27 | — |

- Hedefler (§6.9) tuttu. (a)'da iş ortancası %−0,2 değişti (hedef en çok +%10). İki yeni
  eklentinin kendi süresi yaklaşık 0,3 sn, yani işin %1,5'i; fark ölçüm dalgalanmasının içinde.
- SourceEscalation tek başına en kötü durumda 8,24 sn (hedef en çok 10 sn). Sınıra yakın:
  daha yavaş bir makinede aşılabilir. Yavaş test (`test_new_plugins_timing.py`) bunu denetler.
- On kaynaklı veride işin tamamı 61,88 sn sürdü. Süre kuraldan değil, 47.662 bulgunun
  korelasyonu, riski ve yazılmasından geliyor. Buna hedef konmadı; (b) gibi bilinen sınırdır.
- İlk ölçümde zamanları bütün veri setlerinde mikrosaniyeyle yazmıştım. Satırlar uzayınca (a)
  156.502 satıra düştü ve T-34'ün verisiyle aynı değildi. Kesir yalnızca iki kaynaklı veride
  kaldı; (a) artık `measure_core.py`'nin (a)'sıyla bayt bayt aynı. İlk ölçümün sonuçları
  (aynı hedefler tutmuştu) kayıtta: AI_USAGE_LOG Kayıt 050.

## 4. oturum, 12. parça: rapor belleği ve sınırı (K-138) (29 Aralık 2026)

Betik: `scripts/measure_report_memory.py`. Veritabanı ayrı ve geçici (`data/external/tmp`); her
rapor ayrı süreçte üretildi, aynı anda tek iş çalıştı. Bekçi boş bellek 1 GiB'ın altına inerse
süreci durduracaktı; boş bellek hiç 2.367 MiB'ın altına inmedi. Python 3.14.7, 4 GB'lık makine.
Veri: N aktör/varlık çifti, her birinde 1 sn arayla 24 severity 4 `file_changed` (çift başına
25 bulgu, 48 kanıt satırı, 47 ilişki). Bellek RSS ölçüldü: raporun okunup kurulup yazıldığı
aşamaların en yüksek değeri, sürecin rapordan önceki RSS'inin (yaklaşık 57 MiB) üstünde.
"Önce": K-137 commit'i (`cab59c7`). "Sonra": K-138 (sütun satırları ve doğrudan bayt yazımı).

| Çift | Okunan satır | Yükleme | JSON rapor | JSON tepesi, önce → sonra | findings.csv tepesi, önce → sonra | Rapor önizlemesi tepesi, önce → sonra | K-138 tahmini | Analizin kendi tepesi |
|---|---|---|---|---|---|---|---|---|
| 100 | 14.400 | 0,15 MB | 2,67 MB | 28,1 → 19,0 MiB | 24,7 → 16,5 MiB | 21,2 → 15,8 MiB | 24 MiB | 71 MiB |
| 300 | 43.200 | 0,45 MB | 8,01 MB | 67,1 → 47,4 MiB | 57,8 → 41,8 MiB | 55,2 → 39,7 MiB | 55 MiB | 90 MiB |
| 750 | 108.000 | 1,12 MB | 20,10 MB | 154,5 → 111,8 MiB | 132,9 → 97,7 MiB | 132,7 → 92,6 MiB | 125 MiB | 135 MiB |
| 1.500 | 216.000 | 2,23 MB | 40,28 MB | 304,8 → 221,5 MiB | 263,3 → 192,5 MiB | 263,3 → 182,6 MiB | 241 MiB | 210 MiB |
| 3.000 (doğrulama) | 432.000 | 4,46 MB | 80,68 MB | ölçülmedi → 439,1 MiB | ölçülmedi → 380,8 MiB | ölçülmedi → 362,9 MiB | 473 MiB | 361 MiB |
| T-34 verisi (a) | 349.523 | 10,49 MB | 25,36 MB | ölçülmedi → 188,0 MiB | ölçülmedi → 176,5 MiB | — | 384 MiB | 333 MiB |

- Denetimin bildirdiği sayılar doğrulandı: 1.500 çift, 37.500 bulgu, JSON rapor 40,28 MB (denetim
  40,7 MB dedi). Bellek denetimin tahmininden (yaklaşık 460 MiB) düşük çıktı: önce 305 MiB.
- Önce: en büyük pay `load_analysis` idi (1.500 çiftte 255 MiB): ORM nesneleri ve kimlik
  haritası. Sütun satırlarıyla 149 MiB. Sonra en büyük pay JSON'un yazılmasıydı (115 MiB:
  metin, bayt ve `+ b"\n"` kopyası). Doğrudan bayt yazımıyla 39 MiB, yani çıktının boyu kadar.
- Rapor baytları değişmedi: 100 ve 1.500 çiftte JSON, altı CSV tablosu, `/findings` ve önizleme
  SHA-256 ile önce ve sonra aynı. Fixture raporlarının bayt testleri de aynı.
- Tek CSV tablosu JSON'un %82-87'si kadar bellek istiyor (1.500 ve 3.000 çiftte; `summary` ve
  `issues` tabloları da). CSV de aynı satırları okuyup raporu kuruyor; bu yüzden sınır aşılınca
  CSV önerilmiyor.
- Bellek doğrusal: 3.000 çift, 1.500'ün 1,98 katı. Tahmin (8 MiB + satır × 1,1 KiB) her ölçümün
  üstünde. T-34 verisinde ölçülenin iki katı; bu veri biçiminde olay başına maliyet düşük.
- Sınır 512 MB. Bu veri biçiminde yaklaşık 3.250 çifte (4,8 MB yükleme) kadar rapor üretilir.
  T-34 verisi (a) sınırın altında kalır. Her satırı kritik olan 10 MB veri (b) sınırı aşar;
  3. oturumda bunun raporu için 1,6 GB ölçülmüştü.
