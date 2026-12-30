# ProofTrail — Kararların Sade Açıklaması

Bu dosya, her kararı teknik bilgisi az olan birinin de anlayacağı biçimde anlatır.
Numaralar `ARCHITECTURE.md` §12'deki karar kaydıyla aynıdır.

## 1. oturum — 25 Aralık 2026

### Bu oturumda ne yaptık?
- Projeyi git ile sürüm takibine aldık. Yarışma PDF'leri ve dışarıdan gelecek veri klasörü
  (`data/external/`) depoya girmesin diye `.gitignore`'a eklendi.
- Yarışma rehberini ve kendi tasarım belgemizi karşılaştırdık; 5 çelişki ve 23 boşluk bulduk.
  Her birini proje sahibine sorduk.
- Kod yazmadık; yalnızca gereksinim, mimari, yol haritası ve AI kurallarını yazdık.

### Çelişkiler nasıl çözüldü?

**Ç1 — Puan bulguya mı, incident'a mı?** Rehber "her bulgu için puan" diyor, biz puanı ilişkili
bulgu grubuna (incident) veriyorduk. İkisini birden yapıyoruz: ana puan grubun puanı, ama her
bulgu "tek başına kalsaydı kaç alırdı" puanını da taşıyor (K-31). Örnek: üç başarısız giriş
tek başına 51,25 alıyor, arkasından gelen başarılı giriş 74,00, ikisi birlikte 80,50.

**Ç2 — Korelasyon olayları mı gruplar, bulguları mı?** Rehberde olayları gruplayan bir modül
var. Bizde olayları zaman pencerelerine ayırma işini eklentiler yapıyor, bulguları birleştirme
işini Correlation yapıyor. Rehber modülleri birleştirmeye izin verdiği için sorun yok; hangi
işin nerede yapıldığını gösteren bir eşleşme tablosu ekledik.

**Ç3 — Saat dilimi.** Rehber zamanın UTC olduğunu söylüyor. Biri "+03:00" ile zaman yazarsa
o satırı atmak yerine UTC'ye çeviriyoruz, çünkü bilgi eksiksiz. Saat dilimi hiç yazılmamışsa
satırı geçersiz sayıyoruz; tahmin etmek "bilmediğini uydurmaz" ilkesine aykırı olur (K-22).

**Ç4 — Docker ve 127.0.0.1.** "Yalnızca 127.0.0.1" kuralı API'nin dış ağa açılmamasını istiyor.
Ama konteynerin içindeki uygulama 127.0.0.1'e bağlanırsa bilgisayardan da ulaşılamaz. Çözüm:
konteynerin içinde her yere bağlanıyor, bilgisayarın dışa açık kapısı ise yalnızca 127.0.0.1.
Sonuç aynı: dışarıdan kimse erişemez (K-38).

**Ç5 — Risk motoru eklentileri tanımamalı.** Formül "sıklık" ve "sıra" bilgisini belirli
eklenti adlarından okuyordu. Artık her bulgu "ben bir sıklık sinyaliyim (n kadar)" ya da "ben
bir sıra sinyaliyim" diyen standart bir etiket taşıyor. Yeni bir eklenti yazan kişi risk
motoruna dokunmadan puana katkı verebiliyor (K-32).

### Mimari: neden tek uygulama?

İki seçenek karşılaştırıldı: tek uygulama içinde düzgün ayrılmış modüller (modüler monolit)
ya da ayrı ayrı çalışan servisler. Ayrı servisler büyük sistemlerde işe yarar, ama mesaj
kuyruğu, ayrı veritabanı sunucusu ve servisler arası iletişim gibi ek yükler getirir. Bizde
tek kullanıcı, küçük dosyalar ve 10 gün var. Bu yüzden **modüler monolit** seçildi (K-19).
Modüller birbirine sıkı bağlı olmadığından gerekirse ileride ayrılabilir.

### Teknoloji seçimleri
- **Python, FastAPI, SQLite + SQLAlchemy (K-20):** Python sürümü 2. oturumda 3.12'den 3.14'e
  değişti (2. oturum bölümüne bakın). FastAPI gelen veriyi kendisi doğruluyor ve API belgesini otomatik üretiyor. SQLite ayrı bir sunucu istemiyor, tek
  dosyada çalışıyor. SQLAlchemy ileride PostgreSQL'e geçmeyi kolaylaştırıyor.
- **Arka planda tek işçi (K-21):** Dosya yüklenince kullanıcı beklemiyor, hemen bir iş numarası
  alıyor. Analizi uygulamanın içindeki tek bir işçi sırayla yapıyor; aynı anda en fazla bir
  analiz çalışıyor. Bedeli: işler sırayla bekliyor.
- **Eklentiler ayar dosyasından (K-39):** `config.toml` içine eklentinin yolunu yazmak onu
  etkinleştirmek için yetiyor. TOML'u Python kendi okuyabildiği için yeni kütüphane gerekmiyor.

### Veri kuralları
- **Tipler katı (K-23):** JSON'da severity için `2` geçerli, ama `"2"`, `2.0` ya da `true`
  geçersiz. Python `true`'yu gizlice 1 sayabildiği için bunu açıkça yasakladık. CSV'de her şey
  metin olduğundan, boşlukları kırptıktan sonra yalnızca rakam kabul ediliyor.
- **Yedi alan zorunlu (K-24):** Boş actor ya da asset_id ile olay ilişkilendirilemez, bu
  yüzden satır geçersiz. Fazladan sütun zarar vermiyor; yok sayılıyor ve uyarı olarak sayılıyor.
- **Satır numarası (K-25):** CSV'de dosyayı açınca gördüğünüz satır numarası, JSON'da
  kaçıncı kayıt olduğu.
- **Boş dosya (K-26):** Hiç bayt yoksa ya da dosya bozuksa yükleme anında reddediliyor.
  Başlığı olan ama satırı olmayan CSV geçerli bir dosya; "veri yok" diye tamamlanıyor.
- **Çakışma sayımı (K-27):** Aynı kimlikle farklı içerikler gelirse hangisinin doğru olduğunu
  bilemeyiz. Bu yüzden o kimliğin bütün satırları "çakışma" sayılıyor ve hiçbiri kullanılmıyor.
- **Analiz yalnızca o dosyayla (K-35):** Böylece aynı dosya her zaman aynı sonucu veriyor.
  Bedeli: bir saldırı dizisi iki ayrı dosyaya bölünmüşse görülmüyor. Bunu bilinen sınır olarak yazdık.
- **Dosya boyutu 10 MB (K-37):** Bellek ve süre kontrolde kalıyor; ayardan değiştirilebiliyor.

### Tespit kuralları
- **Pencereler (K-28):** Her başarısız girişten başlayarak 300 saniyelik bir pencere açılıyor.
  İçinde en az 3 deneme varsa ve daha büyük bir pencerenin parçası değilse saklanıyor.
  Örtüşen pencereler tek bulgu oluyor. Böylece 5 deneme aynı pencereye düştüğünde "3 ayrı
  bulgu" yerine tek bulgu ve "5 deneme" deniyor.
- **Başarısız denemelerden sonra giriş (K-08, değişti):** İlk önerimiz, bir deneme dizisinin
  en son denemesine bakmaktı. Proje sahibi bunun hatalı olduğunu bir örnekle gösterdi: 10:00,
  10:01, 10:02 başarısız, 10:03 başarılı, 10:04 yine başarısız. Bizim kuralımızda dizinin sonu
  10:04 olduğu için 10:03'teki giriş gözden kaçıyordu. Yeni kural başarılı girişin **kendi
  geçmişine** bakıyor: "son 5 dakikada, bu girişten önce, arka arkaya en az 3 başarısız
  deneme var mı?" Bu örneğin puanı 82,40 (T-17).
- **Bulguları birleştirme (K-29):** Aynı kişi ve aynı makinedeki bulgular arasında 5 dakikadan
  az boşluk varsa birleşiyor. A ile B yakın, B ile C yakınsa üçü tek grup oluyor; böylece sonuç
  hangi bulgunun önce işlendiğine bağlı kalmıyor.

### Puanlama
- **Şiddetin kanıtı (K-30):** Şiddet puanı gruptaki en ciddi olaydan geliyor. Kanıt olarak da
  bu en yüksek şiddete sahip olaylar gösteriliyor.
- **Yuvarlama (K-33):** Bilgisayarlar ondalık sayıları bazen çok küçük hatalarla saklar.
  59,375 gibi tam sınırdaki bir değer bu yüzden 59,37'ye de düşebilir. Hesabı ondalık hassas
  (Decimal) yapıp yarımları yukarı yuvarlıyoruz. Böylece her bilgisayarda aynı sonuç çıkıyor.
- **Seviyeler (K-34):** 40'ın altı düşük, 40-69,99 orta, 70 ve üstü yüksek. Tek bir kritik olay
  70 aldığı için tek başına "yüksek" oluyor. Bu, "tek kritik olay bastırılmaz" ilkesine uygun.

### Hatalar ve API
- **Eklenti hata verirse (K-36):** İş "başarısız" oluyor ve hangi eklentinin hata verdiği
  yazılıyor. Yarım bir analizi tam gibi göstermek yanıltıcı olurdu.
- **Hata mesajları (K-40):** Her hata aynı biçimde dönüyor: bir kod (örn. `FILE_TOO_LARGE`) ve
  Türkçe bir açıklama. Program kodu okuyor, insan açıklamayı.
- **CSV rapor (K-41):** Tek dosya. Her satırın başında ne olduğu yazıyor (özet, bulgu, hatalı
  satır, çakışma); Excel'de filtrelemek kolay.
- **Raporda ham satır yok (K-42):** Hatalı satırın numarası ve nedeni yazılıyor, satırın içeriği
  yazılmıyor. Veri sentetik olsa da bu iyi bir alışkanlık.
- **Dil (K-43):** Kod ve loglar İngilizce (yaygın gelenek), belgeler ve rapor metinleri Türkçe.
- **Parmak izleri (K-44):** Her olayın ve her analizin içeriğinden bir "parmak izi" (SHA-256)
  hesaplanıyor. Aynı veri ve aynı ayar aynı parmak izini veriyor; sonuçların neden aynı ya
  da farklı olduğu böylece kanıtlanabiliyor.

### Veri stratejisi (K-46)
Ortak bir resmi veri paketi gelmeyecek. Temel olarak rehberdeki 7 satırı kullanıyoruz.
Kuralları sınamak için küçük örnek dosyalar yazacağız; bunların **beklenen sonuçlarını kodu
yazmadan önce** kaydedeceğiz. Böylece testi koda göre uydurmadığımız görülebilecek. İsteğe
bağlı olarak, 3. oturumdan sonra hazır bir dış veri seti (ilk aday AIT Log Data Set V1.1)
ayrı bir çevirici ile denenecek. Bu veri depoya konmayacak; kaynağı ve lisansı README'de yazılacak.

## 1. oturum, ikinci tur — 25 Aralık 2026

Proje sahibi, tasarımı ayrıca bir Claude sohbetinde de inceletti. Eşiğin 2'den 3'e çıkması,
K-08'deki hata ve aşağıdaki 8. madde o incelemede bulundu. Kararları proje sahibi onayladı.

- **Yarım kalan işler (K-15):** Uygulama kapanırken çalışan iş de, sırada bekleyen iş de
  "başarısız, kesildi" olarak işaretleniyor. Sırada bekleyenin yüklenen dosyası kapanışta
  silindiği için onu sonradan çalıştırmak mümkün değil.
- **Veritabanında aynı anda okuma ve yazma (K-47):** Analiz sonuçları yazılırken API de yeni iş
  kaydediyor. SQLite'ın WAL modu okuyanla yazanın birbirini beklemesini önlüyor. busy_timeout
  ise aynı anda gelen iki yazmadan birinin hata vermek yerine kısa bir süre beklemesini
  sağlıyor. Her thread veritabanıyla kendi oturumunu açıyor; böylece bir thread'in yarım işi
  diğerine karışmıyor. Bunun gerçekten çalıştığını bir testle göstereceğiz (T-30).
- **Bulgu puanları toplanmaz (K-48):** Üç başarısız giriş tek başına 51,25, ardından gelen giriş
  tek başına 74,00 alıyor. Ama birlikte 125,25 değil 80,50 alıyorlar; puan 100'ü aşamaz ve
  sinyaller formülle birleşiyor. Okuyan yanlış anlamasın diye raporda bunu söyleyen bir cümle var.
- **Hata yanıtları (K-40):** FastAPI'nin kendi ürettiği "istek hatalı" (422) yanıtı da bizim
  standart hata biçimimize çevriliyor. Henüz bitmemiş bir işin raporu istenirse
  `JOB_NOT_FINISHED`, başarısız olmuş bir işin raporu istenirse `JOB_FAILED` dönüyor. İstemci
  "biraz bekle" ile "bu iş hiç bitmeyecek" arasındaki farkı koddan anlayabiliyor.
- **CSV'de formül tuzağı (K-49):** Excel gibi programlar `=` ile başlayan bir hücreyi formül
  olarak çalıştırır. Kötü niyetli bir veri dosyası bunu kullanabilir. Bu yüzden `=`, `+`, `-`,
  `@`, sekme ya da satır başı ile başlayan metin hücrelerinin başına `'` ekliyoruz; hücre düz
  metin olarak görünüyor.
