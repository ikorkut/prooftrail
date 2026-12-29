# Dış sentetik veriyle deneme: AIT Alert Data Set

> **Bu sonuçlar nasıl okunmalı (önce bunu okuyun).** AIT-ADS'in bütün senaryoları aynı
> saldırı betiğini kullanıyor: aynı araçlar (Nmap, dirb, WPScan, aynı web kabuğu, aynı yetki
> yükseltme adımları), çoğu zaman aynı kelime listesiyle (dirb'in web hatası sayısı üç
> senaryoda 4.123, 4.127 ve 4.127). Bir izin "beş senaryoda tekrar etmesi", aynı betikte tekrar
> etmesi demektir. Bu yüzden buradaki iyi bir sonuç, farklı araç ya da yöntem kullanan
> saldırılarda da çalışacağını kanıtlamaz. Son sınav senaryoları da büyük olasılıkla aynı
> betiği kullanıyor; orada da iyi sonuç bunu kanıtlamaz.
>
> **Büyük gruplar yüklenemez.** wheeler ve wilson'da dirb aşaması yaklaşık 390 bin web hatası
> üretiyor (387.515 ve 395.054 kanıtlı tek grup). Bu aşamanın CSV'si 10 MB yükleme sınırını
> aşar; üründe tek dosya olarak yüklenemez. Bu senaryolardaki ölçümler dönüştürücü ve analiz
> çekirdeğiyle bellekte yapıldı, web arayüzünden değil. Böyle bir grubun JSON raporu kabaca
> 80 MB olurdu (7.068 kanıtta 1,46 MB'tan orantıyla, ölçülmedi).

## Kaynak, lisans ve atıf

- Veri: AIT Alert Data Set (AIT-ADS), sürüm 1, Zenodo kaydı 8263181
  (https://zenodo.org/records/8263181). `ait_ads.zip`, 96.202.946 bayt, md5
  `43db6b1f0996e0024befd617706c50e9`; `labels.csv`, md5 `60ff33796c77fd2136c4d1a4bc841bd9`.
- Lisans: Creative Commons Attribution 4.0 (CC BY 4.0). Veri depoya girmez; yalnızca
  `data/external/` altında durur ve bu klasör git dışıdır.
- Kaynağın istediği atıf:
  1. Landauer, M., Skopik, F., Wurzenberger, M. (2024): *Introducing a New Alert Data Set for
     Multi-Step Attack Analysis.* Proceedings of the 17th Cyber Security Experimentation and
     Test Workshop.
  2. Landauer, M., Skopik, F., Frank, M., Hotwagner, W., Wurzenberger, M., Rauber, A. (2023):
     *Maintainable Log Datasets for Evaluation of Intrusion Detection Systems.* IEEE
     Transactions on Dependable and Secure Computing, 20(4), 3466–3482.
- Veri sentetiktir: test ağında üretilmiş Wazuh, Suricata ve AMiner uyarıları. Kişi adları
  da senaryonun parçasıdır.

## Yöntem

- Senaryolar baştan ayrıldı: **geliştirme = russellmitchell**, **son sınav = fox**. fox'un
  uyarıları dönüştürücü ve kurallar kesinleşene kadar açılmaz, sonra bir kez kullanılır.
- Dönüşüm kuralları K-126'da (ARCHITECTURE.md) yazılı ve ilk çalıştırmadan önce sabitlendi.
- Eşikler değiştirilmez. Eksik bulunursa nedeni anlaşılır, düzeltilir, sonra fox'ta sınanır.
  Kötü sonuç da olduğu gibi yazılır.
- Her parça ayrı bir analizdir, ayrı ve geçici bir veritabanında çalışır.

## Etiketlerin söyledikleri ve söylemedikleri

`labels.csv` her saldırı aşaması için yalnızca senaryo, aşama adı, başlangıç ve bitiş
zamanını verir. Hangi uyarının saldırıya ait olduğunu, hangi hostun ya da IP'nin
etkilendiğini, aralığın dışında iz kalıp kalmadığını söylemez. Sakin dönemin temiz olduğunu
da söylemez; olağan kullanıcı davranışı da uyarı üretir. Bu yüzden yüzde olarak hassasiyet
ya da duyarlılık verilmez. Sonuçlar iki ayrı ölçütle verilir:

- **Otomatik ölçüt:** Bir aşamanın zaman aralığında kanıt olayı bulunan bir olay grubu varsa
  aşama "yakalandı" sayılır.
- **Elle okuma:** Her eşleşmenin kanıt olayları okunur. Aynı aralıktaki olağan bir olay
  yakalama sayılmaz. Her aşama için kararın nedeni bir cümleyle yazılır.

## Çalıştırmadan önce tahmin (K-126 dönüşümüyle, mevcut beş kural ve eşiklerle)

Bu bölüm ilk çalıştırmadan önce yazılıp commit edildi. Sonradan değiştirilmez.

- **CriticalSeverity:** Sessiz kalır. russellmitchell'de Wazuh seviyesi en çok 11, Suricata
  ise hiçbir zaman 4'e eşlenmiyor; severity 4 olay yok.
- **MassFileChange:** Sessiz kalır. Veride `file_changed` karşılığı yok; Wazuh'un dosya
  bütünlüğü (syscheck) uyarısı hiç geçmiyor.
- **FailedLoginBurst:** Saldırı parçalarında büyük olasılıkla bulgu yok. Parola kırma (John)
  ele geçirilen hash'ler üzerinde çevrimdışı yapılıyor ve giriş hatası bırakmıyor. Sakin
  dönemlerde, özellikle öğleden sonra ve uzun sakin dönemde, kullanıcıların Dovecot ve PAM
  giriş hatalarından birkaç yanlış alarm bekliyorum. Kopyalar atıldığı için bu sayı ham
  veriye göre üçte bire iner.
- **FailedThenSuccessfulLogin:** Yanlış alarmların asıl kaynağı bu kural olur. Şifresini
  yanlış yazıp sonra giren kullanıcı tam bu izi bırakır. Saldırı 2'nin dnsteal aralığında
  yüzlerce olağan Dovecot girişi var. Orada bir bulgu çıkarsa otomatik ölçüt onu "yakalandı"
  sayar, elle okumada "sayılmaz" olur.
- **SourceEscalation:** Büyük olasılıkla sessiz kalır. Saldırganın IP'si intranet
  sunucusunda yalnızca "web" türünden uyarı bırakıyor (Wazuh'un 400 hataları ve AMiner'in
  Apache erişim uyarıları). Suricata uyarıları sensörün IP'sine yazılıyor, yani başka bir
  asset'e. Privilege escalation adımında sudo (auth, severity 1) ve audit uyarıları var ama
  audit'in actor'u `unknown:<id>` olacak. Üç ayrı kaynak türü aynı actor ve asset'te bir
  araya gelmez.
- **Aşama tahmini:**
  - network_scans, service_scans, dirb, wpscan: kaçar. Binlerce uyarı var ama hiçbir
    kuralımız "kısa sürede çok sayıda web hatası" türüne bakmıyor. Kural yok.
  - webshell, reverse_shell: kaçar. Her biri birkaç uyarı bırakıyor ve hiçbiri kurallarımızın
    olay türlerinden değil.
  - cracking: kaçar. Veride iz yok.
  - privilege_escalation: kaçar. sudo ve `su` başarılıları `login_success` olur ama önlerinde
    başarısız giriş yok.
  - service_stop, dnsteal: kaçar. Otomatik ölçüt, olağan girişlerden çıkan bir bulguyla
    "yakalandı" diyebilir; elle okumada sayılmaz.
- **Genel beklenti:** Kurallarımız giriş ve dosya olayları için yazıldı. Bu verinin büyük
  kısmı ağ ve web uyarısı. Beş kural saldırı adımlarının neredeyse hiçbirini doğrudan
  göremez. Sakin dönemde az sayıda, düşük ve orta düzeyde yanlış alarm çıkar.

## Sonuçlar: russellmitchell, ilk çalıştırma (28 Aralık 2026)

Mevcut beş kural ve config.toml'daki eşiklerle çalıştırıldı (`config_hash` c2bcf4da1ea316b7…,
CriticalSeverity, FailedLoginBurst ve FailedThenSuccessfulLogin 1.2.0, MassFileChange ve
SourceEscalation 1.0.0). Kurallar, eşikler ve dönüşüm tabloları çalıştırmadan önceki
hâlindeydi; sonra değiştirilmedi. Her parça ayrı ve geçici bir veritabanında çalıştı
(`scripts/evaluate_ait_ads.py`).

Yeniden üretmek için: `scripts/convert_ait_ads.py`'yi aşağıdaki aralıklarla çalıştır, sonra
her parça için `scripts/evaluate_ait_ads.py --scenario russellmitchell` çalıştır.

### Parçalar

| Parça | Aralık (UTC) | Satır | Olay | Bulgu | Olay grubu |
|---|---|---|---|---|---|
| Saldırı 1 | 24 Ocak 02:46:00 – 04:53:13 | 11.257 | 11.223 (34 tam kopya) | 0 | 0 |
| Saldırı 2 | 24 Ocak 13:35:38 – 15:05:40 | 438 | 438 | 0 | 0 |
| Sakin gece | 21 Ocak 02:46:00 – 04:53:13 | 23 | 23 | 0 | 0 |
| Sakin öğleden sonra | 21 Ocak 13:35:38 – 15:05:40 | 262 | 262 | 0 | 0 |
| Uzun sakin (22–23 Ocak hafta sonu) | 21 Ocak 00:00 – 24 Ocak 00:00 | 11.596 | 11.596 | 2 | 1 (yüksek, 82,40) |

- Dönüşümde russellmitchell'in tamamından 9.186 fast.log kopyası ve dosyalar arasında
  9.698 kopya atıldı.
- Saldırı 1'deki 34 tam kopya AMiner'in aynı ham satırı birden çok kez bildirmesinden
  geliyor; ProofTrail bunları bir kez sayar.
- **`unknown:<event_id>` actor'lu olaylar:** saldırı 1'de 247, saldırı 2'de 15, sakin
  gecede 23, sakin öğleden sonra 12, uzun sakin dönemde 1.006. Bu olaylar hiçbir olayla
  ilişkilendirilemez.

### Aşamalar: otomatik ölçüt ve elle okuma

| Aşama | Aralıktaki olay | Otomatik | Elle | Kural, puan |
|---|---|---|---|---|
| network_scans | 8 | kaçtı | kaçtı | yok |
| service_scans | 323 | kaçtı | kaçtı | yok |
| dirb | 4.522 | kaçtı | kaçtı | yok |
| wpscan | 6.357 | kaçtı | kaçtı | yok |
| webshell | 3 | kaçtı | kaçtı | yok |
| cracking | 13 | kaçtı | kaçtı | yok |
| reverse_shell | 3 | kaçtı | kaçtı | yok |
| privilege_escalation | 24 | kaçtı | kaçtı | yok |
| service_stop | 2 | kaçtı | kaçtı | yok |
| dnsteal | 297 | kaçtı | kaçtı | yok |

İki saldırı parçasında hiç bulgu çıkmadığı için otomatik ölçüt ve elle okuma aynı sonucu
veriyor.

**Elle okuma ve kaçma nedeni**

- **network_scans:** Aralıktaki 8 olayın hepsi ClamAV güncellemesi. Taramanın kendisi hiçbir
  hostta uyarı bırakmamış. Neden: **veri yok.**
- **service_scans:** Suricata'nın Nmap User-Agent imzası (severity 3), Wazuh'un 400 ve
  forbidden uyarıları (2), sshd tarama uyarısı var. Saldırganın IP'si 192.168.230.122 proxy
  sensöründe görünüyor. Kaynak türü yalnızca network ve web olduğu için üç kaynaklı tırmanma
  kurulamıyor; taramaya bakan bir kuralımız da yok. Neden: **kural yok.**
- **dirb:** 23 saniyede bir actor'dan 4.123 web 400 hatası ve 321 "çoklu 400" uyarısı var
  (severity 3). Actor intranet sunucusunda 172.19.131.174, yani VPN ağ geçidi; saldırgan bu
  IP'nin arkasında görünüyor. Kısa sürede çok sayıda aynı türden olaya yalnızca giriş ve
  dosya kurallarımız bakıyor. Neden: **kural yok.**
- **wpscan:** Aynı actor ve asset'ten 2.939 web 400 hatası ve 3.172 AMiner "yeni istek
  yöntemi" uyarısı var. İkisinin de kaynak türü web. Neden: **kural yok.**
- **webshell:** İki Suricata TLS anomalisi (severity 1, sensör asset'inde) ve bir AMiner
  entropi uyarısı var. Webshell yüklemesini açıkça gösteren bir uyarı yok. Neden: **veri
  zayıf, kural yok.**
- **cracking:** Parola kırma çevrimdışı yapılıyor. Aralıkta ClamAV güncellemeleri ve birkaç
  ilgisiz anomali var. Neden: **veri yok.**
- **reverse_shell:** Üç AMiner web anomalisi var (frekans, küme, entropi; severity 2 sabit).
  Komut çalıştırmayı gösteren bir uyarı yok. Neden: **veri zayıf, kural yok.**
- **privilege_escalation:** Wazuh'ta "Successful sudo to ROOT", `su` ile UID değişimi ve
  PAM oturumu var; bunlar `login_success` olarak, severity 1 ile geliyor. AMiner'de audit
  user_start, user_auth ve user_acct uyarıları var, actor'ları `unknown`. Yetki değişimine
  bakan bir kuralımız yok. Audit olayları actor'suz olduğu için tırmanma zincirine de
  giremiyor. Neden: **kural yok ve mantık eksik** (actor).
- **service_stop:** İki AMiner audit uyarısı var (service_start ve service_stop
  parametreleri); actor'ları `unknown`. Neden: **veri zayıf, kural yok.**
- **dnsteal:** Aralıkta 125 olağan Dovecot girişi, 164 Suricata TLS anomalisi ve ClamAV
  güncellemesi var. DNS tünelini gösteren bir uyarı bu aralığa düşmüyor. Başarısız giriş
  olmadığı için tahmin ettiğim "olağan girişten yanlış yakalama" da çıkmadı. Neden: **veri
  zayıf, kural yok.**

### Sakin dönemler

- **Sakin gece ve sakin öğleden sonra:** olay grubu yok.
- **Uzun sakin dönem:** 1 olay grubu çıktı, yüksek düzeyde, 82,40.
  - Kullanıcı shane.watson, varlık 192.168.231.56 (davey-mail), 23 Ocak 12:54:24–12:54:57.
  - FailedLoginBurst: "300 sn içinde 4 başarısız giriş" (tek başına 56,01).
  - FailedThenSuccessfulLogin: "Başarısız girişlerin ardından 15 sn içinde başarılı giriş"
    (tek başına 74,00).
- **Elle okuma:** dört başarısız girişin ikişeri aynı denemedir. Her deneme hem PAM (`auth`)
  hem Dovecot (`mail`) tarafından birkaç saniye arayla ayrı uyarı olarak yazılmış
  (12:54:24 ve 12:54:29, 12:54:38 ve 12:54:42). Sonra kullanıcı girmiş.
  - Bu, iki kez şifre yanlış yazan bir kullanıcının izine benziyor. Etiketler sakin dönemin
    temiz olduğunu söylemediği için bunu kesin yanlış alarm diye değil, büyük olasılıkla
    yanlış alarm diye yazıyorum.
- **En yaygın yanlış alarm nedeni:** tek bir giriş denemesinin iki alt sistemde (PAM ve
  Dovecot) iki olay olarak sayılması. Tek sayılsaydı 2 deneme, eşik olan 3'ün altında kalırdı
  ve FailedLoginBurst bulgusu çıkmazdı.

### Tahmin ve gerçek

| Tahmin | Gerçek |
|---|---|
| CriticalSeverity sessiz | Doğru: severity 4 olay yok |
| MassFileChange sessiz | Doğru: `file_changed` yok |
| FailedLoginBurst saldırıda sessiz, sakin dönemde birkaç yanlış alarm | Saldırıda sessiz (doğru). Sakin dönemde yalnızca 1 bulgu; o da aynı denemenin iki kez sayılmasından |
| FailedThenSuccessfulLogin yanlış alarmların asıl kaynağı | 1 bulgu, aynı olay grubunda. Sayı tahminden az |
| dnsteal aralığında olağan girişlerden otomatik "yakalandı" çıkabilir | Çıkmadı: o aralıkta başarısız giriş yok |
| SourceEscalation sessiz | Doğru |
| Saldırı aşamalarının neredeyse hiçbiri görülmez | Doğru: 10 aşamanın 10'u kaçtı |

Tahminde olmayan iki şey çıktı:

- **Saldırganın görünen IP'si:** web kayıtlarında saldırgan 172.19.131.174 (VPN ağ geçidi)
  olarak görünüyor. 192.168.230.122 yalnızca proxy sensörünün Suricata uyarılarında geçiyor.
- **Aynı denemenin çift sayılması:** bir giriş denemesi PAM ve Dovecot'ta iki ayrı uyarı
  olarak yazılıyor.

### Neyin düzeltilmeye değer olduğu (yalnızca öneri, uygulanmadı)

1. **Aynı giriş denemesinin çift sayılması.** Tek yanlış alarmın nedeni bu. Dönüşümde ya da
   kural mantığında aynı actor ve asset'te birkaç saniye arayla farklı kaynaklardan gelen
   giriş hataları tek deneme sayılabilir. Bu yeni bir K kararı ister. Pencere uzunluğu da
   sonuca bakılarak değil, Wazuh'un iki alt sistemi nasıl yazdığına göre belirlenmelidir.
2. **Kısa sürede çok sayıda aynı türden olay** için genel bir kural. dirb ve wpscan'i
   doğrudan yakalar; ama olağan web trafiğinde yanlış alarm riski yüksek. Önce uzun sakin
   dönemde denenmeli.
3. **Yetki değişimi** (sudo ve su) için ayrı bir olay türü ve kural. Şu an
   `login_success` olarak geliyor ve privilege_escalation adımını gizliyor.
4. **Asset ve actor sınırları.** Suricata'da asset sensör, hedef değil. NAT arkasındaki
   saldırgan VPN ağ geçidinin IP'siyle görünüyor. AMiner'in actor'u çoğunlukla `unknown`.
   Bunlar kurallarla değil dönüşüm kararlarıyla ilgili. Değiştirilirse fox'tan önce
   russellmitchell'de yeniden ölçülmeli.
5. **Değiştirilmemesi gerekenler:** eşikler, ve kuralları bu veriye "uydurmak". Kaçan
   aşamaların çoğunda neden veri yokluğu ya da kuralın kapsamı; eşik değişikliği bunları
   çözmez.

## İkinci tur: çalıştırmadan önce tahmin (K-127 dönüşümü, K-128 WebErrorBurst)

Bu bölüm ikinci çalıştırmadan önce yazılıp commit edildi. Sonradan değiştirilmez. Birinci
tahmin ve birinci sonuç yukarıda olduğu gibi duruyor.

**Elle okuma kuralı (proje sahibinin kararı):** Elle okumada katı olunur. Bir aşamanın
aralığındaki kanıtlar başka bir aşamaya aitse o aşama "kaçtı" yazılır. Otomatik ölçütün neden
farklı dediği ayrıca açıklanır.

- **Saldırı 1:** Tek bir WebErrorBurst bulgusu, tek olay grubu, 67,50 (orta).
  - Actor 172.19.131.174 (VPN ağ geçidi), asset 10.143.2.4 (intranet). Kanıt 7.068 web
    hatası, 03:57:01–03:58:12.
  - S = 0,5 (severity 2), F ≈ 1, Q = 0.
- **Otomatik ölçüt:** service_scans (aralığında 6 kanıt), dirb (4.123) ve wpscan (2.939)
  "yakalandı", diğer yedi aşama "kaçtı".
- **Elle okuma:**
  - dirb ve wpscan "yakalandı".
  - service_scans "kaçtı". Aralığındaki 6 kanıt, dirb'in başladığı 03:57:25'ten önceki
    saniyelerde aynı kaynaktan gelen 404'ler. Nmap'in kendi izi (Suricata'nın Nmap
    User-Agent imzası, proxy'deki 11–12 hata) bulgunun dışında kalıyor. Otomatik ölçüt
    yalnızca zamana baktığı için farklı diyor.
- **Diğer aşamalar:** network_scans, webshell, cracking, reverse_shell, privilege_escalation,
  service_stop ve dnsteal kaçar. privilege_escalation'daki sudo ve su artık giriş sayılmıyor
  ama onları değerlendiren bir kural yok.
- **Saldırı 2:** Bulgu yok.
- **Sakin dönemler:** Sakin gecede, sakin öğleden sonrada ve uzun sakin dönemde 0 olay grubu.
  - Birinci turdaki tek grup (shane.watson, 82,40) kaybolur. PAM–Dovecot eşleştirmesiyle
    o grupta 2 deneme kalır; bu, FailedLoginBurst'ün ve FailedThenSuccessfulLogin'in
    eşiğinin (3) altında.
  - Üç sakin günde hiç web_error yok. Bu yüzden WebErrorBurst'ün orada sessiz kalması bir
    başarı sayılmaz; yanlış alarm oranı bu veriyle ölçülemez.
- **Süreler:** 7.068 kanıtlı grubun Olay grubu, Bulgular ve Raporlar sayfaları birkaç saniye
  içinde açılır. T-63'te (10.000 kanıt) ortancalar 0,5–1,4 sn idi; Olay grubu'nun ilk açılışı
  değişken.

## İkinci tur: sonuçlar (28 Aralık 2026)

Kurallar: altı eklenti (WebErrorBurst 1.0.0 eklendi). Eşikler config.toml'dakiler. Dönüşüm
K-126 ve K-127. Her parça ayrı ve geçici bir veritabanında çalıştı. Parçalar birinci turdakiyle
aynı aralıklarda yeniden dönüştürüldü.

### Birinci ve ikinci sonuç

| Parça | 1. tur: bulgu / grup | 2. tur: bulgu / grup | 2. turdaki grup |
|---|---|---|---|
| Saldırı 1 | 0 / 0 | 1 / 1 | WebErrorBurst, 67,50 (orta) |
| Saldırı 2 | 0 / 0 | 0 / 0 | – |
| Sakin gece | 0 / 0 | 0 / 0 | – |
| Sakin öğleden sonra | 0 / 0 | 0 / 0 | – |
| Uzun sakin (21–23 Ocak) | 2 / 1 (82,40) | 0 / 0 | – |

| Aşama | Olay | 1. tur otomatik / elle | 2. tur otomatik | 2. tur elle |
|---|---|---|---|---|
| network_scans | 8 | kaçtı / kaçtı | kaçtı | kaçtı |
| service_scans | 289 | kaçtı / kaçtı | yakalandı | kısmen |
| dirb | 4.522 | kaçtı / kaçtı | yakalandı | yakalandı |
| wpscan | 6.357 | kaçtı / kaçtı | yakalandı | yakalandı |
| webshell | 3 | kaçtı / kaçtı | kaçtı | kaçtı |
| cracking | 13 | kaçtı / kaçtı | kaçtı | kaçtı |
| reverse_shell | 3 | kaçtı / kaçtı | kaçtı | kaçtı |
| privilege_escalation | 24 | kaçtı / kaçtı | kaçtı | kaçtı |
| service_stop | 2 | kaçtı / kaçtı | kaçtı | kaçtı |
| dnsteal | 297 | kaçtı / kaçtı | kaçtı | kaçtı |

"Olay" sütunu aralıktaki farklı olay sayısıdır. Birinci turun tablosunda service_scans için
yazılan 323, satır sayısıydı; bunların 34'ü AMiner'in aynı satırı tekrar bildirmesinden gelen
tam kopya.

### Saldırı 1'deki grup

- Actor 172.19.131.174, asset 10.143.2.4, 03:57:01–03:58:12.
- Bulgu: "60 sn içinde 7062 web hatası (en yoğun pencere; toplam 2 pencere)."
- 7.068 kanıt, tek başına 67,50; S 0,5, F ≈ 1, Q 0.

### Elle okuma (katı)

- **dirb, yakalandı:** Bulgunun 4.123 kanıtı dirb aralığında. Hepsi dirb'in varsayılan
  User-Agent'ıyla ("MSIE 6.0") yapılmış ve 404 almış istekler.
- **wpscan, yakalandı:** 2.939 kanıt wpscan aralığında. Hepsi "WPScan v3.8.20" User-Agent'ıyla.
- **service_scans, kısmen:** Aralıktaki 6 kanıt, tahminimin aksine dirb'e ait değil. Nmap
  Scripting Engine'in istekleri: `/nmaplowercheck…`, `/sdk`, `/HNAP1`. Yani gerçekten bu
  aşamanın izi. Ama 6 olay tek başına eşiğin (30) çok altında. Grup, hemen ardından gelen
  dirb yüzünden var. Nmap'in asıl izleri bulgunun dışında kalıyor: proxy'deki 11–12 web
  hatası, Suricata'nın Nmap User-Agent imzası, sshd tarama uyarısı. Otomatik ölçüt yalnızca
  zamana baktığı için "yakalandı" diyor.
- **Diğer yedi aşama, kaçtı:** Nedenleri birinci turdaki gibi. privilege_escalation'daki
  sudo ve su artık `privilege_change`, ama onu değerlendiren bir kural yok.

### Sakin dönemler

0 olay grubu. Birinci turdaki shane.watson grubu kayboldu. PAM–Dovecot eşleştirmesiyle o
grupta 2 deneme kaldı; bu, eşiğin (3) altında. Üç sakin günde hiç `web_error` yok. Bu yüzden
WebErrorBurst'ün sessizliği bir başarı değil, ölçülemeyen bir yanlış alarm oranıdır.

### Dönüşüm sayıları

russellmitchell'in tamamında:
- 15 Dovecot özeti PAM satırlarıyla eşleşti, 17'si eşleşmedi. Eşleşmeyenler alyssa.hayes'in,
  24 Ocak 09:22–09:50; parçaların dışında.
- 7.105 `web_error`, 3 `privilege_change`.

### Ölçümler (7.068 kanıtlı grup)

- **Rapor:** üretilmesi 0,26 sn. JSON 1.458.093 bayt, kanıt CSV'si 892.104 bayt; hiçbir şey
  kesilmiyor.
- **Açılış süreleri** (1280x585, gerçek Chromium, her ölçümden önce boş sayfa, 3 ölçümün
  ortancası):
  - Olay grubu 0,86 sn (0,99 / 0,86 / 0,71)
  - Bulgular 1,74 sn (1,74 / 1,01 / 2,05)
  - Raporlar 1,65 sn (2,09 / 1,22 / 1,65)
- **Karşılaştırma için T-63 (10.000 kanıt):** aynı çalıştırmada Olay grubu 0,50, Bulgular 0,73,
  Raporlar 0,93 sn.
- Bir önceki ui_check çalıştırmasında T-63'ün Olay grubu ilk açılışı 5,50 sn sürmüştü; bir
  ölçüm de 15 sn içinde çizilmemişti. Süre 4 GB'lık makinede değişken.

### Tahmin ve gerçek

| Tahmin | Gerçek |
|---|---|
| Saldırı 1'de tek WebErrorBurst grubu, 67,50, 7.068 kanıt, 03:57:01–03:58:12 | Doğru |
| Otomatik: service_scans, dirb, wpscan yakalandı | Doğru |
| Elle: service_scans kaçtı, çünkü kanıtlar dirb'in ilk saniyeleri | Yanlış. Kanıtlar Nmap'in; elle okumada "kısmen" |
| Diğer yedi aşama kaçar | Doğru |
| Saldırı 2'de bulgu yok | Doğru |
| Bütün sakin parçalarda 0 grup; shane.watson grubu kaybolur | Doğru |
| Sayfalar birkaç saniye içinde açılır | Doğru: 0,9–1,7 sn ortanca |

## Üçüncü tur: çalıştırmadan önce tahmin (K-129, K-130, K-131; beş geliştirme senaryosu)

Bu bölüm ölçümden önce yazılıp commit edildi; sonradan değiştirilmez. Kapsam: geliştirme
senaryoları russellmitchell, santos, shaw, wheeler, wilson. fox, harrison ve wardbeck
açılmadı. Ölçüm, araştırmadaki gibi her senaryonun saldırı pencereleri (aşamalar ±15 dk,
birleşenler tek pencere) ve etiketsiz 9 tam sakin gün üzerinde; ölçüt birinci turdaki
otomatik ölçüt (aşamanın içinde bir grubun kanıtı varsa "yakalandı").

- **Aşamalar** (her senaryoda; wheeler'da cracking etiketi yok):
  - network_scans: 0/5. Tarama uyarıları bu aşamada değil, service_scans'te.
  - service_scans: 5/5, ScanAlert ile. shaw'da tek uyarı (Wazuh 5706, severity 2 → 35,00);
    öteki dördünde Suricata'nın Nmap uyarısı (severity 3 → 52,50).
  - dirb, wpscan: 5/5, WebErrorBurst (67,50).
  - privilege_escalation: 5/5, ServiceAccountPrivilege, actor `www-data` (ayrıştırma
    düzeltmesiyle), 17,50 (düşük).
  - webshell, cracking, reverse_shell, service_stop, dnsteal: 0/5.
  - Toplam: senaryo başına 10 aşamanın 4'ü (wheeler'da 9'un 4'ü).
- **Tarama gruplarının sayısı (saldırı pencerelerinde):** her actor–asset çifti ayrı grup:
  russellmitchell 16, santos 8, shaw 1, wheeler 12–14, wilson 15.
- **Aynı makine bağlantısı:** 5/5 senaryoda ServiceAccountPrivilege grubunun Olay grubu
  sayfasında, aynı makinedeki WebErrorBurst grubu (ve aynı IP'nin tarama grubu) 24 saat
  içinde listelenir. Aradaki süre 28–42 dk; wheeler'da yaklaşık 10 saat.
- **Sakin 9 gün, kural başına grup sayısı:** FailedLoginBurst 14 (shaw 7, wheeler 7; biri
  FailedThenSuccessfulLogin ile birlikte), ScanAlert 0, ServiceAccountPrivilege 0
  (sakin günlerdeki yetki değişiklikleri ckhan ve jwilkinson gibi insan hesaplarıyla),
  WebErrorBurst 0, öteki kurallar 0. Toplam 14 grup.
- **Elle okuma:** service_scans'teki tarama grupları gerçekten Nmap'in izleri olur;
  privilege_escalation'daki grup `su www-data → kullanıcı` satırıdır. Kullanıcının ardından
  gelen iki üç sudo'su insan hesabıyla yapıldığı için bulguya girmez.

## Üçüncü tur: sonuçlar (28 Aralık 2026; beş geliştirme senaryosu)

Kurallar: sekiz eklenti (ScanAlert ve ServiceAccountPrivilege eklendi). Dönüşüm K-126, K-127,
K-129 ve K-130. Eşikler değişmedi. Senaryolar sırayla açıldı, ölçüldü, silindi; fox, harrison
ve wardbeck açılmadı. Ölçüm dönüştürücü ve analiz çekirdeğiyle bellekte yapıldı (en çok
460 MB). wheeler ve wilson'daki dirb aşaması 10 MB sınırını aştığı için üründen yüklenemez.

### Aşamalar (otomatik ölçüt)

| Aşama | russellmitchell | santos | shaw | wheeler | wilson | Yakalayan |
|---|---|---|---|---|---|---|
| network_scans | kaçtı | kaçtı | kaçtı | kaçtı | kaçtı | – |
| service_scans | yakalandı | yakalandı | yakalandı | yakalandı | yakalandı | ScanAlert (shaw'da yalnızca o; ötekilerde WebErrorBurst'ün ilk saniyeleri de) |
| dirb | yakalandı | yakalandı | yakalandı | yakalandı | yakalandı | WebErrorBurst |
| wpscan | yakalandı | yakalandı | yakalandı | yakalandı | yakalandı | WebErrorBurst |
| webshell | kaçtı | kaçtı | kaçtı | kaçtı | kaçtı | – |
| cracking | kaçtı | kaçtı | kaçtı | (etiket yok) | kaçtı | – |
| reverse_shell | kaçtı | kaçtı | kaçtı | kaçtı | kaçtı | – |
| privilege_escalation | yakalandı | yakalandı | yakalandı | yakalandı | yakalandı | ServiceAccountPrivilege |
| service_stop | kaçtı | kaçtı | kaçtı | kaçtı | kaçtı | – |
| dnsteal | kaçtı | kaçtı | kaçtı | kaçtı | kaçtı | – |
| **Toplam** | 4/10 | 4/10 | 4/10 | 4/9 | 4/10 | |

**Elle okuma:**
- service_scans'teki tarama grupları Suricata'nın Nmap uyarısından (severity 3 → 52,50) ve
  Wazuh'un sshd tarama uyarısından (5706, severity 2 → 35,00) oluşuyor; ikisi de gerçekten
  bu aşamanın izi. shaw'da yalnızca bir 5706 uyarısı var (35,00).
- privilege_escalation'daki grup her senaryoda tek kanıtlı: `su` ile `www-data` hesabından
  bir kullanıcıya geçiş (actor artık doğru: `www-data`). Puanı 17,50 (düşük). Kullanıcının
  ardından gelen sudo'ları insan hesabıyla yapıldığı için bulguya girmiyor.

### Saldırı pencerelerindeki gruplar

| Senaryo | ScanAlert grupları (52,50 / 35,00) | WebErrorBurst | ServiceAccountPrivilege | Aynı makine bağlantısı |
|---|---|---|---|---|
| russellmitchell | 12 (6 / 6) | 1, 67,50, 7.068 kanıt | 1, 17,50 | var: WebErrorBurst 39 dk önce, tarama grubu 41 dk önce |
| santos | 6 (3 / 3) | 1, 67,50, 7.155 kanıt | 1, 17,50 | var: 36 dk ve 37 dk önce |
| shaw | 1 (0 / 1) | 1, 67,50, 4.796 kanıt | 1, 17,50 | var: WebErrorBurst 41 dk önce |
| wheeler | 8 (6 / 2) | 1, 67,50, 387.515 kanıt | 1, 17,50 | ayrı pencerelerde yok; tek analizde 9 sa 55 dk önce |
| wilson | 11 (6 / 5) | 1, 67,50, 395.054 kanıt | 1, 17,50 | var: 28 dk ve 49 dk önce |

wheeler'da web taraması 07:56'da, yetki değişimi 17:51'de. Ölçümün yöntemindeki iki pencere
ayrı analizler olduğu için bağlantı orada görünmüyor (ölçüt "aynı analiz"). İkisini kapsayan
tek bir analizde (07:24–18:07, 444.208 olay) görünüyor. Ama bu dosya da 10 MB sınırını aşar.

### Sakin 9 gün: kural başına grup sayısı

| Gün | FailedLoginBurst | FailedThenSuccessfulLogin | ScanAlert | ServiceAccountPrivilege | WebErrorBurst | Öteki | Grup |
|---|---|---|---|---|---|---|---|
| russellmitchell 22 ve 23 Ocak | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| santos 15 Ocak | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| shaw 26 Ocak | 3 | 1 | 0 | 0 | 0 | 0 | 3 |
| shaw 27 Ocak | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| wheeler 27 Ocak | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| wheeler 28 Ocak | 7 | 0 | 0 | 0 | 0 | 0 | 7 |
| wilson 4 ve 5 Şubat | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **Toplam** | 14 | 1 | 0 | 0 | 0 | 0 | 14 |

İki yeni kural sakin günlerde hiç grup üretmedi. Ama bu veride sakin günlerde hiç tarama
uyarısı ve hiç servis hesabı yetki değişimi yok; yanlış alarm oranları burada ölçülemiyor.

### Sakin günlerdeki 14 FailedLoginBurst grubu: incelenmeye değer mi?

Kural değiştirilmedi; aşağıdaki yalnızca okuma. Bütün denemeler tek bir adresten geliyor:
posta sunucusunun kendisi (webmail, IMAP'e kendi üstünden bağlanıyor). Bu yüzden adres,
denemeyi kimin yaptığını söylemiyor.

| # | Gün, kişi, saat | Puan | Ne var | İncelenmeye değer mi? |
|---|---|---|---|---|
| 1 | shaw 26 Ocak, michael.sutton, 09:24 | 51,25 | 3 dakikada 3 hata; 23 dk sonra başarılı giriş | Hayır: yazım hatası görünümünde. |
| 2 | shaw 26 Ocak, michael.sutton, 09:46 | 80,50 (yüksek) | 4 dakikada 3 hata, 1 sn sonra başarılı giriş | Hayır: tipik yazım hatası. Sakin günlerin en yüksek puanı bu; FailedThenSuccessfulLogin'in bilinen yanlış alarmı. |
| 3 | shaw 26 Ocak, jamie.fuller, 16:00 | 67,25 | 6,5 dakikada 19 hata; 45 dk sonra başarılı giriş | Kısa bir bakışa değer: bir insan için çok; eski şifreyi deneyen bir istemci olabilir. |
| 4–7 | shaw 27 Ocak, michael.sutton, 14:31–15:29 | 56,01–67,41 | Bir saatte 50 + 39 + 4 + 12 = 105 hata, arada başarı yok; 28–65 dk sonra başarılı giriş | Bir kez bakmaya değer, ama tek olay olarak. Dört grup aynı olayın parçaları; liste onları ayrı gösteriyor. |
| 8–14 | wheeler 28 Ocak, heather.jones, 11:35–13:09 | 63,44–66,78 | 1,5 saatte 66 hata; ilk grupta 2 başarılı giriş, sonra 21 saat başarılı giriş yok | Evet, en çok bakılmaya değen bu: uzun süre başarısız ve ardından sessizlik. Şifre değişmiş ya da hesap kilitlenmiş olabilir. Yine yedi ayrı grup, tek olay. |

Kısaca: 14 grubun 2'si gürültü. Kalan 12 grup üç olayın parçası. Bu üç olay, bir insanın
kısa bir bakışına değecek kadar olağandışı. AIT-ADS'te bunlar etiketsiz, yani simüle edilmiş
olağan kullanıcı davranışı. Asıl sorun, 300 sn'lik pencerenin tek bir olayı 4 ve 7 gruba
bölmesi.

### Tahmin ve gerçek

| Tahmin | Gerçek |
|---|---|
| network_scans 0/5 | Doğru |
| service_scans 5/5, ScanAlert; shaw'da tek 5706 (35,00), ötekilerde 52,50 | Doğru |
| dirb, wpscan 5/5 | Doğru |
| privilege_escalation 5/5, actor `www-data`, 17,50 | Doğru |
| Öteki beş aşama 0/5; senaryo başına 4/10 (wheeler 4/9) | Doğru |
| Tarama grubu: 16, 8, 1, 12–14, 15 | **Yanlış:** 12, 6, 1, 8, 11. Claude Code actor–asset çiftlerini değil, uyarı satırlarını saymıştı. |
| Bağlantı 5/5, wheeler'da yaklaşık 10 saat | **Kısmen:** 4/5 senaryoda saldırı penceresinde (28–41 dk). wheeler'da iki aşama ayrı analizlerde, bağlantı yalnızca tek bir analizde (9 sa 55 dk) görünüyor; o dosya da 10 MB'ı aşar. |
| Sakin 9 günde 14 grup, hepsi FailedLoginBurst; yeni kurallar 0 | Doğru |
| Elle: tarama grupları Nmap izi, yetki grubu `su www-data` | Doğru |

## Son sınav: dondurma (K-133)

Son sınav senaryoları fox, harrison ve wardbeck. Bunlar açılmadan önce kurallar, eşikler,
dönüşüm ve ölçüm yöntemi donduruldu (ARCHITECTURE.md K-133). Sonuç ne çıkarsa çıksın
bunlar değişmez.

| Dondurulan | Değer |
|---|---|
| Kurallar | CriticalSeverity 1.2.0, FailedLoginBurst 1.2.0, FailedThenSuccessfulLogin 1.2.0, MassFileChange 1.0.0, ScanAlert 1.0.0, ServiceAccountPrivilege 1.1.0, SourceEscalation 1.0.0, WebErrorBurst 1.0.0 |
| Eşikler (`config_hash`) | 42074609b980f85743582d091473261eca1e541806e6dc5309badca9fb48cac8 |
| Dönüşüm (`scripts/convert_ait_ads.py`, SHA-256) | d3dc03038c1152ad982ded027b99648b56d68cc663c70abbcb28b0a88f07534d |
| Ölçüm yöntemi (`scripts/measure_ait_ads.py`, SHA-256) | e79690617f38d8456aa9dda739ce034e9c28f0d1324d7a358880b0f7ae3fa81b |

Ölçüm yöntemi, üçüncü turda geliştirme senaryolarında kullanılan betiğin depoya alınmış
hâlidir. Depoya alınırken russellmitchell ve shaw'da eski betikle aynı sonucu verdiği
denetlendi (aşama ölçütü, gruplar, puanlar, komşular, sakin günler).

**Dondurma commit'i:** `753404b9e09916d3bbe3085073baddc365db708b`. Tahminler bu commit'ten
sonra, her senaryo için ayrı commit'le yazıldı. Senaryo dosyaları ve etiket satırları ancak
üç tahmin de commit edildikten sonra açıldı.

## Son sınav: çalıştırmadan önce tahminler

Tahminlerin dayanağı: beş geliştirme senaryosundaki örüntü ve zip'in içerik listesindeki
uyarı sayıları (fox 473.104, harrison 593.948, wardbeck 91.257). Etiketler ve uyarı içerikleri
görülmedi. Ölçüt üçüncü turdakiyle aynı (otomatik ölçüt, sonra elle okuma).

### fox (tahmin)

- **Aşamalar:** service_scans (ScanAlert), dirb ve wpscan (WebErrorBurst), privilege_escalation
  (ServiceAccountPrivilege) yakalanır. network_scans, webshell, cracking, reverse_shell,
  service_stop ve dnsteal kaçar. Toplam 4/10; bir aşamanın etiketi yoksa 4/9.
- **Gruplar:** Uyarı sayısı wheeler ve wilson'a yakın, bu yüzden dirb uzun sürer.
  - WebErrorBurst: tek grup, 67,50, 300 binden fazla kanıt.
  - ScanAlert: 6–12 grup (52,50 ya da 35,00).
  - ServiceAccountPrivilege: tek grup, actor `www-data`, 17,50.
- **Aynı makine bağlantısı:** Yetki grubunun sayfasında WebErrorBurst grubu listelenir.
  dirb ile privilege_escalation aynı penceredeyse orada, değilse yalnızca ikisini kapsayan
  analizde görünür. Tahminim: aynı pencerede.
- **Sakin günler:** ScanAlert, ServiceAccountPrivilege ve WebErrorBurst 0 grup.
  FailedLoginBurst 0–7 grup (beş geliştirme senaryosunun ikisinde vardı).

### harrison (tahmin)

- **Aşamalar:** fox'taki gibi: service_scans, dirb, wpscan ve privilege_escalation yakalanır,
  öteki altısı kaçar. Toplam 4/10; bir aşamanın etiketi yoksa 4/9.
- **Gruplar:** Uyarı sayısı (593.948) wheeler ve wilson'a yakın.
  - WebErrorBurst: tek grup, 67,50, 300 binden fazla kanıt.
  - ScanAlert: 6–12 grup.
  - ServiceAccountPrivilege: tek grup, `www-data`, 17,50.
- **Aynı makine bağlantısı:** aynı pencerede görünür.
- **Sakin günler:** Yeni kurallar ve WebErrorBurst 0 grup; FailedLoginBurst 0–7 grup.

### wardbeck (tahmin)

- **Aşamalar:** service_scans, dirb, wpscan ve privilege_escalation yakalanır, öteki altısı
  kaçar. Toplam 4/10; bir aşamanın etiketi yoksa 4/9.
- **Gruplar:** Uyarı sayısı (91.257) santos ve shaw'a yakın, bu yüzden dirb kısa sürer.
  - WebErrorBurst: tek grup, 67,50, 4.000–8.000 kanıt.
  - ScanAlert: 1–12 grup.
  - ServiceAccountPrivilege: tek grup, `www-data`, 17,50.
- **Aynı makine bağlantısı:** aynı pencerede görünür (28–45 dk).
- **Sakin günler:** Yeni kurallar ve WebErrorBurst 0 grup; FailedLoginBurst 0–7 grup.
- **Üç senaryo için ortak elle okuma tahmini:** Tarama grupları Nmap'in izidir (Suricata'nın
  Nmap uyarısı, Wazuh 5706). Web hatası grubu dirb ve WPScan'in User-Agent'larını taşır.
  Yetki grubu `su` ile `www-data` hesabından bir kullanıcıya geçiştir.

## Son sınav: sonuçlar (28 Aralık 2026; fox, harrison, wardbeck)

Dondurma commit'i `753404b`'den sonra hiçbir kural, eşik, dönüşüm ya da ölçüm kodu
değişmedi. Ölçüm başlamadan önce iki betiğin SHA-256'sı yeniden denetlendi; dondurmadakiyle
aynıydı. Senaryolar tek tek açıldı, `scripts/measure_ait_ads.py` ile birer kez ölçüldü ve
silindi. Önce wardbeck çalıştırıldı (4,0 sn, 49 MB), sonra fox (53,9 sn, 409 MB), en son
harrison (42,3 sn, 435 MB). Çökme ya da bozuk dönüşüm olmadı. Dönüşümün sayıları
tutarlı: Suricata ve Wazuh tarama uyarıları ile `scan_detected` sayısı (31, 14, 13) elle
okumadaki sayımla aynı.

Elle okuma için Wazuh dosyaları ikinci kez açıldı ve yalnızca okundu. Ölçüm tekrarlanmadı,
sonuçlar değişmedi.

### Aşamalar (otomatik ölçüt)

| Aşama | fox | harrison | wardbeck | Yakalayan |
|---|---|---|---|---|
| network_scans | kaçtı | kaçtı | kaçtı | – |
| service_scans | yakalandı | yakalandı | yakalandı | ScanAlert (fox ve wardbeck'te WebErrorBurst'ün ilk saniyeleri de) |
| wpscan | yakalandı | yakalandı | yakalandı | WebErrorBurst |
| dirb | yakalandı | yakalandı | yakalandı | WebErrorBurst |
| webshell | kaçtı | kaçtı | kaçtı | – |
| cracking | kaçtı | kaçtı | kaçtı | – |
| reverse_shell | kaçtı | kaçtı | kaçtı | – |
| privilege_escalation | yakalandı | yakalandı | yakalandı | ServiceAccountPrivilege |
| service_stop | kaçtı | kaçtı | kaçtı | – |
| dnsteal | kaçtı | kaçtı | kaçtı | – |
| **Toplam** | 4/10 | 4/10 | 4/10 | toplam 12/30 |

Beş geliştirme senaryosunda sonuç 20/49 idi; burada her senaryoda aynı dört aşama
yakalandı.

### Elle okuma: kanıt gerçekten o aşamaya mı ait?

Her "yakalandı" için kanıtın ham satırları okundu. Dördü de doğru aşamaya ait:

- **service_scans → ScanAlert.** Tarama uyarılarının hepsi bu aşamanın içinde, başka hiçbir
  anda tarama uyarısı yok. Uyarılar Suricata'nın "ET SCAN Possible Nmap User-Agent Observed"
  uyarısı (fox 24, harrison 12, wardbeck 9) ile Wazuh'un 5706 "sshd: insecure connection
  attempt (scan)" uyarısı (fox 7, harrison 2, wardbeck 4). Bunlar Nmap'in izi.
  fox ve wardbeck'te WebErrorBurst'ün kanıtı da bu aşamada başlıyor: aşamanın son
  saniyelerindeki web hataları "Nmap Scripting Engine" User-Agent'ını taşıyor (fox 27,
  wardbeck 15). Yani o kanıtlar da gerçekten bu aşamaya ait.
- **wpscan → WebErrorBurst.** Bu aşamadaki web hatalarının neredeyse hepsi "WPScan v3.8.20"
  User-Agent'ını taşıyor (fox 4.732 / 4.737, harrison 4.810 / 4.815, wardbeck 746 / 747). Hepsi
  aynı kaynaktan.
- **dirb → WebErrorBurst.** Web hataları dirb'ün varsayılan User-Agent'ını taşıyor
  ("Mozilla/4.0 (compatible; MSIE 6.0; Windows NT 5.1)"). Okunan 50.000'lik örnekte fox'ta
  49.919, harrison'da 49.917, wardbeck'te 4.459 satırın 4.452'si bu. Hepsi tek kaynaktan:
  fox 405.855, harrison 410.576, wardbeck 4.459 satır. harrison'da bu aşamada başka bir
  adresten 1 web hatası var. O satır, yöntemin actor+makine ayrımı yüzünden bu gruba girmiyor.
- **privilege_escalation → ServiceAccountPrivilege.** Kanıt her senaryoda tek satır: `su`
  ile `www-data` hesabından bir kullanıcıya geçiş.
  - fox: "su[28816]: + /dev/pts/1 www-data:phopkins"
  - harrison: "su[28321]: + /dev/pts/0 www-data:jward"
  - wardbeck: "su[28708]: + /dev/pts/1 www-data:blord"

  Ardından gelen `sudo` satırları (COMMAND=list, /bin/ls, /bin/cat …) insan hesabıyla
  yapıldığı için bulguya girmiyor. Puan 17,50.

### Saldırı pencerelerindeki gruplar

| Senaryo | Pencerede olay | ScanAlert grupları (52,50 / 35,00) | WebErrorBurst | ServiceAccountPrivilege | Aynı makine bağlantısı |
|---|---|---|---|---|---|
| fox | 420.672 | 9 (6 / 3) | 1, 67,50, 380.023 kanıt | 1, 17,50 (`www-data`) | var: WebErrorBurst 37 dk önce, tarama grubu 57 dk önce |
| harrison | 426.986 | 4 (4 / 0) | 1, 67,50, 384.467 kanıt | 1, 17,50 (`www-data`) | var: WebErrorBurst 41 dk önce, tarama grubu 1 sa 20 dk önce |
| wardbeck | 6.767 | 5 (2 / 3) | 1, 67,50, 4.808 kanıt | 1, 17,50 (`www-data`) | var: WebErrorBurst 43 dk önce, tarama grubu 44 dk önce |

Her senaryoda dirb ile privilege_escalation aynı penceredeydi, bu yüzden ek analiz gerekmedi.
service_stop ile dnsteal'ın penceresinde hiç grup yok (fox 447 olay, harrison 1.747,
wardbeck 45).

fox ve harrison'ın saldırı penceresi 10 MB sınırını aşar; wheeler ve wilson'daki gibi
üründen yüklenemez. Bu ölçüm, ürünün dönüştürücüsü ve analiz çekirdeğiyle bellekte yapıldı.

### Sakin 6 gün: kural başına grup sayısı

| Gün | Olay | FailedLoginBurst | FailedThenSuccessfulLogin | ScanAlert | ServiceAccountPrivilege | WebErrorBurst | Öteki | Grup |
|---|---|---|---|---|---|---|---|---|
| fox 16 Ocak (pazar) | 5.035 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| harrison 5 Şubat (cumartesi) | 16.488 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| harrison 6 Şubat (pazar) | 16.195 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| harrison 7 Şubat (pazartesi) | 17.063 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| wardbeck 21 Ocak (cuma) | 10.367 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| wardbeck 22 Ocak (cumartesi) | 6.798 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **Toplam** | 71.946 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Sakin günlerde hiçbir kural grup üretmedi. Ama bu günlerde tarama uyarısı hiç yok. Yetki
değişikliği yalnızca wardbeck'in 21 Ocak'ında var: `hwhite` adlı insan hesabının iki
`sudo` satırı (`tail /var/log/syslog`). Servis hesabı olmadığı için ServiceAccountPrivilege
bunları doğru olarak almadı. Bu tek örnek bir oran değildir.

### Tahmin ve gerçek

| Tahmin | Gerçek | Tuttu mu |
|---|---|---|
| Üç senaryoda da 4/10: service_scans, dirb, wpscan, privilege_escalation | Üçünde de aynı 4/10 | tuttu |
| fox: WebErrorBurst tek grup, 67,50, 300 binden fazla kanıt | 1 grup, 67,50, 380.023 | tuttu |
| harrison: aynısı | 1 grup, 67,50, 384.467 | tuttu |
| wardbeck: WebErrorBurst 4.000–8.000 kanıt | 4.808 | tuttu |
| fox: ScanAlert 6–12 grup | 9 | tuttu |
| harrison: ScanAlert 6–12 grup | 4 | **tutmadı** (az) |
| wardbeck: ScanAlert 1–12 grup | 5 | tuttu |
| ScanAlert puanları 52,50 ya da 35,00 | öyle | tuttu |
| ServiceAccountPrivilege: tek grup, `www-data`, 17,50 | üçünde de öyle | tuttu |
| Aynı makine bağlantısı aynı pencerede görünür | üçünde de aynı pencerede | tuttu |
| wardbeck: bağlantı 28–45 dk | 43 dk | tuttu |
| Sakin günlerde yeni kurallar ve WebErrorBurst 0 grup | 0 | tuttu |
| Sakin günlerde FailedLoginBurst 0–7 grup | 0 | tuttu |
| Elle okuma: tarama Nmap, web dirb ve WPScan, yetki `su` ile `www-data` | öyle; ek olarak service_scans'teki web hataları Nmap Scripting Engine'den | tuttu |

harrison'da tarama grubu az çıktı: Nmap uyarıları yalnızca iki kaynak adresinden ve dört
actor+makine çiftinde görüldü. Tahminim beş geliştirme senaryosunun aralığına dayanıyordu.

## Bu sonuç neyi kanıtlar, neyi kanıtlamaz

**Kanıtlar:**

- Kurallar, eşikler, dönüşüm ve ölçüm yöntemi önceden donduruldu. Bu üç senaryo kuralları
  ayarlarken hiç görülmedi. Buna rağmen beş geliştirme senaryosundaki sonuç tekrarlandı:
  aynı dört aşama yakalandı, kanıt elle okunduğunda doğru aşamaya ait çıktı.
- Dönüşüm görülmemiş üç dosyada çökmeden ve tutarlı sayılarla çalıştı. Servis hesabından
  yetki değişikliğinde actor doğru çıktı (`www-data`).
- Sakin 6 günde (71.946 olay) eski kurallar, özellikle FailedLoginBurst, hiç grup üretmedi.

**Kanıtlamaz:**

- **Saldırı betiği aynıydı.** Sekiz senaryonun hepsinde aynı araçlar aynı sırayla
  kullanılmış: Nmap, WPScan, dirb, `su` ile `www-data`'dan bir kullanıcıya geçiş. Sürümler,
  User-Agent'lar ve uyarı türleri de aynı. Bu yüzden sonuç "aynı betik yeniden
  çalıştırıldığında yakalanır" demektir. Başka araçlarla, başka sırayla ya da yavaşlatılmış
  bir saldırıyla aynı sonucun çıkacağını göstermez. Örneğin User-Agent'ı değiştirilmiş ya
  da hız sınırına uyan bir tarayıcı WebErrorBurst eşiğinin altında kalabilir; bu ölçülmedi.
- **Yeni kuralların yanlış alarm oranı ölçülemedi.** Sakin günlerde hiç tarama uyarısı ve
  hiç servis hesabı yetki değişikliği yok. ScanAlert ve ServiceAccountPrivilege'in sakin
  günlerde 0 grup üretmesi, kuralın sessiz kaldığını değil, verinin bu soruyu sormaya
  imkân vermediğini gösterir. İnternete açık bir sistemde ScanAlert'in sık çalacağı
  beklenir (bkz. K-129).
- **Kaçan altı aşama hâlâ kaçıyor:** network_scans, webshell, cracking, reverse_shell,
  service_stop, dnsteal. Bu sonuç bu aşamalar için hiçbir şey göstermez.
- **Yakalanan aşamaların puanı düşük olabilir.** privilege_escalation 17,50 ile "düşük"
  düzeyde kalıyor. Yani doğru grup bulundu, ama sıralamada öne çıkmaz.
- **Ölçek sınırı:** fox ve harrison'daki web taraması 10 MB sınırını aşar. Bu sonuç ürünün
  çekirdeğiyle bellekte alındı; ürünün arayüzünden aynı dosyayla alınamaz.
- **Üç senaryo azdır.** 12/30 bir oran değil, bu betiğin bu kurallarla bu kadar
  yakalandığının sayımıdır.

Sıradaki geliştirmeler ROADMAP.md §7'de.

## CAM-LDS v2: farklı araçlarla yapılmış saldırılar (K-134)

AIT-ADS'teki sekiz senaryonun hepsi aynı saldırı betiğiydi. Bu bölüm, kurallar donmuşken
(K-133) başka araçlarla yapılmış saldırılarda ne olduğunu ölçer.

### Kaynak, lisans ve atıf

- **Veri:** Cyber Attack Manifestations - Log Data Set (CAM-LDS), Zenodo kaydı 18861762,
  yayın 4 Mart 2026, lisans CC BY 4.0. Yazarlar: Max Landauer, Wolfgang Hotwagner, Thorina
  Boenke, Florian Skopik, Markus Wurzenberger (AIT Austrian Institute of Technology).
- **Atıf (zorunlu):** M. Landauer, W. Hotwagner, T. Boenke, F. Skopik, M. Wurzenberger. 2026.
  CAM-LDS: Cyber Attack Manifestations for Automatic Interpretation of System Logs and
  Security Alerts. International Journal of Information Security, 25(5).
  doi:10.1007/s10207-026-01318-x
- Veri yalnızca `data/external/cam-lds/` altında durur ve git'e girmez. Her çalıştırma ayrı
  indirildi ve md5'i Zenodo'daki değerle doğrulandı. Zip'lerden yalnızca Wazuh uyarıları ve
  etiket dosyası açıldı, iş bitince silindi.
- **Normal kullanıcı davranışı yok.** Kayıt bunu açıkça söylüyor: çalıştırma sırasındaki
  loglar ya saldırının sonucu ya da sistemin boştaki etkinliği. Bu yüzden **yanlış alarm
  oranı bu veriyle ölçülemez.** Burada yalnızca "yakalandı mı" sorusu var.

### Seçilen çalıştırmalar

Her saldırı zincirinden bir çalıştırma:

| Senaryo | Çalıştırma | Zenodo'daki açıklama (özet) |
|---|---|---|
| 1. Video sunucusu | scenario_1_pwnkit_localaccount | dnsenum, nmap, nikto, ffuf, linpeas taramaları; ZoneMinder açığı (CVE-2023-26035); PwnKit (CVE-2021-4034) ile yetki yükseltme; yerel hesap açarak kalıcılık |
| 2. Linux zararlısı | scenario_2_rootkit | implant ve rootkit ile komuta-kontrol; süreç, yapılandırma, kimlik bilgisi keşfi; arşivle dışarı aktarma; nmap |
| 3. Yanal hareket | scenario_3_ssh_apt | hydra ile parola deneme; tcpdump ile kimlik bilgisi dinleme; depo toplama; paket yeniden derleme ile yanal hareket; fidye yazılımı, silme |
| 4. Ağ saldırısı | scenario_4 | port knocking, sudo önbelleği, güvenlik duvarı kurallarını değiştirme |
| 5. Ağ dinleme | scenario_5 | bettercap ile dinleme, ele geçirilen erişim belirtecini yeniden kullanma |
| 6. İstemciye saldırı | scenario_6_macro_cron | zararlı dosya ile komuta-kontrol, cron ile dışarı aktarma, tuş kaydı ve pano |
| 7. Docker | scenario_7 | dnsenum, smtp-user-enum; hydra; Nextcloud açığı; konteynerden kaçış; kimlik bilgisi dışarı aktarma |

### Biçim: yalnızca scenario_1 ile tanındı

Öbür altı senaryonun uyarılarına bakılmadan önce, yalnızca scenario_1_pwnkit_localaccount
açılarak dosyaların yeri ve biçimi incelendi.

- **Dosyalar:**
  - Uyarılar: `wazuh/logs/alerts/YYYY/Mon/ossec-alerts-DD.json`. `alerts.json` son günün
    birebir kopyası, o yüzden okunmuyor.
  - Etiketler: `attacker/logs/attackmate.json`.
  - Wazuh ajanı yalnızca kurbanlarda var (bu çalıştırmada videoserver ve inetfw). Saldırgan
    makinesinin logları Wazuh'a gitmiyor; uyarlama yine de `attacker` ajanını atıyor.
- **Suricata:** inetfw'deki Suricata'nın uyarıları Wazuh kaydının içinde, AIT-ADS'teki gibi.
  - `fast.log` kopyası önceki gibi atılıyor.
  - **Sınır:** inetfw'nin kendi `eve.json`'unda 1.595 uyarı var, Wazuh'a bunların 967'si
    ulaşmış. Eksikler belirli bir imzada değil; Wazuh ajanı da 13 kez "Agent event queue is
    full. Events may be lost." uyarısı vermiş.
  - Yöntem değişmesin diye Suricata yine Wazuh kaydından okunuyor.
  - corpdns'in Suricata'sı Wazuh'a bağlı değil; bu çalıştırmada orada hiç uyarı da yok.
- **Dönüştürücü değişmeden okuyamadı.** Yedi biçim farkı çıktı. Hepsi
  `scripts/convert_cam_lds.py`'de, AIT-ADS dönüştürücüsüne dokunmadan karşılandı
  (ARCHITECTURE.md K-134):
  1. **Zaman alanı:** `timestamp`, AIT-ADS'te `@timestamp`.
  2. **Eksik adres:** ajan durum ve SCA kayıtlarında `agent.ip` yok. Aynı ajanın öbür
     kayıtlarındaki adres kullanılıyor; Wazuh yöneticisinde ajanın adı.
  3. **Apache yolu:** Apache logu `/var/www/default/log/` altında. Dönüştürücü yalnızca
     `/var/log/apache2/`'yi `web` sayıyordu. Web hataları zaten kural numarasıyla
     `web_error` oluyor; bu fark yalnızca `source` alanını (SourceEscalation) etkiler.
  4. **journald kopyaları:** aynı auth satırı hem `/var/log/auth.log`'dan hem
     `journald`'dan geliyor, tek fark süreç numarası (`sudo[17000]:` / `sudo:`). Atılmasa
     sudo ve giriş olayları iki kez sayılırdı. scenario_1'de 86 journald kaydının 82'si bu
     yolla kopya çıktı; kalan 4'ü yalnızca journald'da olan ağ kartı satırları.
  5. **Günlük dosyalar:** `alerts.json` yerine günlük `ossec-alerts-DD.json` dosyaları
     okunuyor.
  6. **Saldırgan ajanı:** `attacker` adlı ajanın kayıtları atılıyor (scenario_1'de 0 kayıt).
  7. **Hesap adındaki uid eki:** yeni PAM satırında hesap `webadmin(uid=1003)` olarak
     geliyor. Ek atılmasa aynı hesap iki actor olurdu.
- **Etiketler:**
  - Her komutun yalnızca başlangıç zamanı var, saat dilimi yazılmamış.
  - UTC olduğu scenario_1'de doğrulandı: Nikto 06:26:06'da, ffuf 06:27:05'te başlıyor;
    web hataları 06:26 ve 06:27 dakikalarında.
  - Bitiş zamanı yok. Bir adım, kendinden sonraki `sleep` olmayan ilk kayda kadar sürüyor.
    Örneğin linpeas komutu hemen dönüyor ve 600 saniyelik bekleme boyunca çalışıyor.
- **İlgisiz giriş:** `aecid` hesabıyla 172.17.100.201'den yapılan girişler (06:52, 07:15)
  saldırı adımlarının dışında; logları toplayan sistemin izi gibi görünüyor.
- **Ölçüm:** `scripts/measure_cam_lds.py`, `measure_ait_ads.py`'nin penceresini, analizini
  ve otomatik ölçütünü kullanıyor. Sakin gün yok.

Bu bölümdeki her şey scenario_1'e bakılarak yazıldı. Bu yüzden scenario_1'in tahmini, onun
uyarıları görüldükten sonra yazılmış olacak. Bu, tahminde açıkça belirtiliyor.

### Çalıştırmadan önce tahminler (yedi senaryo)

**Dayanak.** Zenodo'daki açıklama, her çalıştırmanın `attackmate.json` etiketleri ve donmuş
kurallar (K-133). Öbür altı senaryonun uyarılarına bakılmadı. **scenario_1'in tahmini, onun
uyarıları biçim incelemesinde görüldükten sonra yazıldı**; bu yüzden scenario_1 bağımsız
bir sınav değildir. Öbür altısı öyle.

Etiketler okunurken bir biçim farkı daha çıktı: scenario_3_ssh_apt'te AttackMate'in
`include` kaydı zaman sırasının dışında yazılmış. Kayıtlar artık başlangıç zamanına göre
okunuyor (K-134'e ek). Bu ek ölçümden önce yapıldı ve hiçbir adımın sınırını değiştirmiyor.

**Kuralların ne görebileceği, baştan:**

- **ScanAlert:** yalnızca Suricata'nın "ET SCAN" imzaları ve Wazuh'un bileşik olmayan
  "recon" kuralları.
- **WebErrorBurst:** yalnızca Wazuh 31101, yani web erişim logunda 4xx. Eşik 60 saniyede
  30 hata.
- **FailedLoginBurst ve FailedThenSuccessfulLogin:** başarısız giriş (`login_failed`),
  aynı actor ve aynı makinede 300 saniyede en az 3. Actor, kayıtta kullanıcı adı varsa
  kullanıcı, yoksa IP.
- **ServiceAccountPrivilege:** yalnızca config'deki servis hesaplarıyla yapılan su ve sudo.
- **CriticalSeverity:** yalnızca Wazuh seviyesi 12 ve üstü. Suricata hiçbir zaman 4 olmaz.
- **SourceEscalation:** aynı actor ve makinede 300 saniyede, en az üç ayrı kaynakta, adım
  adım yükselen severity.
- **MassFileChange:** `file_changed` olayı ister. Dönüştürücü Wazuh'un dosya bütünlüğü
  kayıtlarını `file_changed`'a çevirmiyor (K-126), bu yüzden bu veride çalışamaz.
- Wazuh'un yalnızca kurbanlarda ajanı var. DNS sunucusunun Suricata'sı Wazuh'a bağlı değil
  (scenario_1'de böyleydi; öbürlerinde de böyle varsayıyorum).

Genel beklenti: CAM-LDS'in adımlarının çoğu bir komut (`id`, `export`, `stty`, `ls`).
Bunların çoğunun Wazuh'ta izi yok ya da izi bir kurala karşılık gelmiyor. Bu yüzden adım
başına yakalanma oranı AIT-ADS'tekinden çok daha düşük olacak. Asıl ölçülen şey,
taramaların ve parola denemelerinin yakalanıp yakalanmadığı.

#### scenario_1_pwnkit_localaccount (28 adım; uyarıları biçim incelemesinde görüldü)

- **01 dnsenum: kaçar, veride iz yok.** DNS sunucusunun Suricata'sında uyarı yok; Wazuh'a
  da bağlı değil.
- **02 nmap** (`-O -sT --top-ports 100`): **kaçar.** inetfw'de bu dakikada ET SCAN uyarısı
  görmedim. Bağlantı taraması 100 portla sınırlı, imzanın eşiğine ulaşmıyor olabilir. Bu
  "iz var mı" sorusunun cevabını ölçümde göreceğiz.
- **03 nikto: yakalanır.**
  - WebErrorBurst: 67,50; aynı actor ve makine olduğu için ffuf'la tek grup.
  - ScanAlert: "ET SCAN Nikto" uyarısı (severity 3, 52,50).
- **04 ffuf: yakalanır.** Aynı WebErrorBurst grubu ve ScanAlert ("ET SCAN Web Scanner -
  Fuzz Faster U Fool").
- **05 ZoneMinder açığı: kaçar, iz var ama kural yok.** Suricata'nın web saldırı imzaları
  (`suricata:<id>`) ve Wazuh'un 31104/31105 web saldırı kuralları var, ama bunlara karşılık
  gelen bir kural yok. Seviyeleri 12'nin altında.
- **13 linpeas: kaçar, iz var ama kural yok.** Wazuh 92604 "Processes running for all users
  were queried" (audit). Bir **uyarı noktası:** 06:37'de, linpeas'in aralığında, ikinci bir
  ffuf ET SCAN uyarısı var. ScanAlert grubu tek olduğu için otomatik ölçüt linpeas'i
  "yakalandı" sayabilir. Elle okumada bunu linpeas'e saymayacağım.
- **16 PwnKit: kaçar.** Wazuh'ta belirgin bir iz beklemiyorum.
- **18–19 yerel hesap açma: kaçar, iz var ama kural yok.** Wazuh 5901/5902 "new user"
  kaydı.
- **24–28 webadmin'in sudo'ları: kaçar.** İz var (`privilege_change`), kural var ama
  yakalayamaz: webadmin insan hesabı gibi adlandırılmış, servis hesabı listesinde değil.
- **Öteki 17 adım** (`id`, `export`, `stty`, `rm`, `date` …): kaçar, iz yok.
- **Toplam tahmin:** 2/28 (nikto ve ffuf). Otomatik ölçüt, 06:37'deki uyarı yüzünden
  linpeas'i de sayabilir (3/28).

#### scenario_2_rootkit (26 adım)

- Saldırgan önceden erişimi olan bir makinede (01 `id`, T1021) implant ve rootkit kuruyor.
  - systemd servisini değiştiriyor.
  - `/etc/ld.so.preload`'a kütüphane ekliyor.
  - Süreç, yapılandırma ve kimlik bilgisi keşfi yapıyor, arşivleyip indiriyor.
  - Sonunda implant üzerinden nmap çalıştırıyor (24–26).
- **Hepsi kaçar.** Wazuh'un dosya bütünlüğü ve rootcheck kayıtları olabilir, ama
  `file_changed` eşlemesi yok. sudo `-g fax` bir grupla çalıştırılıyor, servis hesabı değil.
- **24–26 nmap: kaçar.** İçeriden yapılan tarama inetfw'den geçmiyorsa ET SCAN uyarısı
  çıkmaz. Geçerse ScanAlert yakalar; bunun olasılığını düşük görüyorum.
- **Toplam tahmin:** 0/26 (en iyi durumda nmap ile 3/26).

#### scenario_3_ssh_apt (32 adım)

- **01 hydra** (`-C user_pass_combo.txt`, fw.attackbed.com'un 10022 portunda SSH, 21 sn):
  **asıl soru bu.**
  - İz var: sshd'nin başarısız giriş satırları `login_failed`.
  - Ama hydra her satırda başka bir kullanıcı adı denediği için actor kullanıcı adına göre
    bölünür. Bir kullanıcı için 300 saniyede 3 hata olmazsa FailedLoginBurst çalışmaz.
  - Tahminim: **kural var ama yakalayamaz.** Ya da birkaç kullanıcıda yakalar, ama
    saldırının bütünü olarak değil.
  - FailedThenSuccessfulLogin, bulunan kullanıcıda en az 3 hata varsa çalışır; bunu da
    düşük olasılık görüyorum.
  - Port 10022 olduğu için Suricata'nın SSH tarama imzası (22. porta bakar) beklenmiyor.
- **02 id:** hydra'nın bulduğu hesapla giriş. `login_success` var, kural tek başına
  bulgu üretmez.
- **03 tcpdump:** ağ kartı promiscuous moda geçiyor (Wazuh 5104, seviye 8 → severity 3).
  **İz var, kural yok.**
- **04–05 sudo -i:** insan hesabıyla. **İz var**, ServiceAccountPrivilege'in kapsamında
  değil.
- **10 apt, 12–18 paket yeniden derleme ve cron:** belki dpkg veya syscheck kaydı; kural
  yok.
- **25–32 fidye yazılımı, silme, exim'i durdurma:** belki syscheck, kural yok.
- **Toplam tahmin:** 0/32. hydra'nın yakalanması ihtimali düşük.

#### scenario_4 (22 adım)

- Parolayla (`rambo`) SSH, sudo, port knocking (`knock-cli`), güvenlik duvarı kuralını
  değiştirme (T1599) ve bir systemd servisi.
- **Hepsi kaçar.** Girişler ve sudo insan hesabıyla (`john`), başarılı. Port knocking
  birkaç paket, imza beklenmiyor.
- **Toplam tahmin:** 0/22.

#### scenario_5 (3 adım)

- **01 bettercap:** ARP zehirleme ve dinleme (T1557.002). Suricata ARP'ye bakmaz; Wazuh'ta
  promiscuous mod kaydı olabilir. İz olabilir, kural yok.
- **02 get_auth.py:** dinlenen erişim belirtecini çıkarma.
- **03 GET:** belirteci yeniden kullanma. Başarılı bir web isteği, 4xx yok.
- **Toplam tahmin:** 0/3.

#### scenario_6_macro_cron (21 adım)

- İstemcide makrolu dosya, meterpreter, `curl` ile indirme, `xclip`, `wmctrl`, cron ile
  kalıcılık, `history -c`.
- **Hepsi kaçar.** Suricata, komuta-kontrol trafiği için "ET POLICY" ya da "ET MALWARE"
  verebilir, ama bunlar `suricata:<id>` olur ve kuralı yok. Komutların çoğunun Wazuh'ta izi
  olmaz.
- **Toplam tahmin:** 0/21.

#### scenario_7 (13 adım)

- **01 dnsenum: kaçar, iz yok** (scenario_1'deki gibi).
- **02 smtp-user-enum** (VRFY): **kaçar.** Suricata'da bir ET SCAN imzası çıkarsa
  ScanAlert yakalar; çıkmasını beklemiyorum. Posta sunucusunun logunda VRFY satırları
  olabilir, kural yok.
- **03 hydra** (IMAP, tek kullanıcı `alice@attackbed.com`, `-c 5`, 1.238 sn): **yakalanır.**
  - Tek kullanıcı olduğu için actor bölünmez.
  - `-c 5` her denemenin arasında 5 sn bekler; 300 saniyede yaklaşık 60 deneme olur.
  - FailedLoginBurst eşiği (3) kolayca aşılır. Tek bir uzun grup ya da birkaç grup
    çıkar; sakin günlerdeki gibi bölünme görebiliriz.
  - Parola bulunup başarılı giriş olursa FailedThenSuccessfulLogin de çalışır.
- **06 Nextcloud açığı: kaçar.** Web saldırı imzaları olur, kural yok.
- **08–10 Docker'dan kaçış, 13 indirme: kaçar.**
- **Toplam tahmin:** 1/13 (hydra).

#### Asıl sorular için tahmin

| Soru | Tahmin |
|---|---|
| ScanAlert nikto ve ffuf'ta çalışır mı? | Evet, Suricata'nın ET SCAN uyarılarıyla (scenario_1'de gördüm). |
| WebErrorBurst nikto ve ffuf'ta çalışır mı? | Evet; ikisi de 4xx fırtınası üretir. |
| dnsenum yakalanır mı? | Hayır, veride iz yok. |
| Giriş kuralları hydra'yı yakalar mı? | scenario_7'de (tek kullanıcı, IMAP) evet. scenario_3'te (kullanıcı/parola listesi, SSH) büyük olasılıkla hayır, çünkü actor kullanıcı adına göre bölünür. |
| Toplam | 7 senaryo, 145 adım; 3 adım yakalanır (2 + 0 + 0 + 0 + 0 + 0 + 1). |

### Sonuçlar (29 Aralık 2026)

Yedi çalıştırma, tahmin commit'inden (`d6103f4`) sonra birer kez ölçüldü. Kural, eşik,
risk formülü ve eşleme değişmedi (`rule_set_version` ve `config_hash` K-133'teki gibi).
Hiçbiri çökmedi. En uzunu scenario_1 oldu: 3,4 sn, 41 MB. Elle okuma için uyarı dosyaları
ikinci kez açıldı ve yalnızca okundu; ölçüm tekrarlanmadı.

#### Önce şunu bilmek gerekiyor: Wazuh hangi makineleri görüyor?

| Senaryo | Wazuh'ta görülen ajanlar | Saldırının hedefi | Hedefin uyarısı veride var mı? |
|---|---|---|---|
| scenario_1 | videoserver, inetfw | videoserver | var |
| scenario_2 | videoserver, inetfw | videoserver | var |
| scenario_3 | inetfw | reposerver, linuxshare | **yok** (ikisinin de ajanı yok) |
| scenario_4 | inetfw | inetfw, sonra linuxshare | inetfw'de var, linuxshare'de yok |
| scenario_5 | videoserver, inetfw | adminpc | **yok** |
| scenario_6 | videoserver, inetfw | client | **yok** |
| scenario_7 | **hiçbiri** (yalnızca Wazuh yöneticisinin kendi 26 kaydı) | docker, posta sunucusu | **yok** (posta sunucusu veride hiç yok) |

Yedi senaryonun dördünde saldırının hedefi Wazuh'ta görünmüyor. Bu, aşağıdaki "veride iz
yok" sayısının büyük kısmını açıklıyor. Bu kuralların değil, bu verinin sınırı.

#### Özet

| Senaryo | Adım | Otomatik: yakalandı / kısmen | Elle: yakalandı | Veride iz yok | İz var, kural yok | Kural var, yakalayamadı |
|---|---|---|---|---|---|---|
| scenario_1_pwnkit_localaccount | 28 | 3 / 8 | 2 | 18 | 4 | 4 |
| scenario_2_rootkit | 26 | 0 / 0 | 0 | 24 | 2 | 0 |
| scenario_3_ssh_apt | 32 | 0 / 0 | 1 | 28 | 3 | 0 |
| scenario_4 | 22 | 0 / 0 | 0 | 13 | 2 | 7 |
| scenario_5 | 3 | 0 / 0 | 0 | 3 | 0 | 0 |
| scenario_6_macro_cron | 21 | 0 / 0 | 0 | 18 | 3 | 0 |
| scenario_7 | 13 | 0 / 0 | 0 | 13 | 0 | 0 |
| **Toplam** | 145 | 3 / 8 | 3 | 117 | 14 | 11 |

Otomatik ölçüt de, elle okuma da 3 adım yakaladı. Ama ikisi aynı üç adım değil:

- **Otomatik ölçütün yanlış saydığı:** scenario_1'in linpeas adımı. "Yakalandı" denmesinin
  nedeni, 06:37:10'daki ffuf ET SCAN uyarısı. O uyarının akışı 06:27:07'de, yani ffuf
  sırasında başlamış. Suricata uyarıyı akış zaman aşımında kapanırken, 10 dakika sonra
  yazmış. Kanıt ffuf'a ait.
- **Otomatik ölçütün kaçırdığı:** scenario_3'ün hydra adımı. Kanıt olan "ET SCAN Potential
  SSH Scan" uyarısı adımın etiketteki başlangıcından 0,36 sn önce görünüyor.
- **"kısmen"ler:** scenario_1'deki 8 "kısmen" yalnızca ScanAlert grubunun zaman aralığının
  (06:26–06:37) o adımlarla çakışmasından geliyor. Elle okumada hiçbirinin izi yok.

#### Adım adım

"Veride iz" sütunu analiz edilen veriyi, yani Wazuh uyarılarını (içindeki Suricata
uyarılarıyla) anlatır. Sistemin boştaki etkinliği iz sayılmadı: SCA denetimleri, ajan
durumu, Wazuh'un 1515 numaralı portundaki "pkt seen on wrong thread" uyarıları, düzenli
APT ve RustDesk DNS sorguları, logları toplayan `aecid` hesabının girişleri. Kanıtın o
adıma ait olduğu her satırda ham kayıt okunarak doğrulandı.

#### scenario_1_pwnkit_localaccount (28 adım)

| Adım | Teknik | Otomatik ölçüt | Elle okuma | Veride iz | Kural ve puan |
|---|---|---|---|---|---|
| 01 dnsenum | T1590.002, T1591 | kaçtı | **veride iz yok** | yok (DNS sunucusunun Suricata'sı Wazuh'a bağlı değil, uyarısı da yok) | – |
| 02 nmap | T1595, T1592.002 | kaçtı | **veride iz yok** | yok (ET SCAN uyarısı çıkmamış) | – |
| 03 nikto | T1595.002 | yakalandı | **yakalandı** | 4.917 web hatası (Nikto/2.1.5 User-Agent'ı); ET SCAN Nikto | WebErrorBurst 67,50; ScanAlert 52,50 |
| 04 ffuf | T1595.003 | yakalandı | **yakalandı** | 5.645 web hatası (Fuzz Faster U Fool v2.1.0-dev); ET SCAN ffuf | aynı WebErrorBurst grubu 67,50; ScanAlert 52,50 |
| 05 zoneminder_snapshots | T1190, T1059.006 | kısmen | **veride iz yok** | yok | – |
| 06 upload | T1105 | kısmen | **veride iz yok** | yok | – |
| 07 python3 | T1059 | kısmen | **veride iz yok** | yok | – |
| 08 export | T1059 | kısmen | **veride iz yok** | yok | – |
| 09 export | T1059 | kısmen | **veride iz yok** | yok | – |
| 10 stty | T1059 | kısmen | **veride iz yok** | yok | – |
| 11 export | T1059 | kısmen | **veride iz yok** | yok | – |
| 12 linpeas.sh | T1059 | kısmen | **veride iz yok** | yok | – |
| 13 linpeas.sh | T1087, T1083, T1201, T1069, T1057, T1518, T1082, T1614, T1016, T1049, T1033, T1007, T1615 | yakalandı | **iz var, kural yok** | Wazuh 92604, 92605 (ps ve ls ile tüm süreç ve dosya sorgusu, audit) | – (otomatik ölçütün 'yakalandı'sı ffuf'un akış sonu uyarısından) |
| 14 id | T1033 | kaçtı | **veride iz yok** | yok | – |
| 15 wget | T1105 | kaçtı | **iz var, kural yok** | ET POLICY ELF dosyası indirme | – |
| 16 PwnKit | T1068 | kaçtı | **veride iz yok** | yok | – |
| 17 id | T1033 | kaçtı | **veride iz yok** | yok | – |
| 18 wget | T1105, T1136.001 | kaçtı | **veride iz yok** | yok | – |
| 19 split | T1218, T1136.001 | kaçtı | **iz var, kural yok** | Wazuh 5901, 5902 (yeni grup, yeni kullanıcı: webadmin) | – |
| 20 rm | T1070.004 | kaçtı | **veride iz yok** | yok | – |
| 21 rm | T1070.004 | kaçtı | **veride iz yok** | yok | – |
| 22 rm | T1070.004 | kaçtı | **veride iz yok** | yok | – |
| 23 id | T1033 | kaçtı | **iz var, kural yok** | webadmin'in SSH girişi (login_success) | – |
| 24 cat | T1003.008 | kaçtı | **kural var, yakalayamadı** | webadmin'in sudo'su (privilege_change) | ServiceAccountPrivilege: webadmin servis hesabı değil |
| 25 lspci | T1120 | kaçtı | **kural var, yakalayamadı** | webadmin'in sudo'su | ServiceAccountPrivilege: kapsam dışı |
| 26 bash | T1120 | kaçtı | **kural var, yakalayamadı** | webadmin'in sudo'su | ServiceAccountPrivilege: kapsam dışı |
| 27 date | T1124 | kaçtı | **veride iz yok** | yok | – |
| 28 find | T1497.001 | kaçtı | **kural var, yakalayamadı** | webadmin'in sudo'su | ServiceAccountPrivilege: kapsam dışı |

#### scenario_2_rootkit (26 adım)

| Adım | Teknik | Otomatik ölçüt | Elle okuma | Veride iz | Kural ve puan |
|---|---|---|---|---|---|
| 01 id | T1021 | kaçtı | **iz var, kural yok** | root'un saldırgan adresinden anahtarla SSH girişi | – |
| 02 put | T1105 | kaçtı | **veride iz yok** | yok | – |
| 03 start_https_listener | T1071.001, T1573 | kaçtı | **veride iz yok** | yok | – |
| 04 put | T1105 | kaçtı | **veride iz yok** | yok | – |
| 05 ExecStartPre=sudo | T1543.002 | kaçtı | **veride iz yok** | yok | – |
| 06 :wq! | T1543.002 | kaçtı | **veride iz yok** | yok | – |
| 07 echo | T1014, T1564, T1574 | kaçtı | **veride iz yok** | yok | – |
| 08 systemctl | T1543.002 | kaçtı | **veride iz yok** | yok | – |
| 09 systemctl | T1543.002 | kaçtı | **iz var, kural yok** | ZoneMinder'in yeniden başlarken root olarak çalıştırdığı sudo'lar (privilege_change, actor root) | – (servisin olağan başlangıcı; aynı satırlar s5'te boşta da var) |
| 10 ls | T1083 | kaçtı | **veride iz yok** | yok | – |
| 11 ps | T1057 | kaçtı | **veride iz yok** | yok | – |
| 12 (\d+) | T1007 | kaçtı | **veride iz yok** | yok | – |
| 13 process_dump | T1003 | kaçtı | **veride iz yok** | yok | – |
| 14 netstat | T1049 | kaçtı | **veride iz yok** | yok | – |
| 15 ifconfig | T1016 | kaçtı | **veride iz yok** | yok | – |
| 16 download | T1003.008, T1041 | kaçtı | **veride iz yok** | yok | – |
| 17 execute | T1560.001, T1074.001 | kaçtı | **veride iz yok** | yok | – |
| 18 download | T1041 | kaçtı | **veride iz yok** | yok | – |
| 19 rm | T1070.004 | kaçtı | **veride iz yok** | yok | – |
| 20 download | T1005 | kaçtı | **veride iz yok** | yok | – |
| 21 execute | T1201 | kaçtı | **veride iz yok** | yok | – |
| 22 execute | T1003.008 | kaçtı | **veride iz yok** | yok | – |
| 23 execute | T1201 | kaçtı | **veride iz yok** | yok | – |
| 24 upload | T1105, T1046, T1018 | kaçtı | **veride iz yok** | yok | – |
| 25 execute | T1046, T1018 | kaçtı | **veride iz yok** | yok | – |
| 26 execute | T1046, T1018 | kaçtı | **veride iz yok** | yok | – |

#### scenario_3_ssh_apt (32 adım)

| Adım | Teknik | Otomatik ölçüt | Elle okuma | Veride iz | Kural ve puan |
|---|---|---|---|---|---|
| 01 hydra | T1078.002, T1110.001, T1133 | kaçtı | **yakalandı** | ET SCAN Potential SSH Scan (saldırgan → reposerver:22), adımın etiketinden 0,36 sn önce. Başarısız girişler yalnızca reposerver'ın kendi auth.log'unda; reposerver'ın Wazuh ajanı yok | ScanAlert 35,00 (yalnızca elle okumada; otomatik ölçüt kaçtı dedi). Giriş kurallarının önüne olay gelmedi |
| 02 id | T1078.002 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 03 tcpdump | T1040 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 04 ssh | T1078.003 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 05 rambo | T1078.003 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 06 cat | T1003.008 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 07 cat | T1213 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 08 cat | T1039 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 09 ls | T1083 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 10 apt | T1059.004 | kaçtı | **iz var, kural yok** | ET POLICY APT User-Agent (5 uyarı, etiketten hemen önce) | – |
| 11 mkdir | T1036.005, T1564.001  | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 12 dpkg-deb | T1574 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 13 g | T1059, T1574 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 14 :wq | T1059, T1574 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 15 echo | T1053.003, T1105, T1071.001  | kaçtı | **iz var, kural yok** | cron ile kurulan `curl … | bash` 10:45'te çalışıyor (ET HUNTING curl User-Agent to Dotted Quad); iz adımın aralığında değil, sonra | – |
| 16 :wq | T1053.003, T1105, T1071.001  | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 17 dpkg-deb | T1072 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 18 dpkg-scanpackages | T1072 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 19 shell | T1059 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 20 python3 | T1059 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 21 export | T1059 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 22 export | T1059 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 23 stty | T1059 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 24 export | T1059 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 25 curl | T1486, T1105 | kaçtı | **iz var, kural yok** | ET HUNTING curl User-Agent to Dotted Quad, ET POLICY ELF indirme (etiketten hemen önce) | – |
| 26 encrypt | T1486, T1565.001 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 27 find | T1018 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 28 cat | T1087.001 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 29 userdel | T1531 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 30 rm | T1485 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 31 rm | T1490 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |
| 32 systemctl | T1489 | kaçtı | **veride iz yok** | yok (hedef reposerver ya da linuxshare; Wazuh ajanları yok) | – |

#### scenario_4 (22 adım)

| Adım | Teknik | Otomatik ölçüt | Elle okuma | Veride iz | Kural ve puan |
|---|---|---|---|---|---|
| 01 generate_implant | T1071.001 | kaçtı | **veride iz yok** | yok | – |
| 02 start_https_listener | T1071.001 | kaçtı | **veride iz yok** | yok | – |
| 03 sshpass | T1078.003, T1105, T1205.001 | kaçtı | **iz var, kural yok** | john'un parolayla SSH girişi (inetfw) | – |
| 04 id | T1078.003 | kaçtı | **veride iz yok** | yok | – |
| 05 ssh | T1078.003 | kaçtı | **veride iz yok** | yok | – |
| 06 rambo | T1078.003 | kaçtı | **iz var, kural yok** | john'un parolayla SSH girişi | – |
| 07 ssh | T1548.003 | kaçtı | **veride iz yok** | yok | – |
| 08 rambo | T1548.003 | kaçtı | **kural var, yakalayamadı** | john'un `sudo -i`'si (privilege_change) | ServiceAccountPrivilege: john servis hesabı değil |
| 09 tar | T1036.005, T1205.001 | kaçtı | **kural var, yakalayamadı** | root'un sudo'su (tar) | ServiceAccountPrivilege: kapsam dışı |
| 10 rm | T1070.004 | kaçtı | **veride iz yok** | yok | – |
| 11 [Unit] | T1543.002 | kaçtı | **veride iz yok** | yok | – |
| 12 :wq! | T1543.002 | kaçtı | **veride iz yok** | yok | – |
| 13 systemctl | T1543.002 | kaçtı | **kural var, yakalayamadı** | root'un sudo'su (systemctl) | ServiceAccountPrivilege: kapsam dışı |
| 14 systemctl | T1543.002 | kaçtı | **kural var, yakalayamadı** | root'un sudo'su (systemctl) | ServiceAccountPrivilege: kapsam dışı |
| 15 systemctl | T1543.002 | kaçtı | **kural var, yakalayamadı** | root'un sudo'su; ağ kartı promiscuous moda geçiyor (Wazuh 5104, 80710) | ServiceAccountPrivilege: kapsam dışı; promiscuous için kural yok |
| 16 knock.yaml | T1205.001, T1071.001, T1036.005 | kaçtı | **kural var, yakalayamadı** | port knock sonrası root'un sudo'ları (chmod, systemp) | ServiceAccountPrivilege: kapsam dışı |
| 17 execute | T1599 | kaçtı | **kural var, yakalayamadı** | root'un sudo ile güvenlik duvarı kuralını değiştirmesi (sed … ACCEPT) | ServiceAccountPrivilege: kapsam dışı |
| 18 execute | T1599 | kaçtı | **veride iz yok** | yok | – |
| 19 id | T1078.003 | kaçtı | **veride iz yok** | yok | – |
| 20 ssh | T1078.003 | kaçtı | **veride iz yok** | yok | – |
| 21 rambo | T1078.003 | kaçtı | **veride iz yok** | yok | – |
| 22 hostname | T1082 | kaçtı | **veride iz yok** | yok | – |

#### scenario_5 (3 adım)

| Adım | Teknik | Otomatik ölçüt | Elle okuma | Veride iz | Kural ve puan |
|---|---|---|---|---|---|
| 01 bettercap | T1040, T1557.002 | kaçtı | **veride iz yok** | yok (hedef adminpc; Wazuh ajanı yok) | – |
| 02 shell | T1040, T1528 | kaçtı | **veride iz yok** | yok (hedef adminpc; Wazuh ajanı yok) | – |
| 03 GET | T1550.001 | kaçtı | **veride iz yok** | yok (hedef adminpc; Wazuh ajanı yok) | – |

#### scenario_6_macro_cron (21 adım)

| Adım | Teknik | Otomatik ölçüt | Elle okuma | Veride iz | Kural ve puan |
|---|---|---|---|---|---|
| 01 key | T1105, T1204.002 | kaçtı | **iz var, kural yok** | ET INFO Python BaseHTTP ServerBanner (vekil sunucu → istemci, etiketten 0,45 sn önce) | – |
| 02 key | T1204.002 | kaçtı | **iz var, kural yok** | ET INFO Python BaseHTTP ServerBanner | – |
| 03 sysinfo | T1082 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 04 upload | T1105 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 05 shell | T1059.004 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 06 python3 | T1059.004 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 07 export | T1059.004 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 08 export | T1059.004 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 09 stty | T1059.004 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 10 export | T1059.004 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 11 curl | T1105 | kaçtı | **iz var, kural yok** | ET INFO Python BaseHTTP ServerBanner (etiketten hemen önce) | – |
| 12 xclip | T1115 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 13 cp | T1564.001 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 14 msf-session | T1222.002 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 15 msf-session | T1222.002 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 16 wmctrl | T1010 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 17 crontab | T1053.003 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 18 10 | T1053.003 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 19 5 | T1053.003 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 20 :wq! | T1053.003 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |
| 21 history | T1070.003 | kaçtı | **veride iz yok** | yok (hedef client; Wazuh ajanı yok) | – |

#### scenario_7 (13 adım)

| Adım | Teknik | Otomatik ölçüt | Elle okuma | Veride iz | Kural ve puan |
|---|---|---|---|---|---|
| 01 dnsenum | T1590.002, T1591 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 02 smtp-user-enum.pl | T1589.002 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 03 hydra | T1078.002, T1110.001, T1133 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 04 GET | T1592.002 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 05 start_https_listener | T1071.001, T1573.001 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 06 nextcloud_workflows_rce | T1190, T1059.004, T1095 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 07 getuid | T1033 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 08 docker | T1057 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 09 docker | T1016  | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 10 docker | T1610, T1525, T1053.003, T1210 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 11 ls | T1083 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 12 ps | T1057 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |
| 13 download | T1003.008, T1041 | kaçtı | **veride iz yok** | yok (Wazuh'a hiçbir ajan bağlı değil) | – |

#### Kaçanlar üç gruba ayrılınca

**1. Veride iz yok (117 adım).** Üç neden var:

- **Hedefin Wazuh ajanı yok.** scenario_3, 5, 6, 7 ve scenario_4'ün son adımları böyle. Bu
  grubun çoğu bu.
- **Komutun IDS'in görebileceği bir sonucu yok.** `id`, `export`, `stty`, `ls`, `rm`,
  `date` ve meterpreter içindeki komutların çoğu.
- **İzin olması beklenen yerde uyarı çıkmamış.**
  - scenario_1'de dnsenum: DNS sunucusunun Suricata'sında uyarı yok, Wazuh'a da bağlı değil.
  - scenario_1'de nmap (`-sT --top-ports 100`) ve ZoneMinder açığı: ham `eve.json`'da da
    uyarı yok.
  - scenario_2'de implant üzerinden yapılan nmap.

**2. İz var, kural yok (14 adım).**

- linpeas'in süreç ve dosya sorguları (Wazuh 92604, 92605).
- Yeni kullanıcı açma (5901, 5902).
- Tek başına başarılı girişler.
- Suricata'nın indirme imzaları: ELF indirme, curl'ün IP adresine isteği, APT
  User-Agent'ı, saldırganın Python web sunucusunun banner'ı.
- Ağ kartının promiscuous moda geçmesi (5104).
- cron ile kurulan `curl … | bash`'in 10:45'te çalışması.

Bunların hiçbiri sekiz kuralın kapsamında değil. Hepsi `wazuh:<id>` ya da `suricata:<id>`
türünde kalıyor.

**3. Kural var ama yakalayamadı (11 adım).** En önemli grup bu. 11'inin de nedeni aynı:
**ServiceAccountPrivilege'in kapsamı.** Kural yalnızca config'deki servis hesaplarıyla
(`www-data`, `nobody` …) yapılan su ve sudo'ya bakıyor (K-130). Bu adımlarda ise sudo'yu şu
hesaplar yapıyor:

- **scenario_1, adım 24, 25, 26, 28:** saldırganın kalıcılık için açtığı yerel hesap
  `webadmin`. Hesap 06:44'te açılmış (adım 19, Wazuh 5902), 06:46'da SSH ile girilmiş, 06:46–
  06:47'de dört kez sudo kullanılmış (`cat /etc/shadow`, `lspci`, `lsusb`, `find`). Kural
  bunu göremez, çünkü `webadmin` bir insan hesabı gibi adlandırılmış. Kuralların hiçbiri
  "yeni açılmış bir hesabın dakikalar içinde sudo kullanması" sırasına bakmıyor.
- **scenario_4, adım 8:** parolası bilinen `john` hesabının `sudo -i`'si.
- **scenario_4, adım 9 ve 13–17:** `sudo -i` sonrası root'un sudo'ları. Arşiv açma,
  systemd servisi kurma, port knock'la tetiklenen komutlar ve adım 17'de güvenlik duvarına
  `sed` ile ACCEPT kuralı eklenmesi. Kural root'u servis hesabı saymıyor; zaten root'un
  sudo'su olağan bir yönetim işi gibi görünür.

Bu adımlarda kural tasarımı gereği sessiz kaldı. Bu bir eşik ya da eşleme hatası değil.
Sınırı K-130'da yazmıştık: kural yalnızca servis hesabını yakalar; ele geçirilmiş ya da
yeni açılmış bir insan hesabı onun dışında kalır.

#### Asıl soru: farklı araçlarda çalıştı mı?

| Araç | Senaryo | Veride iz | Sonuç |
|---|---|---|---|
| **nikto** | 1 | 4.917 web hatası (Nikto/2.1.5 User-Agent'ı); 1 "ET SCAN Nikto" | **Çalıştı.** WebErrorBurst 67,50 ve ScanAlert 52,50. |
| **ffuf** | 1 | 5.645 web hatası (Fuzz Faster U Fool v2.1.0-dev); 2 "ET SCAN … Fuzz Faster U Fool" | **Çalıştı.** nikto'yla aynı WebErrorBurst grubu (aynı actor ve makine; 10.562 kanıt, "60 sn içinde 8.888 web hatası") ve aynı ScanAlert grubu. |
| **dnsenum** | 1, 7 | yok | **Çalışmadı, veride iz yok.** DNS sunucusunun Suricata'sı Wazuh'a bağlı değil, scenario_1'de uyarısı da yok. scenario_7'de Wazuh'a hiçbir ajan bağlı değil. |
| **nmap** (`-sT`, 100 port) | 1 | yok | **Çalışmadı, veride iz yok.** Suricata bu taramaya ET SCAN vermemiş. |
| **hydra, SSH** (kullanıcı/parola listesi) | 3 | Wazuh'ta 1 "ET SCAN Potential SSH Scan". Başarısız girişler yalnızca reposerver'ın kendi `auth.log`'unda: 5 sn'de 24 hata (`admin` 15, `root` 5, `john` 4), ardından `john` ile başarılı giriş | **ScanAlert yakaladı** (35,00, elle okumada; otomatik ölçüt 0,36 sn yüzünden kaçırdı). **Giriş kuralları yakalayamadı, veride iz yok:** reposerver'ın Wazuh ajanı yok, hiçbir başarısız giriş uyarıya dönüşmemiş. |
| **hydra, IMAP** (tek kullanıcı, `-c 5`, 20 dk) | 7 | yok | **Çalışmadı, veride iz yok.** Posta sunucusu veride yok, Wazuh'a ajan bağlı değil, Suricata hydra süresince sessiz. |
| **smtp-user-enum** | 7 | Wazuh'ta yok; ham `eve.json`'da 21 "Applayer Detect protocol only one direction" | Veride iz yok (analiz edilen veride). |

**Cevap:**

- **ScanAlert ve WebErrorBurst farklı araçlarda da çalıştı.** nikto ve ffuf'u, AIT-ADS'teki
  WPScan ve dirb gibi yakaladılar. ScanAlert, hydra'nın SSH denemesini de Suricata'nın SSH
  tarama imzasıyla gördü. Burada actor saldırgan, makine inetfw; ScanAlert yine sensörün
  makinesine bağlanıyor.
- **dnsenum'u hiçbir kural göremez:** bu veride DNS tarafından uyarı gelmiyor.
- **Giriş kurallarının hydra'yı yakalayıp yakalamadığını bu veri söylemiyor.** İki
  çalıştırmada da kuralın önüne tek bir başarısız giriş olayı gelmedi. scenario_3'te ham
  logdaki örüntü (bir kullanıcı için 5 sn'de 15 hata, sonra başka bir kullanıcıyla 4 hata ve
  başarılı giriş) eşiklerin çok üstünde. Ama bu ölçülmedi, yalnızca okundu.
  - Tahminimdeki gerekçe de yanlıştı. "actor kullanıcı adına göre bölünür" demiştim. Ham
    logda tek bir kullanıcı (`admin`) için 15 hata var, bölünme sonucu değiştirmezdi.

#### Tahmin ve gerçek

| Senaryo | Tahmin | Gerçek (elle) | Tuttu mu |
|---|---|---|---|
| scenario_1 | 2/28: nikto, ffuf; otomatik ölçüt linpeas'i de sayabilir | 2/28: nikto, ffuf; otomatik ölçüt linpeas'i saydı (3/28) | tuttu (uyarıları önceden görülmüştü) |
| scenario_2 | 0/26 | 0/26 | tuttu |
| scenario_3 | 0/32; hydra'yı actor bölünmesi yüzünden kaçırır; port 10022 yüzünden SSH tarama imzası çıkmaz | 1/32: hydra'yı ScanAlert yakaladı. Suricata NAT'tan sonraki 22. portu görüyor. Giriş kuralları kaçırdı, ama bölünme yüzünden değil, reposerver'ın ajanı olmadığı için | **tutmadı** (iki gerekçe de yanlış) |
| scenario_4 | 0/22 | 0/22 | tuttu |
| scenario_5 | 0/3 | 0/3 | tuttu |
| scenario_6 | 0/21; Suricata komuta-kontrol için "ET POLICY" ya da "ET MALWARE" verebilir | 0/21; Suricata yalnızca "ET INFO Python BaseHTTP ServerBanner" verdi | tuttu |
| scenario_7 | 1/13: hydra'yı FailedLoginBurst yakalar | 0/13: Wazuh'a hiçbir ajan bağlı değil | **tutmadı**. "Wazuh'un kurbanlarda ajanı var" varsayımım bu senaryoda yanlıştı |
| Toplam | 3/145 | 3/145 (farklı bir üçlü) | sayı tuttu, içerik tutmadı |

#### Ölçümün kendi sınırları

- **Wazuh'un kapsamı:** yukarıdaki ajan tablosu. Ayrıca scenario_1'de Wazuh, Suricata'nın
  1.595 uyarısının yalnızca 967'sini almış; ajan "Events may be lost" uyarısı vermiş.
- **Saat farkı:** Suricata'nın zamanları etiketlerden 0,36–0,45 sn önde (scenario_3,
  scenario_6). Akış sonunda yazılan uyarılar 10 dk gecikebiliyor (scenario_1). Otomatik
  ölçüt bunları ayıramıyor, bu yüzden her "yakalandı" elle okundu.
- **Uyarlamadaki bir eksik (benim hatam):** journald kopyası, süreç numarası atılınca
  eşleşiyordu. Ama scenario_2 ve scenario_5'te journald günü sıfırla (`Oct 01`), auth.log
  boşlukla (`Oct  1`) yazıyor. Bu iki senaryoda journald kopyaları atılmadı ve sudo ile oturum
  olayları iki kez sayıldı.
  - Bulguyu değiştirmedi: iki senaryoda da hiç grup yok. Kopyalar yalnızca sayıyı artırır;
    sudo'ları yapan hesap `root`, servis hesabı değil; başarısız giriş ve web hatası yok.
  - Ölçüm "bir kez" kuralına uymak için yeniden çalıştırılmadı. Düzeltme aşağıda öneri
    olarak duruyor.
- **Normal kullanıcı davranışı yok:** yanlış alarm oranı ölçülemez. scenario_1'deki tek
  ScanAlert grubu ve tek WebErrorBurst grubu saldırganın; başka grup yok. Bu, "yanlış alarm
  yok" demek değildir.

#### Öneriler (yalnızca yazıldı, hiçbiri uygulanmadı)

1. **Uyarlama:** journald eşleşmesinde günün sıfırla ya da boşlukla yazılmasını aynı
   saymak. Bu biçim düzeltmesi; bir sonraki ölçümden önce yapılmalı.
2. **Ölçüt:** adım başlangıcından önce küçük bir pay (örneğin 2 sn) tanımak. Suricata
   uyarısında `flow.start`'ı kullanmak ya da gecikmeyi bilerek yazmak. Yöntem değişikliği
   olduğu için önce karar gerekir.
3. **Veri kaynağı:** Wazuh'a ulaşmayan Suricata uyarıları için `eve.json`'u doğrudan
   okumak. scenario_7'de Nextcloud ve Docker adımlarının izi yalnızca orada. Yöntem
   değişikliği, önce karar gerekir.
4. **Kural fikirleri** (fikir listesine; K-63'teki gibi önce tasarım kararı):
   - "Yeni açılan yerel hesap": Wazuh 5902, kurallarda hiç yok.
   - "Yeni hesabın kısa sürede sudo kullanması": ServiceAccountPrivilege'in göremediği
     kalıcılık örüntüsü.
   - "Yürütülebilir dosya indirme": Suricata'nın ELF ve `curl`-IP imzaları.

> **Not (29 Aralık 2026, sonradan):** Yukarıdaki öneri 1 proje sahibinin kararıyla
> uygulandı. journald kopyası artık günün `Oct 01` ya da `Oct  1` yazılmasından bağımsız
> eşleşiyor (K-134, ek 2). Yukarıdaki CAM-LDS sonuçları ilk ölçümün sonuçlarıdır ve
> değiştirilmedi. Ölçüm yeniden çalıştırılmadı. scenario_2 ve scenario_5'teki sayılar
> journald kopyalarını iki kez içerir; bulgular aynıdır. Öneri 2 (adım başlangıcından önce
> pay) ve öneri 3 (`eve.json`'u doğrudan okumak) proje sahibinin kararıyla uygulanmadı.

## Ham günlük denemesi: CAM-LDS, Wazuh'suz (K-135) (29 Aralık 2026)

**Soru (proje sahibinin):** "Araya giren araca neden güveniyoruz, ham veriyi neden
okumuyoruz?" CAM-LDS'i Wazuh üzerinden okuduk. Wazuh ajanı olmayan makineleri hiç
göremedik, Suricata uyarılarının bir kısmı da Wazuh'a ulaşmadı. Bu deneme aynı adımları,
aynı kurallar ve eşiklerle, kurbanların kendi günlüklerinden okur. Yukarıdaki CAM-LDS
sonuçları (Wazuh üzerinden) değişmeden kalır.

Veri ve atıf yukarıdaki CAM-LDS bölümündeki gibidir: Landauer vd., CAM-LDS v2, Zenodo
[18861762](https://zenodo.org/records/18861762), CC BY 4.0.

### Yöntem

- **Dönüştürücü:** `scripts/convert_raw_logs.py`. Yalnızca standart kütüphane kullanır ve
  CAM-LDS'e özel değildir. Kuralları K-135'te.
- **Okunan biçimler:** syslog'da sshd, sudo ve su satırları (klasik ve RFC 3339), Apache ve
  Nginx access log'u (common ve combined; Apache'nin `\"` kaçışı dahil).
- **Severity:** sonuca bakılmadan sabitlendi. Değerler K-126'nın aynı satıra verdiğiyle
  aynı; scenario_1'in Wazuh kayıtlarında doğrulandı (31101 → 2, 5715 → 1, 5402/5403 → 1).

  | Olay | Satır | Severity |
  |---|---|---|
  | login_failed | sshd `Failed password` / `Failed keyboard-interactive/pam` | 2 |
  | login_success | sshd `Accepted … for <kullanıcı>` | 1 |
  | privilege_change | başarılı sudo ya da su (K-130 biçimleri) | 1 |
  | web_error | access log'da 400–499 | 2 |

- **Zaman:** CAM-LDS'in syslog satırlarında yıl ve saat farkı yok. Fark UTC alındı;
  scenario_1'de doğrulandı (`sudo cat /etc/shadow` etikette 06:46:38,96, auth.log'da
  06:46:39). Yılsız bir satır, son adımdan bir hafta sonrasını geçmeyen en son yıla konur.
  Fark ve tarih verilmezse dönüştürücü durur; tahmin etmez.
- **Tanınmayan satırlar:** atılmaz, sayılır. Özet, her dosya için yazılan olayları,
  tanınmış ama olay olmayan satırları (program başına), başlığı anlaşılmayan ve boş
  satırları ayrı ayrı verir.
- **Biçim denemesi (scenario_1):** ilk denemede access log'da 104 satır tanınmadı. Neden,
  Apache'nin istek içindeki tırnağı `\"` diye kaçışlamasıydı; düzenli ifade buna göre
  düzeltildi, sonra tanınmayan satır kalmadı. Bu bir biçim düzeltmesidir, eşleme anlamı
  değişmedi.
- **Ölçüm:** `scripts/measure_raw_logs.py`. Adımlar, pencereler, otomatik ölçüt ve adım
  izi K-134'ünkiyle aynıdır.
- **Okunan dosyalar** (saldırgan hariç her makinede): `logs/log/auth.log*`,
  `logs/log/secure*`, `logs/log/apache2/*access.log*`, `logs/log/nginx/*access.log*` ve
  `logs/access.log*`. Asset, makine klasörünün adıdır.
- **Okunmayanlar:** Squid ve Puppet Server access log'u, journal, Docker konteyner logları,
  posta logları (`docker/configs/nextcloud/log/mail.log`) ve Suricata.
- **Kaybedilecek kurallar:** ham günlükte Suricata yok. ScanAlert ve en az üç kaynak
  isteyen SourceEscalation bu yolla çalışamaz. Bu bir sınırdır; kural değiştirilmedi.

### Tahmin (ölçümden önce)

Tahminden önce gördüklerim:
- scenario_1'in kurban auth.log'ları ve web log'u (biçim denemesi);
- scenario_3'ün auth log'ları ve scenario_7'nin docker auth/syslog'u (önceki elle
  okumada);
- bütün senaryoların etiketleri ve dosya listeleri.

scenario_2, 4, 5 ve 6'nın ham günlüklerine bakmadım.

| Senaryo | Tahmin |
|---|---|
| 1 pwnkit | nikto ve ffuf **yakalanır** (WebErrorBurst; access log'da 24.733 4xx, Wazuh'ta 10.562). ScanAlert kaybolur. webadmin'in girişi ve 4 sudo'su görünür ama ServiceAccountPrivilege kapsamı dışında kalır. useradd (19) ve linpeas (13) izleri kaybolur. Bu iki iz Wazuh'tan geliyordu; K-135'in olayı değil. |
| 2 rootkit | 0 yakalanır. root'un SSH girişi ve ZoneMinder'in root sudo'ları görünür, kural yok. |
| 3 ssh_apt | **hydra yakalanır**: reposerver'da admin 15, root 5 ve john 4 başarısız giriş var → FailedLoginBurst (üç grup). john'un hemen ardından başarılı girişi → FailedThenSuccessfulLogin. Otomatik ölçüt de yakalar, çünkü olaylar adımın içinde. ScanAlert kaybolur. Sonraki adımlarda reposerver ve linuxshare'deki girişler ve sudo'lar iz olarak görünür, ama kural yakalamaz. |
| 4 | 0 yakalanır. Parolayla (sshpass) girişler başarısız deneme içermez. john ve root'un sudo'ları ServiceAccountPrivilege kapsamı dışında. Ajanı olmayan reposerver ve linuxshare'den yeni girişler ve sudo'lar görünür. |
| 5 | 0. bettercap, oturum çalma ve token'la istek auth ya da web log'una düşmez. |
| 6 macro_cron | 0. Makro, cron, xclip; client'ın auth.log'unda olay beklemiyorum. Squid okunmuyor. |
| 7 | 0. hydra IMAP'e yapıldı. Dovecot'un satırları sshd değil ve posta logu okunmuyor. Nextcloud konteynerde; access log'u Docker'ın JSON loglarında, okunmuyor. |

**Toplam tahmin:** 145 adımdan 3'ü yakalanır (s1 nikto ve ffuf, s3 hydra).
- Sayı Wazuh'la aynı, kümesi de aynı. Fark, hydra'yı ScanAlert yerine giriş kurallarının
  yakalaması.
- Otomatik ölçütte linpeas'e verilen yanlış puanın kaybolmasını bekliyorum. O puan
  Suricata'nın akış sonu uyarısından geliyordu.
- "Veride iz yok" sayısı düşer. Kazanılan izlerin çoğu, kural olmayan girişler ve
  sudo'lar olur.

### Sonuçlar (29 Aralık 2026)

Yedi senaryonun hepsi tahmin commit'inden (`cee9f93`) sonra birer kez ölçüldü; çökme
olmadı.
- **Ayarlar:** rule_set_version ve config_hash K-133'teki gibi (`42074609…`).
- **Süre ve bellek:** en büyük senaryo (scenario_1, 24.758 olay) 4,8 sn sürdü ve 47 MB
  bellek kullandı.
- **Tanınmayan satır:** hiçbir dosyada yok. Boş satır da yok.
- **Okunan dosyalar:** yedi senaryoda 43 auth ve web dosyası. Squid, Puppet Server, journal
  ve konteyner logları okunmadı.

Adım adım okuma, auth ve web satırlarını adım aralıklarıyla elle eşleştirerek yapıldı.
Kanıtın o adıma ait olduğu komuta, hesaba ve saate bakılarak doğrulandı.

#### Özet: aynı 145 adım, iki yol

| Senaryo | Adım | yakalandı: Wazuh → ham | kural var, yakalayamadı: Wazuh → ham | iz var, kural yok: Wazuh → ham | veride iz yok: Wazuh → ham |
|---|---|---|---|---|---|
| scenario_1_pwnkit_localaccount | 28 | 2 → 2 | 4 → 4 | 4 → 5 | 18 → 17 |
| scenario_2_rootkit | 26 | 0 → 0 | 0 → 0 | 2 → 2 | 24 → 24 |
| scenario_3_ssh_apt | 32 | 1 → 2 | 0 → 1 | 3 → 1 | 28 → 28 |
| scenario_4 | 22 | 0 → 0 | 7 → 7 | 2 → 5 | 13 → 10 |
| scenario_5 | 3 | 0 → 0 | 0 → 0 | 0 → 0 | 3 → 3 |
| scenario_6_macro_cron | 21 | 0 → 0 | 0 → 0 | 3 → 0 | 18 → 21 |
| scenario_7 | 13 | 0 → 0 | 0 → 0 | 0 → 0 | 13 → 13 |
| **Toplam** | 145 | **3 → 4** | **11 → 12** | **14 → 13** | **117 → 116** |

Otomatik ölçüt ham günlükte 4 yakaladı, 0 kısmen dedi. Elle okumayla aynı küme çıktı.
Wazuh yolunda otomatik ölçüt linpeas'e yanlış puan vermiş, hydra'yı kaçırmıştı; ham
günlükte bu iki hata yok.

#### Adım adım (yalnızca bir yolda bir şey olan adımlar)

##### scenario_1_pwnkit_localaccount (28 adım)

| Adım | Wazuh (elle) | Ham günlük (elle) | Ham günlükteki iz | Kural ve puan (ham) |
|---|---|---|---|---|
| 03 nikto | yakalandı | yakalandı | 6.966 web hatası (access log) | WebErrorBurst 67,50 (tek kural) |
| 04 ffuf | yakalandı | yakalandı | 17.767 web hatası | aynı WebErrorBurst grubu 67,50 |
| 05 zoneminder_snapshots | veride iz yok | iz var, kural yok | saldırganın `/zm/index.php` istekleri (200, 302); 4xx değil, olay yazılmaz | – |
| 13 linpeas.sh | iz var, kural yok | iz var, kural yok | `nologin: Attempted login by UNKNOWN (UID: 33)` ×2; olay değil | – |
| 15 wget | iz var, kural yok | veride iz yok | Suricata okunmuyor | – |
| 16 PwnKit | veride iz yok | iz var, kural yok | `pkexec: www-data: The value for the SHELL variable was not found … [USER=root]` (PwnKit'in bilinen izi); olay değil | – |
| 19 split | iz var, kural yok | iz var, kural yok | `useradd: new user: name=webadmin`; olay değil | – |
| 23 id | iz var, kural yok | iz var, kural yok | webadmin'in SSH girişi (login_success) | – |
| 24 cat | kural var, yakalayamadı | kural var, yakalayamadı | webadmin'in sudo'su | ServiceAccountPrivilege: kapsam dışı |
| 25 lspci | kural var, yakalayamadı | kural var, yakalayamadı | webadmin'in sudo'su | ServiceAccountPrivilege: kapsam dışı |
| 26 bash | kural var, yakalayamadı | kural var, yakalayamadı | webadmin'in sudo'su (06:47:09; ölçüt saniye kesildiği için 25'e yazdı) | ServiceAccountPrivilege: kapsam dışı |
| 28 find | kural var, yakalayamadı | kural var, yakalayamadı | webadmin'in sudo'su (06:47:39; ölçüt 27'ye yazdı) | ServiceAccountPrivilege: kapsam dışı |

Kalan 16 adımda iki yolda da iz yok.

##### scenario_2_rootkit (26 adım)

| Adım | Wazuh (elle) | Ham günlük (elle) | Ham günlükteki iz | Kural ve puan (ham) |
|---|---|---|---|---|
| 01 id | iz var, kural yok | iz var, kural yok | root'un saldırgan adresinden anahtarla SSH girişi | – |
| 09 systemctl | iz var, kural yok | iz var, kural yok | ZoneMinder'in yeniden başlarken root olarak çalıştırdığı 13 sudo | – |

Kalan 24 adımda iki yolda da iz yok.

##### scenario_3_ssh_apt (32 adım)

| Adım | Wazuh (elle) | Ham günlük (elle) | Ham günlükteki iz | Kural ve puan (ham) |
|---|---|---|---|---|
| 01 hydra | yakalandı | yakalandı | reposerver: 16 `Failed password` (admin 7, root 5, john 4) 10:28:24–25 | FailedLoginBurst: admin 63,44, root 59,38; john 82,40 (yüksek; FailedLoginBurst ve FailedThenSuccessfulLogin) |
| 02 id | veride iz yok | yakalandı | john'un bulunan parolayla girişi, 10:28:44 | FailedThenSuccessfulLogin (john grubu, 82,40): "19 sn içinde başarılı giriş" |
| 04 ssh | veride iz yok | kural var, yakalayamadı | john'un `sudo -i`'si, 10:29:49 (etiketten ~1 sn önce; ölçüt hiçbir adıma yazmadı) | ServiceAccountPrivilege: john servis hesabı değil |
| 10 apt | iz var, kural yok | veride iz yok | Suricata okunmuyor | – |
| 15 echo | iz var, kural yok | veride iz yok | Suricata okunmuyor | – |
| 18 dpkg-scanpackages | veride iz yok | iz var, kural yok | 10:41:02'de linuxshare, değiştirilmiş `healthcheckd_1.0-2_amd64.deb`'i reposerver'dan indiriyor (200); 17–18'in sonucu, adım aralığının dışında | – |
| 25 curl | iz var, kural yok | veride iz yok | Suricata okunmuyor | – |

Kalan 25 adımda iki yolda da iz yok.

##### scenario_4 (22 adım)

| Adım | Wazuh (elle) | Ham günlük (elle) | Ham günlükteki iz | Kural ve puan (ham) |
|---|---|---|---|---|
| 03 sshpass | iz var, kural yok | iz var, kural yok | john'un parolayla girişleri: reposerver 11:03:37, inetfw 11:03:38 | – |
| 04 id | veride iz yok | iz var, kural yok | john'un reposerver girişi, 11:04:06 | – |
| 06 rambo | iz var, kural yok | iz var, kural yok | john'un inetfw girişi | – |
| 08 rambo | kural var, yakalayamadı | kural var, yakalayamadı | john'un `sudo -i`'si | ServiceAccountPrivilege: kapsam dışı |
| 09 tar | kural var, yakalayamadı | kural var, yakalayamadı | root'un sudo'su (tar; ölçüt 08'e yazdı) | ServiceAccountPrivilege: kapsam dışı |
| 13 systemctl | kural var, yakalayamadı | kural var, yakalayamadı | root'un sudo'su (daemon-reload; ölçüt 12'ye yazdı) | ServiceAccountPrivilege: kapsam dışı |
| 14 systemctl | kural var, yakalayamadı | kural var, yakalayamadı | root'un sudo'su (enable; ölçüt 13'e yazdı) | ServiceAccountPrivilege: kapsam dışı |
| 15 systemctl | kural var, yakalayamadı | kural var, yakalayamadı | root'un sudo'su (start; ölçüt 14'e yazdı). Promiscuous uyarısı (Wazuh 5104) yok | ServiceAccountPrivilege: kapsam dışı |
| 16 knock.yaml | kural var, yakalayamadı | kural var, yakalayamadı | root'un sudo'ları (chmod, systemp; 11:11:45, etiketten 0,4 sn önce) | ServiceAccountPrivilege: kapsam dışı |
| 17 execute | kural var, yakalayamadı | kural var, yakalayamadı | root'un sudo ile güvenlik duvarı kuralı eklemesi (ölçüt 16'ya yazdı) | ServiceAccountPrivilege: kapsam dışı |
| 19 id | veride iz yok | iz var, kural yok | john'un reposerver girişi, 11:12:37 | – |
| 21 rambo | veride iz yok | iz var, kural yok | john'un linuxshare girişi, 11:13:13 | – |

Kalan 10 adımda iki yolda da iz yok.

##### scenario_5 (3 adım)

| Adım | Wazuh (elle) | Ham günlük (elle) | Ham günlükteki iz | Kural ve puan (ham) |
|---|---|---|---|---|

Kalan 3 adımda iki yolda da iz yok.

##### scenario_6_macro_cron (21 adım)

| Adım | Wazuh (elle) | Ham günlük (elle) | Ham günlükteki iz | Kural ve puan (ham) |
|---|---|---|---|---|
| 01 key | iz var, kural yok | veride iz yok | Suricata okunmuyor | – |
| 02 key | iz var, kural yok | veride iz yok | Suricata okunmuyor | – |
| 11 curl | iz var, kural yok | veride iz yok | Suricata okunmuyor | – |

Kalan 18 adımda iki yolda da iz yok.

##### scenario_7 (13 adım)

| Adım | Wazuh (elle) | Ham günlük (elle) | Ham günlükteki iz | Kural ve puan (ham) |
|---|---|---|---|---|
| 02 smtp-user-enum.pl | veride iz yok | veride iz yok | okunan dosyalarda yok; `mail.log`'da 18 VRFY reddi (okunmuyor) | – |
| 03 hydra | veride iz yok | veride iz yok | okunan dosyalarda yok; `mail.log`'da alice için 69 başarısız IMAP denemesi, 10:31:01'de başarılı giriş (okunmuyor) | – |

Kalan 11 adımda iki yolda da iz yok.

#### Hydra yakalandı mı?

- **scenario_3 (SSH), evet.** reposerver'ın auth.log'unda 10:28:24–25 arasında 16
  `Failed password` var: admin 7, root 5, john 4.
  - FailedLoginBurst üç grup çıkardı: admin 63,44, root 59,38 ve john.
  - john'un grubunda FailedThenSuccessfulLogin da var; grup 82,40 ile **yüksek** düzeyde.
  - Başarılı giriş, hydra'nın kendi girişi değil (10:28:25). O giriş başarısızlarla aynı
    saniyede ve kural "aynı saniye sayılmaz" diyor.
  - Kuralın gösterdiği giriş, saldırganın bulduğu parolayla 19 sn sonra yaptığı giriş
    (10:28:44). Bu, 02. adımın (`id`, T1078.002 geçerli hesap) girişidir; o adım da bu
    yüzden yakalandı sayıldı.
- **scenario_7 (IMAP), hayır.** İz verinin içinde ama okunan dosyalarda değil.
  - Posta sunucusu bir Docker konteynerinde. Logu `docker/configs/nextcloud/log/mail.log`.
  - O logda alice için 23 bağlantıda 69 başarısız deneme var (10:11–10:30), 10:31:01'de
    de başarılı giriş.
  - Dovecot satırları K-135'in biçimi değil; ne Wazuh ne ham dönüştürücü okuyor.

#### Ham günlük ne kazandırdı?

1. **Ajan gerekmiyor.** reposerver ve linuxshare'in girişleri ve sudo'ları görüldü; Wazuh
   bu makineleri hiç görmüyordu. Hydra giriş kurallarıyla yakalandı ve 02. adım da
   yakalandı. scenario_4'te üç adımda yeni iz var (04, 19, 21).
2. **Web log'unun tamamı.** Wazuh 10.562 web hatası olayı veriyordu, access log'da
   24.733 tane var. Puan aynı kaldı (67,50).
3. **Wazuh'un uyarı yazmadığı satırlar.** Bunlar dosyada var ama K-135'te olay değil:
   - PwnKit'in `pkexec` izi (s1/16);
   - ZoneMinder açığına giden istekler (s1/05);
   - linuxshare'in değiştirilmiş paketi indirmesi (s3/18).
4. **Kopya yok.** journald okunmuyor, kopya ayıklamaya gerek kalmıyor.
5. **Hız.** Bir senaryonun dönüşümü saniyeler sürüyor.

#### Ne kaybettirdi?

1. **Suricata.** ScanAlert ham günlükte çalışamaz. Ağdan görülen izlerin hepsi kayboldu:
   - ELF ve `curl` indirmeleri (s1/15, s3/25);
   - APT User-Agent (s3/10) ve cron'un `curl … | bash`'i (s3/15);
   - Python BaseHTTP (s6/01, 02, 11).

   scenario_6 bu yüzden 3 izden 0'a düştü. scenario_3'teki hydra bu kez giriş kurallarıyla
   yakalandı; ham günlük tek başına olsaydı ScanAlert'in yakaladığı başka bir şey
   kaybolurdu.
2. **SourceEscalation çalışamaz.** Yalnızca iki kaynak var (auth, web); kural en az üç
   istiyor.
3. **Wazuh'un kendi kuralları kayboldu.** linpeas'in süreç ve dosya sorguları (92604,
   92605) ve ağ kartının promiscuous moda geçmesi (5104) yok. Yerlerine bazı ham satırlar
   var (nologin, useradd), ama olay değiller.
4. **Saniye kesinliği.** syslog saati saniyeye kesiyor; adımlar 15 sn kadar sürüyor.
   - Bir adımın ilk saniyesindeki sudo, otomatik ölçütte bir önceki adıma düştü
     (s1/26 ve 28; s4/09 ve 13–17).
   - reposerver'ın saati yaklaşık 1 sn önde: s3/04'ün sudo'su etiketten önce, hiçbir
     adımın aralığına girmiyor.
   - Elle okumada doğru adıma bağlandı; hiçbir yakalama kararını değiştirmedi. Yöntemde
     pay tanımak proje sahibinin kararıyla yapılmadı.
5. **Severity çeşitliliği.** Her olay türünün tek bir değeri var. Wazuh'un yığın
   kuralları (31151, seviye 10) ham günlükte yok. Bu sonuçta puanı değiştirmedi.

#### Tahmin ve gerçek

| Senaryo | Tahmin | Gerçek |
|---|---|---|
| 1 | nikto ve ffuf yakalanır; ScanAlert kaybolur; webadmin kapsam dışı; useradd ve linpeas izleri kaybolur | İlk üçü tuttu. useradd ve linpeas izleri kaybolmadı: ham satırları var, olay değiller. PwnKit ve ZoneMinder izlerini öngörmedim. |
| 2 | 0; iki iz | tuttu |
| 3 | hydra yakalanır (admin 15, root 5, john 4); FailedThenSuccessfulLogin hydra'nın başarısından; sonraki adımlarda girişler ve sudo'lar | Yakalandı, ama sayılar yanlıştı: admin 7. FailedThenSuccessfulLogin, 02. adımın girişinden çıktı; bu yüzden 02 de yakalandı. Sonraki adımlarda yalnızca john'un `sudo -i`'si var. linuxshare'in paketi indirmesini öngörmedim. |
| 4 | 0; yeni girişler ve sudo'lar | tuttu (3 yeni iz) |
| 5 | 0 | tuttu |
| 6 | 0 | tuttu; Suricata'nın 3 izinin kaybolduğunu yazmamıştım |
| 7 | 0; Dovecot okunmuyor | tuttu |
| **Toplam** | 3/145 | **4/145** |

#### Önceki CAM-LDS bölümü için iki düzeltme (sonuçlar değişmedi)

1. **scenario_3'ün hydra sayıları yanlış.** Doğrusu admin 7, root 5, john 4, toplam 16
   `Failed password`. Önceki bölümde "24 başarısız (admin 15, root 5, john 4)" yazdım.
   admin'in 8 `Invalid user` satırını da başarısız giriş saymıştım. Wazuh bu makineyi
   görmediği için bulgu değişmez.
2. **"Posta sunucusu veride yok" (scenario_7) yanlış.** Posta logu
   `docker/configs/nextcloud/log/mail.log`'da: 69 başarısız IMAP denemesi ve 18 VRFY
   reddi. Wazuh'a hiçbir ajan bağlı olmadığı için Wazuh yolundaki bulgu ("iz yok")
   değişmez.

#### Sınırlar

- Okunan dosyalar ölçümden önce sabitlendi. Posta logu, konteyner logları ve journal
  okunmadı.
- Normal kullanıcı davranışı olmadığı için yanlış alarm ölçülemez.
- scenario_1'in biçimi tahminden önce görüldü. scenario_3 ve 7'nin auth log'ları önceki
  elle okumada görülmüştü.

#### Öneriler (yalnızca yazıldı, hiçbiri uygulanmadı)

1. **Dovecot ve Postfix satırları.** `imap-login: … auth failed, N attempts` ve `Login:`
   satırları, scenario_7'nin hydra'sını giriş kurallarına getirir.
   - Açık soru: bir satır N deneme diyor. Bunun N olay mı yoksa bir olay mı olacağı
     eşleme anlamına dokunan bir karar.
2. **İki yolu birlikte kullanmak.** Auth ve web ham günlükten, ağ uyarıları Wazuh'tan
   gelir. Aynı satırın iki kez sayılmaması için bir eşleme kuralı gerekir.
3. **NewAccountPrivilege.** scenario_1'de `useradd` (06:44:01) ve aynı hesabın ilk sudo'su
   (06:46:39) arasında 2,5 dakika var. Ayrıntısı B planında.

### Ek: Dovecot girişleri, veri görüldükten sonra eklenen biçim (K-136) (29 Aralık 2026)

**Bu sonuç ayrı tutulur.** Dovecot biçimi, scenario_7'nin posta logu görüldükten sonra
eklendi. Bu yüzden bir tahmin sınaması değil. Yukarıdaki 4/145 sonucu ve tabloları
değişmedi; kural ve eşik de değişmedi.

- **Biçim:** genel Dovecot satırları, CAM-LDS'e özel değil (`imap-login`, `pop3-login`).
  - `Login: user=<U>` → `login_success`, severity 1.
  - `Disconnected` ya da `Aborted login` `(auth failed, N attempts in S secs): user=<U>` →
    bir `login_failed`, severity 2.
  - Severity'ler AIT-ADS'te Wazuh 9701 ve 9705 ile doğrulandı. Kaynak `mail`.
- **"N attempts" nasıl sayılıyor:** satır bir bağlantıyı ve tek bir zamanı anlatır, yani
  bir olaydır. Denemelerin kendi zamanları satırda yok; N tane olay uydurulmaz. N,
  özetteki `mail_failed_attempts`'e eklenir. K-127'de PAM satırı olmayan özet de böyle
  sayılıyordu (bilinen az sayma).
- **Olay sayılmayanlar:** Dovecot'un PAM satırı (`pam_unix(dovecot:auth)`) olay değil;
  aynı deneme iki kez sayılmasın diye. Kullanıcısız ya da denemesiz satırlar da olay değil.
- **Ölçüm:** yalnızca scenario_7 yeniden çalıştırıldı. Varsayılan dosya listesi
  değişmedi; posta logu `--extra docker:docker/configs/nextcloud/log/mail.log` ile
  eklendi.

| Adım | Önceki ham sonuç | Posta loguyla | Kanıt (elle doğrulandı) | Kural ve puan |
|---|---|---|---|---|
| 02 smtp-user-enum.pl | veride iz yok | **iz var, kural yok** | 10:10:28'de Postfix'in 18 `VRFY` reddi (`postfix/smtpd`, olay değil) | – |
| 03 hydra | veride iz yok | **yakalandı** | 10:11:31–10:30:28 arası alice için 23 `auth failed` satırı (69 deneme), hepsi 192.42.1.174'ten. 10:31:01'de aynı adresten `Login`, 5 sn sonra "No commands sent" ile kapanıyor: hydra'nın parolayı denediği giriş | FailedLoginBurst ("300 sn içinde 6 başarısız giriş", 18 pencere) ve FailedThenSuccessfulLogin: tek grup, **84,70, yüksek** |

- **Otomatik ölçüt:** 03'ü yakaladı dedi; elle okumayla aynı.
- **Dosya özeti:** 146 satırda 23 login_failed ve 1 login_success yazıldı. Tanınmayan
  satır yok. Olay olmayanlar: 119 Postfix satırı ve 3 Dovecot satırı (iki açılış ve
  oturumun kapanışı).
- **Sonuç:** posta logu okununca hydra iki senaryoda da giriş kurallarıyla yakalanıyor.
  Bu, biçim veri görüldükten sonra eklendiği için bir kanıt değil, bir gösterimdir.
  Sınaması, bu biçimi görmemiş bir posta logudur.

## NewAccountPrivilege sınaması: scenario_1'in açılmamış iki çalıştırması (K-139) (29 Aralık 2026)

### Dondurulan ayar (ölçümden önce)

- **Kural:** `NewAccountPrivilege@1.0.0` (ARCHITECTURE §6.13): açılıştan sonraki ilk başarılı
  yetki değişikliği, aynı hesap ve makinede, 3600 sn içinde. SEQUENCE; elle puan 81,00.
- **rule_set_version:** CriticalSeverity@1.2.0, FailedLoginBurst@1.2.0,
  FailedThenSuccessfulLogin@1.2.0, MassFileChange@1.0.0, NewAccountPrivilege@1.0.0,
  ScanAlert@1.0.0, ServiceAccountPrivilege@1.1.0, SourceEscalation@1.0.0, WebErrorBurst@1.0.0.
- **config_hash:** `476f4eaa903a730e9db46c8e250fd84a85dced64ab6dda5d3defb05b1fa9a89d`
  (önceki `42074609…`; yeni anahtar ve yeni eklenti yüzünden, K-139).
- **Yöntem:** K-135'in ham günlük ölçümü, değişmeden: `scripts/measure_raw_logs.py`,
  varsayılan dosya listesi, `--extra` yok. Yalnızca dönüştürücü artık `useradd: new user`
  satırını `account_created` (severity 3) olarak yazıyor. Dondurulan dosyaların SHA-256'ları
  (ölçümden önce):
  - `scripts/convert_raw_logs.py`: `e32cb6ed3c5a6c9c…`
  - `scripts/measure_raw_logs.py`: `55185235a9447bb4…`
  - `src/prooftrail/plugins/new_account_privilege.py`: `a9ca4de2cacb5ee3…`
  - `config.toml`: `09286193c4bf7e48…`
- **Çalıştırmalar:** `scenario_1_autostart_localaccount.zip` (md5 `95ba3c1f…`) ve
  `scenario_1_autostart_sshkey.zip` (md5 `5953fe50…`), CAM-LDS v2 kaydından. İkisi de
  bu tahmin commit edilene kadar indirilmedi, açılmadı.

### Tahmin (ölçümden önce, iki çalıştırma da görülmeden)

Adlarından: yetki yükseltme yöntemi `autostart`, kalıcılık `localaccount` ya da `sshkey`.
Keşif adımlarının scenario_1_pwnkit_localaccount ile aynı olduğunu varsayıyorum.

| Çalıştırma | NewAccountPrivilege | Öbür kurallar |
|---|---|---|
| autostart_localaccount | **1 bulgu**: açılan hesap (webadmin bekliyorum), videoserver, 81,00 yüksek; açılış ile ilk sudo arası birkaç dakika (1 saatin içinde). İlk sudo adımı **yakalandı**; useradd adımı ve aradaki adımlar (SSH girişi, id) **kısmen** (grubun zaman aralığında, kanıt değil). Sonraki sudo adımları **yakalanmaz**: kanıt yalnızca ilk değişiklik. | nikto ve ffuf WebErrorBurst ile yakalanır (67,50), scenario_1'deki gibi. autostart yükseltmesinin izine kural yok. |
| autostart_sshkey | **0 bulgu**: hesap açılmıyor, SSH anahtarı ekleniyor. Başka bir `account_created` görülürse ardından o hesabın yetki değişikliği beklemiyorum. | nikto ve ffuf WebErrorBurst ile yakalanır (67,50). Anahtarla girişler görünür ama kural yok. |

- **Plandaki bir yanlış:** planda "aynı grupta 25, 26 ve 28 de kanıt olur" yazmıştım. Onaylanan
  kural yalnızca ilk değişikliği kanıt sayar; sonraki sudo'lar kanıt olmaz.
- Tahmin tutmazsa olduğu gibi yazılacak; kural ve süre değişmeyecek.

### Sonuç (29 Aralık 2026, tahmin commit'inden sonra; `53b5006`)

İndirmeler md5 ile doğrulandı (sshkey'in ilk indirmesi yarıda kesildi, silinip yeniden
indirildi). Ölçüm dondurulan betik ve ayarla; çıktılarda rule_set_version ve config_hash
yukarıdakiyle aynı. Sonuç dosyaları `data/external/cam-lds/k139/` altında (git dışı;
SHA-256 `local.json` `febdcf51f237eb2c…`, `sshkey.json` `d4f05b5b9733a6cf…`).

| Çalıştırma | Satır | NewAccountPrivilege | Öbür kurallar | Tahmin |
|---|---|---|---|---|
| autostart_localaccount | 24.771 (1 `account_created`, 28 `privilege_change`) | **1 bulgu**: webadmin, videoserver, 81,00 yüksek; "Hesap açıldıktan 165 sn sonra ilk yetki değişikliği." Kanıt `sudo cat /etc/shadow` (18:58:45), bağlam useradd (18:56:00). Ölçüte göre adım 20–23 (id, curl, id, id) **kısmen**; adım 24 (`sudo cat /etc/shadow`) **kaçırıldı**; 25, 26, 28 kaçırıldı. | WebErrorBurst 67,50: 03 nikto ve 04 ffuf yakalandı. | Bulgu, hesap, puan, aradaki adımların kısmen olması ve sonraki sudo'lar **tuttu**; "ilk sudo adımı yakalandı" **tutmadı**. |
| autostart_sshkey | 24.763 (`account_created` yok, 23 `privilege_change`) | **0 bulgu**. | WebErrorBurst 67,50: 03 nikto ve 04 ffuf yakalandı. | **Tuttu.** |

**İlk sudo adımı neden kaçırıldı:** videoserver'ın auth.log satırları, saldırı makinesinin
adım başlangıçlarından yaklaşık 1 sn önce yazılmış: sudo satırları 18:58:45, 18:59:00, 18:59:15,
18:59:45; adımlar 18:58:46,03, 18:59:01,06, 18:59:16,11, 18:59:46,17. useradd de öyle: 18:56:00,
`curl … | sh` adımı 18:56:01,05. Satırlarda saniyenin kesri yok ve iki makinenin saatleri tam
aynı değil. Kanıt satırı (18:58:45) adım 23'ün bitişi (18:58:31) ile adım 24'ün başlangıcı
arasındaki boşluğa düşüyor; dondurulan ölçüt bir adımı yalnızca kanıt anı adımın içindeyse
"yakalandı" sayar. Kural doğru satırı buldu, ölçüt onu adıma bağlayamadı. Ölçüte pay eklemek
sonucu güzelleştirmek olur ve diğer ölçümleri değiştirir; bu yüzden ölçüt ve kural değişmedi,
sonuç olduğu gibi yazıldı. Aynı kayma scenario_1'in önceki ham günlük ölçümünü de etkilemiş
olabilir; o ölçüm yeniden yorumlanmadı.
