# ProofTrail — Mimari

Sürüm 0.4 · 25 Aralık 2026

Gereksinimler `REQUIREMENTS.md` içindedir. Bu belge bileşenleri, veri akışını,
algoritmaları, veri modelini, API taslağını ve karar kaydını (§12) anlatır.

**v0.4 (mimari revizyon, 25 Aralık 2026):** Korelasyon kanıta dayalı ilişkilere bağlandı
(K-09, K-29, K-58…K-61), açılış kilidi eklendi (K-62), başarısız analizde veri tutarlılığı ve
risk kanıtlarının doğrulanması netleşti (K-01, K-36, K-13, K-30). **Bu sürümle tasarım
dondurulmuştur (K-63):** yeni fikirler `ROADMAP.md` §6'ya yazılır; tasarım yalnızca gerçek bir
hata bulunursa değiştirilir.

## 1. Genel bakış

```
                 ┌──────────────────────────────────────────────────────────┐
  İstemci ──────▶│ API Gateway (FastAPI)  ──▶  Core Engine (uygulama servisi)│
  dosya / sorgu  └───────────────────────────────┬──────────────────────────┘
                                                 │ iş kuyruğu (tek işçi, K-21)
     ┌──────────────┬──────────────┬─────────────┼──────────────┬─────────────┐
     ▼              ▼              ▼             ▼              ▼             │
 Data Collector  Plugin Manager  Analysis     Correlation    Risk Engine   Reporting
 okur, doğrular  eklentileri     Engine       bulguları      0-100 puan,   JSON / CSV
 sınıflandırır   yükler (K-39)   bulgu üretir incident'a     bileşen dökümü
                                              toplar
     └──────────────┴──────────────┴─────────────┴──────────────┴─────────────┘
                                                 │
                          Database Manager (SQLAlchemy, SQLite) — DB'ye erişen tek modül
```

İstemci dosyayı yükler ve hemen bir `job_id` alır. Analiz arka planda sürer; durum ve sonuç
bu kimlikle sorgulanır.

## 2. Mimari alternatifler ve seçim (K-19)

| | **A. Modüler monolit** (seçildi) | **B. Ayrı servisler** (ingest / analiz / API + kuyruk) |
|---|---|---|
| Avantaj | Tek süreç, tek imaj, tek test komutu. Sınırlar paket ve import kurallarıyla korunur. K-15 (INTERRUPTED) basit kalır. | Servisler bağımsız ölçeklenir ve dağıtılır; hata yalıtımı daha güçlüdür. |
| Risk | Disiplin olmazsa modüller birbirine karışır. Ölçek tek makineyle sınırlıdır. | Ağ hataları, kuyruk tutarlılığı, servisler arası sözleşme sürümleri çıkar. SQLite paylaşılamaz. Kesintiden sonra yarım kalan işi bulmak zorlaşır. |
| Maliyet | Düşük; süre algoritma ve testlere kalır. | Yüksek: broker (Redis vb.), PostgreSQL, docker compose, servis başına test ve CI. |

**Karar:** Modüler monolit. Bu ölçek (tek kullanıcı, MB düzeyinde dosyalar, 10 günlük süre)
dağıtık sistemin yükünü haklı çıkarmaz. Modül sınırları, ileride gerekirse servislere
bölünmeyi mümkün kılacak biçimde çizilmiştir: modüller birbirleriyle domain nesneleri
üzerinden konuşur, paylaşılan durum tutmaz.

## 3. Modüller

### 3.1 Sorumluluklar ve rehber eşleşmesi

| Rehber modülü | ProofTrail modülü (paket) | Sorumluluk | Fark / not |
|---|---|---|---|
| API Gateway | `prooftrail.api` | REST uçlarını sunar, yükleme sınırını uygular, hata gövdesini üretir. Analiz mantığı içermez. | — |
| Core Engine | `prooftrail.core` | Adımları sırayla yürütür; iş durumunu, işçiyi ve hataları yönetir. Modüller arasında veri taşır (örn. kayıtlı hash'leri persistence'tan alıp sınıflandırıcıya verir, K-51). | Açılış kilidi, işçi, geçici klasör ve açılış kurtarması (K-62, K-15, K-53) burada. |
| Data Collector | `prooftrail.ingest` | Okur, doğrular, normalleştirir; satırları sınıflandırır. Veritabanını bilmez; kayıtlı hash'ler ona parametre olarak verilir (K-51). Ön kontrol (`precheck`) de buradadır (K-77). | — |
| Plugin Manager | `prooftrail.plugins.manager` | `config.toml`'dan eklentileri yükler ve arayüze uyumu doğrular. | — |
| Analysis Engine | `prooftrail.analysis` | Eklentileri deterministik sırayla çalıştırır, bulguları toplar ve doğrular. | Tespit kuralları eklentilerde. |
| Correlation Engine | `prooftrail.correlation` | Bulgular arasındaki ilişkileri bulur, birleştiren ilişkilerle incident'ları kurar, birleştirmeyen yakınlığı kaydeder (K-09, K-29, K-58). | Rehberde olayları gruplar. Burada olay düzeyindeki zaman/aktör gruplaması eklentilerde (pencereler, K-28), bulgular arası ilişki Correlation'dadır. İki sorumluluk da izlenebilir. |
| Risk Engine | `prooftrail.risk` | Incident ve bulgu puanı, bileşen dökümü, "olmasaydı" puanları. | — |
| Database Manager | `prooftrail.persistence` | Veritabanına erişen tek modül; repository'ler. | — |
| Reporting Engine | `prooftrail.reporting` | JSON ve CSV rapor, OBSERVED/INFERRED/UNKNOWN metinleri. | — |
| — | `prooftrail.domain` | Saf veri tipleri (Event, Finding, Incident, Signal…). G/Ç yoktur. | Ortak dil. |

### 3.2 Paket yapısı (2. oturumda oluşturulacak)

```
src/prooftrail/
  domain/          # dataclass'lar, enum'lar; hiçbir iç pakete bağımlı değil
  ingest/          # csv_reader, json_reader, validator, normalizer, classifier
  plugins/         # base.py (Protocol), manager.py, failed_login_burst.py,
                   # critical_severity.py, failed_then_success.py
  analysis/
  correlation/
  risk/
  reporting/
  persistence/     # SQLAlchemy modelleri, oturum, repository'ler
  core/            # pipeline, worker, job servisleri, hata tipleri
  api/             # FastAPI app, router'lar, şemalar, hata eşleme
  config.py        # config.toml okuma (tomllib) + config_hash
  logging_setup.py # merkezi loglama
tests/
  unit/  integration/  e2e/  fixtures/
config.toml
```

### 3.3 Bağımlılık kuralları

- `domain` hiçbir iç pakete bağımlı değildir.
- `ingest`, `plugins`, `analysis`, `correlation`, `risk` ve `reporting` yalnızca `domain`'e
  (ve `config`'e) bağımlıdır. Veritabanını bilmezler.
- `persistence` yalnızca `domain`'e bağımlıdır.
- `core` tüm modülleri birleştirir. `api` yalnızca `core`'daki uygulama servislerini çağırır.
- API risk formülünü bilmez. Eklentiler veritabanına bağlanmaz. Risk Engine eklentilerin
  iç koduna ya da adlarına değil, standart `Finding.signal` alanına bakar (K-32).
- **Denetim (K-56, onaylandı):** Bu kurallar, `src/prooftrail` altındaki her modülün import'larını
  `ast` ile tarayan bir pytest testiyle denetlenir (T-36). İzin verilen bağımlılıklar testte
  bir tablo olarak tutulur; kural dışı her import testi düşürür. Yeni bağımlılık gerektirmez.
- **3. oturumda netleşti (K-108, K-109):** `analysis` yalnızca eklenti arayüzünü
  (`prooftrail.plugins.base`) import edebilir. `reporting` yalnızca `domain`'i import eder.

## 4. Veri akışı

```
POST /analyses (multipart "file")
  1. API: uzantı kontrolü (415); uygulamanın geçici klasörüne akış halinde yazma;
     10 MB sınırı (413)                                                                 [K-16, K-37, K-53]
  2. Core: ön kontrol threadpool'da çalışır, event loop bloklanmaz → 0 bayt / bozuk JSON /
     derinlik > 32 / eksik CSV başlığı ise 400, iş yok, geçici dosya silinir          [K-24, K-26, K-54]
  3. Core: AnalysisJob(queued) oluştur, işçiye gönder → 202 {job_id}                    [K-21]
İşçi:
  4. running; config_hash, rule_set_version, risk_model_version yazılır                 [K-05]
  5. Data Collector: satırları oku → doğrula → normalleştir (§6.1 adım 1-2); geçerli
     satırların event_id kümesi döner
  6. Core → Persistence: bu event_id'ler için kayıtlı content_hash'ler okunur
     ({event_id: content_hash})                                                         [K-51]
  7. Core → Data Collector: satırlar + kayıtlı hash sözlüğü ile sınıflandırma (§6.1 adım 3-6);
     sonuç: yeni olaylar, yeniden kullanılanlar, sayaçlar, satır sorunları
  8. Persistence (işlem 1): yeni olaylar, ImportBatch sayaçları, AnalysisJobEvent bağları, dataset_hash
  9. Analysis Engine: eklentiler (olaylar (timestamp, event_id) sırasıyla)              [K-06…K-08]
 10. Correlation → ilişkiler (FindingRelation) ve incident'lar; analiz içi numaralar       [K-09…K-11, K-29, K-55, K-58]
 11. Risk → puanlar, bileşen dökümü, standalone ve "olmasaydı" puanları; risk kanıtları
     doğrulanır, ihlal varsa failed + INTERNAL_ERROR                                   [K-12, K-13, K-30, K-31]
 12. Persistence (işlem 2): Incident, Finding, FindingEvidence, FindingRelation, RiskBreakdown —
     hepsi ya da hiçbiri
 13. completed. Herhangi bir hatada failed + hata kodu. Geçici dosya her durumda silinir. [K-16, K-36]
GET …/report → Reporting, veritabanındaki sonuçtan raporu üretir (deterministik sıralama, K-55).
```

Olaylar adım 8'de kalıcı hale gelir. **Başarısız analizde veri tutarlılığı (K-01, K-36,
revizyonda netleşti):** adım 8'den sonraki bir adım başarısız olursa olaylar ve
AnalysisJobEvent bağları korunur; Finding, FindingEvidence, Incident, FindingRelation ve
RiskBreakdown yazılmaz (işlem 2 hiç başlamaz ya da geri alınır). Aynı olaylar sonraki bir
analizde yeniden kullanılır. Aynı dosyanın yeniden yüklenmesi bilinçli olarak yeni bir analiz işi
oluşturur; olaylar çoğalmaz (ikinci işte `new_events = 0`, olaylar `reused_events`'e girer). T-49.

Data Collector hiçbir adımda veritabanına erişmez. Adım 6'daki okuma ile adım 8'deki yazma
arasında araya başka bir yazma girmez, çünkü olay yazan tek yer işçidir ve işçi tektir (K-21).
API olay yazmaz, yalnızca iş kaydı yazar.

## 5. Eklenti arayüzü

```python
class SignalType(str, Enum):
    NONE = "none"            # yalnızca S'ye katkı verir
    FREQUENCY = "frequency"  # F'ye katkı verir; n değeri taşır
    SEQUENCE = "sequence"    # Q'ya katkı verir

@dataclass(frozen=True)
class Signal:
    type: SignalType
    n: int | None = None     # FREQUENCY için en yoğun penceredeki olay sayısı

@dataclass(frozen=True)
class Finding:
    plugin_name: str
    plugin_version: str
    actor: str
    asset_id: str
    signal: Signal
    contributing_event_ids: tuple[str, ...]
    context_event_ids: tuple[str, ...]
    windows: tuple[Window, ...]          # tetikleyen pencereler (K-10, K-52)
    description: str                     # Türkçe, insan okur (K-43)
    missing_context: tuple[str, ...]     # UNKNOWN bölümünü besler

@dataclass(frozen=True)
class Window:                            # K-52: olay listesi saklanmaz
    first_event_id: str
    last_event_id: str
    first_ts: datetime
    last_ts: datetime
    count: int

class AnalysisPlugin(Protocol):
    name: str
    version: str
    missing_context: tuple[str, ...]
    def analyze(self, events: Sequence[Event], config: PluginConfig) -> list[Finding]: ...
```

Taslaktır; alan adları 2. oturumda kesinleşir, anlamları değişmez. 2. oturumda netleşenler:
`PluginConfig`, eklenti adı ve sürümü (K-78), geçersiz bulgu kuralları ve bulgu sırası (K-81),
`PluginError` (K-82). Üçüncü eklenti ilk ikisi
çalıştıktan sonra çekirdeğe dokunmadan eklenir (eklenti mimarisinin kanıtı, T-28).

## 6. Algoritmalar

### 6.1 Satır sınıflandırma (K-01…K-04, K-27)

Adım 1-2 dosyayla, adım 3-6 dosya + `stored_hashes: Mapping[str, Set[str]]` parametresiyle çalışır
(4. oturumda değişti, K-123: bir kimlik birden çok içerikle kayıtlı olabilir; *önceki tip:*
`Mapping[str, str]`).
Sınıflandırıcı veritabanını bilmez; sözlüğü core verir (K-51).

1. Her satır doğrulanır (K-22…K-25, K-50). Geçersizse → `invalid_rows`. Geçersiz satırlar sonraki adımlara girmez.
   Severity'si 4 okunabilen geçersiz satır ayrıca `excluded_rows`'a yazılır (K-123).
2. Geçerli satır normalleştirilir (K-50): metinler kırpılır ve Unicode NFC'ye çevrilir; zaman UTC'ye çevrilip
   tek biçimde yazılır: `YYYY-MM-DDTHH:MM:SS.ffffffZ` (her zaman 6 kesir basamağı). Saklama, korelasyon
   ve hash aynı normalize değeri kullanır.
3. Geçerli satırlar `event_id`'ye göre gruplanır ve her satırın `content_hash`'i hesaplanır (K-44).
4. Bir grupta birden çok farklı hash varsa → grubun **tüm** satırları `conflict_rows` ve `excluded_rows`
   (satır, kimlik, severity, actor, asset_id; K-123).
5. *(4. oturumda değişti, K-123)* Grubun hash'i `stored_hashes`'teki kümede varsa → ilk satır `reused_events`.
   Yoksa → ilk satır `new_events`; kimlik başka içerikle kayıtlıysa ayrıca `id_reuses`'a yazılır
   ve yeni içerik ikinci bir olay olarak saklanır; kayıtlı olay değişmez.
   *Önceki metin: "Grup tek bir hash taşıyorsa ve `stored_hashes`'te aynı kimlik farklı hash ile varsa →
   tüm satırlar `conflict_rows`; kayıtlı olay değişmez."*
6. Grubun kalan satırları `duplicate_rows` olur.

Sonuç satır sırasından bağımsızdır (T-13). Analiz, veritabanında daha önce ne olduğundan
bağımsızdır (T-55, K-123); yalnızca sayaçlar (yeni / yeniden kullanılan) geçmişe bağlıdır.

### 6.2 Pencereler ve FailedLoginBurst (K-06, K-28)

Her (actor, asset_id) için `login_failed` olayları (timestamp, event_id) sırasına dizilir.

- Her olay i için pencere: `W_i = { e : t_i ≤ t_e ≤ t_i + 300 sn }`.
- **İki işaretçi (K-52):** i (başlangıç) ve j (son) yalnızca ileri gider. Her i için j,
  `t_j ≤ t_i + 300` olan en büyük indekse kadar ilerletilir. Toplam iş O(n) (sıralama hariç).
- `count = j − i + 1 ≥ eşik` ve j, en son saklanan pencerenin j'sinden **büyükse** pencere
  saklanır. j ilerlemediyse W_i önceki pencerenin alt kümesidir ve atılır.
- Pencere olay listesi tutmaz: ilk/son event_id, ilk/son zaman ve sayı saklanır. Olaylar
  gerektiğinde sıralı listedeki [i, j] aralığından yeniden elde edilir; bulgu kanıtları zaten
  FindingEvidence'tadır (K-10).
- Ortak olayı olan ardışık pencereler (yeni i ≤ önceki j) bir **zincir** oluşturur. Her zincir
  tek bir bulgudur. `signal = FREQUENCY`, `n = max count`. contributing = zincirdeki tüm olaylar.
- Süre: 10 MB'lık yoğun veride (tek aktör ve varlık, saniyede bir login_failed) içe aktarım
  dahil analiz ≤ 30 sn (T-34, K-57). Bu bir hedeftir; çekirdek yazılınca (2. oturum sonu) ilk
  kez ölçülür. O zamana kadar gerçekleştiği iddia edilmez. *3. oturumda netleşti:* 3 ölçümün
  ortancası sınırlanır (K-57).
- T-09 (2 dakika arayla 5 deneme): {0,2,4}, {2,4,6}, {4,6,8} → 1 bulgu, 3 pencere, n = 3.
- T-18 (tek pencerede 5 deneme): 1 pencere, n = 5.

### 6.3 CriticalSeverity (K-07)

`severity = 4` olan her olay için bir bulgu üretilir. `signal = NONE`, contributing = o olay.

### 6.4 FailedThenSuccessfulLogin (K-08, v0.3)

Her (actor, asset_id) için `login_success` olayları (timestamp, event_id) sırasıyla dolaşılır.

- s için adaylar: `t_s − 300 ≤ t_L < t_s` olan `login_failed` olayları L.
- Aday L, `[t_L − 300, t_L]` aralığında en az `eşik` kadar `login_failed` varsa uygundur.
  Uygun adayların en sonuncusu seçilir.
- L'yi içeren burst zinciri için daha önce bir sıra bulgusu üretilmemişse bulgu üretilir.
  Yani her zincir için ilk uygun başarılı giriş kanıt olur.
  `signal = SEQUENCE`. contributing = {s}. context = `[t_L − 300, t_L]` aralığındaki `login_failed` olayları.
- T-04: s = E04, L = E03, context = E01-E03. T-17: 10:04'teki sonraki deneme sinyali engellemez.
  T-26: aynı saniyedeki başarılı giriş sayılmaz.

### 6.5 Korelasyon (K-09…K-11, K-29, K-58…K-61; v0.4)

Zaman yakınlığı tek başına ilişki kanıtı değildir; aynı aktör ve varlık da değildir. Bulgular
yalnızca kanıta dayalı bir **birleştiren ilişki** varsa aynı incident'a girer. Bütün kurallar
yalnızca aynı `actor + asset_id` içinde çalışır. Süre sınırlarında 300. saniye dahildir.
Eklenti adlarına bakılmaz; sinyal türü, severity ve event_type kullanılır.

**Kritik kanıt:** bir bulgunun `severity = 4` olan contributing olayı. Sinyal türü önemsizdir;
context olayları kritik kanıt sayılmaz. Kuralların kullandığı zaman ve event_type bu olayınkidir.

**Birleştiren ilişkiler**

| İlişki | Koşul | Kaydedilen |
|---|---|---|
| `shared_evidence` | İki bulgunun ortak olayı var ve bu olay bulgulardan en az birinde contributing. Yalnızca context–context ortaklığı birleştirmez. | Ortak olay kimlikleri |
| `behavioral_sequence` | Bir SEQUENCE bulgusunun `login_success` olayından (zamanı t_s) kesin olarak sonra ve en fazla 300 sn içinde bir kritik kanıt gelir: t_s < t_e ≤ t_s + 300. Kritik kanıt, t_s < t_e olan **en yakın önceki** SEQUENCE bulgusuna bağlanır (eşitlikte event_id). Yalnızca başarısız girişlerden oluşan bir burst bu kuralı tetiklemez. | Süre farkı (sn) |
| `repeated_critical_behavior` | Aynı event_type'a sahip kritik kanıtlar (t, event_id) sırasına dizilir. Farklı bulgulara ait **ardışık** iki kanıt arasında en fazla 300 sn varsa bağlanır. Ölçü ardışık iki olayın arasıdır; toplam süre sınırı yoktur (K-61). Aynı olayı paylaşan bulgular zaten `shared_evidence` ile bağlıdır, ayrıca yazılmaz. | Süre farkı (sn) |

**Birleştirmeyen ilişki: `temporal_proximity` (K-58).** Incident'lar kurulduktan sonra aynı
`actor + asset_id`'deki incident'lar (first_ts, incident_no) sırasına dizilir. Her incident A ve
**zamanca bir sonraki** incident B için `gap = max(0, B.first_ts − A.last_ts)` hesaplanır;
gap ≤ 300 sn ise kaydedilir. Bütün çiftler saklanmaz. Kayıt, A'nın en son kanıtlı bulgusu ile
B'nin en erken kanıtlı bulgusu arasında bir FindingRelation satırıdır (`merges = false`,
süre farkı). Incident'lar ayrı kalır, puan etkilenmez. Raporda "yakın zamanda oldu, ilişkisi
kanıtlanmadı" diye gösterilir.

**Genel kurallar**

- Birleştiren ilişkiler geçişlidir: bağlar union-find ile birleştirilir, her bileşen bir
  incident'tır. Rapor yalnızca **doğrudan** ilişkileri gerekçesiyle gösterir; dolaylı bağlı
  bulgular için doğrudan ilişki iddia etmez (K-59).
- İlişki, nedensellik iddiası değildir. Bu, raporda her incident'ta yazılır (K-59).
- İlişki kurulamayan bulgu kendi incident'ı olarak kalır (K-11).
- Birleştirme hiçbir bulguyu veya kanıtı silmez (K-10).
- Bütün doğrudan birleştiren ilişkiler ve `temporal_proximity` kayıtları FindingRelation
  tablosuna yazılır (K-60). Kayıt sayısı doğrusal kalır: repeated yalnızca ardışık çiftler,
  behavioral her kritik kanıt için en fazla bir SEQUENCE, temporal her incident için en fazla bir
  sonraki incident.

**2. oturumda netleşen ayrıntılar (boşluk doldurma, K-84…K-90).** Bir çift + bir tür = bir kayıt;
behavioral eşitlikleri; repeated'da çok sahipli olay ve shared ile bağlı çift; temporal uçları;
numaralardaki "ilk kanıt"; özyinelemesiz union-find; pencere–kanıt uyumu (§12).

**Numaralar (K-55).** Incident numaraları her analizde 1'den başlar ve (ilk kanıt zamanı, actor,
asset_id) sırasıyla verilir. Bulgu numaraları da her analizde 1'den başlar ve (incident no, ilk
kanıt zamanı, plugin_name, ilk kanıt event_id) sırasıyla verilir. İlişkiler (bulgu no çifti,
ilişki türü) sırasıyla listelenir. Veritabanının genel kimlikleri raporda ve API yanıtlarında
gösterilmez.

**Incident özeti (K-59).** Her incident için başlangıç (`first_ts`), bitiş (`last_ts`), süre
(`last_ts − first_ts`, sn) ve olay sayısı (bulgularının contributing + context olaylarının
ayrık sayısı) hesaplanır. Başlangıç ve bitişe de context olayları dahildir (K-59, 2. oturumda netleşti).

**Değerlendirilip reddedilen seçenek (K-61).** Tekrarlayan kritik olaylarda toplam süreyi
300 sn ile sınırlamak. Süren tek bir davranışı yapay olarak bölüyor: 20 dakika boyunca dakikada
bir gelen aynı olay 4 ayrı incident olurdu.