- **Tek biçim (K-50):** Bazı harfler (örn. "é") bilgisayarda iki farklı biçimde yazılabilir ve
  gözle ayırt edilemez. Hepsini aynı biçime (NFC) çeviriyoruz. Zamanları da hep aynı biçimde
  yazıyoruz (`2026-01-01T10:00:00.000000Z`). Böylece aynı olay her zaman aynı parmak izini
  alıyor ve aynı aktör iki farklı kişi sanılmıyor. Saniyenin milyonda birinden daha ince bir
  zaman gelirse satırı geçersiz sayıyoruz, çünkü fazla basamakları atmak iki farklı olayı
  aynıymış gibi gösterebilir.
- **Düzeltme — arka plan görevleri:** Daha önce FastAPI'nin `BackgroundTasks` özelliği için
  "işler aynı event loop'ta koşar" demiştik. Resmi belgeye ve kaynak koda baktık: bu yalnızca
  `async def` ile yazılan görevler için doğru. Normal `def` görevler ayrı bir thread havuzunda
  çalışıyor. Kendi tek işçimizi seçme kararımız değişmedi; çünkü bu yöntemle aynı anda kaç
  analiz çalışacağını açıkça biz belirliyoruz. Düzeltilmiş karşılaştırma ARCHITECTURE.md §9'da.

## 1. oturum, üçüncü tur — 25 Aralık 2026 (ARCHITECTURE.md incelemesi)

- **İçe aktarım veritabanını bilmez (K-51):** Önceki taslakta hem "içe aktarım modülü
  veritabanına dokunmaz" yazıyordu, hem de bu modülün "veritabanında bu kimlik var mı?" diye
  baktığı söyleniyordu. Bu bir çelişkiydi. Artık cevabı yönetici modül (core) veritabanından
  alıyor ve içe aktarım modülüne bir liste olarak veriyor. İçe aktarım modülü yalnızca dosyayla
  ve kendisine verilen listeyle çalışıyor; tek başına test etmek de kolaylaşıyor.
- **Pencereler hafif (K-52):** Her pencere içindeki bütün olayları değil, yalnızca ilk ve son
  olayı, zamanlarını ve sayısını saklıyor. Pencereler iki işaretçiyle bulunuyor: biri pencerenin
  başını, biri sonunu gösteriyor ve ikisi de yalnızca ileri gidiyor. Böylece veri büyüdükçe süre
  patlamıyor. Bunu 10 MB'lık yoğun bir dosyayla ölçeceğiz; 30 saniyeyi geçmemeli (K-57).
- **Kendi geçici klasörü (K-53):** Elektrik giderse yüklenen dosya diskte kalabilir. Uygulama
  dosyaları yalnızca kendi klasörüne yazıyor ve açılışta yalnızca orayı temizliyor; başka hiçbir
  yere dokunmuyor.
- **Ön kontrol beklemiyor (K-54):** Büyük bir JSON dosyasını kontrol etmek zaman alır. Bu iş
  ayrı bir thread'de yapılıyor; o sırada sunucu diğer isteklere cevap vermeye devam ediyor.
  32 kattan daha derin iç içe yazılmış bir JSON reddediliyor; böyle bir dosya Python'u
  çökertebilir ve gerçek veride hiçbir anlamı yoktur.
- **Yabancı anahtarlar açık (K-47):** SQLite, tablolar arasındaki bağları varsayılan olarak
  denetlemez. Bu denetimi her bağlantıda açıyoruz; örneğin var olmayan bir incident'a bağlı
  bulgu kaydedilemiyor.
- **Numaralar 1'den başlıyor (K-55):** Raporda "incident 1, bulgu 2" gibi o analize ait
  numaralar görünüyor, veritabanının iç sayıları görünmüyor. Böylece aynı dosyayı iki kez
  analiz edince iki rapor yan yana konup karşılaştırılabiliyor. Yalnızca iş numarası, saatler
  ve "yeni / zaten kayıtlı olay" sayıları farklı oluyor; bu sonuncusu doğal, çünkü ikinci
  yüklemede olaylar zaten kayıtlı.
- **Mimari kurallar testle korunuyor (K-56):** Hangi modülün hangisini kullanabileceği bir
  testte yazılı. Biri kurala aykırı bir bağlantı eklerse test hemen kırılıyor.


## Mimari revizyon (v0.4) — 25 Aralık 2026

Proje sahibi, ARCHITECTURE.md v0.3'ü bir kez daha değerlendirdi ve kararları `revizyon.txt`
dosyasında topladı (dosya depoya girmiyor). Kararları proje sahibi onayladı. Bu revizyondan
sonra tasarım donduruldu: yeni fikirler yol haritasındaki listeye yazılıyor, tasarım yalnızca
gerçek bir hata bulunursa değişiyor (K-63).

### Neden korelasyon değişti?

Eski kural, aynı kişi ve aynı makinedeki bulguları birbirine 5 dakikadan yakınsa aynı gruba
(incident) koyuyordu. Ama iki şeyin aynı anda olması, birbiriyle ilgili oldukları anlamına
gelmez. Örneğin birinin parolasını üç kez yanlış yazması ile iki dakika sonra bir dosyanın
değişmesi tamamen bağımsız olabilir. Artık bulgular yalnızca bir **kanıt** varsa birleşiyor.
Bu kanıtın üç türü var. Üçü de yalnızca aynı kişi (actor) ve aynı makine (asset_id) için
geçerli; 300. saniye sınırın içinde sayılıyor.

**1. Ortak kanıt (shared_evidence).** İki bulgu aynı olayı kullanıyorsa birleşir. Şart: o olay
bulgulardan en az birinin asıl kanıtı (contributing) olmalı. İki bulgunun yalnızca "arka plan
bilgisi" (context) olarak aynı olaya bakması yetmez.
*Örnek:* 10:00, 10:01, 10:02'de üç başarısız giriş var; üçüncüsü kritik (severity 4). "Üç
başarısız giriş" bulgusu da, "kritik olay" bulgusu da 10:02'deki olayı asıl kanıt olarak
kullanıyor. İkisi tek incident oluyor, puan 77,50.

**2. Davranış sırası (behavioral_sequence).** Birisi başarısız denemelerden sonra sisteme
girmişse ve girişten sonraki 5 dakika içinde kritik bir olay olmuşsa, bu kritik olay o girişe
bağlanır. Kritik olay girişten **sonra** olmalı; önce olan sayılmaz. Arada birden çok giriş
varsa en yakın önceki girişe bağlanır. Yalnızca başarısız denemeler (giriş yok) bu kuralı
çalıştırmaz.
*Örnek:* 10:00-10:02 üç başarısız giriş, 10:03 başarılı giriş, 10:05 kritik bir dosya
değişikliği. Kritik olay girişten 2 dakika sonra geldiği için hepsi tek incident, puan 91,00.
Dosya değişikliği 10:02:30'da, yani girişten önce olsaydı, iki ayrı incident olurdu (80,50 ve
70,00).

**3. Tekrarlayan kritik davranış (repeated_critical_behavior).** Aynı türden kritik olaylar
arka arkaya geliyorsa ve **her iki komşu olay arasında** en fazla 5 dakika varsa birleşir.
Toplam süreye bakılmaz.
*Örnek:* Aynı türden kritik olay 10:00, 10:04 ve 10:08'de geliyor. Aralar 4'er dakika; toplam 8
dakika olsa da tek incident. Üçüncüsü 10:09:01'de gelseydi arada 5 dakika 1 saniye olurdu ve o
olay ayrı bir incident olurdu.
*Neden toplam süre sınırı yok?* Bunu da düşündük ve reddettik (K-61). 20 dakika boyunca dakikada
bir gelen aynı olay tek bir davranıştır; toplam süreyi 5 dakikayla sınırlasaydık yapay olarak
4 parçaya bölünürdü.

**Birleşmeyen yakınlık.** İki incident birbirine 5 dakikadan yakın ama aralarında yukarıdaki
kanıtlardan hiçbiri yoksa ayrı kalıyor, puanları etkilenmiyor. Raporda yalnızca "yakın zamanda
oldu, ilişkisi kanıtlanmadı" notu çıkıyor. Bu not her incident için yalnızca zamanca bir
sonraki incident'a yazılıyor; bütün çiftler tek tek saklanmıyor (K-58).

**Zincirleme.** A ile B, B ile C kanıtla bağlıysa üçü de aynı incident'a girer. Ama rapor A ile
C arasında doğrudan bir ilişki varmış gibi yazmaz; yalnızca gerçekten var olan bağları
gerekçesiyle gösterir. Ayrıca "ilişki", "biri diğerine sebep oldu" demek değildir; raporda bu da
yazılıyor (K-59). İlişkiler yeni bir tabloda (FindingRelation) saklanıyor (K-60).

Bu kuralların tam tanımında birkaç boşluk vardı; proje sahibine soruldu:
- "Kritik kanıt", bir bulgunun severity 4 olan **asıl** kanıtıdır; arka plan bilgisi sayılmaz.
- "Yakın ama ilişkisiz" kaydı, iki incident'ın birbirine en yakın uçlarındaki bulgular arasında
  tutuluyor.
- CSV rapora iki yeni satır türü eklendi: `incident` (başlangıç, bitiş, süre, olay sayısı) ve
  `relation` (ilişki ve gerekçesi) (K-41).

### Startup lock (açılış kilidi) nedir?

Sorun: Uygulama açılırken, önceki kapanıştan yarım kalmış işleri "kesildi" olarak işaretliyor ve
geçici klasörü temizliyor. Biri yanlışlıkla uygulamayı ikinci kez açarsa, ikinci kopya birincinin
**şu anda çalışan** işini "kesildi" sanıp bozar ve kullandığı dosyayı siler.

Çözüm: Uygulama açılır açılmaz, başka hiçbir şey yapmadan önce, veritabanı klasöründeki
`prooftrail.lock` dosyasına bir kilit koyar. Bunu bir odanın kapısına "dolu" levhası asmak gibi
düşünebilirsiniz; ama levhayı işletim sistemi tutuyor. İkinci kopya kilidi alamazsa
veritabanına ve dosyalara hiç dokunmadan "Bu veritabanını başka bir ProofTrail kopyası
kullanıyor" diyerek kapanır.

*Örnek:* Uygulama bir analiz yaparken aynı klasörde ikinci bir terminalden uygulama tekrar
başlatılıyor. İkinci kopya hemen bir hata mesajıyla kapanıyor; birinci kopyanın analizi
etkilenmeden bitiyor.

Ayrıntılar:
- Kilit, dosyanın var olup olmamasına değil, işletim sisteminin kilidine bakar. Elektrik
  giderse veya program çökerse işletim sistemi kilidi kendisi kaldırır; uygulama yeniden
  açılabilir. Bu yüzden kilit dosyası kapanışta silinmiyor; silmek, iki kopyanın aynı anda
  farklı dosyalara kilit koymasına yol açabilirdi.
- Geçici klasör artık her zaman veritabanı klasörünün altında (`data/tmp/`); ayrı bir ayar yok.
  Böylece aynı kilit geçici dosyaları da koruyor (K-53).
- Bu kilit yöntemi (`fcntl`) Windows'ta yok. Windows'ta uygulama Docker ile çalıştırılacak;
  README'de yazılacak (K-62).

### Diğer netleştirmeler

- **Analiz yarıda kalırsa (K-01, K-36):** Olaylar veritabanına yazıldıktan sonra bir eklenti
  hata verirse olaylar silinmiyor ama hiçbir bulgu, incident, ilişki veya puan da yazılmıyor.
  Yarım bir sonuç gösterilmiyor. Aynı dosya yeniden yüklenince yeni bir analiz başlıyor; olaylar
  zaten kayıtlı olduğu için çoğalmıyor.
- **Puan kanıtları denetleniyor (K-13, K-30):** Puanın her parçası (kritiklik S, sıklık F, sıra Q)
  için hangi olayların asıl kanıt, hangilerinin arka plan olduğu ayrı tutuluyor. Bir olay aynı
  parçada iki rolde olamaz, ama farklı parçalarda yer alabilir. Bir incident'ta birden çok
  "başarısız denemeden sonra giriş" bulgusu varsa hepsinin girişleri Q'nun kanıtı oluyor. Bu
  kurallar bozulursa bu bir program hatasıdır: analiz "başarısız" olur ve hiçbir sonuç yazılmaz.
- **Açıkça yazılanlar:** Puan ağırlıkları deneyseldir, puan saldırı olasılığı değildir.
  "failed" işin genel durumudur; "INTERRUPTED" ise nedenidir. 10 MB / 30 saniye bir hedeftir;
  çekirdek yazılınca ilk kez ölçülecek.
- **Puanlar yeniden hesaplandı:** Revizyondaki sekiz örneğin puanları formülle tek tek yeniden
  hesaplandı; hepsi tuttu. Bir uyarı: 10:05'teki kritik olay bir "başarısız giriş" olsaydı
  denemelere katılır ve puan 91,88 çıkardı. Bu yüzden testlerde olay türü açıkça yazılıyor.

## 2. oturum — 25 Aralık 2026

### 1. parça: proje iskeleti

- **Python 3.14 (K-20 değişti):** Tasarımda Python 3.12 yazıyordu, ama geliştirme makinesinde
  3.12 yok, 3.14.7 var. Onaylı paketlerin hepsi 3.14'te kuruldu; kısa bir denemeyle FastAPI'ye
  dosya yükleme ve SQLite bağlantısı çalıştırıldı. Proje sahibi 3.14'ü seçti; Docker ve CI da
  aynı sürümü kullanacak. Tasarım donmuş olduğu için bu değişiklik karar kaydına eski metniyle
  birlikte işlendi.
