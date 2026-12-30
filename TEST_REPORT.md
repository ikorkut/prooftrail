# Test raporu — 0.1.0

Bu rapordaki sayılar 0.1.0 commit'inin çalışma ağacında, 30 Aralık 2026'da alındı.
Çalıştırılmayanlar "çalıştırılmadı" diye yazılıdır. Kabul testlerinin tanımı
[REQUIREMENTS.md](REQUIREMENTS.md) §7'de, beklenen sonuçlar `tests/fixtures/` altındadır.

## Ortam

| | |
|---|---|
| Makine | Kali Linux, çekirdek 7.1.5, 2 çekirdek, 4 GB bellek |
| Python | 3.14.7 (CI ve Docker imajıyla aynı, K-20) |
| Araçlar | pytest 9.2.0, ruff 0.17.8, mypy 2.5.0; FastAPI 0.168.4, SQLAlchemy 2.1.10 (`constraints.txt`) |
| Tarayıcı | Chromium 150 (yalnızca `scripts/ui_check.py` için) |

## Komutlar ve sonuçlar

| Komut | Sonuç |
|---|---|
| `pytest -m "not slow"` | **1.385 geçti**, 5 seçilmedi, 0 düştü; 3 dk 52 sn (1.205 birim, 180 entegrasyon) |
| `pytest -m slow` (T-34 ve iki eklenti süre testi, 5 test) | Yerelde **çalıştırılmadı** (4 GB'lık makinede ağır). CI #10'da (`414912d`): **5 geçti** |
| `ruff check .` ve `ruff format --check .` | Temiz; 150 dosya |
| `mypy` (strict) | Temiz; 133 kaynak dosya |
| `scripts/ui_check.py` (gerçek tarayıcıda CSP, güvenilmez metin, sayfa düzeni) | **362 denetim geçti**, 0 düştü; 9 dk 14 sn |
| `scripts/docker_check.sh` (imaj, bayraklar, kapanış, kurtarma) | **32 denetim geçti**, 0 düştü; 3 dk 10 sn |

Docker denetiminden seçmeler: imaj 167 MB, kullanıcı 10001, yetkiler `CapEff: 0`, yalnızca
`/data` yazılabilir; örnek dosya 80.50; 10 MB'lık veri (a) konteynerin sınırları içinde
(2 GB, 200 süreç) 25,7 sn'de analiz edildi, en yüksek bellek 451 MiB; `docker stop` iş
sürerken 9 sn'de çıktı ve iş `INTERRUPTED` oldu; aynı volume'da ikinci konteyner kod 3 ile
reddedildi; eski şemalı volume'a dokunulmadı.

**CI** (`.github/workflows/ci.yml`, ubuntu-24.04): `checks` (ruff, format, mypy, pytest
`not slow`), `t34` (pytest `slow`) ve `docker` (build ve kısa bir yükle → rapor) işleri.
Son kayıt CI #10, commit `414912d`: üç iş de yeşil, Python 3.14.7. Kaydı proje sahibi
okudu; aşağıdaki T-34 sayıları oradan.

## Rehberin istedikleri

Rehberin zorunlu alanları [REQUIREMENTS.md](REQUIREMENTS.md) §6'dadır.

| Rehber alanı | Gösteren test | Sonuç |
|---|---|---|
| Rehberin 7 satırlık örneği | T-01 (CSV ve JSON), T-04 (`tests/unit/test_fixtures.py`, `tests/fixtures/expected/t01.json`, `t04.json`) | 5 geçerli, 1 tekrar, 1 geçersiz; 1 olay grubu, 80.50, yüksek. Geçti |
| Python / OOP, katmanlar | `tests/unit/test_import_boundaries.py` (T-36), mypy | Geçti; izin verilmeyen bir import testi düşürüyor (bilinçli bozmayla denendi, Kayıt 019) |
| REST API | `tests/integration/test_api.py`, `test_api_process.py` (T-16, T-32) | Geçti: yükle, durumu sor, raporu al; sabit hata gövdesi |
| Veritabanı, kalıcı geçmiş | `tests/unit/test_persistence.py` (T-02, T-11), `tests/integration/test_schema_version.py` (T-54) | Geçti |
| Eklenti mimarisi | `tests/integration/test_t28_config_plugin.py` (T-28), `tests/unit/test_plugin_manager.py` | Geçti: yapılandırmaya eklenen eklenti çekirdek değişmeden çalışıyor |
| JSON / CSV içe aktarım ve hatalı satırlar | T-01, T-12, T-19…T-23, T-35 | Geçti |
| Asenkron çalışma | `tests/integration/test_core_jobs.py`, `test_core_process.py` (T-14, T-15, T-30, T-47…T-49) | Geçti |
| Hata yönetimi ve log | T-12, T-14, `tests/unit/test_logging_setup.py`, `test_api.py::test_unexpected_error_is_a_fixed_500_without_details` | Geçti; logda satır içeriği yok |
| Pytest | Bu rapor | 1.385 geçti |
| Docker / CI | `scripts/docker_check.sh`, `tests/unit/test_docker_config.py`, CI | 32/32; CI #10 yeşil |

**Bütün kabul testleri (T-01…T-69) geçti.** Nerede olduklarını:

- Girdisi ve beklenen sonucu dosyada olanlar (T-01…T-13, T-17…T-26, T-29, T-33, T-38…T-46,
  T-50…T-52, T-55, T-58…T-62, T-64, T-65, T-69): `tests/unit/test_fixtures.py` ve
  `test_analysis_fixtures.py`, beklenenler `tests/fixtures/expected/tNN.json`.
- Süreç, API ve sınırlar (T-14…T-16, T-27, T-30, T-32, T-35, T-47…T-49, T-54):
  `tests/integration/`.
- Diğerleri: T-28 `test_t28_config_plugin.py`, T-31 ve T-63 `tests/unit/test_reporting.py`,
  T-36 `test_import_boundaries.py`, T-37 `test_core_report.py`, T-53 `test_risk.py`,
  T-56 `test_order_independence.py`, T-57 `test_excluded_rows.py`, T-66 `test_api_browse.py`,
  T-67 `test_invisible_characters.py`, T-68 `test_report_budget.py`.
- T-34 `tests/integration/test_t34_timing.py`, yalnızca CI'da (aşağıda).

## 10 MB performans ölçümü (T-34)

Veri test sırasında üretilir, depoya girmez: tek aktör ve varlık, saniyede bir `login_failed`.
Üreticiyi bu commit'te çalıştırdım: **174.761 satır, 10.485.721 bayt.** İçe aktarım dahil
analiz, her seferinde boş bir veritabanıyla 3 kez ölçülür; sınır ortanca ≤ 30 sn (K-57).

| Ölçüm | En az | Ortanca | En çok | Sınır |
|---|---|---|---|---|
| CI #10, `t34` işi (ubuntu-24.04, `414912d`) | 14,69 sn | **14,81 sn** | 14,86 sn | 30 sn |

Kaynak: CI #10'un `t34` işinin kaydı (commit `414912d`, Python 3.14.7); aynı kayıtta satır ve
bayt sayısı da yukarıdakiyle aynı. Yerelde T-34 çalıştırılmadı. Önceki yerel ölçümler
ve hız çalışmasının geçmişi: [docs/olcumler.md](docs/olcumler.md).

## Testlerin bulduğu gerçek hatalar

1. **Log sırası yarışı (Kayıt 018).** Süreç testleri 5 çalıştırmada bir kez düştü. Neden:
   `job_queued` logu iş işçiye verildikten sonra yazılıyordu, işçinin `job_started` logu önce
   düşebiliyordu. Log artık işçiye vermeden önce, kilit altında yazılıyor; yapay gecikmeyle de
   test geçiyor.
2. **`24:00:00` saati (Kayıt 026).** Zaman denetimi hızlandırılırken bir test, yeni yolun
   `24:00:00`'ı ertesi günün gece yarısı olarak kabul ettiğini, eskisinin reddettiğini gösterdi.
   Saat 00-23 ile sınırlandı.
3. **JavaScript sözdizimi hatası (Kayıt 044).** Bir sayfa modülünde aynı koşul iki kez
   yazılmıştı; pytest JS'i denetlemediği için yakalamadı, `ui_check` yakaladı (hiçbir sayfa
   çizilmedi). Düzeltildi; modüller ayrıca `node --check` ile denetlendi.