**Beklenen sonuçlar (revizyon 1.6; puanlar betikle yeniden hesaplandı, §6.6).** "Farklı tür",
login dışı bir event_type'tır (örn. `file_changed`). 10:05 olayı `login_failed` olsaydı burst'e
katılır, n = 4 olur ve puan 91,88 çıkardı; bu yüzden testlerde tür açıkça yazılır.

| Senaryo | Incident | Puan | İlişki | Test |
|---|---|---|---|---|
| E01-E04 | 1 | 80,50 | shared_evidence | T-04 |
| E01-E03 + 10:04 farklı türde severity 4 | 2 | 51,25 ve 70,00 | temporal_proximity (120 sn) | T-38 |
| E01-E04 + 10:05 severity 4 | 1 | 91,00 | behavioral_sequence | T-39 |
| E01-E04 + 10:02:30 farklı türde severity 4 | 2 | 80,50 ve 70,00 | kritik girişten önce; temporal_proximity | T-40 |
| Üçüncü denemesi severity 4 olan 3'lü burst (diğerleri severity 2) | 1 | 77,50 | shared_evidence | T-41 |
| 10:00, 10:04, 10:08 aynı tür severity 4 | 1 | 70,00 | repeated (240 + 240 sn) | T-42 |
| 10:00, 10:04, 10:09:01 aynı tür severity 4 | 2 | 70,00 ve 70,00 | 301 sn: bağ yok | T-43 |
| 1 dakika içinde 3 farklı türde severity 4 | 3 | hepsi 70,00 | yalnızca temporal_proximity | T-44 |

Ayrıca: geçişlilik (T-25), yalnızca context ortaklığı (T-45), 300. saniye sınırı (T-46).

### 6.6 Risk (K-12, K-13, K-30…K-34)

```
R = 100 × [ 1 − (1 − 0,7·S) × (1 − 0,5·F) × (1 − 0,6·Q) ]
S = (incident'taki tüm kanıt olaylarının en yüksek severity'si) / 4
    contributing = bu en yüksek severity'ye sahip olaylar                       (K-30)
F = 1 − 2^(−(n−1)/2), n = FREQUENCY sinyallerinin en büyük n'i; yoksa F = 0
    contributing = en yoğun pencerenin olayları (eşitlikte en erken pencere)
Q = 1, SEQUENCE sinyali varsa; yoksa 0
    contributing = incident'taki bütün SEQUENCE bulgularının başarılı girişleri
    context = bu bulguların context olaylarının birleşimi                     (v0.4)
```

**Risk kanıtlarının doğrulanması (K-13, K-30; revizyonda netleşti).**

- S, F ve Q için contributing ve context olayları ayrı saklanır. S ve F'de context her zaman
  boştur; context yalnızca Q'da bulunur (K-65).
- Aynı bileşende bir olay hem contributing hem context olamaz.
- Aynı olay farklı bileşenlerde bulunabilir; bu hata değildir (örn. E01-E03 hem S hem F contributing).
- Bütün kanıtlar o analizin olayları olmalı (AnalysisJobEvent) ve incident'ın bulgularının
  kanıtlarından gelmelidir.
- Doğrulama, işlem 2'den önce yapılır. İhlal bir program hatasıdır: iş `failed + INTERNAL_ERROR`
  olur, hiçbir sonuç yazılmaz (T-53). S, F ve Q için ayrı testler vardır (T-50, T-51, T-52).

- Hesap `Decimal` ile yapılır, sonuç `ROUND_HALF_UP` ile iki ondalığa yuvarlanır (K-33). 2. oturumda
  netleşenler: açık Decimal bağlamı ve değerlerin gösterimi (K-91), F kanıtında eşitlik ve son güvence
  (K-92), Q context'i (K-93), sürüm ve yerleşim (K-94).
- **Bulgunun kendi puanı (K-31):** Aynı formül, yalnızca o bulgunun sinyali ve kendi olayları
  (contributing + context) ile. E01-E04: burst 51,25, sıra bulgusu 74,00, incident 80,50.
  **Bulgu puanları toplanmaz (K-48):** 51,25 + 74,00 ≠ 80,50. Incident puanı formülle bir kez
  hesaplanır. Raporda bunu söyleyen bir cümle bulunur (§6.7).
- **Olmasaydı (K-14):** S, F ve Q sırayla 0 yapılıp puan yeniden hesaplanır.
  E01-E04: Q olmasaydı 51,25; F olmasaydı 74,00; S olmasaydı 70,00.
- **Seviye (K-34):** < 40 düşük, 40–69,99 orta, ≥ 70 yüksek.
- Ağırlıklar (0,7 / 0,5 / 0,6) deneyseldir, gerçek veriyle kalibre edilmemiştir. Puan bir
  saldırı olasılığı değildir; açıklanabilir bir risk endeksidir.
- Ağırlıklar ve seviye sınırları kodda sabittir ve `risk_model_version` ile sürümlenir.
  Eşik ve pencere `config.toml`'dadır ve `config_hash`'e girer.

Doğrulanmış beklenen değerler (Decimal + ROUND_HALF_UP, 25.12.2026 betikle hesaplandı):

| Senaryo | S | n | Q | Puan |
|---|---|---|---|---|
| E01-E03 | 0,5 | 3 | 0 | 51,25 |
| Tek pencerede 5 deneme | 0,5 | 5 | 0 | 59,38 |
| Tek kritik olay | 1 | 0 | 0 | 70,00 |
| E01-E04 | 0,5 | 3 | 1 | 80,50 |
| T-17 örneği | 0,5 | 4 | 1 | 82,40 |
| Sıra bulgusu tek başına (E01-E04) | 0,5 | 0 | 1 | 74,00 |
| Burst, 3. deneme severity 4 (T-41) | 1 | 3 | 0 | 77,50 |
| E01-E04 + 10:05 severity 4 (T-39, T-25, T-52) | 1 | 3 | 1 | 91,00 |
| (yalnızca uyarı) 10:05 olayı login_failed olsaydı | 1 | 4 | 1 | 91,88 |

Revizyon 1.6'daki sekiz senaryonun puanları 25.12.2026'da aynı yöntemle yeniden hesaplandı;
hepsi revizyondaki değerlerle eşleşti (§6.5 tablosu).

### 6.7 Rapor (K-14, K-41, K-42)

**3. oturumda netleşti (K-109…K-113):** rapor üç katmanlıdır (yönetici özeti, teknik analiz,
doğrulama), üçü de aynı `ReportInput`'tan üretilir; biçim ayrıntıları K-112'de, metin kuralları
K-111'de. Aşağıdaki maddeler geçerlidir; OBSERVED/INFERRED/UNKNOWN teknik analiz katmanındadır.


- Incident başına OBSERVED (gözlenen olaylar, saatler, kimlikler), INFERRED (çıkarım, puan,
  tetikleyen kurallar, olmasaydı puanları) ve UNKNOWN (bulguların `missing_context`
  birleşimi, tekrarlar atılmış ve sıralı).
- JSON: `summary` (sayaçlar, uyarılar, çevrilen zaman damgası sayısı), `versions` (K-05),
  `invalid_rows`, `conflicts`, `incidents[]` (bulgular, kanıtlar, döküm).
  *(4. oturumda eklendi, K-123)* Sayaçlarda `variant_events` (toplama girmez); doğrulamada tam
  `id_reuses` ve `excluded_rows` listeleri; yönetici özetinde `id_reuses` ve `attention`
  (sayı + ilk 5) ile çakışma, kimlik yeniden kullanımı ve "Dikkat" cümleleri. issues CSV'sine
  `severity` sütunu ve `id_reuse` satırları eklendi. Raporun ayrı bir şema sürümü yoktur;
  sürüm alanları `rule_set_version` ve `risk_model_version`'dır (K-05).
- CSV: *(3. oturumda değişti, K-116)* beş tablo: summary, findings, evidence, relations, issues.
  *(4. oturum, K-137)* Altıncı tablo `invisible_characters` (field, event_id, value, visible).
  *Önceki metin:* tek dosya, `record_type ∈ {summary, incident, finding, relation, invalid_row, conflict}`
  (K-41, v0.4). `incident` satırı: incident no, başlangıç, bitiş, süre, olay sayısı, puan, seviye.
  `relation` satırı: iki bulgu no, ilişki türü, birleştirip birleştirmediği, ortak olaylar ya da süre farkı.