- **Sanal ortam (`.venv`):** Projenin paketleri bilgisayarın geneline değil, proje klasöründeki
  ayrı bir ortama kuruldu. Böylece başka projelerle karışmıyor. Klasör git'e girmiyor.
- **Sabit sürümler:** `pyproject.toml` yalnızca onaylı paketleri (K-20) tam sürümleriyle yazıyor.
  Bu paketlerin kendi ihtiyaç duyduğu paketler (`constraints.txt`) de sabitlendi. Böylece aynı
  kurulum bir ay sonra da aynı sürümleri getiriyor. Kurulum komutu:
  `pip install -e ".[dev]" -c constraints.txt`.
- **Boş paket yapısı:** `src/prooftrail` altında mimarideki on modülün klasörü açıldı. İçlerinde
  yalnızca ne iş yapacaklarını söyleyen birer satır var; analiz kodu yok. `config.toml`
  mimarideki örnekle aynı.
- **Araçlar:** `pytest` testleri çalıştırıyor, `ruff` kod biçimini ve olası hataları, `mypy` tip
  tutarlılığını denetliyor. Şimdilik tek test, bütün modüllerin içe aktarılabildiğini sınıyor.
  Belgelerdeki kod örnekleri `ruff` denetiminin dışında tutuldu; onlar çalışan kod değil.
