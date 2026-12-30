# ProofTrail — Yol Haritası

Sürüm 0.4 · 25 Aralık 2026

Başlangıç: 21 Aralık 2026, 00.00 · Son teslim: **4 Ocak 2027, 00.00** (3 Ocak gecesi,
Türkiye saati, UTC+3). Son geliştirme günü 3 Ocak 2027.

## 1. Oturumlar ve rehber fazları

| Oturum | Rehber fazı (gün) | Tarih | Çıktı | Bitti sayılması için | Durum |
|---|---|---|---|---|---|
| 1. Tasarım | 01 Gereksinimler (1-2) + 02 Mimari (3-4) | 25 Ara | REQUIREMENTS, ARCHITECTURE, ROADMAP, AI_GUIDELINES, AI_USAGE_LOG, docs/aciklamalar.md | Kod yok; 11. bölümdeki kararlar kapanmış | Tamamlandı (commit `bbe9b88`). Mimari revizyon v0.4 aynı gün işlendi; tasarım donduruldu (K-63) |
| 2. Çekirdek | 03 Çekirdek ve modüller (5-8) | 26-28 Ara | İçe aktarım, eklentiler, korelasyon, risk, veritabanı | T-01…T-13, T-17…T-26, T-29, T-33, T-36, T-38…T-46, T-50…T-52 geçiyor | Tamamlandı, bir eksikle (son commit `f6db100`): iskelet; beklenen sonuçlar (K-46); domain ve ingest; eklentiler ve Analysis Engine; korelasyon; risk; persistence. T-29 risk adımında (K-77). *Düzeltme (3. oturum, 2. parça):* önceki metin "Tamamlandı" idi, ama T-36 (import sınırları) yazılmamıştı; 3. oturumda yazıldı. T-12, T-22 ve T-23'ün "POST'ta 400" kısmı ve T-38'in rapor satırı API ve rapor adımında sınanır |
| 3. Entegrasyon | 04 Entegrasyon (9-10) | 29-30 Ara | API, arka plan işleri, rapor, Docker | T-14…T-16, T-27, T-28, T-30…T-32, T-34, T-35, T-37, T-47…T-49, T-53, T-54 geçiyor | Devam ediyor (25 Ara başladı): core (iş hattı, işçi, açılış) yazıldı; T-14, T-15, T-30 (veritabanı kısmı), T-47…T-49, T-53 geçiyor. 2. oturumdan kalan T-36 yazıldı. Üç katmanlı JSON rapor ve beş tablolu CSV yazıldı; T-31, T-37 geçiyor (K-108…K-117). Şema sürümü denetimi yazıldı; T-54 geçiyor (K-118). API yazıldı (`python -m prooftrail`); T-12, T-16, T-22, T-23, T-27, T-30, T-32 ve T-35'in API kısımları geçiyor (K-119). Docker imajı yazıldı ve `scripts/docker_check.sh` ile doğrulandı (K-120). Kalan (testlerde adı geçmiyor): T-28 (yapılandırmadan eklenti), T-34 (10 MB süre testi). *4. oturum, 1. parçada yazıldı; ikisi de geçiyor (T-34 ortancası 29,62 sn, sınıra çok yakın).* |
| 4. Kalite | 05 Kalite ve güvenlik (11-12) | 31 Ara-1 Oca | CI, güvenlik kontrolleri, refactoring, TEST_REPORT, SECURITY | CI yeşil, rapor gerçek çıktılı | Tamamlandı (30 Ara): CI yeşil, `TEST_REPORT.md` ve `SECURITY.md` yazıldı |
| 5. Teslim | 06 Teslim (13-14) | 2-3 Oca | README, CHANGELOG, sürüm etiketi, 2-3 sayfa PDF, 3-5 dk demo | Sıfırdan kurulum denenmiş | Devam ediyor (30 Ara başladı): README, CHANGELOG, sürüm 0.1.0; sıfırdan kurulum denendi |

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
5. Korelasyon: birleştiren ilişkiler, temporal_proximity ve FindingRelation (K-29, K-58…K-60;
   T-10, T-25, T-38…T-46) → Risk ve risk kanıtı doğrulaması (T-03…T-05, T-24, T-29, T-50…T-52)
   → sıra bağımsızlığı (T-13).
