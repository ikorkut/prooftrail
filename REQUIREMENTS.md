# ProofTrail — Gereksinimler

Sürüm 0.4 · 25 Aralık 2026 · Operation Phantom, Challenge 002 (Phantom Core)

Bu belge tasarım v0.2'yi ve 1. oturumda proje sahibinin verdiği kararları birleştirir.
Kararlar `K-xx`, kabul testleri `T-xx` biçiminde numaralıdır. K-01…K-18 ve T-01…T-16
tasarım v0.2'den aynen korunmuştur. K-19 ve sonrası ile T-17 ve sonrası 1. oturumda
eklenmiştir. v0.4'te mimari revizyon işlendi: K-58…K-63 ve T-38…T-53 eklendi, T-25 değişti.
2. oturumda K-20 ve K-10 değişti (K-83); K-23, K-34, K-52, K-59 netleşti; K-64…K-82 ve K-84…K-100 boşluk doldurma olarak, K-83 ölçümle bulunan sorun üzerine eklendi (K-63 notu). 3. oturumda K-57 ve T-34 netleşti; K-101…K-107 boşluk doldurma olarak eklendi; K-108 (§3.3'e istisna), K-109…K-117 (üç katmanlı rapor, beş tablolu CSV) K-118 (şema sürümü), K-119 (API ayrıntıları) ve K-120 (Docker) proje sahibinin kararıyla eklendi; K-41 değişti.
Tasarım v0.4 ile dondurulmuştur (K-63). Tam karar listesi `ARCHITECTURE.md` §12'dedir. Yarışma rehberiyle çelişki
görülürse rehber geçerlidir ve çelişki proje sahibine sorulur.

## 1. Amaç

ProofTrail, dosya olarak verilen sentetik güvenlik olaylarını içe aktaran, ilişkilendiren,
puanlayan ve her sonucun kanıtını gösteren yerel bir analiz platformudur. Yalnızca neyin
şüpheli olduğunu değil, bu sonuca nasıl ulaşıldığını da açıklar.

### Dört temel ilke

1. **Anomali, saldırı demek değildir.** Sistem hüküm vermez, incelenecek bulgu üretir.
2. **Bilmediğini uydurmaz.** Eksik bilgi raporda açıkça görünür (UNKNOWN bölümü).
3. **Tek kritik olay bastırılmaz.** Az sayıda olması, önemsiz olduğu anlamına gelmez.
4. **Aynı veri, aynı ayar, aynı sonuç.** Puan o anki saate veya çalıştırma sayısına bağlı değildir.

## 2. Kapsam

| MVP'de var | MVP'de yok |
|---|---|
| CSV ve JSON içe aktarımı, doğrulama, tekrar ve çakışma yönetimi | Adaptif öğrenme ve davranış profilleri |
| Dokuz analiz eklentisi, korelasyon, açıklanabilir risk puanı | Otomatik müdahale |
| Kalıcı analiz geçmişi, REST API, arka planda analiz | IP, cihaz rolü, yetki gibi şemada olmayan alanlar |
| JSON ve CSV rapor, Docker, Pytest, GitHub Actions | Dosyalar arası korelasyon (K-35) |
| | Dış veri seti dönüştürücüsü (3. oturumdan sonra, isteğe bağlı; K-46) |

**Güvenlik sınırı:** Yalnızca yerel ve sentetik veri kullanılır. Gerçek sistem taraması,
parola denemesi ve saldırı otomasyonu yoktur. Uygulama dışarıya istek göndermez; konteynerin dış ağ erişimi ayrıca engellenmez (K-120). Gerçek olay kayıtları, kişisel
bilgi ve gizli anahtarlar GitHub'a veya AI servislerine yüklenmez.

## 3. Veri sözleşmesi

Rehberdeki ortak sözleşme değiştirilmez. Her kayıtta yedi alan bulunur:

| Alan | Tür | Kural |
|---|---|---|
| `event_id` | metin | Boş olmayan, benzersiz metin |
| `timestamp` | metin | ISO 8601. Saat farkı zorunludur, değer UTC'ye çevrilir (K-22) |
| `source` | metin | Boş olmayan; örn. auth, app, file |
| `asset_id` | metin | Boş olmayan; kurgusal varlık, örn. LAB-01 |
| `event_type` | metin | Boş olmayan; örn. login_failed, login_success, file_changed |
| `severity` | tam sayı | 0-4 arası; 0 bilgi, 4 kritik (K-23) |
| `actor` | metin | Boş olmayan; kurgusal kullanıcı/işlem kimliği, kişisel bilgi içermez |

### Doğrulama kuralları

- **K-22 Zaman damgası:** `Z` ve `+00:00` aynı kabul edilir. `+03:00` gibi bir saat farkı
  belirtilmişse değer UTC'ye çevrilir. Saat farkı olmayan ya da yalnızca tarih içeren değer
  geçersizdir. En fazla 6 basamaklı kesirli saniye kabul edilir, fazlası geçersizdir (K-50).
  Kabul edilen biçim ve sınır durumları K-72'dedir.
  Çevrilen satırların sayısı raporda gösterilir: saat farkı sıfırdan farklı geçerli satırlar;
  `Z` ve `+00:00` sayılmaz; tekrar ve çakışma satırları dahildir (K-66).
- **K-23 Tipler ve normalizasyon:** JSON'da `severity` gerçek bir tam sayı olmalıdır;
  `"2"`, `2.0` ve `true/false` geçersizdir. CSV'de baştaki ve sondaki boşluk kırpıldıktan
  sonra tam olarak tek ASCII rakam (0-4) kabul edilir (K-73). Metin alanlarında baştaki ve sondaki boşluk kırpılır,
  büyük/küçük harf korunur. İçerik hash'i bu normalize değerlerden hesaplanır.
- **K-50 Ortak normalizasyon:** Metinler Unicode NFC'ye çevrilir. Zaman UTC'de ve tek biçimde
  yazılır: `YYYY-MM-DDTHH:MM:SS.ffffffZ` (her zaman 6 kesir basamağı). Bu normalize değer hem
  saklanır, hem korelasyonda karşılaştırılır, hem de hash'e girer.
- **K-24 Alanlar:** Yedi alanın hepsi boş olmayan bir değer taşımalıdır, yoksa satır geçersiz
  olur. CSV başlığında zorunlu bir sütun eksikse dosyanın tamamı reddedilir. Fazla sütun ya da
  JSON anahtarı yok sayılır, hash'e girmez ve raporda uyarı olarak sayılır: her farklı alan adı için
  bir `EXTRA_FIELD` (K-67). Sütun sırası serbesttir.
- **K-25 Satır numarası ve dosya biçimi:** CSV'de fiziksel satır numarası kullanılır (başlık 1.
  satırdır). JSON'da 1'den başlayan kayıt sırası kullanılır. Biçim dosya uzantısından anlaşılır
  (`.csv` / `.json`); başka uzantı 415 ile reddedilir. Kodlama UTF-8'dir, BOM tolere edilir,
  CSV ayırıcısı virgüldür.

### Satır sınıflandırması ve sayaçlar (K-01 … K-04, K-27)

Her satır tam olarak bir sayaca girer. Sayaçların toplamı veri satırı sayısına eşittir.

