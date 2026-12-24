# ProofTrail — Yol Haritası

Sürüm 0.3 · 25 Aralık 2026

Başlangıç: 21 Aralık 2026, 00.00 · Son teslim: **4 Ocak 2027, 00.00** (3 Ocak gecesi,
Türkiye saati, UTC+3). Son geliştirme günü 3 Ocak 2027.

## 1. Oturumlar ve rehber fazları

| Oturum | Rehber fazı (gün) | Tarih | Çıktı | Bitti sayılması için | Durum |
|---|---|---|---|---|---|
| 1. Tasarım | 01 Gereksinimler (1-2) + 02 Mimari (3-4) | 25 Ara | REQUIREMENTS, ARCHITECTURE, ROADMAP, AI_GUIDELINES, AI_USAGE_LOG, docs/aciklamalar.md | Kod yok; 11. bölümdeki kararlar kapanmış | Belgeler yazıldı, onay ve commit bekliyor |
| 2. Çekirdek | 03 Çekirdek ve modüller (5-8) | 26-28 Ara | İçe aktarım, eklentiler, korelasyon, risk, veritabanı | T-01…T-13, T-17…T-26, T-29, T-33, T-36 geçiyor | Başlamadı |
| 3. Entegrasyon | 04 Entegrasyon (9-10) | 29-30 Ara | API, arka plan işleri, rapor, Docker | T-14…T-16, T-27, T-28, T-30…T-32, T-34, T-35, T-37 geçiyor | Başlamadı |
| 4. Kalite | 05 Kalite ve güvenlik (11-12) | 31 Ara-1 Oca | CI, güvenlik kontrolleri, refactoring, TEST_REPORT, SECURITY | CI yeşil, rapor gerçek çıktılı | Başlamadı |
| 5. Teslim | 06 Teslim (13-14) | 2-3 Oca | README, CHANGELOG, sürüm etiketi, 2-3 sayfa PDF, 3-5 dk demo | Sıfırdan kurulum denenmiş | Başlamadı |

**Takvim notu:** 1. oturum, rehberin 5. gününde (25 Aralık, Türkiye saati) yapıldı. Rehberin
01 ve 02. fazları bu oturumda birlikte kapatılıyor. Rehberin 03. fazı (gün 5-8) bu yüzden bir
gün kısalıyor: 2. oturum 26-28 Aralık. Sonraki oturumlar rehber takvimine oturuyor.

## 2. Oturum hedefleri

### 2. Çekirdek (26-28 Aralık)
1. `pyproject.toml`, paket iskeleti (`src/prooftrail`), K-20 bağımlılıklarının sürümlerinin sabitlenmesi (onayla).
2. **Önce test verisi ve beklenen sonuçlar (K-46):** rehberdeki 7 satır (CSV + JSON) ve kuralları
   sınayan küçük sentetik örnekler `tests/fixtures/` altına yazılır. Her örneğin beklenen
   sayaçları, bulguları ve puanları analiz kodundan **önce** ayrı bir commit'le kaydedilir.
3. Domain tipleri → Data Collector (T-01, T-11, T-12, T-19…T-23, T-33) → veritabanı; WAL + busy_timeout (K-47) (T-02).
4. Eklenti arayüzü + FailedLoginBurst + CriticalSeverity → FailedThenSuccessfulLogin
   çekirdeğe dokunmadan eklenir (T-03…T-09, T-17, T-18, T-26).
5. Korelasyon (T-10, T-25) → Risk (T-03…T-05, T-24, T-29) → sıra bağımsızlığı (T-13).
6. Modül sınırlarını `ast` ile denetleyen import testi (K-56, T-36; onaylandı). Data Collector
   veritabanını bilmez; kayıtlı hash'ler core'dan parametre olarak gelir (K-51).

### 3. Entegrasyon (29-30 Aralık)
- FastAPI uçları, hata gövdesi; 422 çevirisi, JOB_NOT_FINISHED / JOB_FAILED (K-40, T-32), yükleme sınırı (T-27).
- Tek işçi, açılış kurtarması: running ve queued (T-15), eklenti ve veritabanı hatası (T-14),
  analiz sürerken API yazması (T-30).