4. **Rapor dilinde yasak kelime (Kayıt 076).** Yeni kuralın önem cümlesinde "saldırgan"
   geçiyordu. Rapor kötü niyet iddia etmez (K-111); kelime testi düştü ve cümle yeniden yazıldı.
5. **CSV satır sonları (Kayıt 047 ve 079).** Beklenen CSV dosyalarını metin olarak
   düzenleyince CRLF satır sonları LF'ye döndü; bayt bayt karşılaştıran testler düştü. İki
   seferde de değişiklik bayt düzeyinde yeniden yapıldı.

**Testlerin kaçırdığı:** uyarı olmayan sayfalarda "null" yazıyordu; bütün testler geçiyordu, hatayı
proje sahibi gerçek Chrome'da elle bakarken buldu (Kayıt 044). Nedeni, tarayıcının `append()`'inin
`null`'ı metne çevirmesiydi; düzeltildi ve `ui_check` artık her sayfada "null", "undefined",
"NaN" ve "[object" arıyor.

## Neyi test etmedik

- **Gerçek, kurumsal günlükler.** Bütün testler sentetik veriyle. Dış veriyle denemenin
  sonuçları ve neyi kanıtlamadığı: [docs/dis_veri.md](docs/dis_veri.md).
- **Yeni kuralların yanlış alarm oranı.** Ölçecek normal kullanıcı davranışı içeren veri yoktu.
- **Yük ve uzun süreli çalışma.** Tek işçi, en çok 10 MB; günler süren çalışma ve büyüyen
  veritabanının hızı ölçülmedi.
- **Tarayıcılar.** Yalnızca Chromium (ui_check) ve proje sahibinin Chrome'u; Firefox ve Safari yok.
  Erişilebilirlik için yalnızca kontrast hesaplandı.
- **Platformlar.** Windows ve macOS'ta Python yolu denenmedi; Windows'ta yalnızca Docker
  destekleniyor.
- **Güvenlik.** Bağımsız bir sızma testi yapılmadı. Neyin korunduğu:
  [SECURITY.md](SECURITY.md).
- **Bu turda:** `pytest -m slow` yerelde çalıştırılmadı.
