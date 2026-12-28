# Dış sentetik veriyle deneme: AIT Alert Data Set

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