| Sayaç | Anlamı |
|---|---|
| `new_events` | İlk kez görülen olay |
| `reused_events` | Veritabanında aynı kimlik ve aynı içerikle zaten bulunan olay (K-02) |
| `duplicate_rows` | Aynı dosyada, aynı kimlik ve aynı içerikle gelen fazladan kopya |
| `invalid_rows` | Kurala uymayan satır (K-04) |
| `conflict_rows` | Aynı dosyada aynı kimlik, farklı içerik (K-03, K-123). O kimliğin bütün geçerli satırları buraya girer (K-27). Başka dosyada kayıtlı kimliğin farklı içeriği çakışma değil, yeni olaydır |

Geçerli benzersiz olay sayısı = `new_events + reused_events`.

Örnek 7 satırda (rehber s. 3) beklenen değerler:

| Sayaç | 1. yükleme | 2. yükleme |
|---|---|---|
| new_events | 5 | 0 |
| reused_events | 0 | 5 |
| duplicate_rows | 1 | 1 |
| invalid_rows | 1 | 1 |
| conflict_rows | 0 | 0 |
| **Toplam** | **7** | **7** |

## 4. Kullanıcı senaryoları

| No | Kim | Senaryo | Bağlı kararlar / testler |
|---|---|---|---|
| US-01 | Analist | Bir CSV veya JSON dosyasını API'ye yükler ve hemen bir `job_id` alır. Analiz bitmeden yanıt döner. | K-16, K-21, K-37 · T-16 |
| US-02 | Analist | `job_id` ile işin durumunu (queued / running / completed / failed) ve varsa hata kodunu sorgular. | K-15, K-36, K-40 · T-14, T-15 |
| US-03 | Analist | Bir incident'ı açar. Ne gözlendiğini, ne çıkarıldığını ve neyin bilinmediğini, kanıt olay kimlikleriyle birlikte görür. | K-13, K-14 · T-03, T-04 |
| US-04 | Analist | Puanın hangi bileşenlerden geldiğini ve her sinyal olmasaydı puanın kaç olacağını görür. | K-12, K-14, K-31 · T-04, T-24 |
| US-05 | Analist | Sayaçları, hatalı ve çakışan satırları ve sürüm bilgilerini içeren raporu JSON veya CSV olarak indirir. CSV'yi hesap tablosunda güvenle açar. | K-05, K-41, K-42, K-49 · T-01, T-11, T-12, T-31 |
| US-06 | Analist | Aynı dosyayı yeniden yükler. Olaylar çoğalmaz, bulgular ve puanlar aynı kalır. | K-01, K-02, K-35 · T-02, T-13 |
| US-07 | Geliştirici | Yeni bir analiz eklentisi yazar ve yalnızca yapılandırmaya ekleyerek etkinleştirir. Çekirdek koda dokunmaz. | K-32, K-39 · T-28 |
| US-08 | Geliştirici | Projeyi Docker ile yerelde çalıştırır. API dış ağa açılmaz. Uygulama dışarıya istek göndermez; konteynerin dış ağ erişimi ayrıca engellenmez (K-120). | K-17, K-38 |

## 5. Fonksiyonel gereksinimler

### 5.1 İçe aktarım (Data Collector)
- **FR-01** CSV ve JSON dosyalarını aynı kurallarla okur. Aynı içerik iki biçimde de aynı sonucu verir (T-01).
- **FR-02** Bozuk bir satır dosyayı düşürmez; satır numarası ve neden koduyla raporlanır (K-04).
  Neden kodları ve sıralama K-68'dedir. CSV ve JSON'un belgede yazmayan girdileri (yinelenen
  sütun/anahtar, uzun hücre, çok uzun sayı, geçersiz Unicode, tırnak içinde satır sonu) K-70…K-75'tedir.
  JSON sözdizimi bozuksa dosyanın tamamı reddedilir.
- **FR-03** Her olay bir kez saklanır. Her analiz kullandığı olaylara bağlanır (K-01). Analiz
  başarısız olsa da kaydedilen olaylar ve bağları korunur, sonraki analizde yeniden kullanılır.
- **FR-04** Tekrar ve çakışmalar §3'teki kurallarla ayrılır. Kayıtlı bir olay hiçbir zaman değiştirilmez (K-02, K-03, K-27).
- **FR-05** 0 baytlık dosya, sözdizimi bozuk JSON ya da zorunlu sütunu eksik CSV başlığı
  POST anında 400 ile reddedilir ve iş oluşturulmaz. Geçerli ama veri satırı olmayan dosya
  `completed` olur, sayaçlar 0'dır ve "veri yok" uyarısı (`NO_EVENTS`) verilir (K-26, K-69). Ön kontrol threadpool'da
  çalışır ve event loop'u bloklamaz. İç içelik derinliği 32'yi aşan JSON 400 INVALID_FILE ile
  reddedilir. 3-32 arasında K-24 geçerlidir: iç içe değer zorunlu alandaysa satır geçersiz,
  fazladan anahtardaysa yok sayılır, uyarı sayılır, satır geçerli kalır (K-54).
- **FR-06** Dosya boyutu sınırı varsayılan 10 MB'dir ve ayardan değiştirilebilir. Aşılırsa 413 döner (K-37).
  Yüklenen dosya yalnızca uygulamanın kendi geçici klasörüne (veritabanı klasörünün altındaki
  `tmp/`) yazılır; ani kapanmadan kalan dosyalar açılışta yalnızca o klasörden silinir (K-53).
- **FR-06a** Data Collector veritabanını bilmez. Kayıtlı hash'leri core persistence'tan okur ve
  sınıflandırıcıya parametre olarak verir (K-51).

### 5.2 Tespit (Plugin Manager + Analysis Engine)
- **FR-07** Etkin eklentiler `config.toml` içinden noktalı yol ile seçilir ve yüklenir (K-39).
  Ayar doğrulaması ve yükleme hataları K-79'dadır.
- **FR-08** Her eklenti ortak arayüze uyar, olayları alır ve kanıta bağlı bulgular döndürür.
  Eklentiler veritabanına bağlanmaz.
- **FR-09** **FailedLoginBurst (K-06, K-28):** Aynı aktör ve varlıkta, 300 saniye içinde (300.
  saniye dahil) en az 3 `login_failed` varsa bulgu üretir. Pencere tanımı K-28'dedir. Pencereler
  iki işaretçiyle O(n) hesaplanır ve olay listesi değil ilk/son event_id, ilk/son zaman ve sayı
  olarak saklanır (K-52). Saklanan liste zamanca ilk 100 pencere + en yoğun pencereyle sınırlıdır;
  toplam sayı ve kısaltma bilgisi tutulur (K-83). 10 MB'lık yoğun veride analiz ≤ 30 sn (K-57).
- **FR-10** **CriticalSeverity (K-07):** `severity = 4` olan her olay için bir gözlem bulgusu
  üretir. Bu bir saldırı iddiası değildir.
- **FR-11** **FailedThenSuccessfulLogin (K-08, v0.3):** Bir `login_success` olayı için, bu
  olaydan kesin olarak önce ve en fazla 300 sn uzakta bir başarısız deneme L bulunmalı ve
  [L−300 sn, L] aralığında en az 3 `login_failed` olmalıdır. Birden çok uygun L varsa en
  sonuncusu alınır. Aynı saniyedeki deneme sayılmaz. Her burst zinciri için ilk uygun başarılı
  giriş kanıt olur.
