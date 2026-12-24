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
- **Python 3.12, FastAPI, SQLite + SQLAlchemy (K-20):** FastAPI gelen veriyi kendisi
  doğruluyor ve API belgesini otomatik üretiyor. SQLite ayrı bir sunucu istemiyor, tek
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

