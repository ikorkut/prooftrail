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