6. Modül sınırlarını `ast` ile denetleyen import testi (K-56, T-36; onaylandı). Data Collector
   veritabanını bilmez; kayıtlı hash'ler core'dan parametre olarak gelir (K-51).
7. Çekirdek bitince 10 MB senaryosu ilk kez ölçülür ve gerçek süre not edilir. Kabul testi
   (T-34) 3. oturumdadır; o zamana kadar 30 sn bir hedeftir (K-57).

### 3. Entegrasyon (29-30 Aralık)
- FastAPI uçları, hata gövdesi; 422 çevirisi, JOB_NOT_FINISHED / JOB_FAILED (K-40, T-32), yükleme sınırı (T-27).
- Açılış kilidi: ikinci kopya açılmaz, düzgün kapanış ve çökmeden sonra yeniden açılış (K-62,
  T-47, T-48).
- Tek işçi, açılış kurtarması: running ve queued (T-15), eklenti ve veritabanı hatası (T-14),
  analiz sürerken API yazması (T-30).
- Başarısız analizde veri tutarlılığı (K-01, K-36, T-49); risk kanıtı doğrulama ihlali → INTERNAL_ERROR (T-53).
- Reporting: JSON ve CSV, OBSERVED/INFERRED/UNKNOWN, CSV formül etkisizleştirme (K-49, T-31),
  analiz içi numaralar ve rapor eşitliği (K-55, T-37); doğrudan ilişkiler, yakınlık notu,
  nedensellik cümlesi, incident süresi ve olay sayısı; CSV'de `incident` ve `relation` satırları
  (K-41, K-59).
- Ön kontrol threadpool'da, JSON derinlik sınırı (K-54, T-35); veritabanı klasörünün altındaki
  geçici klasör ve açılış temizliği (K-53, T-15).
- 10 MB süre testi (K-57, T-34): (a) verisi 3 kez ölçülür, ortanca ≤ 30 sn; en düşük, ortanca ve
  en yüksek süre yazılır.
- Yapılandırmadan yeni eklenti ekleme kanıtı (T-28). Uçtan uca API testi (T-16).
- Dockerfile; port yalnızca 127.0.0.1'e açılır (K-38).

### 4. Kalite (31 Aralık-1 Ocak)
- GitHub Actions: ruff, mypy, pytest. *4. oturum, 1. parça C'de yazıldı (`.github/workflows/ci.yml`); gerçek sonuç push'tan sonra proje sahibiyle kontrol edilecek.*
- Hata senaryoları, regresyon testleri, refactoring.
- İyileştirme adayı: en kötü durum verisinin (b, her satır kritik) süresi ve belleği (K-57),
  raporda da (b): yaklaşık 45 sn ve 1,6 GB.
- İyileştirme adayı: `load_events`'in hızı (10 MB (a) verisinde 9,42 sn; rapor süresinin çoğu).
  *4. oturum, 1. parça B'de yapıldı:* istek başına 5,19 → 1,44 sn; rapor 7,82 → 4,56 sn, iş 22,06 → 17,15 sn (`docs/olcumler.md`).
- **Yerel web arayüzü** (proje sahibinin isteği, 3. oturum; önceki "tek dosyalık HTML rapor"
  maddesinin genişletilmiş hali, 3. oturumda yazılmaz): dosya yükleme, iş durumu ve üç katmanlı
  rapor (K-110) aynı sunucudan verilir; hiçbir dış kaynak (CDN, yazı tipi) yüklenmez. Arayüz aynı
  kökenden çalışır, bu yüzden Origin kuralı (K-119) ona izin verir; mevcut uçları kullanır.