- **İlişkiler (K-59):** Her incident'ta başlangıç, bitiş, süre ve olay sayısı gösterilir. Yalnızca
  doğrudan ilişkiler gerekçesiyle listelenir (örn. "Bulgu 1 – Bulgu 2: ortak kanıt E01, E02,
  E03"). `temporal_proximity` ayrı gösterilir: "Incident 2 ile yakın zamanda oldu (120 sn),
  ilişkisi kanıtlanmadı." Her incident'ta sabit bir cümle bulunur: "İlişkiler kanıta dayalı
  bağlantılardır; nedensellik iddia etmez."
- **CSV formül etkisizleştirme (K-49):** `=`, `+`, `-`, `@`, sekme (`\t`) ya da satır başı (`\r`) ile
  başlayan her metin hücresinin başına tek tırnak (`'`) eklenir. Böylece hücre bir hesap tablosunda
  formül olarak çalışmaz. Sayısal alanlar (puan, severity, sayaçlar) etkilenmez. JSON rapor değişmez.
- Her incident'ın açıklamasında sabit bir cümle bulunur (K-48): "Bulguların kendi puanları
  toplanmaz; incident puanı tüm sinyallerden formülle bir kez hesaplanır."
- Hatalı ve çakışan satırlar için: satır no, event_id (okunabiliyorsa), alan, neden kodu (K-68).
  Ham satır içeriği yazılmaz. Uyarı kodları: `EXTRA_FIELD` (K-67), `NO_EVENTS` (K-69).
- Rapor metinleri Türkçe, alan adları İngilizcedir (K-43).
- **Tekrarlanabilirlik (K-55):** Incident ve bulgular analiz içi numaralarla (`incident_no`,
  `finding_no`; 1'den başlar) gösterilir. Bütün listeler deterministik sıralanır. Aynı dosyanın
  aynı ayarla iki analizinin raporları yalnızca `job_id`, zaman alanları ve `new_events` /
  `reused_events` sayaçlarında farklıdır. Geçerli benzersiz olay sayısı, diğer sayaçlar,
  bulgular, puanlar, `dataset_hash` ve `config_hash` aynıdır (T-37).

### 6.8 MassFileChange (K-124, 4. oturum, 3. parça)

Her (actor, asset_id) için `event_type = "file_changed"` olayları (timestamp, event_id) sırasına
dizilir. Tam eşleşmedir: `File_Changed` ya da `file_created` sayılmaz. `source`'a bakılmaz.

- Pencere ve zincir FailedLoginBurst'le aynıdır (§6.2, ortak `find_bursts`):
  `W_i = { e : t_i ≤ t_e ≤ t_i + file_change_window_seconds }`, iki uç dahil;
  `count ≥ file_change_threshold` olan pencereler saklanır, ortak olaylı pencereler tek bulgudur.
- Varsayılan 60 sn'de 20 olay. Eşikte bulgu var, bir eksiğinde yok. t_i + 60'taki olay sayılır,
  t_i + 61'deki sayılmaz. Aynı saniyedeki olayların hepsi sayılır.
- Aynı satırın kopyası içe aktarımda tekrar sayılır (K-02), analize bir kez girer: 19 farklı
  değişiklik ve birinin kopyası (20 satır) bulgu üretmez.
- `signal = FREQUENCY`, `n = max count`; contributing = zincirdeki bütün olaylar, context boş.
- Neden 60 sn'de 20: elle çalışan biri bir dakikada 20 dosyayı nadiren değiştirir. Bir
  editörün birkaç dosyayı kaydetmesi bunun altında kalır. Sentetik veride bir varsayımdır,
  gerçek veriyle ayarlanmadı.
- Yedekleme, güncelleme, eşitleme, derleme ya da tarama da aynı izi bırakır. Rapor bunu
  açıkça yazar (`importance`, `missing_context`).
- Süre: gruplamadan sonra O(n).

### 6.9 SourceEscalation (K-125, 4. oturum, 3. parça)

**Zincir.** Aynı (actor, asset_id) içinde, (timestamp, event_id) sırasında e_1 … e_k olayları:

- zaman kesin artar (aynı saniyedeki iki olay ardışık adım olamaz);
- severity kesin artar; düzey atlanabilir (1 → 3 → 4). Severity 0 (bilgi) basamak sayılmaz,
  bu yüzden k ≤ 4 (proje sahibinin kararı; 0 sayılsaydı k ≤ 5 olurdu, her düzeyde 5 aday
  gerekirdi ve son olay başına üst sınır 1275 zincire çıkardı). 0 → 1 → 2 bulgu üretmez;
  0 → 1 → 2 → 3'te zincir 1'den başlar;
- kaynaklar birbirinden farklıdır; `source.casefold()` ile karşılaştırılır. K-50 ve
  `content_hash` değişmez, raporda özgün yazım kalır: "AUTH 1, auth 2, app 3" iki kaynaktır,
  bulgu üretmez;
- kaynak sırası serbesttir; auth → app → file zorunlu değildir;
- `k ≥ escalation_min_sources` (varsayılan 3, izinli 3–4) ve
  `t_k − t_1 ≤ escalation_window_seconds` (varsayılan 300, uç dahil).

Araya giren olaylar zinciri bozmaz; ne kanıt ne bağlamdır. Bağlam olsalardı yüksek
severity'li bir ara olay S'yi yükseltirdi.

**Seçim (deterministik, olay paylaşmayan zincirler).**

1. Son olay adayları `(−severity, timestamp, event_id)` sırasıyla işlenir.
2. Kullanılmış olan atlanır. Değilse, yalnızca kullanılmamış olaylardan kurulabilen en uzun
   zincir seçilir. Eşitlikte zincir sondan geriye karşılaştırılır; her konumda (timestamp,
   event_id) değeri büyük olan kazanır. Olaylar ayrı olduğu için sıra tamdır.
3. Zincir kabul edilir, olayları kullanılmış sayılır.

Satır sırası sonucu değiştirmez: her şey (timestamp, event_id) sırasından türer.

*Garanti:* bittiğinde kullanılmamış olaylardan geçerli zincir kurulamaz. Kanıt: kalan bir
zincir C olsaydı, son olayı işlendiğinde C'nin bütün olayları kullanılmamıştı (kullanılmış
küme yalnızca büyür). Algoritma o anda bir zincir seçer ve son olayı kullanılmış sayardı.

Bu en çok sayıda zinciri değil, maksimal (genişletilemeyen) bir zincir kümesini verir.
Taslakta 2500 rastgele küçük dosyanın 21'inde en iyi ayrık paketlemeden 1 zincir az buldu.
En iyisini aramak genel durumda üstel; bu bilinçli karardır (K-125).

**Aday sınırı ve hız.** Bir düzeyde, sonraki adımdan önce ve `[t_son − pencere, t_sonraki)`
aralığında, kullanılmamış olaylardan her kaynağın en geç olayı alınır. Bunlar (timestamp,
event_id) azalan sırada dizilir, ilk 4'ü aday olur.

*4 neden yeter:* zincirde bu konum dışında en çok 3 olay, yani en çok 3 kaynak vardır. En iyi
zincir bu konumda listede olmayan bir x kullansaydı, listedeki 4 kaynaktan en az biri
zincirin öteki olaylarıyla çakışmazdı. Onun olayı y, x'ten geç ya da x'le aynı anda ve
`t_sonraki`'den önce olurdu. x yerine y konunca:

- alttaki adımların zaman koşulu gevşer;
- süre kısalır;
- zincir sondan geriye karşılaştırmada büyür.

Bu, en iyi zincir varsayımıyla çelişir. 3 aday yetmez; karşı örnek K-125'te.

*Üst sınırlar (son olay başına):*

- 1–2–3–4 düzeyleri: 4³ = 64 dört olaylı zincir.
- Üç olaylı zincirler: 3–2, 3–1 ve 2–1 öncül düzeyleri, her biri 4² = 16, toplam 48.
- Toplam 112 zincir, en çok 31 aralık sorgusu.

İlk planın "en çok 64" sayısı düzey atlayan zincirleri saymıyordu, yanlıştı.

*Veri yapısı:* her (grup, severity) için olaylar sıralı tutulur. Bir segment ağacının her
düğümü, kendi aralığındaki kullanılmamış olaylardan farklı kaynaklı en geç 4 olayı saklar.

- Sorgu ve "kullanıldı" güncellemesi: O(log n).
- Toplam: O(n log n). Olayların hepsi tek pencerede ve iki kaynakta olsa da sınırlı kalır;
  pencere boyunca geriye yürüme (O(n·w)) yoktur.
- Arama, kurulabilecek en uzun zincir bulununca durur. Daha uzununa ulaşamayacak dallar
  kesilir.

`signal = SEQUENCE` (Q); contributing = zincirin olayları (k tane), context boş.

**Birim testleri (6.8 ve 6.9).**

- *Sınırlar:* tam eşik ve bir eksiği; pencerenin tam sonu ve bir saniye sonrası; aynı saniyede
  olaylar; zincir süresi 300 ve 301 sn.
- *Üretmemeli:*
  - 2 kaynak;
  - aynı kaynak (`AUTH`/`auth` dahil);
  - eşit ya da azalan severity;
  - aynı saniyede adım;
  - farklı actor ya da varlık;
  - `File_Changed`, `file_created`;
  - geçersiz satırlar;
  - 19 olay ve bir kopya.
- *Yanlış alarm senaryoları:*
  - yedekleme gibi düzenli 20 değişiklik bulgu üretir ve rapor bunu söyler;
  - olağan giriş → uygulama → dosya akışı tırmanma görünür.
- *Proje sahibinin örneği:* auth1 t=0, auth1 t=10, app2 t=20, app2 t=30, file3 t=40,
  file3 t=50 → iki ayrık zincir: (10, 30, 40) ve (0, 20, 50).
- *Satır sırası:* karıştırılmış satır sırası.
- *Kaba kuvvet karşılaştırması (sabit tohum, yeni bağımlılık yok):*
  - Küçük rastgele dosyalarda bütün zincirler sayılır. Aynı seçim kuralının kaba kuvvetli
    hâliyle sonuç aynı olmalı.
  - Garanti sınanır: kalan olaylardan zincir kurulamamalı.
  - Hazırlanmış bir dosyada son olay başına zincir sayısı en çok 112, sorgu sayısı en çok 31.
- *Ölçüm (10 MB, 174.761 satır, 3 ölçüm, ortanca):*
  - (a) verisinde analiz süresi en çok %10 artar.
  - Hazırlanmış en kötü dosyalarda (hepsi tek pencerede ve iki kaynakta; hepsi tek pencerede
    ve on kaynakta, çok sayıda zincirle) yalnızca SourceEscalation en çok 10 sn sürer.
  - Hedef aşılırsa proje sahibine getirilir. Taslakta ölçülen süreler: (a) benzeri 1,0 sn,
    iki kaynak 6,3 sn, on kaynak 8,5 sn (43.750 zincir).
  - *Ölçüldü (`scripts/measure_plugins.py`, `docs/olcumler.md`):* (a)'da iş %−0,2; SourceEscalation
    tek başına iki kaynak 2,13 sn, on kaynak 8,24 sn (47.662 zincir). On kaynaklı verinin işi
    61,88 sn (bulguların korelasyonu ve yazılması; hedef konmadı, bilinen sınır).
    Yavaş testler: `tests/integration/test_new_plugins_timing.py`.


### 6.10 WebErrorBurst (K-128, 4. oturum, 5. parça)

MassFileChange'in (§6.8) aynısı, olay türü `web_error`: aynı actor ve asset_id'de, (zaman,
event_id) sırasıyla, `find_bursts` penceresi; varsayılan 60 sn'de (uç dahil) en az 30 olay.
İki eklenti ortak yardımcıyı (`plugins/burst_rule.py`) kullanır; yardımcı yalnızca olay türünü,
pencereyi, eşiği ve açıklamayı alır. Analiz motoru, korelasyon, risk ve rapor değişmez.
`web_error` türünü AIT-ADS dönüştürücüsü Wazuh'un 31101 kuralından üretir (K-127); rehberin
kendi verisinde bu tür yoktur.

### 6.11 ScanAlert (K-129, 4. oturum, 6. parça)

Aynı actor ve asset_id'nin bütün `scan_detected` olayları, zaman sınırı olmadan, tek bir
NONE bulgusudur. Eşik 1: bir algılayıcının "tarama" demesi yeterlidir. Pencere ve sinyal
olmadığı için puan yalnızca en yüksek severity'den gelir (K-30). `group_by_actor_asset`
kullanılır; analiz motoru, korelasyon, risk ve rapor değişmez. `scan_detected` türünü AIT-ADS
dönüştürücüsü üretir (Suricata "ET SCAN" imzaları, Wazuh'un kompozit olmayan `recon` kuralları;
K-129).

### 6.12 ServiceAccountPrivilege (K-130, 4. oturum, 6. parça)

Actor'ı `[analysis] service_accounts` listesinde (birebir) olan aynı actor ve asset_id'nin
bütün `privilege_change` olayları, zaman sınırı olmadan, tek bir NONE bulgusudur. Puan
yalnızca en yüksek severity'den gelir (K-30); su ve sudo başarısı Wazuh'ta severity 1'dir,
bulgu 17,50 alır. `privilege_change` başarılı bir değişikliktir: AIT-ADS dönüştürücüsü onu
yalnızca satırdan okunan başarı biçimlerinden yazar ve actor'ı satırdan alır (K-130).

### 6.13 NewAccountPrivilege (K-139, 4. oturum, 14. parça)

Her `account_created` olayı C için, aynı actor (açılan hesap) ve asset_id'nin
t_C < t_P ≤ t_C + `new_account_window_seconds` (3600) koşulunu sağlayan ilk `privilege_change`
olayı P bulgunun kanıtıdır; C bağlamdır, sinyal SEQUENCE. Aynı an sayılmaz (sıra bilinmiyor).
Açılıştan önceki, başka makinedeki ya da süre dışındaki değişiklik bulgu değildir.
`privilege_change` yalnızca başarılı su ve sudo satırlarından yazılır (K-130). Wazuh yeni
kullanıcıya (5902) seviye 8, severity 3 verir; bulgu S = 0,75 ve Q = 1 ile 81,00 (yüksek)
alır. Bu puan yeni bir çalışana açılıp hemen sudo verilen hesapta da aynıdır; kural ikisini
ayıramaz. `account_created`'ı yalnızca ham dönüştürücü (K-135) `useradd: new user: name=X`
satırından yazar.

## 7. Veri modeli

| Tablo | Temel alanlar | Not |
|---|---|---|
| Event | `event_id` (PK), timestamp (UTC), source, asset_id, event_type, severity, actor, `content_hash`, first_batch_id | Hiçbir zaman güncellenmez |
| ImportBatch | id, filename, format, size_bytes, 5 sayaç, warning_count, converted_timestamp_count, `row_issues` (JSON: satır no, event_id, alan, neden kodu, tür) | Hatalı ve çakışan satırlar burada |
| AnalysisJob | `job_id` (UUID), batch_id, status, created/started/finished_at, error_code, error_detail, dataset_hash, rule_set_version, risk_model_version, config_hash | K-05, K-15 |
| AnalysisJobEvent | job_id, event_id | Hangi analiz hangi olayları kullandı (K-01) |
| Incident | id (iç), job_id, incident_no (analiz içi, 1'den), actor, asset_id, first_ts, last_ts, event_count, score, level | K-11, K-34, K-55, K-59 |
| Finding | id (iç), job_id, finding_no (analiz içi, 1'den), incident_id, plugin_name, plugin_version, signal_type, signal_n, description, windows (JSON: ilk/son event_id, ilk/son zaman, sayı; zamanca ilk 100 pencere + en yoğun pencere), window_count, windows_truncated, missing_context (JSON), standalone_score | K-10, K-31, K-32, K-52, K-55, K-83 |
| FindingEvidence | finding_id, event_id, role (`contributing` / `context`) | K-13 |
| FindingRelation | id (iç), job_id, finding_a_id, finding_b_id (a'nın finding_no'su küçük), relation_type (`shared_evidence` / `behavioral_sequence` / `repeated_critical_behavior` / `temporal_proximity`), merges (bool), shared_event_ids (JSON, yalnızca shared_evidence), gap_seconds (diğerleri) | K-58, K-60 |
| RiskBreakdown | incident_id, component (S/F/Q), value, contributing_event_ids, context_event_ids, score_without_component | K-13, K-14 |

Şema `create_all` ile oluşturulur; migration aracı yoktur (K-20). Yabancı anahtarlar tanımlıdır
ve `PRAGMA foreign_keys=ON` ile zorlanır (K-47). `(job_id, incident_no)` ve `(job_id, finding_no)` benzersizdir.
Başarısız bir işin Incident, Finding, FindingEvidence, FindingRelation ve RiskBreakdown kaydı yoktur (K-36).

**2. oturumda netleşenler (K-95…K-100).** Tabloya eklenen alanlar: ImportBatch.`warnings` (JSON: kod, alan),
FindingEvidence.`position` (rol içindeki sıra); AnalysisJob.`batch_id` işlem 1'e kadar boş kalabilir. Zamanlar
K-50 metni, Decimal değerler (puan, S/F/Q, gap_seconds) tam metin olarak saklanır. Finding'in actor ve asset_id'si
incident'tan, incident süresi başlangıç ve bitişten alınır. Durum geçişleri, işlemler ve bağlantı ayarları §12'de.

## 8. API taslağı

| Uç | Başarılı yanıt | Hatalar |
|---|---|---|
| `POST /api/v1/analyses` (multipart, alan `file`) | 202 `{job_id, status: "queued"}` | 400 INVALID_FILE / EMPTY_FILE / MISSING_COLUMNS, 413 FILE_TOO_LARGE, 415 UNSUPPORTED_FORMAT, 503 QUEUE_FULL / SHUTTING_DOWN (K-102, K-103) |
| `GET /api/v1/analyses` | 200 iş listesi (yeniden eskiye) | — |
| `GET /api/v1/analyses/{job_id}` | 200 durum, zamanlar, sayaçlar, varsa hata | 404 JOB_NOT_FOUND |
| `GET /api/v1/analyses/{job_id}/findings` | 200 incident'lar, bulgular, puanlar, kanıtlar | 404, 409 JOB_NOT_FINISHED (queued/running), 409 JOB_FAILED, 409 REPORT_TOO_LARGE (K-138) |
| `GET /api/v1/analyses/{job_id}/report?format=json\|csv` | 200 rapor | 400 INVALID_FORMAT, 404, 409 JOB_NOT_FINISHED, 409 JOB_FAILED, 409 REPORT_TOO_LARGE (K-138) |
| `GET /api/v1/health` | 200 `{status: "ok"}` | — |

Hata gövdesi (K-40):

```json
{"error": {"code": "FILE_TOO_LARGE", "message": "Dosya 10 MB sınırını aşıyor.", "job_id": null}}
```

- FastAPI'nin kendi doğrulama hatası (422, örn. `file` alanı yok) da bu gövdeye çevrilir: HTTP 422,
  kod `VALIDATION_ERROR`. Hangi alanın hatalı olduğu `message` içinde yazılır (K-40).
- `JOB_FAILED` yanıtında işin kendi hata kodu (örn. `PLUGIN_ERROR`) `message` içinde belirtilir.
- 500 yanıtı iç ayrıntı içermez (`INTERNAL_ERROR`); ayrıntı `job_id` ile loglanır.
- **3. oturumda netleşti (K-119):** ek kodlar ve uçların ayrıntısı K-119'da. `GET /analyses` `?limit=` (1-500, varsayılan 50) ve `?before=<job_id>` alır, `{jobs, next_before}` döner. `/findings`, rapordaki verification katmanının `incidents` ve `relations` kısmıdır. Rapor `?format=json|csv` (varsayılan json) ve `?table=` (yalnızca csv ile, K-116) alır. `/docs` ve `/redoc` kapalı, `/openapi.json` açık. Başlatma: `python -m prooftrail [--config config.toml]`.
- **4. oturumda eklendi (K-121):** web arayüzü için yalnızca okuma uçları: `GET /incidents`, `GET /analyses/{id}/incidents/{no}`, `GET /analyses/{id}/finding-list`, `GET /analyses/{id}/findings/{no}`, `GET /analyses/{id}/issues`, `GET /analyses/{id}/report-preview`, `GET /settings`. Ayrıntı K-121'de.

## 9. İş yaşam döngüsü ve hata kodları

```
queued ──▶ running ──▶ completed
                 └───▶ failed (error_code)
açılışta running ──▶ failed (INTERRUPTED)      [K-15]
açılışta queued  ──▶ failed (INTERRUPTED)      [K-15]
```

`failed` işin genel durumudur; `INTERRUPTED`, `PLUGIN_ERROR` gibi kodlar başarısızlığın
nedenidir. Ayrı bir "interrupted" durumu yoktur.

| Kod | Ne zaman | HTTP / durum |
|---|---|---|
| UNSUPPORTED_FORMAT | Uzantı .csv/.json değil | 415 |
| FILE_TOO_LARGE | Boyut sınırı aşıldı | 413 |
| EMPTY_FILE | 0 bayt | 400 |
| INVALID_FILE | Bozuk JSON sözdizimi, JSON kökü dizi değil, iç içelik derinliği > 32, UTF-8 değil | 400 |
| MISSING_COLUMNS | CSV başlığında zorunlu sütun eksik | 400 |
| VALIDATION_ERROR | FastAPI istek doğrulaması (eski 422 gövdesi çevrilir) | 422 |
| INVALID_FORMAT | `format` parametresi json/csv değil | 400 |
| INVALID_TABLE | `table` altı tablodan biri değil (K-137'den önce beş) ya da `format=json` ile verildi (K-119) | 400 |
| UNSUPPORTED_MEDIA_TYPE | İstek multipart/form-data değil (K-119) | 415 |
| TOO_MANY_UPLOADS | Aynı anda 2 yükleme akıyor (K-119) | 503 |
| INVALID_HOST | Host başlığı localhost/127.0.0.1 değil ya da birden fazla (K-119) | 400 |
| FORBIDDEN_ORIGIN | Origin isteğin kendi kökeni değil, `null` ya da birden fazla (K-119) | 403 |
| NOT_FOUND / METHOD_NOT_ALLOWED | Bilinmeyen adres / yöntem (K-119) | 404 / 405 |
| JOB_NOT_FOUND | Bilinmeyen job_id | 404 |
| JOB_NOT_FINISHED | İş queued ya da running iken findings/report istendi | 409 |
| JOB_FAILED | İş failed iken findings/report istendi | 409 |
| REPORT_TOO_LARGE | Raporun tahmini belleği `[server] max_report_mb`'yi aşıyor; JSON, her CSV tablosu, findings ve rapor önizlemesi için aynı (K-138, 4. oturum) | 409 |
| PLUGIN_ERROR | Bir eklenti istisna attı veya geçersiz bulgu döndürdü; `error_detail` = ad + sürüm | job failed |
| DATABASE_ERROR | Veritabanı işlemi başarısız | job failed |
| INTERRUPTED | Uygulama, iş queued ya da running iken kapandı | job failed |
| INTERNAL_ERROR | Beklenmeyen hata; risk kanıtı doğrulama ihlali (§6.6) | job failed / 500 |
| QUEUE_FULL | Kuyrukta `max_queued_jobs` kadar iş bekliyor; iş açılmaz, dosya silinir (K-103, 3. oturum) | 503 |
| SHUTTING_DOWN | Uygulama kapanıyor; iş açılmaz, dosya silinir (K-102, 3. oturum) | 503 |

**Arka plan işçisi (K-21):** Uygulama içinde `ThreadPoolExecutor(max_workers=1)`. Analizler
sırayla çalışır. Uygulama açılırken `running` ve `queued` kalmış işlerin ikisi de
`failed + INTERRUPTED` yapılır (K-15). `queued` işlerin geçici dosyası kapanışta kaybolduğu için
bu işler yeniden çalıştırılamaz. T-15 iki durumu da sınar.

**Açılış kilidi (K-62, v0.4).** İkinci bir kopya açılırsa birincinin süren işini INTERRUPTED
yapabilir ve geçici dosyalarını silebilirdi. Bunu önlemek için açılış şu sırayla yapılır:

1. Veritabanı klasörü yoksa oluşturulur.
2. Veritabanı klasöründeki kilit dosyası (`prooftrail.lock`) açılır ve
   `fcntl.flock(LOCK_EX | LOCK_NB)` ile kilitlenir. Dosyanın var olup olmadığına bakılmaz;
   yalnızca kilidin alınıp alınamadığına bakılır.
3. Kilit alınamazsa uygulama veritabanına ve geçici dosyalara **dokunmadan**, anlaşılır bir
   mesajla ("Bu veritabanını başka bir ProofTrail kopyası kullanıyor: <yol>") ve sıfırdan farklı
   bir çıkış koduyla kapanır.
4. Kilit alındıktan sonra: `create_all`, INTERRUPTED kurtarması (K-15), geçici klasör temizliği
   (K-53), işçinin başlatılması.

Kilit düzgün kapanışta bırakılır; ani kapanmada işletim sistemi bırakır. Kilit dosyası
silinmez: silmek, dosyayı o anda açmış başka bir kopyayla yarış yaratır (iki kopya farklı
dosyalarda kilit alabilir). `uvicorn --workers 2` gibi bir çalıştırmada ikinci süreç de kilidi
alamaz ve kapanır. `fcntl` standart kütüphanededir, yeni bağımlılık gerekmez; Windows'ta yoktur,
bu yüzden Windows'ta yalnızca Docker ile çalıştırma desteklenir (README'de yazılır). T-47, T-48.

**Geçici klasör (K-53, v0.4'te değişti).** Yüklenen dosyalar yalnızca uygulamanın kendi geçici
klasörüne yazılır: **veritabanı klasörünün altındaki `tmp/`** (varsayılan veritabanı
`./data/prooftrail.db` ile `./data/tmp/`). Ayrı bir `temp_dir` ayarı yoktur; böylece açılış kilidi
geçici klasörü de korur. Sistemin `/tmp`'si kullanılmaz. Normal akışta dosya işin sonunda
silinir. Ani kapanmada dosya kalabilir; bu yüzden açılışta, kilit alındıktan sonra ve
INTERRUPTED işaretlemesiyle birlikte, **yalnızca bu klasördeki** ProofTrail dosyaları
(`upload-*.tmp` adlı) silinir. Klasör dışındaki hiçbir şeye dokunulmaz; klasör bir sembolik
bağsa açılış hata verir.

**Ön kontrol threadpool'da (K-54).** JSON ayrıştırma CPU yoğun bir iştir. POST ucu bunu
`run_in_threadpool` ile (ya da uç normal `def` ise FastAPI'nin threadpool'unda) çalıştırır;
event loop bloklanmaz ve diğer istekler (örn. health, durum) yanıt almaya devam eder. Ön
kontrol, ayrıştırmadan önce metin dışındaki `[`/`{` derinliğini sayan bir tarama yapar.
Derinlik 32'yi aşarsa 400 INVALID_FILE döner ve `json` modülünün `RecursionError`'ına hiç
ulaşılmaz. Derinlik 3-32 arasındaysa dosya düşmez ve K-24 geçerli kalır: iç içe değer yedi
zorunlu alandan birindeyse satır alan tipi hatasıyla geçersizdir (K-04); fazladan bir
anahtardaysa yok sayılır, uyarı olarak sayılır ve satır geçerli kalır.

**Arka plan seçenekleri karşılaştırması (düzeltilmiş).** Kaynaklar: Starlette resmi belgesi
(starlette.dev/background) ve kaynak kodu (`starlette/background.py`); FastAPI belgesi
(fastapi.tiangolo.com/tutorial/background-tasks). 25.12.2026'da okundu.

| | Süreç içi tek işçi (seçildi) | FastAPI `BackgroundTasks` | Harici kuyruk (Celery/RQ) |
|---|---|---|---|
| Nasıl çalışır | Kendi `ThreadPoolExecutor(1)`'imiz; iş veritabanında izlenir | Yanıt gönderildikten sonra aynı süreçte. `async def` görev event loop'ta `await` edilir; normal `def` görev `run_in_threadpool` ile threadpool'da çalışır | Ayrı işçi süreci + broker (Redis/RabbitMQ) |
| Eşzamanlılık kontrolü | Açık: en fazla 1 analiz | Analiz sayısı sınırlanmaz: her istek kendi görevini paylaşılan threadpool'a gönderir. Bir yanıta bağlı görevler sırayla çalışır; biri hata verirse sonrakiler çalışmaz | Broker ve işçi ayarına bağlı |
| Yaşam döngüsü | Uygulamanın açılış ve kapanışına bağlı; K-15 kurtarması doğal | Yanıta bağlı; iş durumu ve kurtarma yine elle yazılmalı | Kalıcı kuyruk; ek altyapı |
| Bağımlılık | Yok | Yok | Broker + kütüphane |

*Düzeltme:* 1. oturumun soru ekranında `BackgroundTasks` için "işler aynı event loop'ta koşar"
demiştim. Bu yalnızca `async def` görevler için doğrudur. Normal `def` görevler threadpool'da
çalışır. Seçimin gerekçesi değişmez: tek işçi, analiz sayısını açıkça 1'de tutar ve iş
yaşam döngüsünü yanıttan bağımsız yönetir.

**SQLite eşzamanlılığı (K-47).** İşçi analiz sonuçlarını yazarken API de yazar (yeni iş kaydı)
ve okur (durum, sonuç). Bu yüzden:

- Bağlantı açılırken `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000` (ms) ve
  `PRAGMA foreign_keys=ON` uygulanır. SQLite'ta yabancı anahtar denetimi varsayılan olarak
  kapalıdır ve bağlantı başına açılmalıdır; bu yüzden her yeni bağlantıda çalıştırılır.
  WAL'da okuyucular yazanı, yazan da okuyucuları bloklamaz. Aynı anda gelen iki yazmadan biri
  busy_timeout süresince bekler.
- Her thread kendi SQLAlchemy `Session`'ını açar: API isteği başına bir oturum, işçide iş başına
  bir oturum. Oturumlar ve ORM nesneleri thread'ler arasında paylaşılmaz; yalnızca `Engine`
  (bağlantı havuzu) ortaktır. Havuz ve `check_same_thread` ayarı 2. oturumda SQLAlchemy 2.x
  belgesinden doğrulanarak yazılır.
- Uzun işlemlerden kaçınılır: ingest ve sonuç yazımı iki kısa işlemdir (§4).
- T-30: analiz sürerken API'nin yazabildiği (yeni iş oluşturma) ve durum okuyabildiği test edilir.

## 10. Yapılandırma (K-39)

```toml
[server]
host = "127.0.0.1"       # Docker'da 0.0.0.0, port yalnızca 127.0.0.1'e açılır (K-38)
port = 8000
max_upload_mb = 10       # K-37
max_queued_jobs = 10     # K-103; config_hash'e girmez
max_report_mb = 512      # K-138; config_hash'e girmez

[database]
url = "sqlite:///./data/prooftrail.db"   # kilit: ./data/prooftrail.lock, geçici klasör: ./data/tmp/ (K-53, K-62)

[analysis]
window_seconds = 300
failed_login_threshold = 3
correlation_window_seconds = 300   # korelasyon sınırı (K-29, K-58, K-84); window_seconds'tan bağımsız
file_change_window_seconds = 60     # MassFileChange (K-124)
file_change_threshold = 20
escalation_window_seconds = 300     # SourceEscalation (K-125)
escalation_min_sources = 3          # 3 veya 4
web_error_window_seconds = 60       # WebErrorBurst (K-128)
web_error_threshold = 30
service_accounts = ["daemon", "bin", …, "www-data", …, "ftp"]   # ServiceAccountPrivilege (K-130), 35 ad
enabled = [
  "prooftrail.plugins.failed_login_burst:FailedLoginBurst",
  "prooftrail.plugins.critical_severity:CriticalSeverity",
  "prooftrail.plugins.failed_then_success:FailedThenSuccessfulLogin",
  "prooftrail.plugins.mass_file_change:MassFileChange",
  "prooftrail.plugins.source_escalation:SourceEscalation",
  "prooftrail.plugins.web_error_burst:WebErrorBurst",
  "prooftrail.plugins.scan_alert:ScanAlert",
  "prooftrail.plugins.service_account_privilege:ServiceAccountPrivilege",
]
```

Plugin Manager listeyi önce sıralar (sonuç eklenti sırasına bağlı olmamalı, T-13), her yolu
`importlib` ile yükler, `AnalysisPlugin` arayüzüne uyumu doğrular ve aynı adlı iki eklentiyi
reddeder. `config.toml` yerel ve güvenilir bir dosya kabul edilir. Analiz sonucunu etkileyen
alanlar (`[analysis]`, `[plugins]`) kanonik JSON'a çevrilip `config_hash` olarak saklanır (K-44).

## 11. Güvenlik özeti

Ayrıntı 4. oturumda `SECURITY.md`'ye yazılacak.

- Yalnızca yerel ve sentetik veri. Uygulama dışarıya istek göndermez; konteynerin dış ağ erişimi ayrıca engellenmez (K-120).
- API varsayılan olarak 127.0.0.1'de (K-17, K-38). Kimlik doğrulama yok; bu bilinçli bir
  sınırdır ve yerel kullanıma dayanır.
- Dosya yolu değil dosyanın kendisi alınır; boyut sınırı akış sırasında uygulanır; geçici
  kopya her durumda silinir, ani kapanmadan kalanlar açılışta yalnızca uygulamanın kendi
  geçici klasöründen temizlenir (K-16, K-37, K-53).
- Aşırı iç içe JSON, ayrıştırmadan önce 400 ile reddedilir (K-54).
- Açılış kilidi, ikinci bir kopyanın çalışan işleri kesmesini ve geçici dosyaları silmesini önler (K-62).
- Loglarda ve raporda ham satır içeriği yok (K-18, K-42). 500 yanıtında iç ayrıntı yok.
- Bütün SQL işlemleri parametreli (SQLAlchemy).
- Web arayüzü: sıkı CSP, yalnız kendi kökeni, satır içi script/stil yok, güvenilmez metin yalnız `textContent` ile (K-122).
- CSV raporda formül enjeksiyonu etkisizleştirilir (K-49).

## 12. Karar kaydı

Kaynak: T = tasarım v0.2, O = 1. oturumda proje sahibinin kararı (25.12.2026), R = mimari
revizyon ve ona bağlı netleştirmeler, proje sahibi onayladı (25.12.2026, v0.4), B = dondurmadan sonra
boşluk doldurma, proje sahibinin kararı (2. oturum, 25.12.2026; K-101 ve sonrası 3. oturum). Değişen
maddelerde eski metin italik notla korunur.

| No | Karar | Kaynak |
|---|---|---|
| K-01 | **4. oturumda değişti (K-123).** Olayın kimliği event_id + content_hash'tir; aynı kimlik ve içerik bir kez saklanır. *Önceki metin: "Her olay bir kez saklanır" (kimlik yalnızca event_id).* Her olay bir kez saklanır; her analiz kullandığı olaylara AnalysisJobEvent ile bağlanır. Aynı dosya yeniden yüklenince olay çoğalmaz, analiz yine tam sonuç üretir. **v0.4'te netleşti:** analiz olaylar kaydedildikten sonra başarısız olursa olaylar ve AnalysisJobEvent bağları korunur ve sonraki analizde yeniden kullanılır; aynı dosyanın yeniden yüklenmesi bilinçli olarak yeni bir iş oluşturur (§4, T-49). | T + R |
| K-02 | Aynı kimlik, aynı içerik: normalize içeriğin hash'i eşitse olay yeniden kullanılır. Aynı dosyadaki ikinci kopya tekrar sayılır. | T |
| K-03 | **4. oturumda değişti (K-123; proje sahibinin kararı, sorunu proje sahibi gerçek kullanımda buldu).** Aynı event_id, farklı içerik: *farklı dosyadaysa* çakışma değildir; iki olay da saklanır, yüklenen dosyadaki olay analize girer, kayıtlı olay ve eski analizler değişmez, durum uyarı olarak raporlanır. *Aynı dosyadaysa* çakışmadır: o kimliğin bütün satırları analize girmez ve raporlanır. Sayım: K-27. *Önceki metin: "Aynı kimlik, farklı içerik: çakışma. Kayıtlı olay değişmez, gelen satır analize girmez ve raporlanır. Çakışma aynı dosyadaysa o kimliğin bütün satırları çıkarılır." Bu kural aynı dosyanın sonucunu veritabanının geçmişine bağlıyordu.* | T |
| K-04 | Bozuk satır dosyayı düşürmez; satır no ve nedeniyle raporlanır. JSON sözdizimi bozuksa dosyanın tamamı reddedilir. | T |
| K-05 | Her analiz izlenebilir: dataset_hash, rule_set_version, risk_model_version, config_hash saklanır. Hesap: K-44. | T |
| K-06 | FailedLoginBurst: aynı aktör ve varlıkta, 300 sn içinde en az 3 login_failed; 300. saniye dahil. Pencere tanımı: K-28. | T |
| K-07 | CriticalSeverity: yalnızca severity = 4; saldırı iddiası değil, kritik olay gözlemi. | T |
| K-08 | **v0.3'te değişti.** FailedThenSuccessfulLogin: login_success'ten kesin olarak önce ve en fazla 300 sn uzakta bir başarısız deneme L olmalı ve [L−300 sn, L] aralığında en az 3 login_failed bulunmalı. Birden çok uygun L varsa en sonuncusu; aynı saniye sayılmaz; her zincir için ilk uygun başarılı giriş kanıt olur. *Önceki metin: "K-06'yı sağlayan denemelerin sonuncusundan sonra, en fazla 300 sn içinde…"* | O |
| K-09 | **v0.4'te değişti.** Aynı aktör ve varlıktaki bulgular yalnızca birleştiren bir ilişkiyle (shared_evidence, behavioral_sequence, repeated_critical_behavior; tanımlar K-29) aynı incident'a girer. Zaman yakınlığı tek başına birleştirmez (K-58). *Önceki metin: "Aynı aktör ve varlıktaki bulgular, ortak olayları varsa ya da aralarında en fazla 300 sn varsa tek incident altında toplanır."* | T + R |
| K-10 | **2. oturumda değişti (ölçümle bulunan gerçek sorun, K-63, K-83).** Birleştirme hiçbir şeyi silmez; bulgular ve kanıtlarının tamamı saklanır. Pencerelerin tamamı eklentide ve doğrulamada kullanılır; saklanan listede ise zamanca ilk 100 pencere ve en yoğun pencere bulunur, ayrıca `window_count` ve `windows_truncated` (K-83). *Önceki metin: "Birleştirme hiçbir şeyi silmez; bulgular, kanıtları ve her pencere ayrı ayrı saklanır."* | T + B |
| K-11 | Tek başına kalan bulgu da bir incident'tır. | T |
| K-12 | Puan incident başına hesaplanır; bulgular bağlı oldukları incident'ın puanını taşır. Bulgunun kendi puanı: K-31. | T |
| K-13 | Kanıtlar her puan bileşeni için ayrı tutulur (contributing / context). S için: K-30. **v0.4'te netleşti:** aynı bileşende bir olay hem contributing hem context olamaz; aynı olay farklı bileşenlerde olabilir; bütün kanıtlar o analizin olayları olmalı ve incident'ın bulgularından gelmeli; Q kanıtı incident'taki bütün SEQUENCE bulgularının birleşimidir; ihlal → failed + INTERNAL_ERROR, sonuç yazılmaz (T-50…T-53). | T + R |
| K-14 | Her incident OBSERVED / INFERRED / UNKNOWN ile açıklanır; "olmasaydı" puanları verilir; UNKNOWN missing_context'ten üretilir. | T |
| K-15 | Durumlar: queued, running, completed, failed. Açılışta running kalmış iş failed + INTERRUPTED olur. **1. oturumda netleştirildi:** queued kalmış iş de failed + INTERRUPTED olur. | T + O |
| K-16 | Dosya yolu değil dosyanın kendisi alınır; boyut sınırı uygulanır; geçici kopya işlem sonunda silinir. | T |
| K-17 | API varsayılan olarak yalnızca 127.0.0.1'den erişilebilir; Docker'da port da yalnızca bu adrese açılır. Uygulama: K-38. | T |
| K-18 | Loglarda job_id ve hata sınıfı bulunur; gizli anahtar ve ham satır içeriği bulunmaz. | T |
| K-19 | Mimari stil: modüler monolit. | O |
| K-20 | **2. oturumda değişti (25.12.2026).** Python 3.14; yerel ortam, Docker ve CI aynı sürümü kullanır. pyproject.toml + pip. Çalışma bağımlılıkları: fastapi, uvicorn, sqlalchemy (2.x), python-multipart. Geliştirme: pytest, httpx2, ruff, mypy. Doğrudan bağımlılıklar `pyproject.toml`'da `==` ile, dolaylı bağımlılıklar `constraints.txt`'te sabitlenir. Migration aracı yok. *Önceki metin: "Python 3.12; … Geliştirme: pytest, httpx, ruff, mypy. Sürümler 2. oturumda sabitlenir. …" Neden: (1) geliştirme makinesinde 3.12 yok, 3.14.7 var; onaylı paketlerin hepsi 3.14'te kuruldu ve çalıştı; proje sahibi 3.14'ü seçti. (2) Starlette 1.11.2'nin test istemcisi httpx ile kullanımdan kaldırma uyarısı veriyor ve httpx2'ye geçmiş; proje sahibi httpx yerine httpx2'yi seçti. httpx2'nin getirdiği httpcore2 ve truststore yalnızca geliştirme ortamına girer.* | O |
| K-21 | **v0.4'te değişti.** Arka plan: süreç içi tek işçi (ThreadPoolExecutor, max_workers = 1) + veritabanındaki iş durumu. Uygulama tek süreç olarak çalışır (`uvicorn --workers 1`); ikinci bir kopyanın açılması açılış kilidiyle engellenir (K-62). Seçenek karşılaştırması §9'da. *Önceki metin: "…ikinci bir kopya açılışta K-15 ve K-53 yüzünden ilkinin işlerini INTERRUPTED yapıp geçici dosyalarını silebilir."* | O + R |
| K-22 | Saat farkı belirtilmiş zaman damgası UTC'ye çevrilir; farkı olmayan ya da yalnızca tarih olan değer geçersizdir; en fazla 6 basamaklı kesirli saniye kabul edilir, fazlası geçersizdir (K-50); çevrilen satır sayısı raporlanır. | O |
| K-23 | JSON'da severity yalnızca gerçek tam sayı (bool hariç); CSV'de kırpıldıktan sonra yalnızca rakam. Metin alanları kırpılır, harf büyüklüğü korunur. **2. oturumda netleşti (boşluk doldurma, K-63):** CSV'de kırpıldıktan sonra tam olarak tek ASCII rakam, 0-4 (K-73). | O |
| K-24 | Yedi alan zorunlu ve boş olamaz. CSV başlığında zorunlu sütun eksikse dosya reddedilir. Fazla alanlar yok sayılır, hash'e girmez, uyarı olarak sayılır. Sütun sırası serbest. | O |
| K-25 | Satır no: CSV'de fiziksel satır (başlık = 1), JSON'da 1'den başlayan kayıt sırası. Biçim uzantıdan; UTF-8 (BOM tolere); CSV ayırıcısı virgül. | O |
| K-26 | 0 bayt, bozuk JSON ya da eksik başlık → POST'ta 400, iş oluşmaz. Sıfır veri satırı → completed, sayaçlar 0, "veri yok" uyarısı. | O |
| K-27 | **4. oturumda değişti (K-123).** Dosya içi çakışmada o kimliğin bütün geçerli satırları conflict_rows'a girer. Geçersiz satırlar çakışma kontrolüne girmez. Kayıtlı bir olayla aynı kimliği taşıyan ama içeriği farklı satır çakışma değildir: yeni olaydır (new_events), kopyaları tekrar sayılır (duplicate_rows). *Önceki metin: "Kayıtlı olayla çakışan satırın dosya içindeki kopyaları da conflict sayılır."* | O |
| K-28 | Pencere: her login_failed için [t, t+300]; ≥ eşik ve önceki bir pencerenin alt kümesi değilse saklanır (hesap ve saklama biçimi: K-52). Ortak olayla zincirlenen pencereler tek bulgu olur. Aynı saniyedeki olaylar event_id ile sıralanır. | O |
| K-29 | **v0.4'te değişti.** Birleştiren ilişkiler (yalnızca aynı actor + asset_id; 300. saniye dahil): shared_evidence = ortak olay, bulgulardan en az birinde contributing (context–context birleştirmez); behavioral_sequence = SEQUENCE bulgusunun login_success'inden kesin olarak sonra, ≤ 300 sn içinde kritik kanıt; kritik kanıt en yakın önceki SEQUENCE bulgusuna bağlanır; repeated_critical_behavior = aynı event_type'ta ardışık iki kritik kanıt arası ≤ 300 sn, toplam süre sınırı yok. Kritik kanıt = bulgunun severity 4 olan contributing olayı (sinyal türü önemsiz, context sayılmaz). Bağlar geçişlidir (union-find). Eklenti adlarına bakılmaz. *Önceki metin: "Korelasyon ölçümü: bulguların kanıt aralıkları çakışıyorsa ya da arada ≤ 300 sn varsa bağlanır; bağlar geçişlidir (union-find); yalnızca aynı actor + asset_id."* **2. oturumda netleşti (K-84):** süre sınırı `[analysis].correlation_window_seconds` ayarıdır (varsayılan 300); `window_seconds`'tan bağımsızdır ve `config_hash`'e girer. | O + R |
| K-30 | S için contributing olaylar, incident'taki en yüksek severity'ye sahip kanıt olaylarıdır. **v0.4'te netleşti:** S, F ve Q kanıtları K-13'teki doğrulamadan geçer; her bileşen için ayrı test vardır. | O + R |
| K-31 | Her bulgu, incident puanına ek olarak kendi puanını (standalone_score) taşır: aynı formül, yalnızca kendi sinyali ve kendi olayları (contributing + context) ile. | O |
| K-32 | Finding standart bir signal alanı taşır: none / frequency (n) / sequence. Risk Engine eklenti adlarını bilmez; sinyali olmayan bulgu yalnızca S'ye katkı verir. | O |
| K-33 | Puan Decimal ile hesaplanır, ROUND_HALF_UP ile iki ondalığa yuvarlanır. | O |
| K-34 | Risk seviyeleri: < 40 düşük, 40–69,99 orta, ≥ 70 yüksek. **2. oturumda netleşti (boşluk doldurma, K-63):** kodda ve API'de `low` / `medium` / `high`, rapor metninde düşük / orta / yüksek. | O |
| K-35 | Analiz yalnızca yüklenen dosyanın olaylarını (new + reused) kullanır; dosyalar arası korelasyon yok. | O |
| K-36 | Eklenti hatasında iş failed, hata kodu PLUGIN_ERROR, eklenti adı ve sürümü kaydedilir; kısmi sonuç yayımlanmaz. **v0.4'te netleşti:** başarısız işte Finding, FindingEvidence, Incident, FindingRelation ve RiskBreakdown yazılmaz; olaylar ve AnalysisJobEvent bağları korunur (K-01, T-49). | O + R |
| K-37 | Dosya boyutu sınırı 10 MB, ayardan değiştirilebilir; aşılırsa 413 FILE_TOO_LARGE. | O |
| K-38 | Yerelde bind 127.0.0.1. Docker imajında uygulama 0.0.0.0'a bağlanır, port yalnızca `-p 127.0.0.1:8000:8000` ile açılır. | O |
| K-39 | Eklentiler config.toml'da noktalı yol ile listelenir; Plugin Manager importlib ile yükler ve arayüze uyumu doğrular (tomllib, yeni bağımlılık yok). | O |
| K-40 | API hataları sabit JSON gövdesiyle döner: `{"error": {"code", "message", "job_id"}}`; kodlar §8–9'da. FastAPI'nin 422 yanıtı da bu gövdeye çevrilir (HTTP 422, VALIDATION_ERROR). Bitmemiş iş 409 + JOB_NOT_FINISHED, başarısız iş 409 + JOB_FAILED. Rapor biçimi `?format=json\|csv`. | O |
| K-41 | **3. oturumda değişti (K-116, proje sahibinin kararı).** CSV rapor beş ayrı tablodur: summary, findings, evidence, relations, issues; API'de `?format=csv&table=…`, varsayılan `findings`. *Önceki metin (v0.4): "CSV rapor tek dosyadır, `record_type` sütunu taşır: summary / incident / finding / relation / invalid_row / conflict." Daha önceki: "…summary / finding / invalid_row / conflict."* | O + R + B |
| K-42 | Raporda ham satır içeriği yok; satır no, event_id (okunabiliyorsa), alan ve neden kodu var. **4. oturumda genişledi (K-123):** analiz dışında kalan çakışan satırların ve severity'si 4 okunabilen geçersiz satırların normalize severity, actor ve asset_id değerleri (okunabiliyorsa) de saklanır ve raporlanır; dışarıda kalan kritik satır böylece görünür. | O |
| K-43 | Kod, tanımlayıcılar, API alanları ve loglar İngilizce; belgeler ve rapor metinleri Türkçe. | O |
| K-44 | content_hash = SHA-256(7 normalize alanın (K-50) sıralı anahtarlı kanonik JSON'u); dataset_hash = SHA-256(event_id'ye göre sıralı "event_id:content_hash" listesi); config_hash = SHA-256(analizi etkileyen config bölümlerinin kanonik JSON'u). | O |
| K-45 | Ek uçlar: GET /api/v1/health ve GET /api/v1/analyses (geçmiş listesi). | O |
| K-46 | Ortak organizatör paketi beklenmiyor. Temel kabul verisi rehberdeki 7 satır. Kuralları sınayan sentetik örnekler tests/ altında; beklenen sonuçları analiz kodundan önce commit'lenir. 3. oturumdan sonra bir dış veri seti, ayrı bir dönüştürücüyle 7 alanlı sözleşmeye çevrilerek denenir. Dış veri repoya girmez. | O |
| K-47 | SQLite WAL modu, busy_timeout ve `PRAGMA foreign_keys=ON` (her bağlantıda) ile çalışır; her thread kendi Session'ını açar. Analiz sürerken API'nin yazabildiği test edilir (T-30). | O |
| K-48 | Bulguların standalone_score'ları toplanmaz; raporda bunu belirten bir cümle bulunur. | O |
| K-49 | CSV raporda `=`, `+`, `-`, `@`, `\t`, `\r` ile başlayan metin hücrelerinin başına `'` eklenir (formül enjeksiyonuna karşı); testi T-31. | O |
| K-50 | Normalizasyon saklama, korelasyon ve hash için ortaktır: metinler kırpılır ve Unicode NFC'ye çevrilir; zaman UTC'de, tek biçimde (`YYYY-MM-DDTHH:MM:SS.ffffffZ`) yazılır; 6'dan fazla kesir basamağı geçersizdir. | O |
| K-51 | Data Collector veritabanını bilmez. Core, dosyadaki event_id'ler için kayıtlı content_hash'leri persistence'tan okur ve sınıflandırıcıya sözlük olarak parametre verir. **4. oturumda değişti (K-123):** sözlük event_id → kayıtlı hash kümesidir (bir kimliğin birden çok sürümü olabilir). | O |
| K-52 | Pencere olay listesi saklamaz: ilk/son event_id, ilk/son zaman ve sayı. Pencereler iki işaretçiyle O(n) hesaplanır; alt küme kontrolü, son olay işaretçisinin önceki saklanan pencereye göre ilerleyip ilerlemediğine bakar. **2. oturumda netleşti (K-83):** pencere sayısı olay sayısı kadar büyüyebildiği için saklanan ve raporlanan pencere listesi kısaltılır. | O + B |
| K-53 | **v0.4'te değişti.** Uygulama kendi geçici klasörünü kullanır: veritabanı klasörünün altındaki `tmp/`; ayrı bir ayar yoktur, böylece açılış kilidi (K-62) bu klasörü de korur. Açılışta, kilit alındıktan sonra, yalnızca oradaki artık yükleme dosyaları silinir. T-15 bunu da sınar. *Önceki metin: "Uygulama kendi geçici klasörünü kullanır (`[storage] temp_dir`); açılışta yalnızca oradaki artık yükleme dosyaları silinir."* | O + R |
| K-54 | POST'taki ön kontrol threadpool'da çalışır, event loop'u bloklamaz. JSON iç içelik derinliği ayrıştırmadan önce taranır; 32'yi aşarsa 400 INVALID_FILE. 3-32 arasında K-24 geçerlidir: iç içe değer zorunlu alandaysa satır geçersiz, fazladan anahtardaysa yok sayılır, uyarı sayılır, satır geçerli kalır. | O |
| K-55 | Rapordaki ve API'deki incident ve bulgu numaraları her analizde 1'den başlar; genel veritabanı kimliği gösterilmez. Aynı dosyanın iki raporu job_id, zamanlar ve new_events/reused_events dışında aynıdır. **4. oturumda genişledi (K-123):** `variant_events` ve `id_reuses` da veritabanının geçmişini anlatır ve bu istisnaya girer; bulgular, puanlar, dataset_hash ve config_hash yalnızca dosyaya ve ayarlara bağlıdır. | O |
| K-56 | Modül bağımlılık kuralları (§3.3), import'ları `ast` ile tarayan bir pytest testiyle denetlenir (T-36). | O |
| K-57 | Süre testi: 10 MB'lık yoğun veriyle (test sırasında üretilir, depoya girmez) içe aktarım dahil analiz CI'da ≤ 30 sn; `slow` pytest işaretiyle ayrı da çalıştırılabilir; gerçek süre TEST_REPORT'a yazılır (T-34). **2. oturumda netleşti (proje sahibi kararı):** 30 sn sınırı yoğun `login_failed` verisi (ölçüm betiğinde a) içindir. Her satırın kritik olduğu veri (b) en kötü durum olarak ölçülüp raporlanır; ona sınır konmaz. **3. oturumda netleşti (proje sahibi kararı):** (a) verisi 3 kez ölçülür; ortanca ≤ 30 sn olmalıdır. En düşük, ortanca ve en yüksek süre TEST_REPORT'a yazılır. 2. oturumdaki tek ölçümler (veritabanı dahil 32,88 sn ve 18,96 sn, AI_USAGE_LOG Kayıt 015) kayıtta kalır. (b)'nin süresi (70,37 sn) ve belleği (1.033 MiB) bilinen sınırlamadır; 4. oturumun iyileştirme adayıdır. | O |
| K-58 | temporal_proximity birleştirmez: aynı actor + asset_id'de zamanca ardışık iki incident arasındaki `max(0, B.first_ts − A.last_ts)` ≤ 300 sn ise yalnızca bu ardışık çift için kaydedilir (A'nın en son kanıtlı bulgusu – B'nin en erken kanıtlı bulgusu, merges = false, süre farkı). Puan etkilenmez; raporda "yakın zamanda oldu, ilişkisi kanıtlanmadı" yazılır. | R |
| K-59 | Rapor yalnızca doğrudan ilişkileri gerekçesiyle gösterir, dolaylı bağlı bulgular için doğrudan ilişki iddia etmez. İlişki nedensellik iddiası değildir; bu raporda yazılır. Her incident için başlangıç, bitiş, süre ve olay sayısı gösterilir. **2. oturumda netleşti (boşluk doldurma, K-63):** incident'ın başlangıç ve bitiş zamanına context olayları da dahildir; temporal_proximity aralığı bu zamanlarla hesaplanır (T-45'te 0 sn). | R |
| K-60 | FindingRelation tablosu: iki bulgu, ilişki türü, birleştirip birleştirmediği, ortak olaylar (shared_evidence) ya da süre farkı. Başarısız işte yazılmaz. | R |
| K-61 | Reddedildi: tekrarlayan kritik olaylarda toplam süreyi 300 sn ile sınırlamak. Süren tek bir davranışı yapay olarak böler (20 dakika boyunca dakikada bir gelen olay 4 incident olurdu). | R |
| K-62 | Açılış kilidi: veritabanı klasöründeki `prooftrail.lock` dosyasında `fcntl.flock`; dosyanın varlığına bakılmaz; kilit, kurtarma ve geçici dosya temizliğinden önce alınır; alınamazsa uygulama veritabanına ve geçici dosyalara dokunmadan anlaşılır bir mesajla çıkar. Kilit düzgün kapanışta bırakılır, ani kapanmada işletim sistemi bırakır; kilit dosyası silinmez. Windows'ta yalnızca Docker desteklenir (README). T-47, T-48. | R |
| K-63 | Tasarım v0.4 ile dondurulmuştur. Yeni fikirler ROADMAP.md §6'ya yazılır; tasarım yalnızca gerçek bir hata bulunursa değiştirilir. **Dondurmadan sonraki değişiklikler:** K-20 (Python 3.12 → 3.14, ortamda 3.12 yok; geliştirme bağımlılığı httpx → httpx2, Starlette'in kullanımdan kaldırma uyarısı; 2. oturum, proje sahibinin kararı). K-10 ve K-52 (pencere listesi, ölçümle bulunan gerçek sorun, K-83). K-23, K-34 ve K-59'a netleştirme, K-64…K-82 ve K-84…K-100: dondurmadan sonra boşluk doldurma, tasarım değişikliği değil (2. oturum, proje sahibinin kararı). K-57 ve T-34: ölçüm yöntemi netleşti (3 ölçümün ortancası; 3. oturum, proje sahibinin kararı). K-101…K-107: 3. oturumda boşluk doldurma (proje sahibinin kararı). K-108 (§3.3'e istisna, T-36 ile bulunan sapma) ve K-109…K-113 (rapor): 3. oturum, proje sahibinin kararı. K-41 değişti, K-114…K-117 eklendi (beş tablolu CSV, önem cümlesi; 3. oturum, proje sahibinin kararı). K-118 (şema sürümü) ve K-106'nın 5. adımına not: 3. oturum, proje sahibinin kararı. K-119 (API ayrıntıları, ek hata kodları; K-40'ı tamamlar): 3. oturum, proje sahibinin kararı. K-120 (Docker): 3. oturum, proje sahibinin kararı. K-121 (web arayüzünün okuma uçları) ve K-122 (web arayüzünün sunumu): 4. oturum, proje sahibinin kararı. | R |
| K-64 | Beklenen sonuçlarda (`tests/fixtures/`) belgede açıkça yazan değerler `doc`, kurallardan türetilenler `derived` diye işaretlenir. Türetilmiş değerler commit'ten önce proje sahibine onaylatılır; puanlar ayrı bir Decimal betiğiyle hesaplanır, betik depoya girmez. Belgenin belirlemediği girdi ayrıntıları için ortak kurallar: tarih 2026-01-01, zamanlar `Z`, aktör u1, varlık LAB-01; girişler `auth`, login_failed severity 2, login_success severity 1; kritik olay `file`, `file_changed`, severity 4. | B |
| K-65 | S ve F bileşenlerinde context her zaman boş kümedir. Context yalnızca Q'da bulunur (K-13'ü tamamlar). | B |
| K-66 | `converted_timestamp_count` = saat farkı sıfırdan farklı olan geçerli satırların sayısı. `Z` ve `+00:00` sayılmaz. Tekrar ve çakışma satırları dahildir, geçersiz satırlar dahil değildir (K-22'yi tamamlar). | B |
| K-67 | Fazla alan uyarısı: dosyadaki her farklı fazla alan adı için bir `EXTRA_FIELD` uyarısı (satır başına değil). CSV ve JSON'da aynı (K-24'ü tamamlar). | B |
| K-68 | Satır sorunu neden kodları: `MISSING_VALUE` (eksik veya boş), `INVALID_TIMESTAMP`, `INVALID_SEVERITY`, `INVALID_TYPE` (metin alanında yanlış tür), `MALFORMED_ROW` (hücre sayısı başlıkla uyuşmuyor), `ID_CONFLICT`. Satırdaki bütün hatalar şema sırasıyla (event_id, timestamp, source, asset_id, event_type, severity, actor) raporlanır; satır `invalid_rows`'ta bir kez sayılır. Hücre sayısı uyuşmayan satırda yalnızca `MALFORMED_ROW` raporlanır, alan hataları aranmaz. `ID_CONFLICT` kaydında `field` boştur (null). JSON karşılığı ve event_id kuralı: K-71, K-74. (K-04, K-42'yi tamamlar.) | B |
| K-69 | Veri satırı olmayan geçerli dosya `NO_EVENTS` uyarısını alır; testler yalnızca kodu bekler, metni beklemez (K-26'yı tamamlar). | B |
| K-70 | CSV okuma: başlık adları kırpılır, harf büyüklüğü korunur. Zorunlu bir sütun iki kez geçerse dosya POST'ta 400 INVALID_FILE ile reddedilir (hangi değerin geçerli olduğu belirsizdir). Fazla bir sütun iki kez geçerse yok sayılır, o ad için bir `EXTRA_FIELD` verilir. `csv` modülünün alan sınırı 2^31−1'e yükseltilir (süreç geneli bir ayardır; bellek K-37 ile sınırlıdır); sözleşmede uzunluk sınırı yoktur, uzun hücre geçerlidir. Satır numarası satırın **başladığı** fiziksel satırdır; tırnak içindeki satır sonu değerde korunur ve sonraki satırların numaralarını kaydırmaz. Tamamen boş satır veri satırı değildir. | B |
| K-71 | JSON okuma: dizi öğesi nesne değilse ya da zorunlu bir anahtar aynı kayıtta iki kez geçiyorsa satır `MALFORMED_ROW` olur (K-68'deki tanım JSON'u da kapsar). Fazla bir anahtar iki kez geçerse yok sayılır, bir `EXTRA_FIELD` verilir. 4300 basamaktan uzun tam sayı dosyayı düşürmez: severity'de `INVALID_SEVERITY`, metin alanında `INVALID_TYPE`, fazla alanda yok sayılır. `NaN`, `Infinity` ve `1e999` severity'de `INVALID_SEVERITY`. Zorunlu bir metin alanında eşlenmemiş vekil karakter (U+D800–U+DFFF, örn. `\ud800`) `INVALID_TYPE`'tır; fazla alanda yok sayılır. CSV'de geçersiz UTF-8 baytları dosyayı 400 INVALID_FILE yapar (§9). | B |
| K-72 | Zaman damgası biçimi: `YYYY-MM-DDTHH:MM:SS`, isteğe bağlı 1-6 basamaklı kesir, sonda `Z` ya da `±HH:MM`; yalnızca ASCII rakam. Boşluk ayraç, küçük `t`/`z`, iki noktasız fark (`+0300`) ve saniyesiz yazım geçersizdir. Saat farkı en fazla 23:59'dur (`+99:99` geçersiz). `24:00:00`, `:60` saniye, olmayan tarih ve UTC'ye çevrilince datetime aralığını aşan değer (örn. `0001-01-01T00:00:00+03:00`) `INVALID_TIMESTAMP`'tir. `-00:00` sıfır farktır, çevrilmiş sayılmaz (K-66). | B |
| K-73 | CSV severity kırpıldıktan sonra tam olarak tek ASCII rakam, 0-4 olmalıdır; `"02"`, `"²"`, `"٢"` geçersizdir. JSON'da yalnızca gerçek tam sayı (K-23). Boş ya da yalnızca boşluk `MISSING_VALUE`'dur. Uzun basamaklarda `int()` hatası oluşamaz. | B |
| K-74 | `RowIssue.event_id` yalnızca event_id geçerli bir metin olarak okunabildiyse yazılır; geçerli Unicode değilse, boşsa, yanlış türdeyse ya da satır `MALFORMED_ROW` ise null'dır. Sorunlu karakter rapora veya loga taşınmaz. | B |
| K-75 | `EXTRA_FIELD` uyarısındaki alan adı UTF-8'e çevrilebilir hale getirilir (`backslashreplace` kaçışı, örn. `\ud800`) ve en fazla 100 karakter gösterilir. Sayım tam ad üzerinden yapılır: ilk 100 karakteri aynı iki farklı ad iki uyarıdır. | B |
| K-76 | Hash biçimleri (K-44'ü tamamlar): content_hash = SHA-256(`json.dumps(7 alan, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` UTF-8; severity tam sayı, zaman K-50 metni). dataset_hash = SHA-256(analizin olayları (yeni + yeniden kullanılan) için event_id'ye göre sıralı `"event_id:content_hash"` satırlarının `"\n"` ile birleşimi, UTF-8). | B |
| K-77 | Ön kontrol (`precheck`) ingest modülündedir: dosyanın tamamını okur ve dosya düzeyindeki her sorunda `FileRejectedError` atar; core onu 3. oturumda threadpool'da çağırır (K-54). Seviye sınırları ve T-29 risk adımında yazılır; `RiskLevel` enum'u domain'dedir. | B |
| K-78 | `PluginConfig` = `[analysis]` bölümü (`window_seconds`, `failed_login_threshold`); bütün eklentiler aynısını alır. Yerleşik eklentilerin `name`'i sınıf adıdır, sürümü `1.0.0`'dır. `description` ve `missing_context` Türkçe metinlerdir; rapor oturumunda değişebilir, testler metne bakmaz. **4. oturum, 3. parçada netleşti (proje sahibinin kararı):** `[analysis]`'e dört anahtar eklenir: `file_change_window_seconds` (≥ 1), `file_change_threshold` (≥ 2), `escalation_window_seconds` (≥ 1) ve `escalation_min_sources` (3 veya 4). Hepsi zorunludur ve `config_hash`'e girer. Bunun için `config.py` değişir (`AnalysisSettings`, `_SCHEMA`, sınır denetimi, `config_hash`). Ayarlar sayfasında görünsünler diye `core/browse.py`'deki `settings()` de değişir. Yani eşik isteyen bir eklenti bugün `config.py`'ye dokunmadan eklenemez. "Çekirdeğe dokunmadan eklenir" iddiasının kanıtı T-28'dir: kendi eşiği olmayan bir eklenti yalnızca yapılandırmayla yüklenir. Bu değişiklik analiz motoruna, korelasyona, riske, rapora ve mevcut üç eklentiye dokunmaz; eklentilere özel genel bir ayar tablosu seçenek olarak sunuldu, seçilmedi. | B |
| K-79 | config.toml doğrulaması: bütün bölüm ve anahtarlar zorunludur, varsayılan yoktur, bilinmeyen bölüm/anahtar reddedilir. Tam sayı alanlarında `true` ve `3.0` geçersizdir. `failed_login_threshold` ≥ 2, `window_seconds` ≥ 1, `port` 1-65535, `max_upload_mb` ≥ 1, `host` boş olmayan metin. `database.url` `sqlite:///` ile başlayan bir **dosya** yolu olmalıdır: `sqlite:///:memory:`, boş yol, klasör yolu, `?` sorgusu ve `file:` reddedilir (kilit ve geçici klasör veritabanı klasörüne bağlıdır, K-53, K-62). Eklenti listesi boş olamaz; her yol `modül.yolu:SınıfAdı` biçimindedir ve iki kez yazılamaz. Yüklenemeyen modül/sınıf, arayüze uymayan sınıf ve aynı adlı iki eklenti de açılışta anlaşılır bir hatayla reddedilir. | B |
| K-80 | `config_hash`'e eklenti listesi sıralanarak girer (sıra sonucu etkilemez, T-13). `rule_set_version` (K-05) = yüklü eklentilerin ada göre sıralı `"ad@sürüm"` listesi, virgülle. | B |
| K-81 | Geçersiz bulgu (→ PLUGIN_ERROR): dönüş `list[Finding]` değil; `plugin_name`/`plugin_version` eklentininkinden farklı; actor/asset boş; contributing boş; kanıt alanları metin demeti değil; bir kimlik iki kez ya da hem contributing hem context'te (K-13); kanıt olayı analizde yok ya da bulgunun aktör/varlığıyla uyuşmuyor; FREQUENCY'de pencere yok ya da `n` en büyük pencere sayısına eşit değil; NONE/SEQUENCE'ta `n` dolu; pencerenin ilk/son olayı kanıtta yok, zamanı o olayınkiyle uyuşmuyor, sırası ters ya da sayısı < 1. Eklentiler yol sırasıyla yüklenir, ad sırasıyla çalışır. Bulgular (actor, asset_id, ilk contributing zamanı, plugin_name, ilk contributing event_id, kanıtlar) sırasına dizilir. | B |
| K-82 | `PluginError` yalnızca eklenti adı, sürümü ve istisna sınıfının adını taşır. İstisnanın mesajı olay verisi içerebileceği için saklanmaz, loga ve hata ayrıntısına yazılmaz, istisna zincirine de konmaz (K-18). Yalnızca `Exception` yakalanır; `KeyboardInterrupt` ve `SystemExit` yutulmaz. | B |
| K-83 | **Pencere listesinin saklanması (ölçümle bulunan gerçek sorun, K-63).** Eklenti ve bulgu doğrulaması bütün pencerelerle çalışır. Saklanan ve raporlanan listede zamanca ilk 100 pencere ve en yoğun pencere (ilk 100'ün içinde değilse; eşitlikte en erken) bulunur; ayrıca toplam `window_count` ve `windows_truncated` (bool). Rapor kısaltmayı açıkça söyler. Kanıtların (contributing ve context) tamamı saklanır. K-77 (ön kontrolün dosyayı tam okuması) değişmez. Gerekçe: 10 MB yoğun veride (tek aktör, saniyede bir login_failed) tek bulgu 174.461 pencere üretti; pencere listesinin JSON'u 24,96 MiB, girdinin 2,5 katı (Kayıt 009). Uygulaması veritabanı adımında. | B |
| K-84 | İki bulgu arasında aynı türden en fazla bir ilişki yazılır; birden fazla gerekçe varsa süre farkı en küçüğüdür. `shared_event_ids` yalnızca en az bir bulguda contributing olan ortak olaylardır, (zaman, event_id) sırasında; yalnızca context–context ortak olay listeye girmez. `gap_seconds` ve incident süresi mikrosaniyeye kadar kesin Decimal saniyedir (JSON gösterimi rapor oturumunda). Korelasyonun süre sınırı `[analysis].correlation_window_seconds`'tır (varsayılan 300, > 0, `config_hash`'e girer, `window_seconds`'tan bağımsız); proje sahibinin kararıyla eklendi. *İlk metin: "Korelasyonun 300 sn sınırı kodda sabittir (K-29, K-58); `[analysis].window_seconds`'a bağlı değildir."* | B |
| K-85 | behavioral_sequence: SEQUENCE bulgusunun başlangıcı en son contributing olayıdır (zaman, event_id); eklenti adına ve event_type'a bakılmaz. Aynı saniyedeki iki başlangıçtan event_id'si büyük olan "en yakın önceki"dir; başlangıç olayı aynıysa bulgu sıralamasında önce gelen seçilir. En yakın önceki başlangıç 300 sn'den uzaksa ilişki yoktur, daha geriye bakılmaz. | B |
| K-86 | repeated_critical_behavior: ardışık iki farklı olay e1, e2 için e1'i kritik kanıt olarak taşıyan her bulgu, e2'yi taşıyan her bulguya bağlanır (aynı bulgu hariç). shared_evidence ile zaten bağlı bir çifte repeated ayrıca yazılmaz (olay düzeyindeki kural çift düzeyine genişletildi); behavioral_sequence anlamı farklı olduğu için yine yazılır. | B |
| K-87 | Union-find özyinelemesizdir: döngüyle yol yarılama ve boyuta göre birleştirme. Özyineleme sınırının çok üstünde derinlikte bir zincirle ve 60.000 bulguluk bir zincirle test edilir. | B |
| K-88 | temporal_proximity: A'dan kanıtı (context dahil) en geç olan bulgu, B'den kanıtı en erken olan bulgu alınır; eşitlikte numarası küçük bulgu. İlişkinin `a` ucu her zaman numarası küçük bulgudur (bütün ilişki türlerinde). | B |
| K-89 | Numaralardaki "ilk kanıt" contributing ve context olaylarının en erkenidir (K-59 ile aynı). Kalan eşitlikler: bulguda (actor, asset, ilk kanıt zamanı, plugin_name, ilk kanıt event_id, contributing, context, sürüm, sinyal, açıklama) tam sırası; incident'ta bulgularının en küçük sıra değeri. İlişki türlerinin sırası: shared_evidence, behavioral_sequence, repeated_critical_behavior, temporal_proximity. | B |
| K-90 | Analysis Engine'in bulgu doğrulamasına eklendi (K-81): contributing (zaman, event_id) sırasında olmalı; pencerenin ilk ve son olayı contributing'de olmalı ve sayısı bu iki olay arasındaki (ikisi dahil) contributing sayısına eşit olmalı. Uymazsa PLUGIN_ERROR. Konumlar bir kez kurulan indeksle bulunur (karesel değil). Risk Engine'deki kontrol son güvence olarak kalır. | B |
| K-91 | Risk hesabı genel Decimal ayarından bağımsız, açık bir bağlamda (28 basamak, ara işlemler ROUND_HALF_EVEN) yapılır; yalnızca puan aynı bağlamla `ROUND_HALF_UP` ile iki ondalığa yuvarlanır. S, F, Q değerleri yuvarlanmaz, fazladan sıfır olmadan saklanır ("0.5", "1"; n = 4 için F = 0.6464466094067262377995778189). Korelasyondaki saniye farkları da genel bağlamdan bağımsızdır. | B |
| K-92 | F kanıtı: en yoğun pencere; eşitlikte en erken pencere (ilk zaman, ilk event_id), o da eşitse incident'ta numarası küçük bulgu. Contributing = bulgunun contributing listesinde pencerenin ilk olayından son olayına kadar olan dilim. Pencere ucu contributing'de yoksa ya da dilim uzunluğu pencere sayısına eşit değilse `RiskEvidenceError` (son güvence; asıl kontrol K-90). | B |
| K-93 | Q context = incident'taki SEQUENCE bulgularının context birleşiminden Q contributing olaylarının çıkarılmasıyla elde edilir. Yerleşik eklentilerle çakışma olmaz; kurallara uyan başka bir eklenti grubu işi çökertmesin diye. | B |
| K-94 | `risk_model_version = "1.0.0"`. Ağırlıklar (0.7 / 0.5 / 0.6) ve seviye sınırları (40, 70) `prooftrail.risk` içinde sabittir. Incident, FindingRelation, RelationType, ComponentEvidence, IncidentRisk ve RiskResult domain'dedir (risk, korelasyonu import edemez, §3.3). Kanıt ihlali `RiskEvidenceError`'dur; mesajında yalnızca bileşen ve kural bulunur, olay kimliği bulunmaz. İhlalin işi INTERNAL_ERROR yapması 3. oturumdadır (T-53). | B |
| K-95 | İş durumu geçişleri yalnızca queued → running, running → completed, running → failed ve queued → failed'dir. Güncelleme mevcut durumu koşul olarak kullanır (`UPDATE … WHERE status = <mevcut>`); başka geçiş ya da koşulu tutmayan güncelleme `InvalidTransitionError` verir ve kayıt değişmez. `completed`, işlem 2'nin içinde sonuçlarla birlikte yazılır; işlem 2 geri alınırsa iş `running` kalır ve `fail_job` (DATABASE_ERROR) ile kapatılır (3. oturumda işçi). | B |
| K-96 | Persistence yalnızca domain'i import edebildiği için (§3.3) işlem 1'in girdisi domain'deki `ImportRecord`'dur (dosya adı, biçim, boyut, sayaçlar, satır sorunları, uyarılar, çevrilen zaman sayısı, dataset_hash, yeni olaylar ve hash'leri, analizin olay kimlikleri). Ingest sonucundan core kurar (3. oturum). Arayüz tek bir `Database` sınıfıdır; her metot kendi Session'ını ve işlemini açar ve yalnızca domain nesnesi ya da düz değer döner; ORM nesneleri modül dışına çıkmaz (K-47). Veritabanı klasörünü persistence oluşturmaz (açılış sırası, K-62). | B |
| K-97 | Saklama biçimi: zamanlar K-50 metni (TEXT, iş zamanları dahil); puan, S/F/Q değerleri ve gap_seconds tam metin Decimal (SQLite NUMERIC float'a çevirir; F 28 basamaklı); JSON sütunları `ensure_ascii=False`. §7'ye eklenen alanlar: ImportBatch.`warnings`, FindingEvidence.`position`; AnalysisJob.`batch_id` boş olabilir. | B |
| K-98 | Kayıtlı hash'ler 500'lük parçalarla okunur (SQLite'ın en eski parametre sınırı 999). Yazma toplu (Core `insert`, executemany). `create_engine(hide_parameters=True)`: SQL parametreleri (olay verisi) hata mesajına ve loga girmez (K-18); bir veritabanı hatasıyla test edilir. Havuz `QueuePool`, `check_same_thread=False` (dosya veritabanı için SQLAlchemy 2.1.10 belgesindeki varsayılanlar, açıkça yazıldı); `connect` olayında belgedeki tarifle WAL, busy_timeout=5000, foreign_keys=ON. | B |
| K-99 | Incident ve Finding kimlikleri `RETURNING … sort_by_parameter_order=True` ile parametre sırasıyla alınır (SQLAlchemy 2.0.10+, SQLite 3.35+); FindingEvidence, FindingRelation ve RiskBreakdown bu kimliklerle yazılır. | B |
| K-100 | Kaydet/oku eşitliği: kısaltılmayan bulgular birebir aynı döner; kısaltılanlarda beklenen, K-83 kuralının uygulanmış halidir (zamanca ilk 100 pencere; en yoğun pencere ilk 100'ün dışındaysa sona eklenir, içindeyse iki kez yazılmaz; eşitlikte en erken). Incident'ın event_count'u, riskler, sayaçlar, satır sorunları, uyarılar ve dataset_hash da aynı döner. | B |
| K-101 | Düzgün kapanış (3. oturum): durma bayrağı açılır ve yeni iş alınmaz (K-102). Kuyrukta bekleyen işler işçiden geri çekilir, tek ifadeyle failed + INTERRUPTED yapılır, yükleme dosyaları silinir. Çalışan işe kapanış dokunmaz: iş hattı her adımdan önce bayrağa bakar ve bir sonraki adım sınırında kendi işini failed + INTERRUPTED ile kapatır; süren adım zorla kesilmez, işlem 2 başladıktan sonra bayrağa bakılmaz. İşçi bir işi başlatırken kaydın artık queued olmadığını (örneğin kapanışın INTERRUPTED yaptığını) görürse sessizce çıkar, yükleme dosyasını siler, durumu üzerine yazmaz. Kapanış işçinin bitmesini bekler; ortam süre dolunca süreci öldürürse işlem 2 geri alınır ve açılış kurtarması (K-15) devreye girer. Kilit (K-62) işçi durduktan sonra bırakılır. | B |
| K-102 | Kapanış başladıktan sonra `create_job` iş açmaz, yükleme dosyasını siler ve `SHUTTING_DOWN` hatası verir (API'de 503). İş kaydı açılıp işçiye verilemezse kayıt queued kalmaz: failed + INTERNAL_ERROR yazılır (yazılamazsa K-104), dosya silinir, hata çağırana iletilir. Kapanış bayrağı, kuyruk sayısı ve iş açma aynı kilit altında denetlenir; kapanışla yarışan bir kayıt işçiye verilmeden kalmaz. | B |
| K-103 | Kuyruk sınırı: `[server] max_queued_jobs` (zorunlu, ≥ 1; depodaki değer 10; analiz sonucunu etkilemediği için `config_hash`'e girmez). İşçinin henüz almadığı iş sayısı sınırdaysa iş açılmaz, dosya silinir, `QUEUE_FULL` (API'de 503). Sayı bellekte tutulur ve iş açılırken kilit altında denetlenir; çalışan iş sayılmaz. En kötü durumda geçici dosyalar yaklaşık `max_queued_jobs × max_upload_mb` (100 MB) yer tutar. API dosyayı akıtmadan önce `check_accepting` ile erken reddedebilir. | B |
| K-104 | Hata durumu yazılamazsa (örn. disk dolu): `fail_job` 0,5 sn sonra bir kez yeniden denenir. Yine yazılamazsa CRITICAL log (job_id, asıl hata kodu, yazma hatasının sınıfı) yazılır, iş bellekteki "yazılamayan hatalar" tablosuna girer, işçi sıradaki işe geçer. İşin durumu tek ortak fonksiyondan (`job_status`) okunur: `get_job`, `list_jobs` ve findings/report'un kullanacağı `require_completed` böyle bir işi failed + DATABASE_ERROR olarak, ayrıntıda asıl kodla gösterir. Bellek kaydı kalıcı değildir: yeniden açılışta kurtarma işi INTERRUPTED yapar. `fail_job` geçersiz geçiş verirse (kayıt başka yerde kapanmış) durum üzerine yazılmaz. | B |
| K-105 | Loglama (K-18'i tamamlar): standart `logging`, `prooftrail` kaydedicisi, çıktı stderr. Satır = olay adı + job_id + kod/sınıf alanları (`job_failed job_id=… error_code=… error_class=…`). Değerler yalnızca kod biçimli kısa metin olabilir, başkası `<redacted>` yazılır. İstisna mesajı, traceback, değişken değeri ve ham satır loglanmaz. INTERNAL_ERROR logunda ek olarak hatanın atıldığı en içteki çerçevenin dosyası (paket içindeyse `src`'ye göre yol), satır numarası ve fonksiyonu yazılır. `error_detail`: PLUGIN_ERROR'da `ad sürüm: Sınıf` (K-82); DATABASE_ERROR ve INTERNAL_ERROR'da yalnızca istisna sınıfı. | B |
| K-106 | Açılış sırası (K-62'yi tamamlar): (1) config.toml ve eklentiler yüklenir; hata varsa diskte hiçbir şeye dokunulmadan çıkılır; (2) veritabanı klasörü oluşturulur; (3) `prooftrail.lock` üzerinde `flock(LOCK_EX \| LOCK_NB)`; (4) `tmp/` denetlenir: sembolik bağ ya da klasör olmayan bir şeyse açılış veritabanı değişmeden durur; (5) `create_all` (önce şema sürümü denetlenir, K-118); (6) queued ve running işler failed + INTERRUPTED (K-15); (7) yalnızca `tmp/` içindeki `upload-*.tmp` dosyaları (ya da bağları; bağın hedefi değil) silinir, klasörler ve başka adlar kalır; (8) işçi başlar. Kilit tanıtıcısı Python dosya nesnesi değil ham dosya tanımlayıcısıdır (int); çöp toplayıcı kapatamaz, süreç boyunca açık kalır; çocuk süreçlere geçmez. Düzgün kapanışta işçi durduktan ve veritabanı kapandıktan sonra bırakılır. Çıkış kodları: 2 = ayar, eklenti, klasör ya da veritabanı açılamadı; 3 = kilit başka kopyada. Mesaj stderr'e yazılır. Kilit ve çökme testleri ayrı süreçlerle yapılır (T-15, T-47, T-48). | B |
| K-107 | İş hattı hata eşlemesi (§4): `start_job`, kayıtlı hash okuma, işlem 1 ve işlem 2'deki veritabanı hatası → DATABASE_ERROR; eklenti hatası → PLUGIN_ERROR; ön kontrolden geçmiş dosyanın okumada reddedilmesi, korelasyon hatası, risk kanıtı ihlali (`RiskEvidenceError`, T-53) ve beklenmeyen her `Exception` → INTERNAL_ERROR. Yalnızca `Exception` yakalanır. Core SQLAlchemy'yi import etmez; persistence'ın verdiği `DATABASE_ERRORS` demetini (`SQLAlchemyError`, `sqlite3.Error`) yakalar (§3.3). Persistence'a `list_jobs` (yeniden eskiye), `interrupt_queued` ve `interrupt_unfinished` eklendi (tek ifade, K-95 geçişleri). | B |
| K-108 | **§3.3'e istisna (3. oturum, T-36 ile bulunan sapma, proje sahibinin kararı).** `analysis`, eklentileri çalıştırdığı için yalnızca eklenti arayüzünü (`prooftrail.plugins.base`: `AnalysisPlugin`, `PluginConfig`) import edebilir; Plugin Manager'ı ve eklenti kodlarını import edemez. T-36'nın tablosunda bu tek modül çifti adıyla yazılıdır. | B |
| K-109 | Rapor girdisi: reporting yalnızca `domain`'i import eder (§3.3'teki `config` izni reporting için kaldırıldı). Core, iş, içe aktarım ve analiz kayıtlarından domain'deki `ReportInput`'u kurar (K-96'daki `ImportRecord` gibi): iş zamanları, sürümler ve hash'ler, dosya bilgisi, sayaçlar, satır sorunları, uyarılar, analizin olayları, korelasyon ve risk sonuçları, pencere sayıları ve kısaltma bilgisi, "olmasaydı" puanlarının seviyeleri (core `risk.level_for` ile; reporting hiçbir puan ya da seviye hesaplamaz). `JobService.report(job_id, format)` `require_completed` (K-104) kullanır. | B |
| K-110 | **Üç katmanlı rapor (proje sahibinin önerisi).** JSON üç bölüm taşır, üçü de aynı `ReportInput`'tan üretilir, yeniden hesap yapılmaz: (1) `executive_summary`: sayaçlar (geçersiz ve çakışan dahil), seviyeye göre incident sayısı, en yüksek puan ve seviye, en yüksek puanlı en fazla 5 incident'ın (puan azalan, sonra numara) bulgu açıklamaları (tekrarsız, en fazla 5), "Doğrulanmalı" (bütün incident'ların bilinmeyenleri, tekrarsız ve sıralı). S/F/Q ve teknik terim yoktur; incident yoksa "Tanımlı kurallara uyan bulgu yok." yazılır, "sorun yok" ya da "güvenli" denmez. (2) `technical_analysis`: incident başına başlık (aktör, varlık, puan), OBSERVED (zaman aralığı, olay türü özetleri, ilk ve son olay), INFERRED (bulgular ve tek başına puanları, Şiddet (S) / Sıklık (F) / Sıra (Q), seviyeli "olmasaydı" satırı, K-48 ve endeks cümlesi), ilişkiler ve K-59 cümlesi, yakınlık notları, UNKNOWN. Satır listeleri 20 ile sınırlıdır, fazlası "tam liste doğrulama bölümünde" notuyla söylenir. (3) `verification`: tam kanıt listeleri, kesin değerler, zamanlar, sürümler, hash'ler, pencereler, geçersiz ve çakışan satırlar, ilişkiler; büyük listeler yalnızca burada. Pencere notu yalnızca liste kısaltıldıysa görünür (K-83). | B |
| K-111 | Rapor metni: sade Türkçe; eklenti adına göre özel metin yazılmaz, bulgu açıklamaları ve bilinmeyenler eklentilerden gelir, bileşen ve ilişki metinleri sinyal ve ilişki türüne göredir. Aktör ve varlığı başlık yazar. Saldırı ya da nedensellik iddiası yoktur; bir test bütün rapor metinlerinde yasak kelimeleri arar. Metinde ondalık virgül ve binlik nokta (80,50; 174.461), zaman `2026-01-01 10:00:00 UTC`; 4 basamaktan uzun kesirler `≈` ile 4 basamağa kısaltılır (kesin değer doğrulama bölümünde). Madde işareti `•` (K-49 ile çakışmasın diye `-` değil). | B |
| K-112 | JSON rapor: puan, S/F/Q değerleri, süre ve gap_seconds metin olarak tam Decimal (`"80.50"`, `"0.5"`); sayaçlar, severity, n ve numaralar tam sayı. Girintisiz, `ensure_ascii=False`. Bulgu başına `missing_context` tekrarlanmaz, incident'ın UNKNOWN bölümünde birleşir. CSV rapor: UTF-8 BOM'lu (Excel), virgül, CRLF, tek başlık, `record_type` yapısı K-41'deki gibi. Kimlik listeleri JSON dizisidir (`["E01","E02"]`); hücre 32.000 karakteri aşacaksa tam kimlik sınırında kısaltılır ve geçerli JSON kalır; toplam sayı (`*_count`) ve kısaltma bilgisi (`*_truncated`) ayrı sütunlardadır. JSON rapor kısaltılmaz. K-49 yalnızca metin hücrelerine uygulanır. | B |
| K-113 | Eklenti metinleri (proje sahibinin onayı, Claude sohbetindeki incelemeden): açıklamalardan `aktör / varlık:` öneki kalktı. Burst: "300 sn içinde 3 başarısız giriş."; birden çok pencere varsa "(en yoğun pencere; toplam N pencere)". Sıra: "Başarısız girişlerin ardından 60 sn içinde başarılı giriş." Kritik: "Severity 4 olay (file_changed)." (önceki "Saldırı iddiası değil…" cümlesi K-111'in yasak kelime denetimiyle çakıştığı için kalktı). Burst bilinmeyeni: "Denemelerin kasıtlı mı, unutulan bir parola yüzünden mi olduğu bilinmiyor." Çıktı değiştiği için üç eklentinin sürümü 1.1.0 oldu (K-05; sürüm artışı Claude Code'un seçimi). | B |
| K-114 | **Önem cümlesi (Claude sohbetindeki incelemeden, proje sahibinin onayı).** Her eklenti boş olmayan bir `importance` sabiti taşır (Plugin Manager `missing_context` gibi doğrular); her bulgu bunu `Finding.importance` alanında taşır (Analysis Engine doğrular, K-81). Finding tablosunda NOT NULL sütundur. Risk ve korelasyon bu alanı kullanmaz. Yönetici özetinin "Neden önemli?" bölümü ilk 5 olay grubu için grup başına tekrarsız cümlelerdir; teknik analizde yazılmaz, doğrulama bölümünde her bulguda alan olarak bulunur. Metinler: burst "Kısa sürede çok sayıda başarısız giriş, parola denemesine de unutulan bir parolaya da işaret edebilir."; sıra "Başarısız denemelerin ardından gelen başarılı giriş, hesaba yetkisiz erişilmiş olabileceği için öncelikle kontrol edilmelidir."; kritik "En yüksek önem derecesiyle kaydedilmiş bir olaydır; yetkili bir işlem olup olmadığı kontrol edilmelidir." Eklentilerin çıktısı değiştiği için sürümleri 1.2.0 (K-05). | B |
| K-115 | **Rapor metinleri yalnızca yapılandırılmış veriden üretilir (proje sahibinin kararı).** Metindeki her puan, seviye, sayı, süre, zaman ve kimlik `ReportInput`'taki bir değerden ya da adı konmuş bir sabitten (örn. `MAX_SEVERITY`, liste sınırları) gelir; elle yazılmış puan veya sayı yoktur. Eklenti açıklamaları da sayıları ayardan ve veriden alır (CriticalSeverity'deki sabit "4" bu yüzden olayın severity değerine bağlandı). | B |
| K-116 | **CSV beş tablo (Claude sohbetindeki incelemeden, proje sahibinin onayı; K-41 ve K-112'nin CSV kısmını değiştirir).** Her tablo `job_id` ile başlar; tablolar `job_id`, `incident_no`, `finding_no` (ve `relation_no`) ile bağlanır. summary: `key`/`value`. findings: bulgu başına satır; incident'ın zamanı, süresi, olay sayısı, puanı, seviyesi, S/F/Q, seviyeli "olmasaydı" puanları; bulgunun eklentisi, sinyali, tek başına puanı, kısa açıklaması, kanıt ve pencere sayıları. evidence: bulgu-olay başına satır (rol, rol içi sıra, zaman, kaynak, tür, severity). relations: ilişki başına satır, `shared_evidence`'ta ortak olay başına satır (`shared_event_id`). issues: geçersiz satır, çakışma ve uyarılar (`kind`). Kimlik listesi içeren hücre ve kısaltma yoktur; uzun rapor metinleri (özet, OBSERVED/INFERRED/UNKNOWN, ilişki cümleleri) CSV'ye yazılmaz. Tek sürümler `v` önekiyle (`v1.2.0`; Excel'in tarih sanmaması için); `rule_set_version` K-80'deki saklanan değerle aynı kalır. K-49, UTF-8 BOM, virgül ve CRLF aynen. Excel'in 1.048.576 satır sınırı denetlenmez; 10 MB'lık verilerde tablolar bu sınırın altında kalıyor (en büyüğü (b) için yaklaşık 350 bin satır). | B |
| K-117 | Yönetici özeti sırası (proje sahibinin kararı): sonuç, olay grupları ("Olay grubu 1 (Incident 1)"), "Neden önemli?", "Doğrulanmalı", kayıt sayıları, puan açıklaması. Bulgu yoksa: "Tanımlı kurallara uyan bulgu yok.", ardından kayıt sayıları. JSON'da ilişkiler `relation_no` (1'den, saklanan sırada) taşır. | B |
| K-118 | Şema sürümü `PRAGMA user_version` ile veritabanı dosyasına yazılır (`SCHEMA_VERSION = 1`; bir tablo değişince artırılır, migration yok, K-20). Açılışın 5. adımında (K-106) dosya, yazabilecek bir bağlantı açılmadan önce salt okunur denetlenir. Dosya yoksa, 0 baytsa ya da hiç tablosu olmayıp sürümü 0 ise yeni veritabanı kurulur ve sürüm yazılır. Tabloları olup sürümü 0 olan (K-118'den önceki) ya da başka sürümlü dosya eskidir: uygulama dosyaya, iş durumlarına ve geçici dosyalara dokunmadan çıkış kodu 2 ile çıkar. Mesajda dosyanın tam yolu, bulunan ve beklenen sürüm ve yapılacak iş yazar: dosyayı (varsa `-wal` ve `-shm` dosyalarıyla) başka bir klasöre taşı ya da sil, sonra yeniden başlat. Uygulama dosyayı kendiliğinden silmez. Yanında boş olmayan bir `-wal` dosyası yoksa denetim `immutable` açılır ve diskte hiçbir dosya oluşmaz. Çökmeden kalan boş olmayan bir `-wal` dosyası varsa sürüm WAL üzerinden okunur: veritabanı ve WAL değişmez, SQLite yalnızca `-shm` dosyasını güncelleyebilir (T-54). | B |
| K-119 | API (3. oturum; K-16, K-37, K-40, K-53, K-54'ü tamamlar). **Yükleme:** FastAPI'nin `UploadFile`'ı kullanılmaz: FastAPI uçtan önce `request.form()` çağırıyor, Starlette dosya parçasını `dir` vermeden ve toplam sınır olmadan `SpooledTemporaryFile(max_size=1 MB)`'a yazıyor, 1 MB üstü sistemin `/tmp`'sine düşüyor (kaynak kodda doğrulandı: `fastapi/routing.py`, `starlette/formparsers.py`). Gövde `request.stream()` ile okunur, python-multipart'ın akışlı `MultipartParser`'ı ile ayrıştırılır, tek `file` parçası doğrudan `data/tmp/upload-*.tmp`'ye yazılır. Sınır yalnızca dosya içeriğine, gerçek okunan bayta uygulanır: `max_upload_mb` MiB kabul, 1 bayt fazlası 413 FILE_TOO_LARGE. Gövdenin geri kalanı en fazla 64 KiB, aşılırsa da 413 FILE_TOO_LARGE. Content-Length yalnızca erken ret için kullanılır; yoksa ya da yanlışsa sayaç yeter. Tam olarak bir `file` parçası (dosya adıyla) olmalı; eksik, fazla ya da beklenmeyen alan 422 VALIDATION_ERROR. multipart/form-data olmayan istek 415 UNSUPPORTED_MEDIA_TYPE, bozuk ya da eksik multipart 422 VALIDATION_ERROR. Uzantı .csv/.json değilse 415 UNSUPPORTED_FORMAT. Her ret, hata ve bağlantı kopmasında yarım dosya silinir. PAYLOAD_TOO_LARGE eklenmedi. **Dosya adı** yalnızca gösterimdir, yol olarak kullanılmaz: son yol parçası, Unicode kontrol/biçim/ayırıcı karakterleri atılır, en fazla 255 karakter (uzantı korunur), loga yazılmaz. CSV indirme adı job_id'den üretilir. **Host ve Origin:** tek Host başlığı, `localhost` ya da `127.0.0.1` (port serbest), yoksa 400 INVALID_HOST. Origin yoksa (curl) izin verilir. Varsa tek olmalı, `null` olmamalı ve isteğin kendi kökeniyle (şema `http`, host, port; harf büyüklüğü yok sayılır, varsayılan port 80) aynı olmalı, yoksa 403 FORBIDDEN_ORIGIN. `[::1]` kapsam dışı. CORS katmanı yok. Docker'da tarayıcı yayımlanan adresi gönderdiği için kural aynı kalır. **Kaynak sınırları:** ön kontrol aynı anda en fazla bir, rapor ve findings üretimi aynı anda en fazla bir kez çalışır; bekleyenler `asyncio.Semaphore`'da bekler, event loop'u ve threadpool'u tutmaz. Aynı anda en fazla 2 yükleme akabilir; üçüncüsü gövde okunmadan 503 TOO_MANY_UPLOADS alır (Claude Code'un önerisi). En kötü durumda diskte yaklaşık (10 + 2) × 10 MB olur. `GET /health` bunlardan etkilenmez. **Yanıtlar:** her yanıtta `X-Content-Type-Options: nosniff` ve `Cache-Control: no-store`. Bütün hatalar (404 NOT_FOUND, 405 METHOD_NOT_ALLOWED, 422, 500 dahil) K-40 gövdesiyle döner. INVALID_TABLE: geçersiz tablo ya da `format=json` ile `table`. İş listesi `created_at` azalan, eşitlikte `job_id` artan; `next_before` son sayfada null; bilinmeyen imleç 422. Hata ayrıntısında yol, stack trace ve istisna mesajı yok; K-82'deki eklenti adı ve istisna sınıfı kalır. Hata gövdesindeki `job_id`, yoldaki metin yalnızca UUID biçimindeyse doldurulur; değilse null olur (yoldaki metin yanıta yansıtılmaz). **Loglama:** Starlette'in ServerErrorMiddleware'i istisnayı yeniden fırlatıyor, uvicorn da onu `exc_info` ile (mesaj ve traceback dahil) logluyor (kaynak: `starlette/middleware/errors.py`, `uvicorn/protocols/http/h11_impl.py`). Bu yüzden en dıştaki kendi katmanımız 500'ü yanıtlar, istisnayı yeniden fırlatmaz, yalnızca sınıfı ve kod konumunu loglar (K-105). uvicorn'da `proxy_headers=False`, `server_header=False`, erişim logu kapalı, `log_config=None`. **Başlatma:** `python -m prooftrail [--config config.toml]`, tek süreç, `start_or_exit` (K-106). uvicorn sinyal sonrası eski işleyiciyi geri koyup sinyali yeniden yükselttiği için (`uvicorn/server.py`) önce boş bir işleyici kurulur. uvicorn açık istekleri bitirip durunca `Application.shutdown()` (K-101) çalışır, çıkış kodu 0. **`/docs`:** FastAPI'nin sayfaları jsdelivr CDN'inden ve Google Fonts'tan dosya yüklüyor; "dış ağ yok" kuralı yüzünden kapalı. **İçe aktarım:** `prooftrail.__main__` yalnızca `prooftrail.api.server`'ı import eder (T-36'da adıyla istisna). API'nin ihtiyaç duyduğu domain, config, ingest ve log adları `prooftrail.core` üzerinden verilir (§3.3). | B |
| K-120 | Docker (3. oturum; K-17, K-20, K-38'i uygular). İmaj `python:3.14.7-slim`, digest ile sabit (`sha256:51dafde8…5b3d`), iki aşamalı: builder `pip wheel . -c constraints.txt`, çalışma aşaması yalnızca wheel'lerden `--no-index` kurar; geliştirme paketleri yok. Build sırasında Docker Hub ve PyPI'a erişim izinli; "dış ağ yok" kuralı çalışan uygulama içindir (proje sahibinin kararı). Uygulama dışarıya istek göndermez; konteynerin dış ağ erişimi ayrıca engellenmez: belgelenen komutta `--network none` yok. Kullanıcı uid/gid 10001, root değil. Kalıcı veri tek named volume `/data`'da (veritabanı, kilit, `tmp/`); bind mount belgelenmez. Konteyner ayarı `docker/config.toml`: depodaki config.toml'den yalnızca `server.host = "0.0.0.0"` ve `database.url = "sqlite:////data/prooftrail.db"` farklı, `config_hash` aynı (pytest ile denetlenir). `SQLITE_TMPDIR=/data/tmp`: SQLite geçici dosya isterse volume'a yazar. (a) verisinde hiç istemediği, yazılabilir geçici klasör olmadan da işin tamamlanmasıyla gösterildi. Exec biçiminde `ENTRYPOINT ["python", "-m", "prooftrail", "--config", "/app/config.toml"]`; süreç PID 1'dir, `docker stop` SIGTERM gönderir, düzgün kapanış (K-101) çalışır. HEALTHCHECK Python'un urllib'iyle yapılır, curl kurulmaz. Belgelenen komut: `docker volume create prooftrail-data`, ardından `docker run -d --name prooftrail -p 127.0.0.1:8000:8000 -v prooftrail-data:/data --read-only --cap-drop ALL --security-opt no-new-privileges --memory 2g --pids-limit 200 --stop-timeout 40 prooftrail:0.1.0.dev0`. Etiket pyproject sürümüyle aynıdır; 0.1.0 teslimde verilir. Doğrulama `scripts/docker_check.sh` ile yapılır: yalnızca kendi imajını, volume'unu ve konteynerlerini siler, pytest'e ve CI'a girmez. | B |
| K-121 | **Web arayüzünün okuma uçları (4. oturum, proje sahibinin kararı).** Arayüz 10 MB'lık analizde bile büyük raporu indirmeden açılsın diye saklanan sonuçlardan sınırlı dilimler okunur; analiz, korelasyon, risk ve rapor mantığı değişmez, hiçbir puan yeniden hesaplanmaz. Sorgular `persistence/browse.py`'de (parametreli, veritabanı kimliği döndürmez), `require_completed` ve "olmasaydı" seviyesi (`risk.level_for`) core'da. (1) `GET /incidents?limit=1-100&offset&latest_only=true&job_id`: tamamlanmış analizlerin olay grupları, puan azalan (sayısal), sonra yeni analiz, job_id, numara; `latest_only` dört değeri (dataset_hash, config_hash, rule_set_version, risk_model_version) aynı analizlerden yalnız en yenisini bırakır (TASARIM §4.6). Başlık: tek başına puanı en yüksek bulgunun açıklaması (eşitlikte küçük numara). İz: grubun ayrık kanıt olayları (zaman, event_id) sırasıyla, en çok 12 (ilk 6 ve son 6, arası `hidden_count`); işaret severity 4 → `critical`, değilse SEQUENCE bulgusunun contributing olayı → `sequence`, değilse `other`; event_type'a bakılmaz. (2) `GET /analyses/{id}/incidents/{no}`: iş ve sürümler, aynı girdili başka tamamlanmış analiz sayısı (karşılaştırma yapılmaz), S/F/Q (değer, olmasaydı puanı ve seviyesi, kanıt sayıları), iz (olay ayrıntısı ve bulgu numaralarıyla), en çok 20 bulgu, tekrarsız önem cümleleri (bulgu sırasıyla) ve bilinmeyenler (sıralı), en çok 20 doğrudan ilişki, yakınlık notları. (3) `finding-list` (sayfalı) ve `findings/{no}?evidence_limit=1-200&evidence_offset` (kanıt (zaman, event_id) sırasıyla sayfalı, ilişkiler en çok 20). (4) `issues`: işlem 1'deki geçersiz ve çakışan satırlar, sayfalı; başarısız işte de (K-01). (5) `report-preview`: tam rapordan (`build_report`) Reporting Engine'in kestiği önizleme: yönetici özeti, özetteki en çok 5 grubun teknik analizi, doğrulama başlıkları (listeler en çok 20 + toplam sayı), beş CSV tablosunun satır sayısı (tabloları yazan üreteçlerle sayılır). Tamamlanmış işin sonucu değişmediği için son 8 önizleme bellekte tutulur; ağır iş sınırına (K-119) dahildir. (6) `GET /settings`: yalnız güvenli alanlar (eşik, pencere, korelasyon süresi, yükleme ve kuyruk sınırı, eklenti adı ve sürümü, risk modeli sürümü ve seviye sınırları, config_hash, rule_set_version); host, port, veritabanı yolu ve eklenti yolları verilmez. Hatalar K-40 gövdesiyle: 404 JOB_NOT_FOUND, 404 NOT_FOUND (bilinmeyen grup/bulgu numarası), 409 JOB_NOT_FINISHED / JOB_FAILED, 422 VALIDATION_ERROR. Kanıt sorguları `finding_id IN (…)` ile birincil anahtar üzerinden okunur (tabloyu taramaz); yeni dizin eklenmedi, şema sürümü değişmedi (K-118). | B |
| K-122 | **Yerel web arayüzünün sunumu (4. oturum, proje sahibinin kararı; tasarım `arayuz-tasarim/TASARIM.md`, git dışı).** Düz HTML, CSS ve JavaScript modülleri; framework ve derleme adımı yok. Dosyalar `src/prooftrail/web/` altında, pakete (package-data) ve Docker imajına girer; FastAPI aynı kökenden sunar (`api/web.py`). Sayfa adresleri (`/`, `/yeni-analiz`, `/analizler`, `/olay-gruplari`, `/olay-grubu`, `/bulgular`, `/raporlar`, `/ayarlar`) aynı HTML kabuğunu verir; modül adrese göre sayfayı kurar. Statik dosyalar açılışta bellekte okunur, yalnızca tam adıyla ve bilinen uzantılarla verilir (istek yolu dosya yoluna eklenmez). **CSP** (Guard, her yanıtta): `default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'`; ayrıca `Referrer-Policy: no-referrer`. Satır içi script ve stil yok; değişen ölçüler CSSOM ile (`style.setProperty`). Güvenilmez metin yalnızca `textContent` ile yazılır; `innerHTML` ve benzerleri yok (statik testle denetlenir). CSP'nin tarayıcıda gerçekten uygulandığı ve güvenilmez metnin kod olarak çalışmadığı `scripts/ui_check.py` ile (yerel headless Chromium) gösterilir; pytest'e ve CI'a girmez. **Önbellek** (proje sahibinin kararı): API ve HTML `no-store`; CSS ve JS `no-cache` + güçlü ETag (sha-256, 304); fontlar `public, max-age=31536000, immutable`. Guard `no-store`'u yalnızca yanıt kendi Cache-Control'ünü vermediyse ekler. **Fontlar:** Instrument Sans 400/500/600 ve JetBrains Mono 400/500, woff2, SIL OFL 1.1; kaynak, sürüm/commit ve SHA-256 `web/fonts/KAYNAK.txt`'te (`.md` değil: `.dockerignore` `*.md`'yi dışarıda bırakır). `font-display: block` ve preload: sayfa geçişinde yazı değişmez. **Sayfa geçişi:** yalnız CSS, `@view-transition { navigation: auto }` ile kısa solma; menü sabit; `prefers-reduced-motion`'da kapalı. **Dil:** bütün arayüz metinleri `web/js/sozluk.js`'te (tr); başka modüllerde Türkçe metin olmadığı testle denetlenir. Olay türünün okunur adı (login_failed "Başarısız giriş", login_success "Başarılı giriş", file_changed "Dosya değişti"; yoksa ham değer) yalnızca çeviridir; işaret, sıra ve başlık olay türüne bakmaz. "Örnek dosyayla dene" pakete konan rehberin 7 satırını (`web/ornek/guide_7rows.csv`, `tests/fixtures/inputs/` ile aynı) gerçekten yükler. **4. oturum, 3. adımda eklendi (proje sahibinin kararı):** Olay grubu sayfasında sinyal düğmeleri başlık ve puanın hemen altında, izin üstünde; kısa ekranda (en çok 760 px yükseklik) boşluklar daralır, 1280x585'te düğmeler, puan ve iz kaydırmadan görünür. Yeni analiz kısa ekranda (en çok 820 px) boşlukları ve dosya kutusunu küçültür; uzun ekranda tasarım aynıdır. Sol menü 900 px ve üstünde sabit (sticky, ekran boyu), daha darda üstte. **Logo** `web/logo.svg` ve **favicon** `web/favicon.svg` (proje sahibinin seçimi): iz aşağıdan başlar, P harfini çizer ve yanan ışıkta biter. Logo menüde 40 px, Yeni analiz'de 32 px, adın solunda; `alt=""`, çünkü ad zaten yazılıdır. Arayüzün çizdiği tek görsel budur; `scripts/ui_check.py` başka her `<img>`'yi saldırı yükü sayar. Bütün yazı tipleri preload edilir (`font-display: block` ile önceden yüklenmeyen kalın mono yazı ilk çizimde görünmüyordu). **Aydınlatma (4. oturum, proje sahibinin kararı; ilk uygulamadaki zemin açma yanlış anlaşılmaydı ve geri alındı):** renkler TASARIM §2 değerlerinde. Her sayfada tek ışık var: iki katman, aynı merkez. Parlak orta 340x230 px `rgba(233,190,107,.09)`, geniş hale 900x580 px `rgba(210,162,76,.20)`; Olay grubu'nda .10/.22, Yeni analiz'de .10/.25 (hale 900x700 px). Merkez `web/js/lamp.js` ile sayfadaki bir öğeye bağlanır. Işıldayan öğeler: 30 px ve üstü amber puanlar, izdeki dolu amber nokta, listelerdeki küçük nokta, "Yeni analiz başlat", seçili menü. Olay grubu'nda Sıra çıkarılınca lamba, puan ve nokta ışıltısı birlikte söner. Işığın üstünde 4,5:1'in altına düşen soluk yazı ışığı kısmaz, #C9C1B0 olur (`--muted-lit`). Yazıcıda ışık ve ışıltı yoktur. **Düzeltmeler (4. oturum, proje sahibinin kararı):** Kısa ekranda (900 px ve üstü genişlik, en çok 640 px yükseklik) menünün boşlukları küçülür, 1280x520'de çubuksuz sığar. Bulgular ve Raporlar'da analiz tek bir açılır listeden seçilir: "ad, gün ay yıl, ss:dd", en yeni üstte; ad ve dakika çakışırsa saniye de yazılır. Kaydırma çubukları ince ve soluk renklidir (`color-scheme: dark`). Olay grubu ucundaki "Neden önemli?" cümleleri tek başına puana göre yüksekten düşüğe (eşitlikte küçük bulgu numarası); rapordaki sıra (K-117) değişmedi. | B |
| K-123 | **Bir dosyanın analizi yalnızca o dosyanın içeriğine ve ayarlara bağlıdır (4. oturum, proje sahibinin kararı).** Sorunu proje sahibi gerçek kullanımda buldu: rehber yüklüyken t39 yüklenince t39'daki severity 4 E05, kayıtlı E05 ile çakıştığı için analize girmedi ve 91,00 yerine 80,50 çıktı. Kod eski K-03'e uygundu; eksik olan karardı. (1) Olayın kimliği event_id + content_hash'tir. (2) Farklı dosyada aynı event_id farklı içerikle gelirse iki olay da saklanır. Yüklenen dosyadaki olay analize girer ve `new_events`'te sayılır. Kayıtlı olay, eski analizler ve eski raporlar değişmez. Durum raporda `id_reuses` (satır, event_id; tam liste doğrulama katmanında) ve `variant_events` sayısıyla gösterilir; `variant_events` sayaç toplamına girmez (K-27 toplamı aynı kalır). (3) Aynı event_id ve aynı içerik yeniden kullanılır, kayıt artmaz (K-02). (4) Aynı dosyada aynı kimlik, farklı içerik: çakışmadır, satırlar analize girmez (K-27). Çakışan satırların ve severity'si 4 okunabilen ama başka alanı geçersiz satırların satır no, event_id, neden, severity, actor ve asset_id değerleri saklanır (K-42). Severity 4 bir satır dışarıda kaldıysa yönetici özetinde, Yeni analiz sonucunda, Genel bakış'ta ve, çakışan satırlardan birinin actor ve asset_id'si grupla eşleşiyorsa, Olay grubu'nda "Dikkat" uyarısı görünür. Çok kimlikte arayüz ve yönetici özeti sayıyı ve ilk 5 kimliği gösterir. (5) Bir analizde her kimliğin tek sürümü vardır. `analysis_job_event` (job_id, event_id) içerik hash'iyle olaya bağlanır. `finding_evidence` (job_id, event_id) ile `analysis_job_event`'e, (finding_id, job_id) ile bulguya bağlıdır; kanıtın bulgunun kendi analizinin olayı olduğunu veritabanı zorlar. (6) Şema sürümü 2'dir (K-118). Eski dosya reddedilir ve dokunulmaz; taşıma betiği yok (henüz sürüm yok, veritabanında yalnızca deneme verisi var). Mesaj dosyanın nasıl kenara alınacağını ve Docker volume'unu anlatır. Testler: T-11 (değişti), T-55 (yükleme sırası), T-56 (eski rapor aynı kalır), T-57 (dışarıda kalan kritik satır görünür). | B |
| K-124 | **MassFileChange (4. oturum, 3. parça, proje sahibinin kararı).** Aynı actor ve asset_id'de `file_changed` olayları için FailedLoginBurst'ün penceresi (§6.8, K-28): varsayılan 60 sn'de (uç dahil) en az 20 olay. FREQUENCY sinyali, n = en yoğun pencere; contributing = zincir, context boş. Sürüm 1.0.0. Bulgu saldırı iddiası değildir; yedekleme, güncelleme, eşitleme de aynı izi bırakır ve rapor bunu söyler. Açıklama (bulgu başlığı, kısa): "{pencere} sn içinde {n} dosya değişikliği." Pencereler zincirlenmişse n zincirin tamamı değil en yoğun pencere olduğu için FailedLoginBurst'ün eki eklenir (K-113): "60 sn içinde 61 dosya değişikliği (en yoğun pencere; toplam 60 pencere)." Sinyal başlıkta yazılmaz; puanın nedeni Analiz sekmesinde ve raporun risk dökümündedir (proje sahibinin kararı, 4. oturum). Neden önemli: "Kısa sürede çok sayıda dosya değişikliği planlı bir yedekleme, güncelleme veya eşitlemeden de, dosyaların izinsiz ya da zararlı bir yazılımla değiştirilmesinden de kaynaklanabilir." Doğrulanmalı: "Değişikliklerin planlı bir yedekleme, güncelleme veya eşitleme olup olmadığı bilinmiyor." / "Hangi dosyaların değiştiği veride yok." Testler: T-58, T-61. | B |
| K-125 | **SourceEscalation (4. oturum, 3. parça, proje sahibinin kararı).** Aynı actor ve asset_id'de, varsayılan 300 sn içinde (uç dahil), zaman ve severity'si kesin artan, kaynakları farklı (casefold ile karşılaştırılır; K-50 ve content_hash değişmez, raporda özgün yazım) en az 3 olaylık zincir (§6.9). Kaynak sırası serbesttir; araya giren olaylar ne kanıt ne bağlamdır. SEQUENCE sinyali (Q); contributing = zincir, context boş. Sürüm 1.0.0. **Bilinçli karar (proje sahibi):** amaç bütün olası zincirler değil, olay paylaşmayan ve deterministik zincirlerdir. Son olaylar (−severity, zaman, event_id) sırasıyla işlenir; her biri için yalnızca kullanılmamış olaylardan en uzun zincir seçilir (eşitlikte sondan geriye büyük (zaman, id)); kabul edilince olaylar kullanılmış sayılır. Garanti: sonunda kullanılmamış olaylardan geçerli zincir kurulamaz. En çok sayıda zincir garanti edilmez. **Kaynak:** ilk planda her son olay için tek aday hazırlanıyordu; aday olay paylaştığı için elenirse aynı son olayın kullanılmamış olaylardan kurulabilecek başka zinciri aranmıyordu. Bu eksiği sohbetteki Claude 2500 rastgele küçük dosyanın 179'unda buldu. Düzeltme yöntemi ve netleştirme istekleri proje sahibinindir. Claude Code yöntemi taslakta kaba kuvvetle karşılaştırdı: 2500 dosyada hiç fark yok, satır sırası sonucu değiştirmiyor, hiçbirinde kullanılmamış olaylardan zincir kalmıyor. Severity 0 basamak sayılmaz (proje sahibinin kararı); 0 → 2 → 3 gibi bir dizi bu kuralla yakalanmaz (bilinen sınır). Her düzeyde farklı kaynaklı en geç 4 aday yeter (gerekçe §6.9). 3 yetmez, karşı örnek: D(4, x) t=100, C(3, y) t=90, B(2, z) t=80, düzey 1'de x t=70, y t=69, z t=68, w t=10. 3 adayla yalnızca B→C→D bulunur, 4 adayla w→B→C→D. Son olay başına en çok 112 zincir ve 31 aralık sorgusu (ilk planın "64"ü düzey atlayan zincirleri saymıyordu). Kullanılmamış olaylarda farklı kaynaklı en geç 4 olayı tutan segment ağacıyla O(n log n). En kötü durumda bile sınırlıdır. Açıklama (bulgu başlığı, kısa): "{süre} sn içinde {kaynak → kaynak → kaynak}, severity {a → b → c}." Süre ayardaki pencere değil, zincirin ilk ve son olayı arasındaki gerçek süredir. Sinyal başlıkta yazılmaz; puanın nedeni Analiz sekmesinde ve raporun risk dökümündedir (proje sahibinin kararı, 4. oturum). Neden önemli: "Belirli bir sürede, farklı kaynaklarda, severity'si yükselen bir olay dizisi gözlendi. Bu, kötü niyetli bir işlemin doğrulandığı anlamına gelmez; yetki ya da etki genişlemesine de olağan bir iş akışına da işaret edebilir. (K-111: rapor metninde "saldırı" kelimesi olumsuz cümlede de geçmez)" Doğrulanmalı: "Kaynakların severity ölçeklerinin karşılaştırılabilir olup olmadığı bilinmiyor." / "Olayların aynı oturuma ya da kişiye ait olup olmadığı bilinmiyor." Testler: T-59…T-61. | B |
| K-126 | **AIT-ADS dönüşümü (4. oturum, 4. parça, proje sahibinin kararı; çalıştırmadan önce sabitlendi, sonra değişmez).** Dış sentetik veri AIT Alert Data Set (Zenodo 8263181, CC BY 4.0; atıf `docs/dis_veri.md`), `scripts/convert_ait_ads.py` ile 7 alana çevrilir. Geliştirme senaryosu russellmitchell, son sınav fox; fox dönüştürücü ve kurallar kesinleşince bir kez kullanılır. **event_id:** Wazuh ve Suricata `wz-<id>`; AMiner'de id yok, `am-<ham satırın SHA-256'sının ilk 16 hanesi>`. **timestamp:** Wazuh `@timestamp`, Suricata `data.timestamp`, AMiner `LogData.Timestamps[0]` (kaydın zamanı); UTC. **source = kaydın türü, araç adı değil** (gerekçe: rehberin sözleşmesinde source bir türdür; araç adı seçilseydi aynı web isteğini gören üç araç üç kaynak sayılır, sahte tırmanma çıkardı; araç bilgisi event_type'ta durur). Kayıt dosyası (Wazuh `location`, AMiner `LogResources[0]`) şu tabloyla eşlenir: `/var/log/auth.log` → auth; `/var/log/apache2/*`, `/var/log/horde/*` → web; `/var/log/mail.log`, `/var/log/mail.info`, `/var/log/exim4/*` → mail; `/var/log/suricata/*`, `/var/log/openvpn.log` → network; `/var/log/dnsmasq.log` → dns; `/var/log/audit/*` → audit; `/var/log/syslog`, `/var/log/messages`, `/var/log/user.log`, `/var/log/logstash/*` → system; tanınmayan dosya → other (sayısı özete yazılır). **asset_id:** Wazuh ve Suricata `agent.ip`, AMiner `AMiner.ID` (kaydın yazıldığı host; Suricata'da hedef değil sensör). **event_type:** `authentication_failed` grubundaki tekil kural → `login_failed`; `authentication_success` grubundaki tekil kural → `login_success`. Bileşik kurallar (`rule.frequency` taşıyan, örneğin Dovecot brute force 9751) login_failed sayılmaz, kendi türünde kalır. Geri kalan `wazuh:<rule.id>`, `suricata:<signature_id>`, `aminer:<AnalysisComponentType>`. **severity (sabit):** Wazuh 0–2 → 0, 3–4 → 1, 5–7 → 2, 8–11 → 3, 12–15 → 4 (Wazuh'un seviye tanımları; 12 "yüksek önem" ve e-posta uyarısının varsayılanı). Suricata `alert.severity` 1 → 3, 2 → 2, 3 → 1 (ağ imzası tek başına kritik değil). AMiner her zaman 2 (doğrulanmamış anomali). **actor:** önce kullanıcı (`data.srcuser`, sonra `data.dstuser`, `<…>` atılır; Dovecot kurallarında `full_log`'daki `user=<…>`), yoksa kaynak IP (Wazuh `data.srcip`, Suricata `data.src_ip`). AMiner'de yalnızca `/var/log/apache2/` altındaki erişim kayıtlarında (`*access*.log`) ham satırın ilk alanı geçerli bir IP ise o; başka kayıttan IP ayıklanmaz. Hiçbiri yoksa `unknown:<event_id>`: bilinmeyen iki olayın aynı kişiye ait olduğu varsayılmaz. Bedeli: bu olaylar hiçbir olayla ilişkilendirilemez; sayısı özete ve sonuca yazılır. **Kopyalar:** Wazuh'un `/var/log/suricata/fast.log` uyarıları Suricata'nın `eve.json` uyarılarının kopyasıdır ve atılır (Wazuh'un bu dosyadan türettiği 20151, 20152, 20162 dahil). Aynı (`agent.ip`, `rule.id`, `full_log`) birden çok dosyada görülürse tek dosyanınki kalır: syslog ve messages en son, mail.info mail.log'dan sonra; eşitlikte yolu alfabetik önce gelen. Aynı dosyadaki tekrarlar gerçek tekrar sayılır ve kalır (proje sahibinin kararı: mail olayları mail.log, mail.info ve syslog'da üçer kez geliyordu). Atılanların sayısı özete yazılır. **Parçalar:** saldırı 1 (24 Ocak 02:46:00–04:53:13 UTC), saldırı 2 (13:35:38–15:05:40), aynı saatler 21 Ocak'ta (cuma) sakin gece ve sakin öğleden sonra, 21 Ocak 00:00 – 24 Ocak 00:00 uzun sakin dönem (22–23 Ocak hafta sonu). Eşikler mevcut config.toml'dakiler. **Not:** bu satır ilk çalıştırmadaki hâliyle kalır; değişen kısımlar K-127'de (dönüşüm) ve K-128'de (WebErrorBurst). | B |
| K-127 | **AIT-ADS dönüşüm değişiklikleri (4. oturum, 5. parça, proje sahibinin kararı; K-126'nın ilk hâli ve ilk sonucu korunur).** *(6. parçada K-129 `scan_detected` türünü ekledi; K-130 `privilege_change`'i satırdan okunan başarı biçimleriyle daralttı ve actor'ı satırdan okur.)* İlk çalıştırmadan sonra, sonucu değil iki alt sistemin nasıl yazdığını gerekçe alarak üç değişiklik: **(1) web_error:** Wazuh `rule.id = 31101` ("Web server 400 error code"; erişim kaydında durum kodu 4xx; Wazuh resim, css, js gibi uzantılardaki 4xx'i zaten 0 seviyeli kuralla susturur) ve kompozit değilse → `web_error`. Girmeyenler: 31151 (Wazuh'un kendi çoklu 400 sayımı, kompozit), 30305 ve 30306 (aynı isteğin Apache error log'daki ikinci kaydı), 31104 ve 31516 (anlamı farklı), 5xx, AMiner web uyarıları, Suricata. **(2) privilege_change:** grubunda `sudo` ya da `su` olan, kompozit olmayan ve `authentication_failed` grubunda olmayan Wazuh kuralı → `privilege_change` (artık login_success değil). su ve sudo için PAM oturum satırları (`pam_unix(su:session)`, `pam_unix(sudo:session)`) kendi türlerinde kalır (`wazuh:<rule.id>`), çünkü aynı yetki değişiminin ikinci kaydıdır. Bu tür için kural yazılmadı (bilinen sınır). **(3) PAM–Dovecot eşleştirmesi:** Dovecot her parola denetiminde PAM'i çağırır; PAM her deneme için `pam_unix(dovecot:auth): authentication failure; … rhost=R user=U` yazar, imap-login bağlantı kapanınca tek özet yazar: `Disconnected (auth failed, N attempts in S secs): user=<U>, … rip=R`. Bir özetin aynı hostta, aynı U ve rip = rhost olan ve zamanı [t − S − 1 sn, t] aralığındaki PAM satırları tam N taneyse özet `login_failed` değil `wazuh:<rule.id>` olur; tutmazsa login_failed kalır ve özete "eşleşmeyen" yazılır. PAM satırları hiç birleştirilmez, bu yüzden iki gerçek deneme tek sayılamaz. Kalan riskler: PAM satırı olmayan N denemelik özet tek olay sayılır (az sayma); üst üste binen iki bağlantıda bir özetin penceresine N'den fazla PAM satırı düşerse özet eşleşmez ve deneme iki kez sayılır (fazla sayma). Horde'un `FAILED LOGIN for U` satırından kullanıcı ayıklanmaz (ayıklansa aynı deneme yeniden çift sayılırdı). Kural, eşik ve diğer K-126 tabloları değişmedi. | B |
| K-128 | **WebErrorBurst (4. oturum, 5. parça, proje sahibinin kararı).** Aynı actor ve asset_id'de `web_error` olayları için MassFileChange ile aynı pencere (ortak yardımcı `plugins/burst_rule.py`; çekirdek değişmez, MassFileChange'in çıktısı ve sürümü aynı kalır): varsayılan 60 sn'de (uç dahil) en az 30 olay (`[analysis]` `web_error_window_seconds`, `web_error_threshold`, `config_hash`'e girer). Eşiğin gerekçesi dağılımdan önce yazıldı: insan ya da bozuk sayfa dakikada birkaç 4xx, izleme botu dakikada en çok 6, tarama araçları saniyede onlarca; 30 = ortalama 2 sn'de bir hata. FREQUENCY sinyali, n = en yoğun pencere; contributing = zincir, context boş. Sürüm 1.0.0. Açıklama: "{pencere} sn içinde {n} web hatası.", zincirlenirse K-113'ün eki. Neden önemli ve doğrulanmalı metinleri olağan nedenleri adıyla yazar: bozuk sayfa ya da bağlantı, silinmiş içerik, izleme botu, yanlış yapılandırılmış istemci. Binlerce kanıtlı bulgu: arayüz sınırlı (iz 12 olay, listeler 20), rapor bilerek kesmez. Testler: T-62, T-63 (T-63 test sırasında üretilir, depoda durmaz). | B |
| K-129 | **ScanAlert (4. oturum, 6. parça, proje sahibinin kararı).** Dayanağı bu verideki sayılar değil, şu genel ilke: bir algılayıcı trafiği kendisi "tarama" diye adlandırmışsa bu bir gözlemdir. **Dönüşüm (AIT-ADS, K-126'ya ek):** Suricata imzası `ET SCAN ` ile başlıyorsa (Emerging Threats'in SCAN sınıfı, tek bir imza değil) ya da Wazuh kuralı `recon` grubundaysa ve kompozit değilse → `scan_detected`. 31151 (Wazuh'un kendi 400 sayımı, kompozit) `wazuh:31151` kalır. Severity kaynağın severity'sidir (K-126 tablosu). **Kural:** eşik 1 (eşiği aracın kendisi koymuştur); aynı actor ve asset_id'nin bütün `scan_detected` olayları tek bulgu, pencere yok, sinyal NONE; contributing = bu olaylar (zaman, event_id sırasıyla), context boş; puan yalnızca en yüksek severity'den (K-30): severity 3 → 52,50, 2 → 35,00, 1 → 17,50. Açıklama: "{n} tarama uyarısı." (binlik ayırıcı nokta). Sürüm 1.0.0; eşik ya da pencere ayarı yok, `config.py` değişmez. Neden önemli metni olağan nedenleri adıyla yazar: yetkili zafiyet taraması, envanter aracı, izleme sistemi. **Sınır:** internete açık bir sistem hemen her gün taranır; orada bu kural sık ve gürültülü olur. AIT-ADS'in 9 sakin gününde 0 uyarı görüldü, ama o test ağı internete açık değil. Bir tarama birçok makineye dokunduğu için çok sayıda olay grubu üretebilir (russellmitchell'de 16 actor–asset çifti). Test: T-64. | B |
| K-130 | **ServiceAccountPrivilege (4. oturum, 6. parça, proje sahibinin kararı).** Dayanağı bu veri değil, şu genel bilgi: servis hesapları insan değildir, bir programı çalıştırır; onlarla etkileşimli olarak kullanıcı değiştirilmesi ya da sudo kullanılması beklenmez. **Liste:** `[analysis] service_accounts`, boş olmayan, tekrarsız ad listesi (`[A-Za-z_][A-Za-z0-9_.-]*$?`), birebir karşılaştırılır (Linux adları büyük/küçük harfe duyarlı), sırası sonucu değiştirmez (`config_hash`'e sıralı girer). Varsayılan liste Debian'ın base-passwd hesaplarından ve yaygın sunucu paketlerinden kuruldu, bu veriden değil: daemon, bin, sys, sync, games, man, lp, mail, news, uucp, proxy, www-data, backup, list, irc, gnats, nobody, _apt, systemd-network, systemd-resolve, systemd-timesync, messagebus, sshd, apache, nginx, httpd, mysql, postgres, redis, tomcat, postfix, dovecot, bind, named, ftp. **Kural:** aynı actor ve asset_id'de actor listedeyse bütün `privilege_change` olayları tek bulgu, pencere yok, sinyal NONE; puan yalnızca en yüksek severity'den (K-30). Açıklama: "Servis hesabıyla {n} yetki değişikliği." (*K-132 ile değişti; önceki metin: "… ayrıcalık değişikliği.", sürüm 1.0.0.*) Neden önemli metni olağan nedenleri yazar: bakım betiği, dağıtım aracı, yapılandırma yönetimi aracı. Sürüm 1.1.0 (K-132). **Sınır, açıkça:** puan kaynağın severity'sine bağlıdır. Wazuh su ve sudo başarısına seviye 3 verir (K-126 tablosunda severity 1), bulgu 17,50 (düşük) alır. Severity, sinyal ya da ağırlık bunun için değiştirilmez. **Dönüşüm (K-127'yi daraltır):** `privilege_change` yalnızca satırın kendisinden okunan başarı biçimleridir: `su[pid]: + tty KİMDEN:KİME`, `Successful su for KİME by KİMDEN`, `su: (to KİME) KİMDEN on tty`, `sudo: KİM : TTY=… ; COMMAND=…` (ya da `PWD=` ile başlayan). Actor değişikliği yapan hesaptır ve satırdan okunur. Wazuh'un çözümleyicisi `www-data:jhall`'ı ilk tireden böler ("www", "data:jhall"); Linux adında `:` olamaz ama `-` olabilir, bu yüzden ayırma iki noktadan yapılır. Başka her su ya da sudo satırı (reddedilen, sudoers'ta olmayan, yanlış şifre, bilinmeyen biçim) kendi türünde (`wazuh:<id>`) kalır. Test: T-65. | B |
| K-131 | **Aynı makinede başka gruplar (4. oturum, 6. parça, proje sahibinin kararı; araştırmadaki (A) seçeneği).** Yalnızca okuma katmanı (`persistence/browse.py`, `Browse.incident` → `same_asset`) ve arayüz (Olay grubu sayfası). Puan, grup, korelasyon, rapor ve veritabanı şeması değişmez. **Ölçüt:** aynı analiz, aynı asset_id, actor farklı (birebir), iki grubun zaman aralıkları arasındaki boşluk ≤ 24 saat (86.400 sn, iki uç dahil; çakışan aralıkta 0). Yön: `before` (öteki bu gruptan önce bitmiş), `after` (öteki bu grup bittikten sonra başlamış), `overlap`. **Sıra:** en küçük boşluk, sonra grup numarası; en çok 5 satır, fazlası sayıyla ("N grup daha"). Satırda başlangıç saati, actor, başlık (en yüksek tek başına puanlı bulgunun açıklaması, §4.1), puan ve zaman farkı. Not: "Bağlantılı olduğu kanıtlanmış değildir, yalnızca aynı makinede görülmüştür." Sabitler `SAME_ASSET_SECONDS`, `SAME_ASSET_SHOWN`; ayar değildir, `config_hash`'e girmez. **Sınır:** ortak kullanılan bir sunucuda (posta, web) ilgisiz kullanıcıların grupları da listelenir; liste bir ilişki iddiası değildir. Gerekçe: korelasyon bilinçli olarak tek actor + asset içinde çalışır (§6.5); farklı actor'lu grupları birleştirmek yanlış birleştirme riski taşır. Test: T-66 (API ve ui_check). | B |
| K-132 | **Olay grubu rötuşları (4. oturum, 6. parça, proje sahibinin kararı).** (1) Aynı makinede başka grup varsa puan notunun altında "Aynı makinede {n} grup daha var" bağlantısı (n = K-131'deki toplam); `#near` çapasıyla alttaki bölüme iner. 1280x585'te başlık, puan, bağlantı, düğmeler ve iz kaydırmadan görünür (ui_check). (2) Yeni olay türlerinin Türkçe adları (yalnızca arayüz, `sozluk.js`): `web_error` "Web hatası", `scan_detected` "Tarama uyarısı", `privilege_change` "Yetki değişti"; ham tür izde altta küçük yazıyla kalır. (3) Metinlerde "ayrıcalık değişikliği" yerine "yetki değişikliği": ServiceAccountPrivilege'in açıklaması değiştiği için sürümü 1.0.0 → 1.1.0 (K-113'teki gibi; `rule_set_version` değişir, `config_hash` değişmez). Puan, bulgu, grup ve korelasyon değişmez. | B |
| K-133 | **Son sınav için dondurma (4. oturum, 6. parça, proje sahibinin kararı).** Son sınav senaryoları fox, harrison ve wardbeck açılmadan önce şunlar donduruldu ve sonuca göre değişmez: **kurallar** `CriticalSeverity@1.2.0, FailedLoginBurst@1.2.0, FailedThenSuccessfulLogin@1.2.0, MassFileChange@1.0.0, ScanAlert@1.0.0, ServiceAccountPrivilege@1.1.0, SourceEscalation@1.0.0, WebErrorBurst@1.0.0`; **eşikler** `config.toml` (`config_hash` 42074609b980f85743582d091473261eca1e541806e6dc5309badca9fb48cac8); **dönüşüm** `scripts/convert_ait_ads.py` (SHA-256 d3dc03038c1152ad982ded027b99648b56d68cc663c70abbcb28b0a88f07534d; K-126, K-127, K-129, K-130); **ölçüm yöntemi** `scripts/measure_ait_ads.py` (SHA-256 e79690617f38d8456aa9dda739ce034e9c28f0d1324d7a358880b0f7ae3fa81b). Yöntem, üçüncü turda beş geliştirme senaryosunda kullanılanın aynısıdır; depoya alınırken russellmitchell ve shaw'da eski betikle birebir aynı sonucu verdiği denetlendi. Yöntem özetle: aşamalar ±15 dk, değen pencereler birleşir, her pencere bir analiz; etiketsiz tam günler (ilk ve son gün hariç) birer analiz; otomatik ölçüt yakalandı / kısmen / kaçtı; K-131 komşuları her analizin içinde; dirb ile privilege_escalation ayrı pencerelerdeyse ikisini kapsayan bir analiz daha (yalnızca K-131 sorusu için). **Sıra:** dondurma commit'i → her senaryo için tahmin ve ayrı commit → senaryolar tek tek, bir kez açılır, ölçülür, silinir → sonuç olduğu gibi yazılır. Elle okumada her "yakalandı" için kanıtın ham satırları okunur ve o aşamaya ait olduğu doğrulanır. Çökme ya da bozuk dönüşüm gibi bir hata çıkarsa düzeltilmeden durulur ve proje sahibine sorulur. Dondurma commit'inin kimliği `docs/dis_veri.md`'de. | B |
| K-134 | **CAM-LDS v2 ile farklı araçlarla deneme (4. oturum, 7. parça, proje sahibinin kararı).** Kurallar, eşikler ve risk formülü K-133'teki gibi donmuş kalır. Veri: CAM-LDS v2 (Landauer vd. 2026, Zenodo 18861762, CC BY 4.0); her saldırı zincirinden bir çalıştırma: scenario_1_pwnkit_localaccount, scenario_2_rootkit, scenario_3_ssh_apt, scenario_4, scenario_5, scenario_6_macro_cron, scenario_7. **Biçim uyarlaması** (`scripts/convert_cam_lds.py`; yalnızca scenario_1 incelenerek belirlendi, AIT-ADS dönüştürücüsü değişmedi): (1) zaman alanı `timestamp` → `@timestamp`; (2) `agent.ip` olmayan kayıtta aynı ajanın başka kayıttaki adresi, Wazuh yöneticisinde adı; (3) `/var/www/default/log/` Apache logu olarak `web` kaynağı; (4) `journald`'daki kopya, süreç numarası atılınca başka bir dosyadaki kayıtla aynıysa (bire bir eşleşme) atılır; (5) günlük `ossec-alerts-DD.json` dosyaları okunur, `alerts.json` (son günün kopyası) okunmaz; (6) saldırgan makinesinin ajanı (`attacker`) atılır; (7) `srcuser`/`dstuser` içindeki tam `(uid=N)` eki atılır. event_type, severity, source ve actor eşlemesinin anlamı değişmez. **Ölçüm** (`scripts/measure_cam_lds.py`): `measure_ait_ads.py`'nin penceresi, analizi ve otomatik ölçütü; adımlar `attacker/logs/attackmate.json`'daki tekniği olan kayıtlar; bir adım, kendinden sonraki `sleep` olmayan ilk kayda kadar sürer (ardındaki bekleme ona aittir); yalnızca bekleme izliyorsa son beklemenin bitişine, hiçbir şey izlemiyorsa 60 sn. Etiket zamanları UTC kabul edilir (scenario_1'de Nikto ve ffuf'un web hatalarıyla doğrulandı). Normal kullanıcı davranışı olmadığı için sakin gün ve yanlış alarm oranı yoktur. Suricata uyarıları AIT-ADS'teki gibi Wazuh kaydından okunur; scenario_1'de Wazuh `eve.json`'daki 1.595 uyarının 967'sini almış, bu sınır olarak yazılır. **Sıra:** bu commit → yedi senaryonun tahmini ve commit'i (öbür altı senaryodan yalnızca etiketler açılır) → yedi senaryo birer kez ölçülür → elle okuma → sonuç olduğu gibi yazılır. Sonuca göre kural, eşik ya da eşleme değişmez; eşleme anlamını değiştirmeden okunamayan bir şey çıkarsa durulup sorulur. *Ek (etiketler okunurken, ölçümden önce):* scenario_3_ssh_apt'te AttackMate'in `include` kaydı, içerdiği komutlardan sonra kendi başlangıç zamanıyla yazılmış; kayıtlar artık hata yerine başlangıç zamanına göre (eşitlerde dosya sırasıyla) okunur. Tekniği olmayan bu kayıt hiçbir adımın sınırını değiştirmez; scenario_1'in adımları aynı kalır. *Ek 2 (ölçümden sonra, proje sahibinin kararı):* journald kopyası eşleşirken syslog günü sayı olarak okunur (`Oct 01` = `Oct  1`); ilk ölçüm bu farkı görmediği için scenario_2 ve scenario_5'te kopyaları iki kez saymıştı (bulgu değişmedi). Eski ölçüm yeniden çalıştırılmadı; sonuçlar olduğu gibi kalır. | B |
| K-135 | **Ham günlük denemesi: Wazuh'suz dönüştürücü (4. oturum, 8. parça, proje sahibinin kararı).** Kurallar, eşikler, risk formülü ve ölçüm yöntemi K-133/K-134'teki gibi donmuş kalır; Wazuh sonuçları değişmez. `scripts/convert_raw_logs.py` (yalnızca standart kütüphane, CAM-LDS'e özel değil) Linux auth kayıtlarını ve Apache/Nginx access log'unu doğrudan okur. *Olaylar:* sshd `Failed password` / `Failed keyboard-interactive/pam` → `login_failed`; sshd `Accepted <yöntem> for <kullanıcı>` → `login_success`; başarılı sudo ve su (K-130 biçimleri, `convert_ait_ads.privilege_actor`) → `privilege_change`, actor değişen hesap; access log'da 400–499 → `web_error`, actor istemci adresi. Aynı denemenin öteki satırları (`Invalid user`, PAM `authentication failure`, oturum açıldı/kapandı, reddedilen sudo, başarısız su) tanınır ama olay yazılmaz: bir deneme bir olaydır. *Severity, ölçümden önce sabit:* K-126 dönüşümünün aynı satıra verdiği değer: login_failed 2 (Wazuh 5760, seviye 5), login_success 1 (5715, seviye 3), privilege_change 1 (5402/5403/5304, seviye 3–4), web_error 2 (31101, seviye 5). *Kaynak:* auth satırları `auth`, access log `web`. *Zaman:* RFC 3339 syslog ve access log kendi yılını ve farkını taşır; klasik syslog (`Sep 22 06:46:09`) yalnızca `--offset` ve `--yearless-before` verilince okunur, satır o tarihten sonraya düşmeyen en son yıla konur; verilmezse dönüşüm hata verip durur, tahmin edilmez. *Tanınmayan satır atılmaz, sayılır:* özet dosya başına yazılan olayları, olay olmayan tanınmış satırları (program başına), başlığı anlaşılmayan ve boş satırları ayrı yazar. *CAM-LDS ölçümü* (`scripts/measure_raw_logs.py`): K-134'ün adımları ve yöntemi; dosyalar her makinede (saldırgan hariç) `logs/log/auth.log*`, `logs/log/secure*`, `logs/log/apache2/*access.log*`, `logs/log/nginx/*access.log*`, `logs/access.log*`; asset makine klasörünün adı; saat UTC (scenario_1'de etiketle doğrulandı), yılsız satır son adımdan bir hafta sonrasına kadar. Squid ve Puppet Server access log'u, journal, Docker konteyner logları ve posta logları okunmaz: K-135'in biçimleri değil. Ham günlükte Suricata yok; ScanAlert ve SourceEscalation (en az 3 kaynak) bu yolla çalışamaz, bu bir sınırdır, kural değişikliği değildir. | B |
| K-136 | **Ham günlük dönüştürücüsüne Dovecot girişleri (4. oturum, 11. parça, proje sahibinin kararı; veri görüldükten sonra eklenen biçim).** K-135'in kuralları, eşikleri ve öteki eşlemeleri değişmez; 4/145 sonucu ve tablosu olduğu gibi kalır. `imap-login` ya da `pop3-login` (program `dovecot`, `dovecot[pid]` ya da doğrudan `imap-login`/`pop3-login`): `Login: user=<U>` → `login_success`; `Disconnected` ya da `Aborted login` (araya `: Connection closed` gibi bir neden girebilir) `(auth failed, N attempts in S secs): user=<U>` → **tek** `login_failed`. *N denemenin sayılması:* satır bir bağlantıyı ve tek bir zamanı anlatır. N deneme N olay olarak yazılmaz, çünkü denemelerin zamanları satırda yok ve uydurulmaz. N, özetteki `mail_failed_attempts`'e eklenir. Bu K-127'nin PAM satırı olmayan özet için verdiği anlamla aynıdır (az sayma, bilinen sınır). Dovecot'un kendi PAM satırı (`pam_unix(dovecot:auth)`) olay değildir; böylece aynı deneme iki kez sayılmaz. Kullanıcısı boş (`user=<>`) ya da denemesiz (`no auth attempts`) satır olay değildir, sayılır. *Kaynak:* `mail` (K-126'da `/var/log/mail.log` → mail). *Severity:* K-126'nın karşılığı, AIT-ADS russellmitchell'de doğrulandı: 9705 (auth failed, seviye 5) → 2, 9701 (Login, seviye 3) → 1. *Ölçüm:* `measure_raw_logs.py`'nin varsayılan dosya listesi değişmez; `--extra ASSET:YOL` bir dosya ekler. Yalnızca scenario_7 yeniden çalıştırıldı (`docker:docker/configs/nextcloud/log/mail.log`); sonuç ayrı yazılır. | B |
| K-137 | **Görünmez karakterler (4. oturum, 12. parça, proje sahibinin kararı; bulgu: proje sahibinin yaptırdığı ChatGPT denetimi).** *Kapsam:* Unicode kategorisi Cc (NUL, ESC, TAB, CR, LF, DEL, C1), Cf (sıfır genişlikli U+200B–200D, BOM U+FEFF, yön değiştiren U+202A–202E, U+2066–2069, U+200E/F …), Zl, Zp. *İlke:* satır reddedilmez; değer aynen saklanır ve analize girer. event_id, content_hash, dataset_hash, bulgular ve puanlar değişmez. Doğrulandı (29 Aralık 2026): CSV ve JSON okuyucusu NUL dahil altı türü kabul ediyor, SQLite değeri kısaltmadan geri veriyor. `normalize_text`'in `strip()`'i kenardaki boşluk sayılan karakterleri (TAB, satır sonu) zaten atıyor; bu davranış değişmez. *Görünür biçim* (`domain.visible`, arayüzde `web/js/visible.js`, ortak vektörler `tests/fixtures/visible_vectors.json`): değerde görünmez karakter yoksa değer **hiç değişmez** (`SIRKET\idil` olduğu gibi). Varsa ters bölü `\\` olur, U+007F'e kadar olan karakter `\xNN`, U+FFFF'e kadar `\uNNNN`, ötesi `\UNNNNNNNN` (küçük harf onaltılık). *İçe aktarma:* analize giren benzersiz olaylarda alan başına (event_id, source, asset_id, event_type, actor) görünmez karakterli farklı değerlerin sayısı ve (timestamp, event_id) sırasında ilk 5'i, mevcut uyarı listesinde `INVISIBLE_CHARACTER` uyarısı olarak saklanır (`count`, `first`); şema değişmez, şema sürümü 2 kalır. *Rapor:* yönetici özetinin kayıt satırlarına bir bilgi cümlesi; doğrulamanın `warnings` listesinde aynı uyarı `count` ve `first` ile; doğrulamada `invisible_characters` (alan, event_id, ham değer, görünür değer; tam liste) ve altıncı CSV tablosu `invisible_characters`. İki yeni anahtar yalnızca böyle bir değer varsa yazılır: görünmez karakteri olmayan dosyaların raporu bayt bayt aynıdır. JSON'daki `actor` gibi alanlarda ham değer aynen kalır; rapor cümlelerinde değerler görünür biçimde yazılır. *Arayüz:* güvenilmez metin text node olurken görünür biçime çevrilir (`dom.append`); textContent kuralı ve CSP değişmez. Analizin uyarılarında bir bilgi satırı (Dikkat değil), Olay grubu'nda aktör ya da varlıkta görünmez karakter varsa aynı bilgi. *Metin:* uyarı yalnızca bilgi verir, kötü niyet iddia etmez; bu karakterlerin bazı dillerde ve sistemlerde olağan olduğu yazılır. Testler: T-67. | B |
| K-138 | **Rapor bellek sınırı (4. oturum, 12. parça, proje sahibinin kararı; bulgu: proje sahibinin yaptırdığı ChatGPT denetimi).** *Ölçüm önce:* `scripts/measure_report_memory.py`, 4 GB'lık makinede, ayrı geçici veritabanında, her rapor ayrı süreçte; N aktör/varlık çifti, her birinde 1 sn arayla 24 severity 4 `file_changed` (100, 300, 750, 1.500 ve doğrulama için 3.000 çift). Bellek doğrusal büyüyor; tepe raporun okuduğu satır başına (olay + bulgu + kanıt + ilişki) yaklaşık 1,05 KiB. Tek CSV tablosu JSON'un tepesinin %82-87'sini istiyor, çünkü CSV de aynı satırları okuyup raporu kuruyor. *İki küçük iyileştirme (rapor baytları değişmez):* `load_analysis` ORM nesneleri yerine sütun satırları okur; `render_json` ve `render_csv` metni kurup kodlamak yerine UTF-8 baytlarını doğrudan tampona yazar. 1.500 çiftte JSON tepesi 304 → 222 MiB; JSON, altı CSV tablosu, `/findings` ve önizleme 100 ve 1.500 çiftte SHA-256 ile aynı. *Sınır:* `[server] max_report_mb` (zorunlu, ≥ 1, depoda 512; sonucu etkilemediği için `config_hash`'e girmez). Rapor kurulmadan önce satırlar sayılır (`report_rows`), tahmin = 8 MiB + satır × 1,1 KiB (satır başına ölçülen en yüksek değer yukarı yuvarlandı; küçük raporlarda satırların üstünde 4 MiB'a kadar sabit pay ölçüldü), MiB'a yukarı yuvarlanır. Başka bir veri biçimi, T-34'ün yoğun verisi (a), tahmininin yarısını kullandı (349.523 satır: tahmin 384, ölçülen 188 MiB). Tahmin sınırı aşarsa hiçbir şey okunmaz; JSON, her CSV tablosu, `/findings` ve rapor önizlemesi 409 `REPORT_TOO_LARGE` alır. Mesajda yalnızca tahmin ve sınır sayıları var; CSV'nin de aynı sınıra takıldığı ve sayfa sayfa okuyan sayfaların (olay grupları, bulgular) çalıştığı açıkça yazar. CSV yolu yalnız istenen tablonun verisini okuyacak biçimde yeniden yazılmadı: en büyük tablolar (kanıt, bulgular) yine verinin çoğunu okur. Bu yüzden mesaj CSV'yi çözüm diye önermez. *Sınır değeri:* ölçümler sırasında makinede en az 2.367 MiB boş bellek vardı; 1 GiB pay bırakılınca yaklaşık 1,3 GiB kalır. Rapor kapısı (K-119) bir seferde tek rapora izin verir, ama analiz işçisi aynı anda çalışabilir (3.000 çiftte analiz tepesi 361 MiB). 512 MB, yaklaşık 469.000 okunan satır, bu veri biçiminde yaklaşık 3.250 çift (yaklaşık 4,8 MB yükleme). *Arayüz:* Raporlar sayfası API'nin mesajını aynen gösterir; yeniden dene düğmesi gösterilmez, seçici ve diğer sayfalar çalışır. Ayarlar sayfası sınırı gösterir. *Test:* T-68; K-119 kapısının önizlemeyi de kapsadığı `test_api_limits` ile; ui_check 9. bölüm. |
| K-139 | **NewAccountPrivilege (4. oturum, 14. parça, proje sahibinin kararı; kararlar 1-a, 2-a ve ekler).** *Fikir:* kısa süre önce açılmış bir hesabın yönetici yetkisi kullanması. Dayanak genel bilgidir, bir veri seti değil. *Kural* §6.13'te: açılıştan sonraki ilk başarılı yetki değişikliği, `[analysis] new_account_window_seconds = 3600` içinde (sınır dahil), aynı hesap ve aynı makine. Açılış yetkiden sonra geldiyse, aynı andaysa ya da makine farklıysa bulgu yok. Aynı hesap iki kez açılıp aynı değişiklikten önce geldiyse sonraki açılış bağlamdır; bir değişiklik bir bulgu. *Sinyal* SEQUENCE: contributing ilk `privilege_change`, context `account_created`. Elle puan: S = 3/4 (açılış, Wazuh 5902 seviye 8 → 3; CAM-LDS scenario_1'in kendi Wazuh uyarısında doğrulandı), Q = 1, F = 0: R = 100·[1 − (1 − 0,525)(1 − 0,6)] = 81,00, yüksek. *Yanlış alarm, açıkça:* yeni bir çalışana hesap açılıp sudo verilmesi ya da kurulum betikleri (Ansible, cloud-init, imaj hazırlama) aynı sırayı üretir ve aynı 81,00'ı alır. Kural niyeti değil sırayı görür; bu bulgu metninde ve önem cümlesinde yazar. 1 saat, saldırganın hesabını (CAM-LDS scenario_1'de 2 dk 38 sn) kaçırmamak için seçildi; kurulum betiklerini dışarıda bırakamaz. *Olay:* yeni tür `account_created`, yalnızca ham dönüştürücüde (`scripts/convert_raw_logs.py`, K-135), `useradd: new user: name=X,` satırından; actor açılan hesap. Açan hesap satırda yok, yedi sütunda da yeri yok; bu bir sınır. `convert_ait_ads.py` donmuştur (K-133), değişmedi; AIT-ADS'in sekiz senaryosunun Wazuh uyarılarında 5901–5909 hiç yok, kural orada tetiklenmezdi. *config_hash neden değişti:* yeni ayar anahtarı `config_hash`'e girer ve eklenti listesi de girer (K-44, K-80): `42074609…` → `476f4eaa…`; `rule_set_version`'a `NewAccountPrivilege@1.0.0` eklendi. *Eski sonuçlar neden geçerli:* sekiz eski kuralın kodu, sürümü ve eşikleri değişmedi; yeni eklenti yalnızca `account_created` olayı olan veride bulgu üretir. AIT-ADS ve Wazuh üzerinden CAM-LDS ölçümlerinde bu tür yok; ham günlük ölçümü (K-135) bu karardan önce yapıldı ve olduğu gibi kalır. Bu sonuçlar kayıtlı `config_hash` (`42074609…`) ile anılır. Fixture raporlarında yalnızca bu iki sürüm satırı değişti; bulgular ve puanlar aynı. *Sınama:* scenario_1'in açılmamış iki çalıştırması, kural dondurulup tahmin commit edildikten sonra: `autostart_localaccount` (yeni hesap açan) ve `autostart_sshkey` (açmayan; bulgu beklenmez). *Sınır:* aynı AttackMate betiği, aynı hesap adı ve sıra; ezber değil ama aynı betiğin yeniden çalıştırılmasıdır. *Test:* T-69; `test_new_account_privilege.py`; ham dönüştürücü testi. |
| K-140 | **NewAccountPrivilege metninde puan yok (30 Aralık 2026, proje sahibinin kararı).** Önem cümlesi "aynı puanı alır (81,00, yüksek)" diyordu. 81,00 yalnızca açılış olayı severity 3 iken doğru (ham dönüştürücü 3 yazar); kendi CSV'sinde severity 4 veren kullanıcı sayfada 88,00 görür, metinde 81,00 okurdu. Cümleden sayı ve düzey çıkarıldı: "…aynı sırayı üretir ve aynı puanı alır; puan niyeti değil, sırayı gösterir." Yalnızca metin değişti; bulgular, puanlar ve `config_hash` aynı. Eklenti sürümü 1.0.0 → 1.1.0 (metin değişikliğinde sürüm artar, K-113, K-132), `rule_set_version` buna göre; fixture raporlarında yalnızca bu satır değişti. K-139'un ölçümü 1.0.0 ile yapıldı ve geçerli: metin bulguyu ve puanı etkilemez. *Test:* severity 4'lü açılış 88,00 alır; bulgunun önem, açıklama ve doğrulanmalı metinlerinde puan ya da düzey geçmez (`test_new_account_privilege.py`). | B |