- **httpx yerine httpx2 (K-20 değişti):** Testlerde API'yi gerçek bir sunucu açmadan çağıran
  "test istemcisi" httpx adlı pakete dayanıyordu. Starlette (FastAPI'nin altındaki kütüphane)
  bu pakete artık "kullanımdan kalktı, httpx2 kurun" uyarısı veriyor. Proje sahibi httpx2'ye
  geçmeye karar verdi. httpx2'nin yanında gelen iki paket (httpcore2, truststore) yalnızca
  geliştirme ortamına kuruluyor; çalışan uygulamada yok. Bu ayrı bir boş ortamda denenerek
  doğrulandı. Geçişten sonra uyarı kayboldu.
- **`.gitignore`:** Çalışma sırasında oluşan veritabanı ve geçici dosyalar kökteki `data/`
  klasöründe. `/data/` yazıldı; böylece alt klasörlerde `data` adlı başka bir klasör varsa
  etkilenmiyor.
- **Push'u proje sahibi yapıyor:** İlk commit'ten sonra GitHub'a gönderme (push) denemesi kimlik
  bilgisi olmadığı için başarısız oldu. Bundan sonra AI yalnızca commit ediyor; gönderme işini
  proje sahibi yapıyor.

### 1. parça: beklenen sonuçlar (K-46)

- **Neden önce beklenen sonuçlar?** Testlerin "doğru cevabı" kod yazılmadan önce kaydedildi.
  Böylece kod yazıldıktan sonra testleri koda uydurma imkânı kalmıyor. Bir test geçmezse
  beklenen değeri değil kodu düzeltiyoruz; beklenen değer ancak proje sahibinin onayıyla değişir.
- **Ne yazıldı?** `tests/fixtures/inputs/` altında 45 küçük girdi dosyası, `tests/fixtures/expected/`
  altında 2. oturumun 37 testi için birer beklenen sonuç dosyası. Rehberdeki 7 satır hem CSV hem
  JSON olarak var; CSV, PDF'teki metinle birebir karşılaştırıldı.
- **"doc" ve "derived":** Her değerin yanında nereden geldiği yazıyor. "doc" belgede açıkça yazan
  değer (örn. T-04'teki 80,50). "derived" belgede yazmayan ama kurallardan çıkan değer (örn. 5
  denemelik dizinin puanı 51,25). Türetilmiş değerlerin hepsi önce bir tabloyla proje sahibine
  gösterildi ve onaylandı.
- **Boşluklar dolduruldu (K-64…K-69):** Test yazarken belgelerde bazı ayrıntıların eksik olduğu
  görüldü. Örneğin "saat dilimi çevrilen satır" sayılırken `+00:00` sayılır mı, hatalı bir satırda
  hangi kod yazılır. Proje sahibi bunları karara bağladı. Bunlar tasarımı değiştirmiyor, yalnızca
  eksik kalan yerleri dolduruyor; tasarım donmuş olduğu için karar kaydına ayrıca not düşüldü.
- **Kendini denetleyen test:** `tests/unit/test_fixtures.py` beklenen sonuç dosyalarının kendi
  içinde tutarlı olduğunu denetliyor: her değer işaretli mi, sayaçların toplamı satır sayısına
  eşit mi, CSV ile JSON aynı mı, bulgular gerçekten var olan olaylara mı dayanıyor. Analiz kodunu
  sınamıyor; o kod henüz yok.

### 2. parça: seviye adları

- **Seviyeler iki dilde (K-34 netleşti):** Kodda ve API'de risk seviyeleri İngilizce yazılıyor:
  `low`, `medium`, `high`. Kullanıcının okuduğu rapor metninde Türkçe karşılıkları (düşük, orta,
  yüksek) görünüyor. Bu, "kod İngilizce, metin Türkçe" kuralıyla (K-43) uyumlu. Beklenen sonuç
  dosyalarında yalnızca etiketin adı değişti; hiçbir puan veya sınır değişmedi.

### 2. parça: domain ve ingest (veriyi okuyan bölüm)

**Domain (ortak dil).** `src/prooftrail/domain/` içinde programın her yerinde kullanılan veri
tipleri var. En önemlisi `Event`: doğrulanmış ve düzeltilmiş tek bir olay. Bir `Event` yalnızca
kurallara uyuyorsa oluşturulabiliyor; örneğin zamanı UTC değilse ya da severity 0-4 dışındaysa
program hata veriyor. Ayrıca hata ve uyarı kodlarının listeleri (örn. `INVALID_TIMESTAMP`,
`EXTRA_FIELD`) ve risk seviyeleri (`low`, `medium`, `high`) burada. Bu klasör dosya okumuyor,
veritabanına dokunmuyor; yalnızca "bir olay neye benzer" sorusunun cevabı.

**Ingest (Data Collector) adım adım.** `src/prooftrail/ingest/` yüklenen dosyayı olaylara çeviriyor:

1. **Ön kontrol (`precheck`):** Dosya boşsa, UTF-8 değilse, JSON bozuksa ya da çok derin iç içe
   geçmişse, CSV başlığında zorunlu bir sütun yoksa dosya en başta reddediliyor. Bu durumda iş
   bile oluşturulmuyor.
2. **Okuma:** CSV ve JSON için ayrı okuyucular var. İkisi de her satırı "satır numarası +
   alanlar" olarak veriyor. CSV'de satır numarası dosyadaki gerçek satır; bir hücrenin içinde
   satır sonu olsa bile sonraki satırların numarası kaymıyor.
3. **Doğrulama ve düzeltme:** Her satırın yedi alanı tek tek kontrol ediliyor. Metinlerin başındaki
   ve sonundaki boşluk siliniyor, aynı görünen harfler tek bir yazılışa çevriliyor (NFC). Zaman
   UTC'ye çevriliyor ve hep aynı biçimde yazılıyor. Hatalı bir satır dosyayı düşürmüyor;
   satırdaki bütün hatalar sırayla not ediliyor.
4. **Parmak izi (hash):** Her olayın düzeltilmiş yedi alanından bir parmak izi (`content_hash`)
   hesaplanıyor. Aynı içerik her zaman aynı parmak izini veriyor; CSV ile JSON arasında da.
5. **Sınıflandırma:** Her satır beş kutudan birine giriyor: yeni, daha önce kaydedilmiş,
   dosya içi tekrar, geçersiz, çakışma. "Daha önce kaydedilmiş mi?" sorusu için ingest
   veritabanına bakmıyor; kayıtlı parmak izleri ona dışarıdan bir liste olarak veriliyor (K-51).
   Böylece bu bölüm veritabanı olmadan da test edilebiliyor.

**Belgede yazmayan girdiler (K-70…K-75).** Program şu durumlarda çökmüyor:

- CSV'de aynı sütun iki kez: zorunlu bir sütunsa hangi değerin doğru olduğu belli olmadığı için
  dosya reddediliyor; fazladan bir sütunsa yok sayılıp bir uyarı veriliyor.
- JSON'da aynı anahtar iki kez: Python normalde sessizce sonuncuyu alırdı. Biz bunu fark edip
  zorunlu alansa satırı "bozuk" sayıyoruz.
- Çok uzun CSV hücresi: Python'un varsayılan sınırı yükseltildi; dosya boyutu sınırı (10 MB)
  belleği zaten koruyor.
- Binlerce basamaklı sayı: Python bunu sayıya çevirmeyi reddedip bütün dosyayı düşürürdü. Biz
  sayıyı "çok büyük" diye işaretleyip yalnızca o alanı geçersiz sayıyoruz.
- `\ud800` gibi yarım karakter: Geçerli bir metin değil; zorunlu alandaysa satır geçersiz.
  Bu karakter rapora ve loglara hiç taşınmıyor; olay kimliği okunamıyorsa raporda boş kalıyor.
- Uyarılardaki alan adları güvenli biçimde yazılıyor ve en fazla 100 karakter gösteriliyor.

**Testler.** Üç tür test var:

- Önceden onaylanan beklenen sonuç dosyalarını okuyup ingest'in aynı sayaçları, hataları ve
  uyarıları ürettiğini denetleyen test. Beklenen dosyalar hiç değiştirilmedi; ilk çalıştırmada geçti.
- Her kural ve sınır durumu için küçük testler: örneğin 24:00:00, +99:99, "02".
- Fixture dosyalarını rastgele bozan testler: binlerce bozuk girdide program ya sonuç veriyor ya
  da "bu dosya işlenemez" diyor; başka hiçbir hata dışarı sızmıyor. Rastgelelik sabit bir
  tohumla yapıldığı için test her çalıştırmada aynı girdileri deniyor.

### 3. parça: eklentiler ve Analysis Engine (A: altyapı ve ilk iki eklenti)

- **Bulgu (`Finding`):** Bir eklentinin "şuna bakılmalı" dediği şey. Hangi eklentinin bulduğunu,
  hangi aktör ve varlığa ait olduğunu, hangi olaylara dayandığını (kanıt) ve risk puanına nasıl
  katkı vereceğini söyleyen bir "sinyal" taşıyor: sıklık (kaç deneme), sıra (başarısız denemelerden
  sonra başarılı giriş) ya da yalnızca önem derecesi.
- **Ayar dosyası (`config.py`):** `config.toml` açılışta okunuyor ve sıkı denetleniyor. Eksik ya
  da tanınmayan bir ayar, 2'den küçük eşik, sıfır pencere, boş eklenti listesi, bellekte duran
  (`:memory:`) veritabanı gibi durumlarda uygulama hiç açılmıyor ve hangi ayarın neden yanlış
  olduğunu söylüyor. Sonucu etkileyen ayarlardan bir parmak izi (`config_hash`) çıkarılıyor;
  eklentilerin yazılış sırası bu izi değiştirmiyor.
- **Eklenti yöneticisi:** Ayar dosyasında adı yazan eklentileri buluyor ve "doğru biçimde mi
  yazılmış" diye denetliyor (adı, sürümü, `analyze` metodu var mı). İki eklentinin adı aynıysa
  açılışı durduruyor.
- **Ortak pencere fonksiyonu:** "5 dakika içinde en az 3 başarısız giriş" kuralını hesaplayan
  parça. İki işaretçi dizinin üzerinde yalnızca ileri gidiyor; bu yüzden olay sayısı on katına
  çıkınca süre de yaklaşık on katına çıkıyor, daha fazla değil. İç içe geçen pencereler zincir
  oluşturuyor ve tek bulgu sayılıyor.
- **İki eklenti:** `FailedLoginBurst` yukarıdaki kuralı uyguluyor. `CriticalSeverity` severity 4
  olan her olay için bir gözlem bulgusu üretiyor; bu bir saldırı iddiası değil.
- **Analysis Engine:** Eklentileri her zaman aynı sırayla çalıştırıyor ve çıkan bulguları aynı
  sıraya diziyor; böylece satırların ya da eklentilerin sırası sonucu değiştirmiyor. Her bulguyu
  denetliyor: kanıt olayı bu analizde var mı, başka bir kullanıcıya mı ait, aynı olay iki kez mi
  yazılmış gibi. Bir eklenti hata verirse ya da kurala uymayan bir bulgu döndürürse analiz
  durduruluyor ve yalnızca eklentinin adı, sürümü ve hatanın türü kaydediliyor. Hatanın kendi
  mesajı kaydedilmiyor, çünkü içinde olay verisi olabilir.
- **Ölçüm betiği (`scripts/measure_core.py`):** ~10 MB'lık yoğun bir test dosyası üretip okuma ve
  eklenti sürelerini, en yüksek bellek kullanımını ve pencere sayısını ölçüyor. Dosya geçici bir
  klasörde üretilip siliniyor, depoya girmiyor.

### 3. parça B: üçüncü eklenti, çekirdeğe dokunmadan (T-28'in ön kanıtı)

- **FailedThenSuccessfulLogin:** Bir kullanıcı birkaç kez yanlış girip hemen ardından girmeyi
  başarırsa bunu işaretliyor. Başarılı girişten en fazla 5 dakika önceki son uygun başarısız
  denemeye bakıyor; o denemenin öncesindeki 5 dakikada en az 3 başarısız giriş olmalı. Aynı
  saniyedeki başarılı giriş sayılmıyor. Bir deneme dizisi için yalnızca ilk başarılı giriş
  bulgu oluyor.
- **Neden ayrı commit?** Eklenti sisteminin gerçekten çalıştığını göstermek için. `src` altında
  yalnızca yeni eklentinin dosyası eklendi; çekirdek koda (yönetici, engine, pencere fonksiyonu,
  domain) dokunulmadı. Eklenti, ayar dosyasına tek satır yazılarak etkinleştirildi.
- **Sonuç:** Önceden onaylanan beklenen sonuçlardaki 17 sıra bulgusunun hepsi ilk denemede
  tuttu; beklenen dosyalar değiştirilmedi.

### 4. parça C: korelasyon

- **Ne yapıyor?** Bulguları birbirine bağlıyor ve birbirine bağlı bulguları tek bir "olay
  dosyası" (incident) altında topluyor. Bağ kurmak için kanıt gerekiyor: iki bulgu aynı olaya
  dayanıyorsa, başarılı bir girişten kısa süre sonra kritik bir olay geldiyse ya da aynı türden
  kritik olaylar 5 dakikadan kısa aralıklarla tekrarlandıysa. Yalnızca zaman yakınlığı bağ sayılmıyor;
  raporda "yakın zamanda oldu, ilişkisi kanıtlanmadı" diye ayrıca gösteriliyor.
- **Neden hızlı?** Bütün bulgu çiftleri tek tek karşılaştırılmıyor. Her kural için önceden bir
  dizin kuruluyor (olay → bulgular, zamana göre sıralı listeler) ve yalnızca gerçekten aday olan
  çiftlere bakılıyor.
- **Birleştirme:** "A, B'ye bağlı; B, C'ye bağlı" ise üçü aynı incident oluyor. Bunu "union-find"
  denen bir yöntem yapıyor; çok uzun zincirlerde çökmemesi için kendini çağırmadan, döngüyle yazıldı.
- **Numaralar:** Incident'lar ve bulgular her analizde 1'den numaralanıyor; sıra zamana göre ve
  her zaman aynı. Satırların ya da bulguların geliş sırası sonucu değiştirmiyor.
- **Ek güvence:** Engine artık bir eklentinin verdiği pencerelerin kanıt listesiyle tutarlı olup
  olmadığına da bakıyor; tutarsızsa eklentiyi hatalı sayıyor.
- **Test:** Önceden onaylanan beklenen sonuçlardaki 44 ilişkinin ve 37 incident'ın hepsi tuttu;
  beklenen dosyalara dokunulmadı.

### 4. parça D: risk puanı

- **Ne yapıyor?** Her incident'a 0-100 arasında bir puan veriyor. Puan üç şeyden oluşuyor: olayların
  en yüksek önem derecesi (S), deneme sıklığı (F) ve "başarısız denemelerden sonra başarılı giriş"
  var mı (Q). Puan bir saldırı olasılığı değil; neden o kadar olduğu açıklanabilen bir endeks.
- **Açıklanabilirlik:** Her parçanın hangi olaylara dayandığı ayrı ayrı tutuluyor. Ayrıca "bu parça
  olmasaydı puan ne olurdu" sorusunun cevabı da hesaplanıyor. Rehberdeki örnekte (E01-E04) puan
  80,50; sıra bilgisi olmasaydı 51,25, sıklık olmasaydı 74,00, önem derecesi olmasaydı 70,00.
- **Kesin hesap:** Ondalık sayılar bilgisayarın yaklaşık sayılarıyla değil, kesin ondalık
  aritmetikle (`Decimal`) hesaplanıyor; yuvarlama okulda öğrenilen yöntemle yapılıyor (…,5 yukarı).
  Programın başka bir yeri ondalık ayarlarını değiştirse bile sonuç değişmiyor.
- **Güvence:** Puanın dayandığı her olayın gerçekten bu analizde ve bu incident'ta olup olmadığı
  denetleniyor; tutmazsa sonuç hiç yazılmıyor (bu bir program hatası sayılıyor).
- **Ölçüm:** 10 MB'lık dört farklı yoğun veriyle okuma, eklentiler, korelasyon ve risk süreleri
  ölçüldü (veritabanı yok). En ağır durum her satırın kritik olduğu veri: 174 bin bulgu, 350 bin ilişki.

### 5. parça E: veritabanı (persistence)

- **Ne yapıyor?** Olayları, analiz işlerini ve sonuçları bir SQLite dosyasına yazıyor ve geri
  okuyor. Uygulamanın veritabanına dokunan tek parçası bu.
- **İki kısa işlem:** Önce olaylar ve dosya bilgisi yazılıyor. Analiz bittikten sonra sonuçlar
  (incident'lar, bulgular, kanıtlar, ilişkiler, puan dökümü) tek seferde yazılıyor. İkinci yazma
  yarıda hata verirse yazdığı her şey geri alınıyor; olaylar kalıyor, sonraki analizde yeniden
  kullanılıyor.
- **İş durumları:** Bir iş yalnızca izin verilen sırayla ilerleyebiliyor (sırada → çalışıyor →
  tamamlandı ya da başarısız). Bitmiş bir işi yeniden başlatmak gibi hatalı bir istek reddediliyor
  ve kayıt değişmiyor.
- **Güvenlik:** Veritabanı hata verdiğinde hata mesajına olay verisi (kullanıcı adı, zaman gibi)
  yazılmıyor.
- **Büyük dosyalar:** Kayıtlı olaylar 500'erli gruplar halinde sorgulanıyor; SQLite'ın tek
  sorguda kabul ettiği değer sayısı sınırına takılmıyor. Yazma toplu yapılıyor.
- **Kesinlik:** Puanlar ve zamanlar metin olarak saklanıyor; okununca birebir aynı çıkıyor.
  Çok uzun pencere listelerinin yalnızca ilk 100'ü ve en yoğun pencere saklanıyor, toplam sayı ve
  "kısaltıldı" bilgisi de tutuluyor.
- **Test:** Bütün örnek dosyalar veritabanına yazılıp geri okundu; sonuçlar bellektekiyle aynı.

## 3. oturum — 25 Aralık 2026

### Süre ölçümü nasıl yapılacak? (T-34)

- **Sorun:** Aynı 10 MB'lık dosyanın analizi bir çalıştırmada 32,88 saniye, bir sonrakinde
  18,96 saniye sürdü. Makinenin o anki yüküne göre süre dalgalanıyor; tek ölçüme bakarak
  "geçti" ya da "kaldı" demek yanıltıcı.
- **Karar:** Ölçüm 3 kez yapılır. Ortadaki değer (ortanca) 30 saniyeyi geçmemeli. En kısa,
  ortanca ve en uzun süre rapora yazılır. 32,88 saniyelik ilk ölçüm de kayıtta kalır.
- **En kötü durum:** Dosyadaki her satır kritikse analiz 70 saniye ve yaklaşık 1 GB bellek
  tuttu. Buna sınır konmadı; bilinen bir sınırlama olarak yazıldı ve 4. oturumda iyileştirilmeye
  aday.

### 1. parça A: analizi arka planda yürüten bölüm (core)

- **Ne yapıyor?** Yüklenen dosya için bir iş açıyor ve hemen bir iş numarası veriyor. Analiz
  arka planda, tek bir işçi tarafından sırayla yapılıyor: dosyayı okuma, olayları kaydetme,
  eklentiler, korelasyon, puan, sonuçları kaydetme. Bir adım hata verirse iş "başarısız" olur ve
  nedeni bir kodla yazılır (eklenti hatası, veritabanı hatası, iç hata, kesinti).
- **Kuyruk sınırı:** Aynı anda en fazla 10 iş sırada bekleyebilir. Her bekleyen iş diskte 10 MB'a
  kadar yer tuttuğu için sınır diskin dolmasını önlüyor. Sıra doluysa yeni dosya "biraz sonra
  deneyin" yanıtıyla geri çevriliyor.
- **Uygulama kapanırken:** Sıradaki işler hemen "kesildi" diye kapatılıyor. O anda çalışan iş
  yarıda bırakılmıyor; bulunduğu adımı bitirince kendini "kesildi" olarak kapatıyor. Kapanış
  başladıktan sonra yeni iş kabul edilmiyor.
- **Disk doluysa:** Bir işin "başarısız" durumu veritabanına yazılamazsa bir kez daha deneniyor.
  Yine olmazsa durum bellekte tutuluyor; kullanıcı işi "çalışıyor" diye sonsuza kadar görmüyor,
  "veritabanı hatası" görüyor. Uygulama yeniden açılınca bu iş "kesildi" görünüyor.
- **Loglar:** Hangi işte ne olduğu ve hatanın türü yazılıyor. Olayların içeriği (kullanıcı adı,
  zaman gibi) ve hata mesajları yazılmıyor. İç hatalarda hatanın kodda hangi satırda olduğu da
  yazılıyor.

### 1. parça B: açılış, kilit ve çökme

- **Açılış sırası:** Önce ayarlar ve eklentiler okunuyor; bir sorun varsa diske hiç dokunmadan
  anlaşılır bir mesajla kapanıyor. Sonra veritabanı klasörü hazırlanıyor ve bir kilit alınıyor.
  Kilit alındıktan sonra yarım kalmış işler "kesildi" olarak işaretleniyor ve geçici klasördeki
  artık yükleme dosyaları siliniyor.
- **Kilit neden var?** Aynı veritabanıyla ikinci bir kopya açılırsa birincinin çalışan işini
  "kesildi" yapabilir ve dosyalarını silebilirdi. Kilit bunu önlüyor: ikinci kopya hiçbir şeye
  dokunmadan "Bu veritabanını başka bir ProofTrail kopyası kullanıyor" diyerek kapanıyor.
- **Kilit kendiliğinden düşmüyor:** Kilit, Python'un çöp toplayıcısının kapatamayacağı bir
  biçimde tutuluyor; uygulama çalıştığı sürece kilit de duruyor. Uygulama çökerse işletim sistemi
  kilidi bırakıyor ve uygulama yeniden açılabiliyor.
- **Geçici klasör:** Yalnızca uygulamanın kendi `tmp/` klasöründeki `upload-...tmp` dosyaları
  siliniyor. `tmp/` başka bir yere giden bir kısayolsa (sembolik bağ) uygulama açılmıyor; böylece
  başka bir klasördeki dosyalar yanlışlıkla silinmiyor.
- **Testler gerçek süreçlerle:** Uygulama ayrı bir süreç olarak başlatılıp `kill -9` ile
  öldürüldü, yeniden açıldı, ikinci kopya denendi. Bu testler art arda 5 kez çalıştırıldı.

### 2. parça A: modül sınırlarının testi ve eksik test denetimi

- **Ne denetleniyor?** Her modülün hangi modülleri kullanabileceği mimari belgede yazılı. Örneğin
  dosya okuyan bölüm veritabanını bilmemeli. Yeni test, kaynak kodun her dosyasını okuyup bu
  kurala uymayan bir `import` satırı varsa düşüyor. Bilerek bir kural dışı satır eklendi, test
  düştü, satır geri alındı.
- **Bulunan sapma:** Analizi yürüten bölüm, eklentilerin ortak arayüzünü kullanıyor. Bu doğal,
  çünkü eklentileri o çalıştırıyor; ama belgede yazılı değil. Test bunu adıyla yazılmış tek bir
  istisna olarak geçiriyor ve karar proje sahibine soruldu.
- **Eksik test denetimi:** Gereksinimlerdeki 53 testin her biri gerçek testlerle eşleştirildi.
  2. oturumdan eksik kalan tek test buydu. "2. oturum tamamlandı" ifadesi bu yüzden düzeltildi.

### 2. parça B: üç katmanlı rapor

- **Üç katman:** Rapor aynı bilgiyi üç düzeyde veriyor. *Yönetici özeti* kısa: kaç satır
  okundu, kaç olay grubu bulundu, en yüksek puan ne, neyin doğrulanması gerekiyor. *Teknik
  analiz* her olay grubu için ne gözlendiğini, ne çıkarıldığını ve neyin bilinmediğini anlatıyor.
  *Doğrulama* bölümünde bütün kanıt kimlikleri, kesin değerler ve hash'ler var.
- **Hesap tekrarlanmıyor:** Üç katman da aynı kayıtlardan yazılıyor; puanlar ve seviyeler
  kopyalanıyor, yeniden hesaplanmıyor. Bir test bütün örneklerde üçünün aynı olduğunu sınıyor.
- **Bulgu yoksa:** "Tanımlı kurallara uyan bulgu yok" yazılıyor. "Güvenli" ya da "sorun yok"
  denmiyor, çünkü kuralların görmediği bir şey olabilir.
- **Dil:** Rapor saldırı ya da "şu, şuna yol açtı" gibi bir iddia içermiyor; bir test bunu
  yasak kelimelerle denetliyor.
- **CSV ve Excel:** Dosyanın başında Excel'in Türkçe karakterleri doğru göstermesini sağlayan
  bir işaret (BOM) var. Formül gibi başlayan hücrelerin başına `'` ekleniyor. Çok uzun kimlik
  listeleri Excel'in hücre sınırında kesiliyor ve bu ayrı bir sütunda yazıyor; tam liste JSON'da.

### 2. parça C: beş tablolu CSV ve "Neden önemli?"

- **CSV artık beş ayrı tablo:** özet, bulgular, kanıtlar, ilişkiler, sorunlu satırlar. Her
  tabloda iş numarası, olay grubu numarası ve bulgu numarası var; tablolar bu numaralarla
  birbirine bağlanabiliyor. Bir hücrede kimlik listesi yok: her kanıt olayı kendi satırında.
  Böylece hiçbir şey kısaltılmıyor ve tablo Excel'de süzülebiliyor.
- **Neden önemli?** Her eklenti, bulgusunun neden incelenmesi gerektiğini anlatan tek bir cümle
  taşıyor. Yönetici özeti bu cümleleri her olay grubu için bir kez yazıyor. Puan hesabı bu
  cümleleri kullanmıyor.
- **Sayılar elle yazılmıyor:** Rapordaki her sayı veriden ya da adı konmuş bir sabitten geliyor.
- **Excel notu:** CSV, LibreOffice'te Türkçe ayarla denendi; gerçek Excel'de henüz denenmedi.

### Şema sürümü: eski veritabanı dosyası

- Veritabanı dosyasının içine bir **şema sürümü** (şu an 1) yazılıyor. Şema, tabloların
  yapısıdır. Bu sürümde bulgu tablosuna "Neden önemli?" cümlesi için yeni bir sütun eklendi,
  bu yüzden eski dosyalar yeni kodla uyumlu değil.
- Uygulama açılırken dosyayı önce **yalnızca okuyarak** denetler. Sürüm tutmuyorsa dosyaya hiç
  yazmadan durur ve şunları söyler: hangi dosya, neden açılmadı, ne yapılmalı. Dosyayı
  (yanındaki `-wal` ve `-shm` dosyalarıyla) başka bir klasöre taşıyın ya da silin, sonra yeniden
  başlatın.
- Uygulama dosyayı **kendiliğinden silmez**: içinde eski işler olabilir, karar kullanıcınındır.
- Dosya hiç yoksa ya da boşsa normal biçimde kurulur. İçinde tablolar olan ama sürüm yazılmamış
  dosya, bu değişiklikten önce oluşturulmuştur ve eski sayılır.
- **Şu an ne yapmalısınız:** 3. oturumun önceki sürümleriyle oluşturduğunuz
  `data/prooftrail.db` dosyası artık açılmaz. Taşıyın ya da silin.

### 3. parça: API (web arayüzü olmadan)

- Uygulama artık `python -m prooftrail` komutuyla açılan küçük bir web sunucusu. Yalnızca bu
  bilgisayardan (`127.0.0.1` ya da `localhost`) erişilebilir.
- **Dosya yükleme:** Dosya parça parça okunur ve doğrudan uygulamanın kendi `data/tmp/`
  klasörüne yazılır. 10 MB'yi bir bayt bile aşarsa okuma durur, yarım dosya silinir. Hazır
  yükleme aracı (FastAPI'nin `UploadFile`'ı) dosyayı sınır koymadan sistemin geçici klasörüne
  yazıyordu; bu yüzden kullanılmadı.
- **Dosya adı** yalnızca ekranda gösterilir; diskteki hiçbir yol ondan üretilmez. Satır sonu gibi
  görünmeyen karakterler atılır, ad 255 karakterle sınırlanır.
- **Başka sitelerden gelen istek reddedilir:** Tarayıcıda açık başka bir site, ProofTrail'e
  dosya gönderemez ve sonuç okuyamaz.
- **Hatalar** her zaman aynı biçimde döner: bir kod ve Türkçe bir açıklama. İç ayrıntı (dosya
  yolu, hata metni) yanıta da loga da yazılmaz.
- **Yük:** Aynı anda en fazla bir dosya denetlenir ve bir rapor üretilir; ötekiler sırada bekler.
  En fazla iki dosya aynı anda yüklenebilir. Sağlık denetimi (`/health`) her zaman yanıt verir.
- **Örnek kullanım (curl):**

  ```
  curl -F file=@ornek.csv http://127.0.0.1:8000/api/v1/analyses
  curl http://127.0.0.1:8000/api/v1/analyses/<job_id>
  curl -o rapor.csv "http://127.0.0.1:8000/api/v1/analyses/<job_id>/report?format=csv&table=evidence"
  ```

- `/docs` sayfası kapalı, çünkü internetten dosya yüklüyordu. Tarayıcıdan dosya yüklemek için
  4. oturumda kendi yerel arayüzü yazılacak.

### 4. parça: Docker

- ProofTrail artık bir Docker imajı olarak da çalışıyor. Kurulum:

  ```
  docker build -t prooftrail:0.1.0 .
  docker volume create prooftrail-data
  docker run -d --name prooftrail -p 127.0.0.1:8000:8000 -v prooftrail-data:/data \
    --read-only --cap-drop ALL --security-opt no-new-privileges \
    --memory 2g --pids-limit 200 --stop-timeout 40 prooftrail:0.1.0
  ```

- **Veriler tek yerde:** Veritabanı, kilit dosyası ve geçici yüklemeler `prooftrail-data`
  adlı volume'da. Konteyner silinse de analizler kaybolmaz; aynı volume ile açılan yeni
  konteyner eski raporları gösterir.
- **Kısıtlar:** Uygulama root olmayan bir kullanıcıyla çalışır, yalnızca `/data`'ya yazabilir,
  hiçbir Linux yetkisi yoktur. Bellek 2 GB, süreç sayısı 200 ile sınırlıdır. 10 MB'lık dosyada
  570 MB bellek ve 13 süreç yetti.
- **Port** yalnızca bu bilgisayara (`127.0.0.1`) açılır. Farklı bir port (`-p 127.0.0.1:9000:8000`)
  da çalışır; başka sitelerden gelen istekler yine reddedilir.
- **Kapatma:** `docker stop prooftrail` düzgün kapatır; süren analiz yarıda kalırsa "kesildi"
  (INTERRUPTED) olarak işaretlenir. Aynı volume ile ikinci bir konteyner açılmaz; ilki çalışmaya
  devam eder.
- Bütün bu denetimler `scripts/docker_check.sh` ile tekrar edilebilir. Betik yalnızca kendi
  oluşturduğu konteyner, volume ve imajı siler.

## 4. oturum — 26 Aralık 2026

### 1. parça A: kalan iki test (T-28, T-34)

- **T-28, yeni eklentiyi yalnızca ayarla eklemek:** Testin kendi dosyasında yeni bir eklenti
  yazıldı (`AuthAttemptBurst`, yalnızca bu test için). Kısa sürede yapılan bütün giriş
  denemelerini (başarılı ya da başarısız) sayıyor. Test, depodaki `config.toml`'ün bir kopyasına
  bu eklentinin adını ekliyor ve uygulamayı gerçek açılış yoluyla başlatıyor. `src` altında
  hiçbir dosya değişmedi; test ayrıca `src` altında eklentinin adının geçmediğini de denetliyor.
- **Sonuç:** Rehberin 7 satırında yeni eklenti E01-E04 için bir bulgu üretiyor. Bulgu mevcut
  olayla birleşiyor ve puanı 80,50'den 82,40'a çıkarıyor, çünkü 4 denemelik pencere sıklık
  bileşenini büyütüyor. Beklenen değerler test çalıştırılmadan önce elle hesaplandı.
- **T-34, 10 MB süre testi:** Saniyede bir başarısız giriş içeren yaklaşık 10 MB'lık dosya test
  sırasında üretiliyor (174.761 satır), boş bir veritabanına 3 kez analiz ettiriliyor. Ortadaki
  süre 30 saniyeyi geçmemeli. Bu test uzun sürdüğü için `slow` olarak işaretli; tek başına
  `.venv/bin/pytest -m slow` ile çalışır.
- **İlk ölçüm:** 25,69 / 29,62 / 34,43 sn; ortanca 29,62 sn. Test geçti ama sınıra çok yakın.
  Ölçüm sırasında makinenin swap alanı neredeyse doluydu. Hızlandırma bir sonraki adımda.

### 1. parça B: hızlandırma

- **Ne yavaştı?** Ölçüm, sürenin çoğunun veritabanına yazma ve okumada geçtiğini gösterdi.
  Rapor her istekte bütün olayları okuyor; bu okuma her olay için bir ORM nesnesi kuruyor ve
  zamanı yavaş bir fonksiyonla (`strptime`) çözüyordu. Yazarken de ORM'in toplu ekleme katmanı
  zaman alıyordu.
- **Üç küçük değişiklik:** (1) Olaylar düz bir sütun sorgusuyla okunuyor. (2) Zaman metni
  `fromisoformat` ile çözülüyor. Bu fonksiyon daha gevşek olduğu için (örneğin T yerine
  boşluğu, saat 24'ü kabul ediyor) önce metnin tam biçimi denetleniyor; bozuk örnekler için
  test yazıldı. (3) Olay, bağlantı ve kanıt satırları ORM'i atlayarak doğrudan yazılıyor.
- **Sonuç:** 10 MB'lık dosyada JSON rapor 7,8 sn'den 4,6 sn'ye, analiz 22,1 sn'den 17,2 sn'ye
  indi. T-34'ün ortancası aynı koşulda 23,0 sn'den 18,5 sn'ye düştü. Bellek 444 MiB'den 370 MiB'ye
  indi. Raporlar ve veritabanındaki sonuçlar bayt bayt aynı kaldı. Ayrıntılı tablo:
  `docs/olcumler.md`.
- **Yapılmayanlar:** Dosyanın okunup doğrulanması (yaklaşık 6-8 sn) daha büyük bir değişiklik
  gerektirdiği için dokunulmadı. En kötü durum verisi (b) bilinen sınırlama olarak kalıyor.

### 1. parça C: GitHub Actions (CI)

- **Ne yapıyor?** Her push'ta ve pull request'te GitHub, projeyi temiz bir makinede kurup
  denetliyor. Üç ayrı iş var:
  1. Kod denetimleri ve testler: ruff, biçim denetimi, mypy ve uzun süre testi dışındaki bütün
     testler.
  2. T-34, yani 10 MB süre testi. Uzun sürdüğü için ayrı bir işte çalışıyor. En düşük, ortanca
     ve en yüksek süre her durumda loga yazılıyor.
  3. Docker: imaj oluşturuluyor ve belgelenen güvenlik kısıtlarıyla çalıştırılıyor. Sağlık ucu
     yanıt verene kadar en çok 60 sn bekleniyor (sabit bekleme yok). Ardından rehberin 7 satırı
     yükleniyor, raporun en yüksek puanı (80,50) ve CSV kanıt tablosu denetleniyor ve konteyner
     düzgün kapatılıyor.
- **Güvenlik:** Kullanılan iki hazır GitHub eylemi (checkout ve setup-python) sürüm adıyla değil,
  değiştirilemeyen commit kimliğiyle sabitlendi. İşlerin depoya yalnızca okuma izni var ve hiçbir
  gizli anahtar kullanılmıyor. Bağımlılıklar `constraints.txt`'teki sabit sürümlerle kuruluyor.
  Python sürümü yereldeki ve Docker'daki ile aynı: 3.14.7.
- **Her işin süre sınırı var** (20 dk). Takılan bir iş sonsuza kadar çalışmıyor.
- **Docker işi yerelde de denendi.** Adımlar farklı konteyner ve volume adlarıyla bu makinede
  çalıştırıldı ve hepsi geçti. GitHub'daki gerçek sonuç, proje sahibi push yaptıktan sonra
  birlikte kontrol edilecek.


### 2. parça, 1. adım: arayüz için okuma uçları (27 Aralık 2026)

- **Neden?** Web arayüzünün sayfaları, 10 MB'lık bir analizde bile 25 MB'lık raporu indirmeden
  açılmalı. Bu yüzden arayüz, veritabanındaki sonuçlardan yalnızca gösterdiği kadarını okuyan
  yeni uçlar kullanıyor. Hepsi yalnızca okuyor; analiz, korelasyon, risk ve rapor kodu değişmedi,
  hiçbir puan yeniden hesaplanmıyor.
- **Yeni uçlar:** bütün analizlerin olay grupları (puana göre, sayfalı), tek bir olay grubunun
  ayrıntısı, bir analizin bulguları (sayfalı) ve tek bir bulgu (kanıtları sayfalı), sorunlu satırlar
  (sayfalı), raporun küçük bir önizlemesi ve güvenli ayar alanları. Ayrıntı ARCHITECTURE K-121'de.
- **Olay grubu başlığı** elle yazılmıyor: tek başına puanı en yüksek bulgunun açıklaması.
- **Zaman çizgisi** en çok 12 olay gösteriyor: ilk 6 ve son 6, arası sayıyla. İşaretler olay
  türüne değil önem derecesine ve sinyale bakıyor: severity 4 kritik, sıra bulgusunun kanıtı
  ışıklı, diğerleri boş daire.
- **Tekrarlanan analizler:** Aynı dosyanın aynı ayarlarla yeniden analizi Genel bakış'ta tek
  görünür; yalnızca en yenisi. Analizler sayfası hepsini gösterir.
- **Rapor önizlemesi** tam rapordan kesiliyor; bir kez hazırlanınca bellekte tutuluyor, çünkü
  tamamlanmış bir analizin sonucu değişmiyor. Son 8 analizin önizlemesi saklanıyor.
- **Ayarlar ucu** sunucu adresini, portu, veritabanı yolunu ve eklenti dosya yollarını vermiyor.
- **Ölçümle bulunan sorun:** İlk yazılan sorgu, bir olay grubunun kanıtlarını ararken kanıt
  tablosunun tamamını tarıyordu; veritabanına analiz eklendikçe yavaşlayacaktı. Sorgu, tablonun
  birincil anahtarından okuyacak şekilde yeniden yazıldı. 174 bin kanıtlı grupta olay grupları
  listesi yaklaşık 0,9 sn'den 0,3-0,5 sn'ye indi. Sayılar `docs/olcumler.md`'de.

### 2. parça, 2. adım: arayüzün iskeleti (27 Aralık 2026)

- **Ne var?** ProofTrail artık tarayıcıda da açılıyor: `python -m prooftrail` çalışırken
  `http://127.0.0.1:8000/`. Sayfalar aynı sunucudan geliyor; internetten hiçbir şey
  yüklenmiyor. Bu adımda menü, renkler, yazı tipleri, sözlük, güvenlik başlıkları ve boş, yükleniyor
  ve hata durumları var; sayfaların içeriği sonraki adımlarda.
- **Yazı tipleri** pakete kondu (Instrument Sans ve JetBrains Mono, ikisi de açık lisanslı; lisans
  metinleri ve indirildikleri adres `src/prooftrail/web/fonts/` içinde). Türkçe harfler tarayıcıda
  denendi.
- **Güvenlik:** Tarayıcıya "yalnızca bu sunucudan gelen dosyaları çalıştır, sayfanın içine
  yazılmış kodu çalıştırma, başka bir sitenin içinde açılma" diyen bir kural (CSP) her yanıtta
  gönderiliyor. Dosya adı, aktör gibi kullanıcıdan gelen metinler sayfaya her zaman düz yazı olarak
  konuyor, HTML olarak yorumlanmıyor. Bunun gerçekten işlediği gerçek bir tarayıcıyla
  (`scripts/ui_check.py`) gösterildi: sayfaya konan bir kod parçası ve `onerror` çalışmadı.
- **Hızlı sayfa geçişi:** Yazı tipleri bir yıl önbellekte tutuluyor, bu yüzden sayfa değişince
  yazı titremiyor. CSS ve JavaScript her seferinde "değişti mi?" diye soruluyor; değişmediyse
  yeniden indirilmiyor. Sayfalar ve veriler hiç önbelleğe alınmıyor. Sayfa değişirken kısa bir
  solma var; hareketi azaltma ayarı açık olan bilgisayarda kapalı.
- **Metinler** tek bir sözlük dosyasında (`web/js/sozluk.js`). İleride başka bir dil eklemek için
  yalnızca bu dosya çoğaltılır.
- **Docker imajında** da açıldığı denendi (ayrı bir deneme imajıyla; proje sahibinin imajına ve
  konteynerine dokunulmadı). CI'ın Docker işi de sayfayı, bir yazı tipini ve örnek dosyayı
  istiyor.

### 2. parça, 3. adım: Yeni analiz ve Olay grubu (27 Aralık 2026)

- **Yeni analiz:** Dosyayı kutuya bırakınca ya da "Örnek dosyayla dene"ye basınca yükleme
  başlar. Sayfa analizin gerçek durumunu her saniye sorar ve yalnızca gerçek durumları gösterir:
  Sırada, Analiz ediliyor, Tamamlandı ya da Başarısız. Uydurma yüzde yok. Bitince kaç olay grubu
  bulunduğu, en yüksek puan ve satırların hesabı yazar; "Olay grubunu aç" düğmesi grubun
  sayfasını açar. Hatalarda (boş dosya, büyük dosya, sıra dolu…) ne olduğu ve ne yapılacağı yazar.
- **Olay grubu:** Başlık, puan, olayların zaman çizgisi ve bulgular. "Bir sinyali çıkar"
  düğmeleri puanın nasıl değişeceğini gösterir; bu sayılar hesaplanmaz, motorun daha önce
  hesapladığı "olmasaydı" puanlarıdır. Özet, Analiz ve Kanıt sekmeleri aynı grubun üç ayrıntı
  seviyesidir. 174 bin olaylı bir grupta bile sayfa yalnızca ilk 6 ve son 6 olayı ister
  (yaklaşık 4 KB), büyük raporu indirmez.
- **Proje sahibinin tarayıcı denemesinden sonra (1280x585 ekranda bulundu):** sinyal düğmeleri
  puanın hemen altına taşındı; kısa ekranda Yeni analiz sayfası küçülüyor, böylece "Örnek
  dosyayla dene" kaydırmadan görünüyor; sol menü geniş ekranda sabit kalıyor.
- **Proje sahibinin isteğiyle:** ekran renkleri biraz aydınlatıldı ve amber ışık biraz
  güçlendirildi. En parlak yerde bile yazıların okunurluğu ölçüldü (en düşük 5,00:1; sınır
  4,5:1). Yazıcıdan çıkan görünüm değişmedi. "Neden önemli?" cümleleri artık en yüksek puanlı
  bulgudan başlıyor; raporun kendisi değişmedi. Sekmede küçük bir simge (favicon) var.

### 2. parça, 4. adım: Genel bakış, Olay grupları, Analizler (27 Aralık 2026)

- **Genel bakış:** En yüksek riskli beş olay grubu ve son beş analiz. Aynı dosya aynı ayarlarla
  yeniden yüklendiyse yalnızca en yeni analizin grupları sayılır; o zaman "Tekrarlanan analizler
  gizli" yazar ve Analizler'e bağlantı verir.
- **Olay grupları:** Bütün gruplar, en yüksek puandan, yirmişer yirmişer ("Daha fazla göster").
  Her satırın sağındaki küçük iz en çok altı işaret gösterir; daha uzun gruplarda ilk üç ve son
  üç işaretin arasında kaç olayın gizlendiği yazar.
- **Analizler:** Bütün analizler, tekrarlar dahil. Bir analiz açılınca yüklenen satırların hesabı
  görünür: yeni olay, daha önce kayıtlı, tekrar, çakışan (kırmızı kesik kenarlı boş kutu) ve
  geçersiz. 60 satıra kadar her satır bir kutu, daha fazlasında orantılı tek şerit; küçük pay da
  görünür kalır. Yanında sorunlu satırların numarası ve nedeni yazar.

### 2. parça, 5. adım: Bulgular, Raporlar, Ayarlar (27 Aralık 2026)

- **Bulgular:** Üstte analiz seçilir. Soldaki listeden bir bulgu seçilince sağda açıklaması,
  tek başına puanı, dayandığı olaylar (kanıt ve bağlam; ellişer ellişer), onu üreten eklentinin
  adı ve sürümü (Ayarlar'a bağlantıyla) ve başka bulgularla bağlantısı görünür.
- **Raporlar:** Aynı raporun üç katmanı: yönetici özeti, teknik analiz, doğrulama. Metinler
  raporun kendi cümleleridir. Sağda tam JSON rapor ve beş CSV tablosu indirilebilir. Büyük bir
  analizde ilk açılış birkaç saniye sürer (önizleme hazırlanır), sonra hemen açılır.
- **Ayarlar:** `config.toml`'daki değerler yalnızca okunur: kural eşikleri, sınırlar, etkin
  eklentiler, risk seviyelerinin sınırları, adres ve ayarların parmak izi.
- **Açılış süreleri** 10 MB'lık analizde ölçüldü (`docs/olcumler.md`): çoğu sayfa 0,5-2 sn'de
  açılıyor; hiçbiri büyük raporu indirmiyor.

### 2. parça, düzeltmeler: menü, analiz seçimi, kaydırma çubukları (27 Aralık 2026)

Proje sahibi sayfaları gerçek Chrome'da, 1280x585 civarı bir ekranda gezdi ve şunları buldu:

- **Sol menü** kısa ekranda kendi kaydırma çubuğunu gösteriyordu. Artık kısa ekranda boşlukları
  küçülüyor ve 1280x520'de çubuksuz sığıyor. Daha kısa ekranda menü yine kaydırılabiliyor.
- **Aynı adlı analizler** ayırt edilemiyordu. Bulgular ve Raporlar'da düğmeler yerine tek bir
  açılır liste var: "guide_7rows.csv, 27 Aralık 2026, 18:00", en yeni üstte. Ad ve dakika
  aynıysa saniye de yazılır. Genel bakış'taki son analizlerde de tarih ve saat görünür.
- **Kaydırma çubukları** koyu temaya uyar: ince ve soluk renkli, yatay olanlar da.
- **Bulgular'daki kanıt tablosu** 1280 genişlikte kaydırmadan sığar; "Severity" başlığı
  kesilmez. 390 px'te tablo kendi kutusunda kayar.

### 2. parça, aydınlatma: yalnızca amber ışık güçlendi (27 Aralık 2026)

3. adımdaki "genel aydınlık biraz artsın" isteği yanlış anlaşılmıştı: zemin, menü, yüzey,
çizgi ve soluk metin açılmıştı. Proje sahibinin istediği yalnızca amber ışığın güçlenmesiydi.
Bu renkler ilk değerlerine döndü (#17181A, #121315, #202122, #34332F, #A8A194). Düğme yeri,
sabit menü gibi diğer düzeltmeler yerinde kaldı.

- **Tek ışık, iki katman:** Her sayfada aynı merkezli parlak bir orta ve geniş bir hale var.
  Merkez sayfaya göre bir öğeye bağlı: başlık, açık analizin sağ üstü, bulgunun puanı, rapor
  kâğıdının üstü, dosya kutusunun üstü, Olay grubu'nda puan ile son olayın arası. Ekran
  boyutu ya da içerik değişince merkez yeniden hesaplanır.
- **Işıldayan öğeler:** büyük amber puanlar, izdeki dolu amber nokta (listelerde küçük
  nokta), "Yeni analiz başlat" ve menüde seçili sayfa.
- **Olay grubu'nda Sıra çıkarılınca** lamba, puanın ve noktanın ışıltısı birlikte söner.
- **Okunurluk:** Işığın üstündeki her yazının kontrastı ölçüldü. İki soluk yazı 4,5:1'in
  altında kaldı (Olay grubu'ndaki puan notu 3,85, Raporlar'daki sekmeler 3,95). Işık kısılmadı;
  bu iki yazı #C9C1B0 oldu. Şimdi en düşük değer 4,64:1.
- **Yazıcıda** ışık ve ışıltı yok.

### 2. parça, üç rötuş: kutulara ışık, Analizler'de lamba, ince çizgiler (27 Aralık 2026)

- Bulgular'daki ayrıntı kutusuna ve Analizler'de açık analizin kutusuna üst kenardan hafif bir
  ışık düşüyor. Bu ışık tasarımda vardı, önceki istekte yazılmamıştı. Kutulardaki en düşük yazı
  kontrastı 5,45:1; renk değiştirmek gerekmedi.
- Analizler'de lambanın merkezi sağ köşede kalıyordu ve ışığın yarısı ekran dışına taşıyordu.
  Merkez artık aynı yükseklikte, yatayda içerik alanının %70'inde.
- İnce ayırıcı çizgiler ışığın altında kayboluyordu. Ekranda yarı saydam açık bir çizgi
  kullanılıyor; yazıcıda çizgiler eski düz renkte kalıyor.

### 2. parça, logo (27 Aralık 2026)

ProofTrail'in artık bir logosu var. Bir iz aşağıdan başlıyor, P harfini çiziyor ve yanan bir
ışıkta bitiyor: kanıtın izini sürüp sonuca varmak. Logo sol menüde ve Yeni analiz sayfasında
adın solunda duruyor; tarayıcı sekmesindeki simge de aynı çizim. Taslakları Claude (sohbet)
çizdi, proje sahibi üç seçenekten birini seçti, uygulamayı Claude Code yaptı. Ekran okuyucu
adı zaten okuduğu için logoyu ikinci kez okumaz.

### 3. parça: bir dosyanın sonucu yalnızca o dosyaya bağlı (K-123) (27 Aralık 2026)

Proje sahibi gerçek kullanımda bir sorun buldu. Rehber dosyası yüklüyken t39 dosyası
yüklendiğinde, t39'daki kritik E05 olayı daha önce kaydedilmiş başka bir E05 ile "çakıştı"
ve analize girmedi. Sonuç 91,00 yerine 80,50 çıktı. Yani aynı dosya, veritabanında daha önce
ne olduğuna göre farklı sonuç veriyordu.

Artık bir olayın kimliği yalnızca numarası (event_id) değil, numarası ve içeriğidir:

- **Başka dosyada aynı numara, farklı içerik:** İki olay da saklanır. Yeni dosyanın analizi
  kendi olayını kullanır; eski olay ve eski raporlar değişmez. Bu durum uyarı olarak yazılır.
- **Aynı numara, aynı içerik:** Olay yeniden kullanılır, kayıt artmaz.
- **Aynı dosyada aynı numara, farklı içerik:** Hangisinin doğru olduğu bilinmediği için yine
  analize girmez. Ama özellikle severity 4 bir satır dışarıda kaldıysa artık açıkça gösterilir.

Veritabanı dosyasının yapısı değişti (şema sürümü 2). Eski dosyayla ProofTrail açılmaz.
Dosyaya dokunmaz, ne yapılacağını yazar: dosyayı kenara alıp yeniden başlatmak (Docker'da yeni
bir volume). Taşıma betiği yazılmadı, çünkü henüz bir sürüm yayımlanmadı ve veritabanında
yalnızca deneme verisi var.

**Raporda (K-123, 3. adım):** Sayaçlara `variant_events` eklendi. Bu, numarası daha önce başka
içerikle kaydedilmiş yeni olayların sayısıdır ve toplama girmez, çünkü bu olaylar zaten
`new_events` içinde. Yönetici özeti üç yeni cümle yazabilir: bir kimliğin bu dosyada başka içerikle
geldiğini, aynı dosyada çakışan kimlikleri ve severity 4 bir satırın analize girmediğini ("Dikkat").
Kimlik çoksa yalnızca sayı ve ilk 5 kimlik yazılır, tam liste doğrulama bölümündedir. Sorunlar CSV'sinde
`severity` sütunu ve `id_reuse` satırları var. Raporun ayrı bir şema sürüm numarası yok; bu yüzden
artırılacak bir sürüm de yoktu.

**Arayüzde (K-123, 4. adım):** Uyarılar dört yerde görünür:

- *Yeni analiz* sonucunda, olay grubu çıkmasa bile.
- *Genel bakış*'ta, son analizin uyarıları başlığın hemen altında.
- *Olay grubu*'nda, aktörü ve varlığı o grupla aynı olan ama analize girmemiş satırlar varsa.
- *Analizler*'de, açılan analizin yanında.

"Dikkat" satırları amber çizgi ve amber yazıyla öne çıkar. Bunlar severity 4 olup çakışma ya da
geçersiz bir alan yüzünden analize girmeyen satırlardır. Kırmızı kullanılmaz, çünkü bu bir hata
değil. Analizler'deki satır kutularında "yeni sürüm" için yarısı dolu yeni bir kutu var: olay yenidir
ama aynı kimlik daha önce başka içerikle kaydedilmişti. Raporlar sayfası yönetici özetindeki
uyarıları da aynı biçimde gösterir. Aynı kimliğin iki sürümü arayüzde hiçbir yerde yan yana
gelmez, çünkü bir analizde her kimliğin tek sürümü vardır. Bu yüzden kısa içerik hash'i
eklenmedi.

### 3. parça: iki yeni kural için kararlar (K-124, K-125) (27 Aralık 2026)

Rehberdeki olaylar üç kaynaktan geliyor: giriş (auth), uygulama (app) ve dosya (file). Ama
üç kuralımızın ikisi yalnızca girişlere bakıyordu. İki yeni kural eklenecek. Bu adımda yalnızca
kararlar ve beklenen sonuçlar yazıldı, kod yazılmadı.

- **Toplu dosya değişikliği:** Aynı kullanıcı aynı varlıkta bir dakika içinde 20 ya da daha
  fazla dosya değiştirdiyse bulgu çıkar. Bu bir saldırı olduğu anlamına gelmez. Yedekleme,
  güncelleme ya da eşitleme de aynı izi bırakır; rapor bunu açıkça yazar. Aynı satırın kopyası
  bir kez sayılır, yani 19 değişiklik ve bir kopya bulgu üretmez.
- **Kaynaklar arası tırmanma:** Aynı kullanıcı ve varlıkta, 5 dakika içinde, en az üç farklı
  kaynaktan gelen olayların önem derecesi her adımda yükseliyorsa bulgu çıkar; örneğin giriş 1,
  uygulama 2, dosya 3. Kaynakların sırası önemli değildir. "AUTH" ile "auth" aynı kaynak
  sayılır; raporda dosyadaki yazım kalır. Aradaki önemsiz olaylar diziyi bozmaz.

Birden çok dizi mümkün olduğunda bir olay yalnızca bir dizide kullanılır. Seçim her zaman
aynı sonucu verir; satırların sırası onu değiştirmez. Bütün olası dizileri değil, olay
paylaşmayan dizileri arıyoruz. Program bitirdiğinde kalan olaylardan yeni bir dizi kurulamaz.
İlk plandaki seçimde bir eksik vardı: bazı ayrık diziler kaçıyordu. Bunu sohbetteki Claude
buldu; düzeltme yöntemini proje sahibi istedi.

Hız: 10 MB'lık, kötü niyetle hazırlanmış bir dosya bile programı kilitlememeli. Bu yüzden her
adımda yalnızca en fazla dört aday denenir ve bu adaylar özel bir ağaç yapısından hızlıca
okunur. İlk taslakta en zor dosya bu kuralda 8,5 sn sürdü.

Severity 0 (yalnızca bilgi) bir basamak sayılmaz. Bu yüzden 0 → 2 → 3 gibi bir dizi
bu kuralla yakalanmaz; bu da bilinen bir sınır.

Bilinen sınır: 1 → 2 → 3 tırmanması 81,00 alır, rehberdeki giriş senaryosu (80,50) bundan
düşük kalır. Ağırlıklar ve eşikler gerçek veriyle ayarlanmadı.

Dürüst not: yeni eşikler `config.toml`'a yazılabilsin diye `config.py`'nin değişmesi gerekiyor.
Ayarlar dosyası tanımadığı anahtarı reddediyor. Yani eşiği olan bir kural bugün çekirdeğe hiç
dokunmadan eklenemiyor. Eşiği olmayan bir kuralın yalnızca ayarla eklenebildiğini T-28 testi
gösteriyor. Analiz, korelasyon, risk ve rapor kodu değişmiyor.

### 3. parça: iki yeni kural yazıldı; "son kaynaklar" ağacı nasıl çalışıyor? (28 Aralık 2026)

İki kural artık çalışıyor: toplu dosya değişikliği (MassFileChange) ve kaynaklar arası
tırmanma (SourceEscalation). Rehber örneğinin ve öteki bütün örnek dosyaların sonuçları
değişmedi. Yalnızca raporun "kural seti" ve "ayarların parmak izi" satırları değişti, çünkü
artık beş kural ve dört yeni ayar var.

**Tırmanma kuralı neye bakıyor?** Bir dizinin sonundaki olaydan geriye doğru gider. Her
adımda daha düşük severity'li, daha önce olmuş ve kaynağı dizide henüz olmayan bir olay
arar. Bütün olaylara bakmak yavaş olurdu: kötü niyetle hazırlanmış 10 MB'lık bir dosyada
170.000 olayın hepsi aynı beş dakikada olabilir. Program her adımda bu olayların hepsini tek
tek dolaşsaydı dakikalarca takılırdı.

**Kısayol:** Her adımda yalnızca dört aday yeter: her kaynağın en son olayı, en son dört
kaynak. Nedeni şu: dizinin geri kalanında en çok üç olay, yani en çok üç kaynak var. Dört
kaynaktan en az biri boşta kalır ve onun en son olayı her zaman en az öteki kadar iyidir.

**Bu dört adayı hızlı bulmak için bir ağaç kullanıyoruz.** Örnek: aynı severity düzeyinde
sekiz olay, zaman sırasıyla:

```
sıra:    1     2     3     4     5     6     7     8
kaynak:  auth  app   auth  app   file  app   auth  app
```

Soru: "3 ile 8 arasında hangi kaynaklar en son görüldü?" Ağaç olayları ikişer ikişer, sonra
dörder dörder gruplar. Her grup kendi cevabını önceden bilir:

```
[1-8]
[1-4]           [5-8]: app(8), auth(7), file(5)
[1-2]   [3-4]: app(4), auth(3)   [5-6]   [7-8]
```

3-8 aralığının cevabı için yalnızca iki grubun cevabı okunur, [3-4] ve [5-8]: önce sonraki
grup, sonra önceki grup, görülen kaynak atlanır. Sonuç: app(8), auth(7), file(5). Altı olaya
tek tek bakmak yerine iki kutuya bakıldı. 170.000 olayda bile en çok 36 kadar kutuya
bakılır.

Bir olay bir dizide kullanılınca kutusu boşaltılır ve yalnızca onun üstündeki kutular (yine
yaklaşık 18 tane) yeniden hesaplanır. Böylece aynı olay ikinci bir dizide kullanılmaz.

**Ölçüm:** Bu kural tek başına, 10 MB'lık en zor dosyada (bütün olaylar aynı beş dakikada,
on kaynak, 47.000'den fazla dizi) yaklaşık 8 saniye sürdü. Hedef en çok 10 saniyeydi.
Ama böyle bir dosyanın tamamının analizi yaklaşık bir dakika sürüyor. Bunun nedeni kural
değil, bulunan 47.000 bulgunun gruplanıp veritabanına yazılması. Bunu bilinen sınır olarak
yazdık.

**Arayüz:** Yeni eşikler Ayarlar sayfasında görünüyor. Denetim betiği (ui_check) yeni örnek
dosyaları yükleyip Genel bakış, Olay grubu ve Bulgular sayfalarını gerçek bir tarayıcı
penceresinde açıyor. Puanların ve açıklamaların göründüğünü ve 20 olaylı izin sayfayı
taşırmadığını hem geniş ekranda hem telefon genişliğinde ölçüyor.

**Kısa başlıklar:** Yeni kuralların bulgu başlıkları kısaltıldı: "60 sn içinde 20 dosya
değişikliği." ve "240 sn içinde auth → app → file, severity 1 → 2 → 3." Tırmanmadaki süre,
ayardaki beş dakika değil, dizinin ilk ve son olayı arasında gerçekten geçen süredir. Puanın
hangi sinyalden geldiği başlıkta yazmıyor; Olay grubu sayfasının Analiz sekmesinde ve
raporun risk dökümünde yazıyor. Değişiklikler birkaç pencereye yayılmışsa "20" bütün bulgu
değil, en yoğun penceredir. Bu durumda başlık, başarısız giriş kuralındaki gibi bunu söyler:
"60 sn içinde 61 dosya değişikliği (en yoğun pencere; toplam 60 pencere)."

### Dış veri, ikinci tur: web hataları, yetki değişimi ve çift sayılan girişler

İlk denemede kurallarımız AIT-ADS'teki saldırı adımlarının hiçbirini görmedi. Sonuca bakıp
eşik oynatmadık. Bunun yerine verinin nasıl yazıldığına bakıp üç şeyi düzelttik.

- **Web hatası:** Bir tarama aracı web sunucusunda var olmayan adresleri saniyede onlarca kez
  dener. Sunucu her birine "bulunamadı" (404) der ve Wazuh her biri için bir uyarı yazar. Biz
  bu uyarıyı `web_error` olarak alıyoruz. Yeni kural, aynı kişi aynı makinede bir dakikada en
  az 30 web hatası alırsa bulgu üretir. Bir insan ya da bozuk bir sayfa dakikada birkaç hata
  üretir, bir izleme botu en çok altı tane. 30 bu ikisinin çok üstünde, tarama araçlarının
  çok altında.
- **Yetki değişimi:** `sudo` ve `su` artık "başarılı giriş" sayılmıyor, "yetki değişimi"
  sayılıyor. Bunu değerlendiren bir kural yazmadık, çünkü veride bunun yalnızca üç örneği var
  ve üçü de saldırı sırasında. Sakin dönemde karşılığı olmayan bir kural, yanlış alarm üretip
  üretmediği bilinmeden yazılmış olurdu.
- **Çift sayılan giriş:** Kullanıcı şifresini bir kez yanlış yazınca iki satır çıkıyor. Biri
  PAM'in "bu deneme başarısız" satırı, öteki Dovecot'un "bağlantı 1 başarısız denemeyle
  kapandı" özeti. Özet kendi içinde deneme sayısını ve süreyi söylüyor. O süredeki PAM
  satırlarının sayısı özetteki sayıya eşitse özeti giriş hatası saymıyoruz. PAM satırlarını
  hiç birleştirmediğimiz için iki gerçek deneme hiçbir zaman tek sayılmaz.

### Dış veri, üçüncü tur: tarama uyarısı (K-129) (28 Aralık 2026)

Ağdaki algılayıcılar (Suricata ve Wazuh) bazı trafiği kendileri "tarama" diye adlandırıyor.
Örneğin Suricata, Nmap'in web isteklerindeki tanıtıcıyı görünce "ET SCAN" sınıfından bir uyarı
yazıyor. Wazuh da SSH sunucusuna yarım bırakılan bağlantıları "tarama" grubuna koyuyor.
Dönüştürücü artık bu iki sınıfı tek tek imzalara bakmadan `scan_detected` olarak yazıyor.

Yeni kural tek bir uyarıyı bile yeterli sayıyor, çünkü eşiği aracın kendisi koymuş. Aynı kaynak
aynı makinede kaç tarama uyarısı almışsa hepsi tek bir bulgu oluyor. Puan yalnızca uyarının
önem derecesinden geliyor: Suricata'nın yüksek önemli uyarısı 52,50, Wazuh'un orta önemli
uyarısı 35,00 alıyor. Puanı yükseltmek için sıklık ya da sıra eklemedik.

Sınırı açık: internete açık bir sunucu her gün birçok kez taranır. Orada bu kural çok sık
tetiklenir ve gürültü olur. Test ağında sakin günlerde hiç tarama uyarısı yoktu, ama o ağ
internete açık değil, bu yüzden bu bize gerçek bir sunucu hakkında bir şey söylemiyor.

### Dış veri, üçüncü tur: servis hesabıyla yetki değişimi (K-130) (28 Aralık 2026)

Linux'ta bazı hesaplar insanlar için değil, programlar için vardır. Web sunucusu `www-data`,
veritabanı `mysql` ya da `postgres` hesabıyla çalışır. Bu hesaplarla kimse oturum açmaz, bu
yüzden onlarla `su` ya da `sudo` kullanılması beklenmez. Yeni kural bunu arıyor: değişikliği
yapan hesap ayardaki servis hesapları listesindeyse bulgu üretiyor. Listeyi bu veriye bakarak
değil, Debian'ın kendi sistem hesaplarından ve yaygın sunucu paketlerinden kurduk.

Bir bakım betiği ya da bir dağıtım aracı da bu izi bırakabilir; rapor bunu yazıyor.

Puan düşük çıkıyor: 17,50. Wazuh `su` ve `sudo` başarısını düşük önemli sayıyor ve bizim
kuralımız puanı yalnızca bu önem derecesinden alıyor. Puanı yükseltmek için önem derecesini,
sinyali ya da ağırlığı değiştirmedik. Bu yüzden bu bulgu, en yüksek gruplar arasında
görünmeyebilir; sınır belgelerde yazıyor.

Ayrıca bir okuma hatasını düzelttik. Wazuh `www-data:jhall` satırını ilk tireden bölüp
"www" ve "data:jhall" diye okuyordu. Linux kullanıcı adında tire olabilir ama iki nokta
olamaz; artık satırı iki noktadan bölüyoruz. Başarısız `su` ve `sudo` satırları ("sudoers'ta
yok", "yanlış şifre") artık yetki değişimi sayılmıyor.

### Aynı makinede başka gruplar (K-131) (28 Aralık 2026)

ProofTrail olayları kişi ve makine çiftine göre gruplar: aynı kişi, aynı makine. Ama bir
saldırıda farklı adımlar farklı kimliklerle görünebilir. Örneğin bir web taraması bir IP
adresinden gelir, birkaç dakika sonra aynı makinede `www-data` hesabı kullanıcı değiştirir.
Bunlar iki ayrı gruptur.

Olay grubu sayfasında artık "Aynı makinede başka gruplar" bölümü var. Aynı analizde, aynı
makinede, 24 saat öncesine ve sonrasına kadar görülen, başka bir kişiye ait grupları listeliyor.
En yakın beş grup gösteriliyor, fazlası sayıyla yazıyor. Her satırda saat, kişi, başlık, puan
ve aradaki süre var.

Bu bir bağlantı iddiası değil. Sayfa bunu açıkça yazıyor: "Bağlantılı olduğu kanıtlanmış
değildir, yalnızca aynı makinede görülmüştür." Bir posta sunucusunda birbirini tanımayan
yüzlerce kullanıcı olabilir. Bu yüzden grupları birleştirmiyoruz ve puanları değiştirmiyoruz;
yalnızca bakan kişinin görmesini kolaylaştırıyoruz. Rapor da değişmedi.

### Olay grubu sayfasında küçük düzeltmeler (K-132) (28 Aralık 2026)

- Aynı makinede başka gruplar varsa, puanın hemen altında "Aynı makinede 7 grup daha var"
  gibi bir bağlantı çıkıyor. Tıklayınca sayfa aşağıdaki listeye iniyor.
- Yeni olay türleri artık Türkçe adlarıyla görünüyor: "Web hatası", "Tarama uyarısı",
  "Yetki değişti". Kaynaktaki ham ad (`web_error` gibi) altta küçük yazıyla duruyor.
- "Ayrıcalık değişikliği" yerine her yerde "yetki değişikliği" yazıyor. Bulgu başlığı
  değiştiği için kuralın sürüm numarası da arttı; puanlar ve bulgular aynı kaldı.

### Son sınav: daha önce hiç bakılmamış üç senaryo (K-133) (28 Aralık 2026)

- Önce kurallar, eşikler, dönüşüm ve ölçüm yöntemi donduruldu, yani sonuca göre
  değiştirilmeyecekleri kayda geçti. Sonra her senaryo için tahmin yazıldı. Dosyalar ancak
  bundan sonra açıldı.
- Üç senaryonun üçünde de 10 aşamadan aynı 4'ü yakalandı: servis taraması, WordPress
  taraması, dizin taraması ve yetki yükseltme. Kanıtlar tek tek okundu ve gerçekten o
  aşamaya ait çıktı. Saldırısız 6 günde hiç alarm çıkmadı.
- Bu iyi bir sonuç, ama sınırı da var: sekiz senaryonun hepsi aynı saldırı betiğiyle
  üretilmiş. Başka araçlarla yapılan bir saldırıda aynı sonucun çıkacağını göstermez.
  Ayrıca saldırısız günlerde hiç tarama ve servis hesabı hareketi olmadığı için yeni iki
  kuralın gereksiz alarm üretip üretmediği ölçülemedi.

### Başka araçlarla yapılmış saldırılar: CAM-LDS (K-134) (29 Aralık 2026)

- Bu kez başka bir veri setinde, başka araçlarla yapılmış yedi saldırı zincirine bakıldı.
  Kurallar değiştirilmedi.
- **İyi haber:** web taramasını ve tarama uyarılarını yakalayan iki kural, nikto ve ffuf
  adlı iki farklı aracı da yakaladı. Tarama uyarısı kuralı, bir parola deneme aracının
  (hydra) SSH denemesini de gördü.
- **Asıl sınır:** saldırıların çoğu, izleme sisteminin (Wazuh) hiç görmediği makinelerde
  oldu. Bir senaryoda izleme sistemine hiçbir makine bağlı değildi. Bu yüzden 145 adımın
  117'sinde incelenecek bir iz yoktu. Parola denemelerinin giriş kurallarıyla
  yakalanıp yakalanmadığı bu yüzden ölçülemedi.
- **Öğrenilen:** bir kural (servis hesabıyla yetki değişikliği), saldırganın kendi açtığı
  ya da parolasını ele geçirdiği bir insan hesabıyla yapılan sudo'ları göremedi. Bu bilinen
  bir sınırdı; burada 11 adımda karşımıza çıktı.
- Bu veride normal kullanıcı davranışı olmadığı için gereksiz alarm oranı ölçülemez.

### Aracı atlayıp günlüğü doğrudan okumak (K-135) (29 Aralık 2026)

- Önceki denemede saldırı izlerini Wazuh adlı izleme aracından okumuştuk. Wazuh'un
  bağlı olmadığı makineleri hiç görememiştik. Bu kez makinelerin kendi günlüklerini
  doğrudan okuyan küçük bir dönüştürücü yazıldı: giriş denemeleri, yönetici yetkisi
  kullanımı ve web hataları. Kurallar değişmedi.
- **Kazanılan:** parola deneme aracının (hydra) SSH denemeleri artık giriş kurallarıyla
  yakalandı. Saldırganın bulduğu parolayla yaptığı giriş de "başarısız girişlerin ardından
  başarılı giriş" diye işaretlendi. Wazuh'un görmediği makinelerden yeni izler geldi.
- **Kaybedilen:** ağ cihazının (Suricata) uyarıları günlükte yok. Ağdan görülen
  indirmeler ve tarama uyarıları kayboldu.
- **Hâlâ görülemeyen:** posta sunucusuna yapılan parola denemesi. İzi posta sunucusunun
  kendi günlüğünde; bu dönüştürücü o biçimi henüz okumuyor.
- Sonuç olarak iki yol birbirini tamamlıyor: biri makinelerin içini, öteki ağı görüyor.

### Görünmez karakterler (K-137) (29 Aralık 2026)

- Bir dosyadaki ad ya da kimlik, ekranda görünmeyen karakterler içerebilir. Örnek: "alice"
  ile "ops" arasında bir boş karakter (NUL), sıfır genişlikli bir boşluk ya da yazının
  yönünü çeviren bir işaret. Bunlar bugüne kadar uyarısız kabul ediliyordu; ekranda
  "aliceops" gibi görünüyordu.
- Satır yine reddedilmiyor. Reddedilseydi, bir olay böyle bir karakterle analizden
  kaçırılabilirdi. Değer olduğu gibi saklanıyor ve analize giriyor; puanlar değişmiyor.
- Değişen yalnızca gösterim. Ekranda ve raporda değer `alice\x00ops` gibi görünür
  biçimde yazılıyor ve bir bilgi notu çıkıyor.
- Not suçlamıyor: bu karakterler bazı dillerde ve sistemlerde olağan, yani tek başına bir
  sorun göstermez.
- Görünmez karakteri olmayan değerler hiç değişmiyor. `SIRKET\idil` olduğu gibi kalıyor.

### Rapor bellek sınırı (K-138) (29 Aralık 2026)

- Rapor her istendiğinde veritabanından yeniden kurulur. Çok bulgulu bir analizde bu iş çok
  bellek ister. 1.500 grupta, her grupta 24 kritik olay ve 37.500 bulgu varken JSON rapor 40 MB
  tuttu ve 305 MiB bellek kullandı.
- Önce bellek azaltıldı, rapor tek bayt değişmedi. Veritabanı satırları daha hafif biçimde
  okunuyor ve rapor doğrudan bayt olarak yazılıyor. Aynı rapor 222 MiB kullanıyor.
- Sonra bir sınır kondu: rapor kurulmadan önce kaç satır okuyacağı sayılır ve bellek tahmin
  edilir. Tahmin `max_report_mb`'yi (512) aşarsa rapor kurulmaz; makine donmaz.
- Mesaj neden boş vaat vermiyor: CSV tablosu da aynı veriyi okuyor ve JSON'un %82-87'si kadar
  bellek istiyor. Bu yüzden mesaj "CSV'yi deneyin" demiyor. Olay grupları ve bulgular
  sayfaları veriyi sayfa sayfa okuduğu için bu analizde de çalışıyor; mesaj bunu söylüyor.
- 512 nereden geliyor: ölçüm sırasında 4 GB'lık makinede en az 2,3 GB boş bellek vardı. 1 GB
  pay ve aynı anda çalışabilecek bir analiz için yer bırakıldı. Belleği daha çok olan bir
  makinede bu değer büyütülebilir.

### Yeni hesabın yetki kullanması (K-139) (29 Aralık 2026)

- Yeni kural NewAccountPrivilege şunu arar: bir hesap açılıyor ve aynı makinede bir saat
  içinde ilk kez yönetici yetkisi kullanıyor (sudo ya da su).
- Neden: kendine hesap açan bir saldırgan onu dakikalar içinde kullanır. CAM-LDS'in
  scenario_1'inde webadmin hesabı açıldıktan 2 dk 38 sn sonra sudo kullandı.
- Neden yanlış alarm verebilir: yeni bir çalışana hesap açılıp hemen sudo verilmesi ya da
  bir kurulum betiği de aynı sırayı üretir ve aynı puanı alır (dönüştürücünün verdiği
  severity 3 ile 81,00, yüksek). Kural niyeti
  değil sırayı görür; bulgunun metni bunu söylüyor.
- Ne sayılmaz: hesap açılmadan önceki yetki kullanımı, başka makinedeki kullanım, bir saatten
  sonraki kullanım, başarısız sudo.
- Ayar kimliği (`config_hash`) değişti, çünkü yeni bir ayar ve yeni bir eklenti eklendi.
  Eski sekiz kural aynı kaldığı için eski ölçümler geçerli; onlar eski kimlikle anılıyor.
- Sınama sonucu (iki yeni çalıştırma, tahmin önceden commit edildi): hesabın açıldığı
  çalıştırmada kural bir bulgu verdi (webadmin, 81,00); SSH anahtarının eklendiği çalıştırmada
  bulgu yok. Tahminin bir kısmı tutmadı: ilk sudo adımı "yakalandı" sayılmadı. Sebep, hedef
  makinenin saatinin saldırı makinesinden yaklaşık 1 saniye geride olması; sudo satırı iki adım
  arasındaki boşluğa düşüyor. Ölçüt değiştirilmedi, sonuç olduğu gibi yazıldı.

### Bulgu metninde puan yazmıyor (K-140) (30 Aralık 2026)

- NewAccountPrivilege'in "Neden önemli?" cümlesi "aynı puanı alır (81,00, yüksek)" diyordu.
  Puan, olayların severity değerinden hesaplanır. Hesap açma olayı severity 4 ile gelirse
  sayfada 88,00 görünür; cümle ise 81,00 derdi. İki yer birbirini yalanlardı.
- Sayı cümleden çıktı; cümle yalnızca "aynı puanı alır" diyor. Puanı sayfa gösteriyor.
- Bulgular ve puanlar değişmedi. Metin değiştiği için kuralın sürümü 1.1.0 oldu.

### README ve lisans (30 Aralık 2026)

- README projeyi ilk kez görene ne olduğunu, nasıl kurulduğunu ve neyi yapmadığını anlatır.
  Ayrıntılar başka belgelerde; README onlara bağlantı verir.
- Kurulum komutları temiz bir kopyada gerçekten çalıştırıldı: Python ile de Docker ile de
  örnek dosya 80,50 verdi.
- Görseller yalnızca uydurma (sentetik) veriden çekildi. Sayfanın adresi görüntüye girmesin
  diye menünün altındaki küçük not gizlendi.
- Proje MIT lisansıyla dağıtılır: herkes kullanabilir, değiştirebilir; telif yazısı korunur.

### README'nin yeni girişi (30 Aralık 2026)

- README artık küçük bir hikâyeyle başlıyor: 61 satırlık bir gece ve ProofTrail'in o geceden
  çıkardığı 6 olay grubu. Bu örnek dosya depoda; yükleyen herkes aynı sonucu görür.
- Metindeki her sayı dosyayla karşılaştırıldı. Saatlerdeki ve satır numaralarındaki küçük
  farklar düzeltildi.

### İngilizce README (30 Aralık 2026)

- README'nin İngilizcesi `README.en.md`'de. Arayüz ve öbür belgeler Türkçe kaldı; İngilizce
  metin bunu başta söylüyor.
- Küçük bir test iki dosyayı karşılaştırır: başlıklar, komutlar, sayılar ve bağlantılar aynı
  olmalı. Biri değişip öteki unutulursa test kırılır.

### 0.1.0 hazırlığı (30 Aralık 2026)

- Sürüm artık `0.1.0`. Docker etiketi de `prooftrail:0.1.0`.
- Üç yeni belge: `SECURITY.md` (neyi koruyoruz, neyi korumuyoruz, açık nasıl bildirilir),
  `TEST_REPORT.md` (hangi komut ne sonuç verdi, neyi test etmedik), `CHANGELOG.md` (0.1.0'da
  neler var, bilinen sınırlar).