- `TEST_REPORT.md` (gerçek komut ve çıktı), `SECURITY.md`.

### 5. Teslim (2-3 Ocak)
- `README.md` (kurulum, çalıştırma, API, örnek kullanım; dış veri kaynağı ve lisansı;
  Windows'ta yalnızca Docker desteği, K-62),
  Docker'da konteyner açıldıktan sonra `/api/v1/health` yanıt verene kadar bekleme adımı (açılır açılmaz gelen
  istek "Connection reset by peer" alabiliyor; proje sahibi gerçek kullanımda gördü, 4. oturum),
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
| Açılış kilidi `fcntl` kullanır (K-62) | Windows'ta doğrudan çalışmaz | Windows'ta yalnızca Docker; README'de yazılır |
| Korelasyon kuralları daha sıkı (v0.4) | Yakın ama kanıtsız bulgular ayrı incident kalır | temporal_proximity notu raporda gösterilir (K-58) |
| En kötü durum verisi (b) yavaş ve bellek yoğun: 70,37 sn, 1.033 MiB (Kayıt 015) | Her satırı kritik 10 MB dosya 30 sn'yi aşar | Sınır konmaz, bilinen sınırlama olarak raporlanır; 4. oturumun iyileştirme adayı (K-57) |
| 2. oturuma 12 yeni test eklendi (v0.4) | Zaten kısa olan 2. oturum yüklendi | Testler küçük sentetik veriyle; bonus özellik yok |

## 6. Tasarım dondurma ve fikir listesi (K-63)

Tasarım 25 Aralık 2026'da, v0.4 revizyonuyla dondurulmuştur. Bundan sonra:

- Yeni fikirler bu listeye yazılır, tasarım belgelerine işlenmez.
- Tasarım yalnızca gerçek bir hata bulunursa değiştirilir. Değişiklik, kanıtıyla birlikte proje
  sahibine sorulur ve karar kaydına eski metin korunarak işlenir.

| Tarih | Fikir | Kaynak | Durum |
|---|---|---|---|
| — | Henüz yok | — | — |

## 7. Sıradaki geliştirmeler

Dış veri ölçümünden (docs/dis_veri.md) çıkanlar. Hiçbiri uygulanmadı. Her biri önce K
kararı, tahmin ve geliştirme senaryolarında ölçüm ister. Son sınav senaryoları (fox,
harrison, wardbeck) artık görülmüş sayılır; yeni bir sınav için başka bir veri gerekir.

| Geliştirme | Neden | Kaynak |
|---|---|---|
| Uzun süren giriş hatalarının birkaç gruba bölünmesi | Tek bir hata dizisi FailedLoginBurst'ün 300 sn'lik penceresine göre birkaç gruba bölünüyor: bir saatte 105 hata 4 grup, 1,5 saatte 66 hata 7 grup oldu. Liste bunları ayrı olaylar gibi gösteriyor; tek bir dizi olarak görünmeleri gerekir. | dis_veri.md, üçüncü tur, sakin günlerdeki 14 grup |
| Farklı saldırı araçlarıyla deneme | Sekiz senaryonun hepsi aynı saldırı betiği (Nmap, WPScan, dirb, `su`). Başka araçlarla, yavaşlatılmış ya da User-Agent'ı değiştirilmiş bir saldırıyla ölçülmedi. | dis_veri.md, "Bu sonuç neyi kanıtlar, neyi kanıtlamaz" |
| IP ve kullanıcıyı birlikte taşıyan alan | `actor` ya IP ya kullanıcı taşıyor. Bu yüzden aynı saldırının web taraması (IP) ile yetki değişikliği (`www-data`) ayrı gruplarda kalıyor. Şimdi yalnızca "Aynı makinede başka gruplar" ile yan yana gösteriliyor (K-131). | dis_veri.md, üçüncü tur ve son sınav, aynı makine bağlantısı |