- **FR-32** **MassFileChange (K-124):** Aynı aktör ve varlıkta 60 sn içinde (uç dahil) en az 20
  `file_changed` varsa bulgu üretir (FREQUENCY). Yedekleme ve güncelleme de olabileceğini raporda söyler.
- **FR-33** **SourceEscalation (K-125):** Aynı aktör ve varlıkta 300 sn içinde (uç dahil), zamanı ve
  severity'si kesin artan, en az 3 farklı kaynaktan (büyük/küçük harf eşit sayılır) olay dizisi
  varsa bulgu üretir (SEQUENCE). Zincirler olay paylaşmaz ve deterministiktir; saldırı iddiası değildir.
- **FR-34** **WebErrorBurst (K-128):** Aynı aktör ve varlıkta 60 sn içinde (uç dahil) en az 30
  `web_error` varsa bulgu üretir (FREQUENCY). Bozuk sayfa, silinmiş içerik ve izleme botu da olabileceğini raporda söyler.
- **FR-35** **ScanAlert (K-129):** Bir algılayıcı trafiği kendisi tarama diye adlandırmışsa
  (`scan_detected`) aynı aktör ve varlık için tek bulgu üretir (eşik 1, pencere ve sinyal yok;
  puan yalnızca severity'den). Yetkili tarama ve envanter aracı da olabileceğini raporda söyler.
- **FR-36** **ServiceAccountPrivilege (K-130):** Aktör ayardaki servis hesabı listesindeyse
  (`service_accounts`, birebir) başarılı `privilege_change` olayları için aynı aktör ve varlıkta
  tek bulgu üretir (pencere ve sinyal yok; puan yalnızca severity'den). Bakım betiği ve dağıtım
  aracı da olabileceğini raporda söyler.
- **FR-37** **Aynı makinede başka gruplar (K-131):** Olay grubu sayfası aynı analizde, aynı
  varlıkta, 24 saat öncesi ve sonrası içindeki farklı aktörlü grupları gösterir (en çok 5 satır,
  fazlası sayıyla) ve bunun bir ilişki kanıtı olmadığını yazar. Puan, grup ve rapor değişmez.
- **FR-38** **NewAccountPrivilege (K-139):** Bir `account_created` olayından sonra, aynı hesap ve
  aynı makinede `new_account_window_seconds` (3600) içindeki ilk başarılı `privilege_change`
  için SEQUENCE bulgusu üretir (açılış severity 3 ise 81,00, yüksek). Aynı puanın yeni bir
  çalışana açılıp sudo verilen hesapta ve kurulum betiklerinde de çıkacağını raporda söyler;
  metin puanı sayıyla yazmaz, çünkü severity veriden gelir (K-140).
- **FR-12** Eşik (3) ve pencere (300 sn) ayardan değiştirilebilir. Korelasyonun süre sınırı (300 sn) ayrı bir ayardır:
  `correlation_window_seconds` (K-84).
- **FR-13** Bir eklenti hata verirse iş `failed` olur, hata kodu `PLUGIN_ERROR` ve eklentinin
  adı ile sürümü kaydedilir. Eksik analiz tam gibi gösterilmez (K-36). Geçersiz bulgu tanımı K-81'de,
  hata ayrıntısında yalnızca istisna sınıfının bulunması K-82'dedir. Finding,
  FindingEvidence, Incident, FindingRelation ve RiskBreakdown yazılmaz. Aynı dosyanın yeniden
  yüklenmesi yeni bir iş oluşturur; olaylar çoğalmaz (T-49).

### 5.3 Korelasyon
- **FR-14** *(v0.4'te değişti)* Aynı aktör ve varlıktaki bulgular yalnızca birleştiren bir
  ilişkiyle aynı incident'a girer: `shared_evidence` (ortak olay, en az birinde contributing),
  `behavioral_sequence` (SEQUENCE bulgusunun login_success'inden kesin olarak sonra ≤ 300 sn
  içinde kritik kanıt), `repeated_critical_behavior` (aynı event_type'ta ardışık iki kritik kanıt
  arası ≤ 300 sn, toplam süre sınırı yok). Kritik kanıt, severity 4 olan contributing olaydır.
  300. saniye dahildir. Bağlantı geçişlidir (K-09, K-29, K-61). *Önceki metin: "…ortak olayları
  varsa ya da kanıt zaman aralıkları arasında en fazla 300 sn varsa tek incident altında toplanır."*
- **FR-14a** Yalnızca zamanca yakın (≤ 300 sn) ama ilişkisi olmayan incident'lar ayrı kalır, puan
  etkilenmez; ardışık çift için `temporal_proximity` kaydedilir ve raporda "yakın zamanda oldu,
  ilişkisi kanıtlanmadı" yazılır (K-58).
- **FR-14b** İlişkiler FindingRelation tablosunda saklanır (K-60). Rapor yalnızca doğrudan
  ilişkileri gerekçesiyle gösterir; ilişki nedensellik iddiası değildir (K-59). Eklenti adlarına
  bakılmaz.
- **FR-15** Birleştirme hiçbir şeyi silmez (K-10). Tek başına kalan bulgu da bir incident'tır (K-11).

### 5.4 Risk
- **FR-16** Puan incident başına hesaplanır:
  `R = 100 × [1 − (1 − 0,7·S) × (1 − 0,5·F) × (1 − 0,6·Q)]` (K-12).
  Bileşenler bulgunun standart `signal` alanından okunur; Risk Engine eklenti adlarını bilmez (K-32).
- **FR-17** Her bulgu iki puan taşır: bağlı olduğu incident'ın puanı ve kendi puanı
  (`standalone_score`, K-31). Bulgu puanları toplanmaz; raporda bu bir cümleyle belirtilir (K-48).
- **FR-18** Hesap Decimal ile yapılır, sonuç ROUND_HALF_UP ile iki ondalığa yuvarlanır (K-33).
- **FR-19** Seviyeler: puan < 40 düşük, 40–69,99 orta, ≥ 70 yüksek (K-34).
- **FR-20** Kanıtlar her bileşen için ayrı tutulur: contributing ve context (K-13, K-30). Aynı
  bileşende bir olay iki rolde olamaz; farklı bileşenlerde olabilir. S ve F'de context boştur (K-65). Bütün kanıtlar o analizin
  olayları ve incident'ın bulgularının kanıtlarıdır. Q kanıtı incident'taki bütün SEQUENCE
  bulgularının birleşimidir. İhlal → failed + INTERNAL_ERROR, sonuç yazılmaz (T-50…T-53).

### 5.5 Rapor
- **FR-21** Her incident üç bölümle açıklanır: OBSERVED, INFERRED, UNKNOWN (K-14). Her incident
  için başlangıç, bitiş, süre ve olay sayısı gösterilir; başlangıç ve bitişe context olayları dahildir (K-59).
  UNKNOWN bölümü eklentilerin `missing_context` alanından üretilir.
- **FR-22** "Olmasaydı" puanları: her bileşen sırayla sıfırlanır ve puan yeniden hesaplanır.
- **FR-23** Rapor sayaçları, uyarıları, hatalı ve çakışan satırları (ham içerik olmadan; K-42)
  ve K-05'teki sürüm bilgilerini içerir. Incident ve bulgu numaraları her analizde 1'den başlar;
  veritabanı kimliği gösterilmez. Aynı dosyanın iki raporu yalnızca job_id, zamanlar ve
  new_events/reused_events alanlarında farklıdır (K-55).
- **FR-24** JSON ve CSV biçimleri vardır. *(3. oturumda değişti, K-41, K-116)* CSV beş tablodur:
  summary, findings, evidence, relations, issues; API'de `?format=csv&table=…`, varsayılan findings.
  *(4. oturum, K-137)* Altıncı tablo `invisible_characters`: görünmez karakterli değerler
  (yalnızca böyle bir değer varsa satır taşır; arayüz bağlantıyı yalnız o zaman gösterir).
  *Önceki metin: "CSV tek dosyadır ve `record_type` sütunu taşır: summary / incident / finding /
  relation / invalid_row / conflict (K-41, v0.4)."*
  `=`, `+`, `-`, `@`, `\t`, `\r` ile başlayan metin hücrelerinin başına `'` eklenir (K-49).
- **FR-24a** *(3. oturum)* Rapor üç katmanlıdır: yönetici özeti, teknik analiz, doğrulama; üçü de
  aynı girdiden üretilir, puan ve seviye yeniden hesaplanmaz (K-109, K-110). JSON'da Decimal
  değerler metindir; CSV UTF-8 BOM'ludur (K-112). *(3. oturumda değişti: kimlik listesi hücreleri ve
  kısaltma kalktı, kanıtlar ayrı tabloda satırdır, K-116.)* Metin kuralları K-111 ve K-115'tedir;
  önem cümleleri K-114'te, özet sırası K-117'de.

### 5.6 API ve işler
- **FR-25** Uçlar: `POST /api/v1/analyses`, `GET /api/v1/analyses`, `GET /api/v1/analyses/{job_id}`,
  `…/findings`, `…/report?format=json|csv`, `GET /api/v1/health` (K-45).
- **FR-26** Analiz, süreç içindeki tek bir arka plan işçisinde çalışır. API isteği bloklanmaz (K-21).
- **FR-27** İş durumları: queued, running, completed, failed. Açılışta `running` ve `queued`
  kalmış işlerin ikisi de `failed` + `INTERRUPTED` yapılır (K-15). `failed` genel durumdur,
  `INTERRUPTED` başarısızlığın nedenidir (hata kodu).
- **FR-27a** Açılışta, kurtarma ve geçici dosya temizliğinden önce, veritabanı klasöründeki kilit
  dosyasında `fcntl.flock` ile kilit alınır. Alınamazsa uygulama hiçbir şeye dokunmadan anlaşılır
  bir mesajla çıkar. Windows'ta yalnızca Docker desteklenir (K-62).
- **FR-28** Hatalar sabit bir JSON gövdesiyle döner (K-40). FastAPI'nin 422 doğrulama yanıtı da
  bu gövdeye çevrilir (HTTP 422, `VALIDATION_ERROR`). Bitmemiş işin sonucu istenirse 409 +
  `JOB_NOT_FINISHED`, başarısız işin sonucu istenirse 409 + `JOB_FAILED` döner.
- **FR-29** API varsayılan olarak 127.0.0.1'de dinler. Docker'da port yalnızca host'un
  127.0.0.1 adresine açılır (K-17, K-38).
- **FR-30** Loglar `job_id` ve hata sınıfını içerir; gizli anahtar ve ham satır içeriği içermez (K-18).
- **FR-31** SQLite WAL modu, `busy_timeout` ve `PRAGMA foreign_keys=ON` ile açılır; her thread kendi Session'ını kullanır.
  Analiz sürerken API yazabilir ve okuyabilir (K-47).

## 6. Teknik gereksinimler (rehber zorunlu alanları)

| Rehber alanı | ProofTrail karşılığı | Kanıt |
|---|---|---|
| Python / OOP | Python 3.14 (K-20, 2. oturumda değişti), tipli domain katmanı, API'den ayrı servisler (K-19, K-20) | mypy, import sınır testi (T-36) |
| REST API | FastAPI, §5.6 uçları, sabit hata gövdesi (K-40) | T-16 |
| Veritabanı | SQLite + SQLAlchemy 2.x, kalıcı geçmiş ve tekrar kontrolü | T-02, T-11 |
| Eklenti mimarisi | 9 eklenti (4. oturumda MassFileChange, SourceEscalation, WebErrorBurst, ScanAlert, ServiceAccountPrivilege ve NewAccountPrivilege eklendi, K-124, K-125, K-128…K-130, K-139), Protocol arayüzü, TOML ile yükleme (K-39) | T-28, T-58…T-65, T-69 |
| JSON / CSV | İki biçimden içe aktarım, hatalı satır raporu | T-01, T-12 |
| Asenkron çalışma | Süreç içi işçi + iş durumu (K-21) | T-15, T-16 |
| Hata yönetimi / log | Hata kodları, merkezi loglama (K-18, K-40) | T-12, T-14 |
| Pytest | Birim, entegrasyon, uçtan uca testler; tek komut | TEST_REPORT.md |
| Docker / CI | Dockerfile, GitHub Actions | 4. oturum |

**Ek kısıtlar:** Onaysız yeni bağımlılık eklenmez. Onaylı liste K-20'dedir. Temel analiz,
korelasyon ve risk mantığı projenin kendi kodudur; hazır bir aracı sarmalamaz.

## 7. Kabul testleri

Her testte sayaç toplamı veri satırı sayısına eşit olmalıdır. Örnek 7 satır rehberin 3. sayfasındadır.
Girdiler ve beklenen sonuçlar `tests/fixtures/` altındadır (K-46, K-64).

| No | Senaryo | Beklenen sonuç |
|---|---|---|
| T-01 | 7 satırlık örnek, CSV ve JSON | 5 geçerli, 1 tekrar, 1 geçersiz; iki biçimde aynı sonuç |
| T-02 | Aynı dosya ikinci kez | 0 yeni, 5 yeniden kullanılan; aynı bulgu ve puan |
| T-03 | Yalnızca E01-E03 | 1 incident, kanıt E01-E03, puan 51,25 |
| T-04 | E01-E04 | 1 incident, 2 bulgu, puan 80,50 |
| T-05 | Tek severity 4 olayı | 1 gözlem, puan 70,00 |
| T-06 | 3 deneme: ilk ile son arası 300 sn, sonra 301 sn | 300'de bulgu var, 301'de yok |
| T-07 | 2 başarısız + 1 başarılı giriş | Bulgu yok |
| T-08 | Aynı aktör, farklı varlık; ve tersi | Olaylar karışmaz, bulgu yok |
| T-09 | 2 dakika arayla 5 deneme | 1 incident, 3 pencere, n = 3 |
| T-10 | Birbirinden uzak iki deneme kümesi | 2 ayrı incident |
| T-11 | *(4. oturumda değişti, K-123)* Aynı kimlik, farklı içerik, farklı dosyada | İki olay da saklanır, kayıtlı olay değişmez; ikinci dosyadaki olay analize girer ve uyarı (`id_reuses`) raporlanır. *Önceki: "Çakışma raporlanır, kayıtlı olay değişmez"* |
| T-12 | Boş dosya, bozuk JSON, severity 7 | Çökme yok, anlaşılır hata |
| T-13 | Satır ve eklenti sırası değişir | Sonuç değişmez |
| T-14 | Eklenti veya veritabanı hata verir | Sistem sessizce başarı bildirmez |
| T-15 | Uygulama kapanırken bir iş running, bir iş queued durumda; geçici klasörde artık yükleme dosyaları kalmış; klasör dışında bir dosya var | Açılışta ikisi de failed + INTERRUPTED; geçici klasördeki artıklar silinir; klasör dışındaki dosya yerinde durur (K-15, K-53) |
| T-16 | API ile uçtan uca | Yükle, durumu sorgula, raporu al |
| T-17 | 10:00, 10:01, 10:02 başarısız; 10:03 başarılı; 10:04 başarısız (K-08 v0.3) | Sıra sinyali üretilir; L = 10:02, context = 10:00-10:02; n = 4; puan 82,40 |
| T-18 | Tek 300 sn penceresinde 5 başarısız giriş (severity 2) | 1 pencere (alt kümeler atılır), n = 5, puan 59,38 (K-28, K-33) |
| T-19 | Aynı olay `Z`, `+00:00`, eşdeğer `+03:00` ve `.000000Z` ile; saat farkı olmayan değer; yalnızca tarih; 7 kesir basamaklı değer | İlk dördü aynı içerik hash'i ve aynı saklanan zaman; son üçü geçersiz; çevrilen satır sayısı raporda (K-22, K-50) |
| T-20 | JSON severity `"2"`, `2.0`, `true`; CSV severity `" 2 "` | JSON'dakiler geçersiz; CSV satırı geçerli (K-23) |
| T-21 | Bir kimlik için aynı dosyada 3 satır: 2 aynı, 1 farklı | `conflict_rows = 3`, `duplicate_rows = 0`, olay saklanmaz (K-27) |
| T-22 | CSV başlığında zorunlu sütun eksik; ayrıca fazladan sütunlu geçerli dosya | İlki POST'ta 400; ikincisi işlenir, fazla sütun uyarı olarak sayılır, hash değişmez (K-24) |
| T-23 | 0 baytlık dosya; yalnızca başlık içeren CSV | İlki 400, iş yok; ikincisi completed, sayaçlar 0, "veri yok" uyarısı (K-26) |
| T-24 | E01-E04 bulgu puanları | Burst kendi puanı 51,25; FailedThenSuccessfulLogin kendi puanı 74,00; incident 80,50 (K-31) |
| T-25 | *(v0.4'te değişti)* E01-E04 + 10:05 `file_changed` severity 4 + 10:09 `file_changed` severity 4 | 1 incident, puan 91,00 (geçişlilik). Raporda doğrudan ilişkiler: burst – sıra (shared_evidence), sıra – 10:05 (behavioral_sequence, 120 sn), 10:05 – 10:09 (repeated, 240 sn). 10:09 ile burst ve sıra bulgusu arasında doğrudan ilişki gösterilmez (K-29, K-59). *Önceki: burst 10:00-10:02, kritik 10:06, kritik 10:10 → zaman yakınlığıyla tek incident.* |
| T-26 | 10:00, 10:01, 10:02 başarısız ve 10:02'de başarılı giriş | Sıra sinyali yok (aynı saniye sayılmaz); yalnızca burst, puan 51,25 (K-08) |
| T-27 | 10 MB'yi aşan dosya; desteklenmeyen uzantı | 413 FILE_TOO_LARGE; 415 UNSUPPORTED_FORMAT (K-37, K-25) |
| T-28 | Yapılandırmaya yeni bir eklenti eklenir | Çekirdek kod değişmeden yüklenir ve bulgu üretir; sinyali puana yansır (K-32, K-39) |
| T-29 | Puan → seviye sınırları: 39,99 / 40,00 / 69,99 / 70,00 | düşük / orta / orta / yüksek (K-34) |
| T-30 | Bir analiz running iken API'ye yeni dosya yüklenir ve durum sorgulanır | Yeni iş kaydı yazılır (202), durum okunur; `database is locked` hatası yok; ilk analiz de completed olur (K-47) |
| T-31 | Olay alanları `=1+1`, `+A`, `-A`, `@A`, sekmeyle ve `\r` ile başlayan metinler içerir; CSV rapor alınır | Bu hücreler `'` ile başlar; puan ve severity sütunları değişmez; JSON rapordaki değerler değişmez (K-49) |
| T-32 | `file` alanı olmadan POST; queued/running işin raporu; failed işin raporu | 422 + VALIDATION_ERROR sabit gövdede; 409 + JOB_NOT_FINISHED; 409 + JOB_FAILED (K-40) |
| T-33 | Aynı actor'ün NFC (`é` tek karakter) ve NFD (`e` + birleşik işaret) yazılışı | Aynı saklanan değer ve aynı hash; olaylar aynı aktöre ait sayılır (K-50) |
| T-34 | ~10 MB yoğun CSV (test sırasında üretilir): tek aktör ve varlık, saniyede bir login_failed | *(3. oturumda netleşti)* İçe aktarım dahil analiz 3 kez ölçülür; ortanca CI'da ≤ 30 sn; pencereler iki işaretçiyle; en düşük, ortanca ve en yüksek süre TEST_REPORT'a (K-52, K-57). *Önceki: "İçe aktarım dahil analiz CI'da ≤ 30 sn; … gerçek süre TEST_REPORT'a"* |
| T-35 | İç içelik derinliği 33 olan JSON; bir kaydın zorunlu alanında (örn. `actor`) iç içe değer; bir kaydın fazladan anahtarında iç içe değer; büyük JSON ön kontrolü sürerken health isteği | İlki 400 INVALID_FILE, iş yok, çökme yok; ikincide o satır geçersiz, diğerleri işlenir; üçüncüde satır geçerli, anahtar yok sayılır, uyarı sayılır, hash değişmez; health yanıt verir (K-24, K-54) |
| T-36 | `src/prooftrail` import'ları `ast` ile taranır | §3.3 dışı her import testi düşürür; örn. `ingest` → `persistence` yasak (K-51, K-56) |
| T-37 | Aynı dosya aynı ayarla iki kez analiz edilir; iki JSON rapor karşılaştırılır | job_id, zaman alanları, new_events, reused_events çıkarılınca iki rapor aynı; numaralar 1'den başlar, veritabanı kimliği yok (K-55) |
| T-38 | E01-E03 + 10:04 `file_changed` severity 4 | 2 incident: 51,25 ve 70,00. temporal_proximity kaydı (120 sn, birleştirmez); raporda "yakın zamanda oldu, ilişkisi kanıtlanmadı"; JSON ve CSV'de `relation` satırı (K-41, K-58) |
| T-39 | E01-E04 + 10:05 `file_changed` severity 4 | 1 incident, puan 91,00; behavioral_sequence (10:03 → 10:05, 120 sn) (K-29) |
| T-40 | E01-E04 + 10:02:30 `file_changed` severity 4 | 2 incident: 80,50 ve 70,00; kritik olay başarılı girişten önce olduğu için behavioral_sequence yok; temporal_proximity var (K-29, K-58) |
| T-41 | 3'lü burst, üçüncü deneme severity 4, diğerleri severity 2 | 1 incident, puan 77,50; burst ile kritik bulgu shared_evidence ile bağlı (K-29) |
| T-42 | 10:00, 10:04, 10:08 aynı türde severity 4 | 1 incident, puan 70,00; toplam 480 sn olsa da ardışık aralıklar 240 sn (K-29, K-61) |
| T-43 | 10:00, 10:04, 10:09:01 aynı türde severity 4 | 2 incident: 70,00 ve 70,00; 301 sn bağ kurmaz; temporal_proximity de yok (K-29, K-58) |
| T-44 | 1 dakika içinde 3 farklı türde severity 4 | 3 incident, hepsi 70,00; yalnızca ardışık incident çiftleri için 2 temporal_proximity kaydı (3 değil) (K-58) |
| T-45 | Yalnızca context ortaklığı: elle kurulmuş iki bulgu (korelasyon birim testi), ortak olay ikisinde de context; ardından aynı olay birinde contributing | İlkinde birleşmez, ikincisinde shared_evidence ile birleşir. Not: yerleşik dokuz eklenti bu durumu üretmez (bağlam yazan ikisinden FailedThenSuccessfulLogin'in bağlamı tek bir burst zincirinden gelir ve her zincir en çok bir bulgu verir; NewAccountPrivilege'in bağlamı bir `account_created` olayıdır ve her açılış en çok bir bulgunun bağlamıdır), test bulgu nesneleriyle yazılır (K-29) |
| T-46 | 300. saniye sınırı: başarılı giriş 10:03:00, `file_changed` severity 4 10:08:00; aynı veri 10:08:01 ile | 10:08:00'de 1 incident (91,00); 10:08:01'de 2 incident (80,50 ve 70,00) (K-29) |
| T-47 | Bir kopya çalışırken (bir iş running, geçici klasörde bir yükleme dosyası var) aynı veritabanıyla ikinci kopya açılır | İkinci kopya anlaşılır bir mesajla ve sıfırdan farklı kodla çıkar; veritabanı dosyası, iş durumları ve geçici dosyalar değişmez (K-62) |
| T-48 | Düzgün kapanıştan sonra; süreç SIGKILL ile öldürüldükten sonra yeniden açılış | İki durumda da uygulama açılır; kilit dosyası yerinde durur (K-62) |
| T-49 | Bir eklenti hata verir; ardından aynı dosya hatasız eklentilerle yeniden yüklenir | İlk iş failed + PLUGIN_ERROR; Event ve AnalysisJobEvent kayıtları var, bu işin Finding, FindingEvidence, Incident, FindingRelation ve RiskBreakdown kaydı yok. İkinci yükleme yeni iş; new_events = 0, reused_events = 5; tam sonuç (E01-E04 80,50) (K-01, K-36) |
| T-50 | S kanıtı: T-41 verisi | S contributing yalnızca severity 4 olay; aynı olay F contributing'de de var (izinli); S'de contributing ∩ context = ∅ (K-13, K-30) |
| T-51 | F kanıtı: T-09 verisi (2 dakika arayla 5 deneme) | F contributing = en erken en yoğun pencere (0., 2., 4. dakika); F'de contributing ∩ context = ∅; aynı olaylar S contributing'de de bulunabilir (izinli) (K-13) |
| T-52 | Q kanıtı: 10:00-10:02 başarısız, 10:03 başarılı; 10:20-10:22 başarısız, 10:23 başarılı; 10:05'ten 10:25'e 4 dakika arayla `file_changed` severity 4 | 1 incident, puan 91,00; Q contributing = iki başarılı giriş; Q context = altı başarısız deneme; ayrık (K-13) |
| T-53 | Risk sonucuna analiz dışı bir olay; ayrıca aynı bileşende hem contributing hem context olan bir olay enjekte edilir | İki durumda da iş failed + INTERNAL_ERROR; bu iş için sonuç tablolarında kayıt yok (K-13, K-36) |
| T-54 | *(4. oturumda değişti: şema sürümü 2, K-123)* Veritabanı dosyası: yok; 0 bayt; tabloları var ve sürümü 0; sürümü 1 (eski) ve 3; çökmeden kalmış WAL'lı dosya | İlk ikisinde normal kurulum, `user_version` = 2. Tabloları olan 0, 1 ve 3'te açılış kod 2 ile durur. Mesajda dosya yolu ile "taşıyın ya da silin" yazar. Dosya, running iş ve geçici dosyalar değişmez, dosya silinmez. WAL'daki sürüm okunur (K-118) |
| T-55 | Rehber yüklüyken t39; t39 yüklüyken rehber | Her dosya boş veritabanındaki sonucunu verir: t39 91,00, rehber 80,50; aynı bulgular ve dataset_hash. Farklı içerikli E05 iki sürüm olarak saklanır, uyarı raporlanır (K-123) |
| T-56 | Rehberin raporu alınır, sonra t39 yüklenir | Rehberin JSON ve CSV raporu bayt bayt aynı kalır; kayıtlı rehber E05'i severity 3 kalır (K-123) |
| T-57 | Dosyada aynı kimlik iki farklı içerikle, biri severity 4; ayrıca severity 4 okunabilen ama zamanı geçersiz bir satır | Satırlar analize girmez; ikisi de yönetici özetinde "Dikkat" uyarısıyla, doğrulamada satır, kimlik ve severity ile görünür; Genel bakış, Yeni analiz sonucu ve eşleşen Olay grubu da gösterir (K-123) |
| T-58 | (a) 20 `file_changed`, severity 3, u1 LAB-01, 3 sn arayla (ilk ile son arası 57 sn); (b) 19 farklı `file_changed` ve birinin aynı kopyası | (a) 1 incident, 1 bulgu (MassFileChange, n = 20, contributing 20 olay, context boş); S 0,75, F 0,99862, Q 0 → 76,22, yüksek. (b) 1 tekrar, 19 olay, bulgu yok (K-124) |
| T-59 | u1 LAB-01: auth `login_success` severity 1 10:00, app `app_error` severity 2 10:01, araya app `app_info` severity 1 10:01:30, file `file_changed` severity 3 10:02; u2 LAB-01: `AUTH` 1, `auth` 2, `app` 3 aynı saatlerde | u1: 1 incident, 1 bulgu (SourceEscalation), kanıt 10:00, 10:01, 10:02 olayları, context boş, araya giren olay kanıtta yok; S 0,75, Q 1 → 81,00, yüksek. u2: bulgu yok. Satırlar karıştırılınca aynı sonuç (K-125) |
| T-60 | u1 LAB-01: auth severity 1 10:00, app severity 2 10:01, file severity 4 10:02 | 1 incident, 2 bulgu (CriticalSeverity, SourceEscalation), shared_evidence ilişkisi (10:02 olayı); S 1, Q 1 → 88,00. Bulgu puanları 70,00 ve 88,00 (K-125, K-31) |
| T-61 | u1 LAB-01: auth severity 1 10:00, app severity 2 10:01, 20 `file_changed` severity 3 10:02:00–10:02:57 (3 sn arayla) | 1 incident, 2 bulgu (MassFileChange, SourceEscalation; zincirin sonu 10:02:00 olayı), shared_evidence; S 0,75, F 0,99862, Q 1 → 90,49. Bulgu puanları 76,22 ve 81,00. Mevcut bütün fixture beklentileri (rehber 80,50, t39 91,00 dahil) değişmez; yalnızca `rule_set_version` ve `config_hash` değişir (K-124, K-125) |
| T-62 | (a) u1 LAB-01'de 30 `web_error`, severity 2, 2 sn arayla (ilk ile son arası 58 sn); (b) 29 tane; (c) 30 tane, sonuncusu 61. saniyede | (a) 1 incident, 1 bulgu (WebErrorBurst, n = 30), S 0,5, F 0,99996 → 67,50, orta. (b) ve (c) bulgu yok. Mevcut bütün fixture beklentileri değişmez (K-128) |
| T-63 | Test sırasında üretilir, depoya girmez: u1 LAB-01'de 10.000 `web_error`, severity 2, 0,005 sn arayla | 1 incident, 1 bulgu (WebErrorBurst), contributing 10.000 olay; S 0,5, F ≈ 1 → 67,50, orta. Olay grubu izinde en çok 12 olay; sayfa 1280x585 ve 390x844'te taşmaz; rapor bütün kanıtları yazar (K-128) |
| T-64 | (a) 192.0.2.7 LAB-01'de iki `scan_detected` (severity 3 ve 2, 5 sn arayla) ve bir başka tür (severity 3); (b) LAB-01'de 32 saat arayla iki, LAB-02'de bir `scan_detected` (severity 2) | (a) 1 incident, 1 bulgu (ScanAlert, NONE, contributing S01 ve S02; öteki olay kanıt değil), S 0,75 → 52,50, orta. (b) 2 bulgu: LAB-01'de iki olay tek bulgu (pencere yok), LAB-02'de bir; ikisi de 35,00. Mevcut bütün fixture beklentileri değişmez (K-129) |
| T-65 | LAB-01'de `privilege_change` (severity 1): P01 www-data, P02 jhall; P03 www-data `login_success`; P04 `WWW-DATA` `privilege_change` | 1 incident, 1 bulgu (ServiceAccountPrivilege, NONE, contributing yalnızca P01): insan hesabı, başka tür ve büyük harfli ad bulgu değil. S 0,25 → 17,50, düşük. Mevcut bütün fixture beklentileri değişmez (K-130) |
| T-66 | LAB-01'de 11 severity 4 olay, her biri ayrı grup: u1 10:00 (temel), u9 10:00, u5–u8 10:30–10:33, u2 09:20, u3 ertesi gün 10:00 (tam 24 sa), u4 ertesi gün 10:00:01, u1 11:00; u1 LAB-02'de 10:00 | Temel grupta 7 komşu: gösterilen u9 (aynı zaman aralığında), u5, u6, u7, u8 (30–33 dk sonra), "2 grup daha" (u2 ve tam 24 saatteki u3). u4 (24 sa 1 sn), u1'in kendi öteki grubu ve LAB-02 listelenmez. LAB-02'deki grupta bölüm yok. Puanlar 70,00, 11 grup; rapor değişmez. 1280x585 ve 390x844'te taşmaz (K-131) |
| T-67 | (a) LAB\u200b'de `alice\x00ops` için 3 login_failed ve 1 login_success (CSV ve JSON; ayrıca ESC, TAB, satır sonu, U+202E); (b) aynı dosya `aliceops` ve `LAB` ile; (c) `SIRKET\idil` | (a) Satırlar geçerli, değer aynen saklanır ve analize girer; dataset_hash K-137'den önceki kodla aynı (sabit değer); puan ve bulgular (b) ile aynı. Analizin uyarılarında, raporun kayıt satırlarında ve Olay grubu'nda bilgi (Dikkat değil, kötü niyet iddiası yok); değerler görünür biçimde (`alice\x00ops`, `LAB\u200b`); doğrulamada `invisible_characters` tam listesi ve altıncı CSV tablosu. (b) ve mevcut fixture'ların raporları bayt bayt aynı, yeni anahtar yok. (c) Değer hiç değişmeden görünür, uyarı yok. Python ve tarayıcıdaki görünür biçim aynı ortak vektörlerle sınanır (K-137) |
| T-68 | (a) 40 aktör/varlık çifti × 24 severity 4 `file_changed` (5.760 okunan satır, tahmin 15 MB), sınır 14 MB; (b) aynı dosya, sınır 15 MB; (c) aynı sunucuda 4 çiftlik dosya | (a) JSON rapor, `summary`/`findings`/`issues` CSV, `/findings` ve rapor önizlemesi 409 `REPORT_TOO_LARGE`; mesajda tahmin ve sınır, CSV'nin de aynı sınıra takıldığı, olay grupları ve bulgular sayfalarının çalıştığı yazar; olay grupları, olay grubu, bulgu listesi, bulgu, sorunlu satırlar, analiz ve ayarlar 200. (b) ve (c) rapor 200. Rapor baytları K-138 öncesiyle aynı (fixture bayt testleri; `render_json` ve `render_csv` eski metin yoluyla aynı bayt). Rapor önizlemesi de K-119 rapor kapısında. Arayüzde (ui_check 9. bölüm) Raporlar API'nin mesajını gösterir, yeniden dene düğmesi yok, seçici ve diğer sayfalar çalışır (K-138) |
| T-69 | LAB-01: N01 `webadmin` `account_created` (severity 3) 10:00:00, N02 ve N03 `webadmin` `privilege_change` 10:02:38 ve 10:05:00; `late`: değişiklik 10:10, açılış 10:11; `other`: açılış LAB-01'de, değişiklik LAB-02'de; `same`: açılış ve değişiklik aynı anda; `slow`: değişiklik açılıştan 3601 sn sonra | 1 incident, 1 bulgu (NewAccountPrivilege, SEQUENCE, contributing yalnızca N02, context N01), 81,00 yüksek (S = 0,75, Q = 1). late, other, same ve slow bulgu değil. Birim testlerde: 3600 sn sınırı dahil, 3600,5 değil; başka olay türleri sayılmaz; iki açılış bir değişiklikten önce gelirse sonraki bağlam; yeni çalışan adıyla da 81,00 (K-139); severity 4'lü açılış 88,00 alır ve bulgunun metinlerinde puan geçmez (K-140) |

Oturum hedefleri: T-01…T-13, T-17…T-26, T-29, T-33, T-36, T-38…T-46, T-50…T-52 → 2. oturum;
T-14…T-16, T-27, T-28, T-30…T-32, T-34, T-35, T-37, T-47…T-49, T-53 → 3. oturum
(ayrıntı `ROADMAP.md`).

## 8. Bilinen sınırlar

- Puan bir saldırı olasılığı değil, açıklanabilir bir risk endeksidir. 80,50 "yüzde 80,5 saldırı" demek değildir.
- Ağırlıklar (0,7 / 0,5 / 0,6) deneyseldir, gerçek veriyle kalibre edilmemiştir.
- Kaynaklar arası tırmanma (auth 1 → app 2 → file 3) 81,00 alır. Rehberdeki başarısız
  denemelerden sonra başarılı giriş senaryosu (80,50) bundan düşük kalır. Ağırlıklar ve eşikler
  (60 sn'de 20 dosya, 300 sn'de 3 kaynak) gerçek veriyle ayarlanmadı (K-124, K-125).
- Toplu dosya değişikliği yedekleme, güncelleme ve eşitlemede de tetiklenir. Kaynaklar arası
  tırmanma olağan bir iş akışı da olabilir; kaynakların severity ölçekleri karşılaştırılabilir
  olmayabilir.
- WebErrorBurst bozuk sayfa, silinmiş içerik ve izleme botunda da tetiklenebilir. russellmitchell'in
  üç sakin gününde hiç `web_error` olmadığı için bu kuralın yanlış alarm oranı orada ölçülemedi (K-128).
- ScanAlert, algılayıcının "tarama" dediği her uyarıda bulgu üretir. İnternete açık bir sistem
  hemen her gün taranır; orada bu kural sık ve gürültülü olur. AIT-ADS'te sakin günlerde hiç
  tarama uyarısı yoktu, ama o test ağı internete açık değil. Bir tarama birçok makineye
  dokunduğunda her actor–asset çifti ayrı bir olay grubudur (K-129).
- Yetki değişimi (`privilege_change`, sudo ve su) yalnızca servis hesabıyla yapıldığında
  değerlendirilir (K-130). Puan kaynağın severity'sine bağlıdır: Wazuh su ve sudo başarısına
  düşük seviye verdiği için bulgu 17,50 (düşük) alır ve en yüksek gruplar arasında görünmeyebilir.
  Listede olmayan bir servis hesabı ve bir insan hesabıyla yapılan değişiklik görülmez.
- AIT-ADS dönüşümü su ve sudo satırlarını yalnızca bilinen dört başarı biçiminde
  `privilege_change` sayar; başka biçimde yazan bir sistemin başarılı değişiklikleri kendi
  türünde kalır (K-130).
- AIT-ADS dönüşümünde PAM–Dovecot eşleştirmesi giriş denemelerini az sayabilir: PAM satırı
  olmayan N denemelik Dovecot özeti tek olay sayılır (K-127).
- Severity 0 (bilgi) tırmanma basamağı sayılmaz: 0 → 2 → 3 gibi bir dizi kaynaklar arası
  tırmanma kuralıyla yakalanmaz (K-125).
- Kaynaklar arası tırmanma kuralı, 10 MB'lık hazırlanmış en kötü dosyada (bütün olaylar tek
  pencerede, on kaynak) tek başına 8,24 sn sürer (hedef ≤ 10 sn, sınıra yakın). Böyle bir
  dosyanın işi 47.662 bulguyla 61,88 sn sürer; buna sınır konmaz (K-125, `docs/olcumler.md`).
- Tırmanma zincirleri olay paylaşmaz. Seçim genişletilemeyen bir küme verir, en çok sayıda
  zinciri değil (K-125).
- Kendi eşiği olan bir eklenti `config.py` değişmeden eklenemez. Eşikler `[analysis]`
  bölümündedir, bilinmeyen anahtar reddedilir (K-78). Eşiksiz bir eklenti yalnızca
  yapılandırmayla eklenir (T-28).
- Bileşenlerin birbirinden bağımsız olduğu kanıtlanmamıştır.
- Belirsizlik puana karışmaz, raporda ayrı gösterilir.
- Analiz yalnızca yüklenen dosyanın olaylarını kullanır. İki dosyaya bölünmüş bir burst görülmez (K-35).
- Arka plan işçisi tektir. İşler sırayla çalışır, yatay ölçekleme yoktur (K-21). Kuyrukta en fazla
  `max_queued_jobs` iş bekler; fazlası 503 ile reddedilir (K-103).
- Hata durumu veritabanına yazılamazsa yalnızca bellekte tutulur; uygulama yeniden açılınca iş
  DATABASE_ERROR değil INTERRUPTED görünür (K-104).
- Uygulama tek süreç olarak çalışır (`uvicorn --workers 1`). Aynı veritabanıyla ikinci bir kopya
  açılış kilidi yüzünden açılmaz (K-21, K-62). *v0.3'teki not: ikinci kopya ilkinin işlerini
  INTERRUPTED yapabilir ve geçici dosyalarını silebilirdi; kilitle giderildi.*
- Açılış kilidi `fcntl` kullanır; Windows'ta yalnızca Docker ile çalıştırma desteklenir (K-62).
- "Aynı makinede başka gruplar" listesi bir ilişki iddiası değildir. Ortak kullanılan bir
  sunucuda ilgisiz kullanıcıların grupları da listelenir; 24 saatlik sınır ve 5 satır sabittir,
  ayardan değişmez (K-131).
- İlişki nedensellik iddiası değildir. Zamanca yakın ama kanıtla bağlanamayan bulgular ayrı
  incident kalır; bu, gerçekte ilişkili iki davranışın ayrı görünmesine yol açabilir (K-58).
- Süre sınırı (10 MB / 30 sn) yoğun `login_failed` verisinin (a) 3 ölçümünün ortancasına
  uygulanır; tek ölçümler dalgalanır (2. oturumda veritabanı dahil 32,88 sn ve 18,96 sn). Her
  satırın kritik olduğu en kötü durumda (b) analiz 70,37 sn ve 1.033 MiB sürdü; buna sınır
  konmaz, 4. oturumun iyileştirme adayıdır (K-57).
- Rapor her istekte veritabanından üretilir. 10 MB yoğun veride (a) yaklaşık 11 sn (çoğu
  `load_events`), en kötü durumda (b) yaklaşık 45 sn ve 1,6 GB bellek ölçüldü (kaba betik, 3. oturum,
  2. parça); JSON rapor (a) için yaklaşık 21 MiB, (b) için yaklaşık 93 MiB. 4. oturumda ele alınır.
  *4. oturum, 1. parça B:* `load_events` hızlandırıldı; (a) verisinde JSON rapor 7,82 → 4,56 sn
  (3 ölçümün ortancası, rapor bayt bayt aynı; `docs/olcumler.md`). (b) yeniden ölçülmedi.
- `/findings` ve rapor sayfalanmaz: 10 MB sınırıyla bağlı. (a) verisinde `/findings` 7,0-7,5 sn ve
  24,18 MiB, süreç belleği en çok 371 MiB (3. oturum). En kötü durum verisi (b) çok daha büyük
  (rapor yaklaşık 93 MiB); bilinen sınırdır (K-57, K-119). *4. oturum, 12. parça:* rapor kurulmadan
  önce belleği tahmin edilir; `[server] max_report_mb` (512) aşılırsa JSON, CSV tabloları,
  `/findings` ve önizleme 409 `REPORT_TOO_LARGE` alır, sayfa sayfa okuyan sayfalar çalışır.
  Rapor baytları değişmeden bellek tepesi düşürüldü (1.500 grupta 305 → 222 MiB;
  `docs/olcumler.md`, K-138).
- Docker'da (a) verisi bütün kısıtlarla çalıştı: cgroup bellek tepesi 570 MiB (sınır 2 GiB), en çok
  13 süreç/iş parçacığı (sınır 200). Bu ölçüm sırasında makinenin swap alanı doluydu. Analiz 59,7
  sn, JSON rapor 20,0 sn sürdü; aynı koşulda hostta da 53,8 sn ve 17,7 sn. Yavaşlık konteynerden
  değil, makinenin yükünden. Daha önce boş makinede hostta 25,6 sn ölçülmüştü. T-34 (≤ 30 sn)
  yük altında aşılabilir; ölçüm koşulu yazılmalı (K-57, K-120).
- `/docs` ve `/redoc` kapalı: FastAPI'nin sayfaları dış CDN'den dosya yüklüyor (K-119).
- Migration yok (K-20). Şema değişince eski veritabanı dosyası açılmaz; uygulama dosyanın yolunu
  yazıp çıkar. Kullanıcı dosyayı taşır ya da siler, eski işler yeni sürümde görünmez (K-118).
- CSV raporun Excel'de açılışı doğrulanmadı. Önceki tek tablolu CSV, proje sahibi tarafından
  LibreOffice'te Türkçe ayarla denendi; gerçek Excel'de denenmedi (3. oturum). Beş tablolu CSV için de
  aynı deneme yapılmalıdır.