- Reporting: JSON ve CSV, OBSERVED/INFERRED/UNKNOWN, CSV formül etkisizleştirme (K-49, T-31),
  analiz içi numaralar ve rapor eşitliği (K-55, T-37).
- Ön kontrol threadpool'da, JSON derinlik sınırı (K-54, T-35); kendi geçici klasörü ve açılış
  temizliği (K-53, T-15).
- 10 MB süre testi (K-57, T-34).
- Yapılandırmadan yeni eklenti ekleme kanıtı (T-28). Uçtan uca API testi (T-16).
- Dockerfile; port yalnızca 127.0.0.1'e açılır (K-38).

### 4. Kalite (31 Aralık-1 Ocak)
- GitHub Actions: ruff, mypy, pytest.
- Hata senaryoları, regresyon testleri, refactoring.
- `TEST_REPORT.md` (gerçek komut ve çıktı), `SECURITY.md`.

### 5. Teslim (2-3 Ocak)
- `README.md` (kurulum, çalıştırma, API, örnek kullanım; dış veri kaynağı ve lisansı),
  `CHANGELOG.md`, sürüm etiketi.
- 2-3 sayfalık teknik PDF rapor, 3-5 dakikalık demo.
- Sıfırdan kurulum denemesi.

## 3. Veri stratejisi (K-46)

Kaptanın bildirdiğine göre ortak bir organizatör veri paketi beklenmiyor. Ekipler AIT veri
setiyle sınırlı değil, farklı veri dosyaları da kullanabilir.

1. **Temel kabul verisi:** rehberin 3. sayfasındaki 7 satır (CSV ve JSON).
2. **Kural testleri:** kuralları sınayan küçük sentetik örnekler `tests/` altında. Beklenen
   sonuçları analiz kodundan önce commit'lenir; böylece testler koda göre uydurulmamış olur.
3. **Dış veri denemesi (isteğe bağlı, 3. oturumdan sonra):** hazır bir dış veri seti, onu
   7 alanlı sözleşmeye çeviren **ayrı** bir dönüştürücüyle denenir. Dönüştürücü çekirdeğin
   parçası değildir.
   - İlk aday: AIT Log Data Set V1.1. Kesin seçim o zaman yapılır.
   - Şartlar: veri sentetik olmalı, lisansı uygun olmalı.
   - Dış veri repoya girmez (`data/external/` git dışıdır). Kaynağı ve lisansı README'de yazılır.
4. 1. oturumda veri indirilmez ve üretilmez.

## 4. Çalışma döngüsü

Planla → küçük görev tanımla → AI ile geliştir → diff incele → test et → commit et.
Faz sonunda kabul kriterlerine göre ilerleme kontrol edilir ve eksikler not edilir. Bir faz
başarısızsa önce düzeltilir, sonra yeni özellik eklenir. Her faz sonunda gruba kısa bir
ilerleme notu yazılır: tamamlanan iş, kanıt, sonraki adım, varsa engel.

## 5. Riskler ve bilinen eksikler

| Risk / eksik | Etki | Önlem |
|---|---|---|
| Takvim: 1. oturum 5. günde yapıldı | 2. oturum 4 yerine 3 gün | 2. oturumda önce zorunlu kabul testleri; bonus özellik yok |
| Ağırlıklar kalibre edilmemiş | Puanlar göreli bir endekstir | Raporda ve belgede açıkça yazılır |
| Dosyalar arası korelasyon yok (K-35) | Bölünmüş burst görülmez | Bilinen sınır olarak raporlanır |
| Tek işçi (K-21) | Uzun bir iş diğerlerini bekletir | 10 MB sınırı; teslimde performans ölçümü |
| Kimlik doğrulama yok | Yerel kullanım varsayılıyor | 127.0.0.1 bind (K-17, K-38) |
