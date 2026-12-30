# Değişiklikler

Sürümler [Semantic Versioning](https://semver.org/lang/tr/) ile numaralanır. Her adımın
ayrıntısı [AI_USAGE_LOG.md](AI_USAGE_LOG.md)'de, kararlar [ARCHITECTURE.md](ARCHITECTURE.md)
§12'dedir.

## 0.1.0 — ilk sürüm

### Neler var

- **İçe aktarım.** Yedi sütunlu CSV ya da JSON, en çok 10 MB. Bozuk, tekrar eden ve çelişen
  satırlar ayrılır ve sayılır; hiçbir satır sessizce atılmaz. Görünmez karakterler değiştirilmeden
  saklanır ve görünür biçimde gösterilir.
- **Dokuz kural:** FailedLoginBurst, FailedThenSuccessfulLogin, CriticalSeverity,
  MassFileChange, SourceEscalation, WebErrorBurst, ScanAlert, ServiceAccountPrivilege,
  NewAccountPrivilege. Eşikler `config.toml`'da; yeni bir kural çekirdek kod değişmeden
  eklenebilir.
- **Korelasyon.** İlişkili bulgular tek bir olay grubunda birleşir; yakın zamanda olup
  birleşmeyen gruplar "ilişkisi kanıtlanmadı" notuyla gösterilir.
- **Açıklanabilir risk puanı** (0-100): üç bileşen (S, F, Q), her bileşenin kanıt olayları ve
  bileşen olmasaydı çıkacak puan. Formül: [README](README.md#puan-nasıl-çıkıyor).
- **Raporlar.** JSON ve CSV; aynı dosya aynı ayarla iki kez analiz edilince aynı rapor. CSV'de
  formül enjeksiyonuna karşı koruma.
- **REST API** (`/api/v1`): yükleme, iş durumu, bulgular, rapor, analizler arası olay grupları.
- **Yerel web arayüzü** (Türkçe): Genel bakış, Olay grubu, Bulgular, Analizler, Raporlar.
- **Ham log dönüştürücü** (`scripts/convert_raw_logs.py`): sshd, sudo, su, useradd, Dovecot ve
  Apache/Nginx erişim günlüklerinden, yalnızca standart kütüphaneyle.
- **Kurulum:** Docker imajı (salt okunur, yetkisiz, sağlık denetimli) ya da Python 3.14.
- **Testler:** 1.385 hızlı test, 10 MB süre testi (T-34) ve CI (GitHub Actions).
  Ayrıntı: [TEST_REPORT.md](TEST_REPORT.md).
- **Belgeler:** README (Türkçe ve İngilizce), [SECURITY.md](SECURITY.md), gereksinimler,
  mimari, yol haritası, dış veri denemesi ([docs/dis_veri.md](docs/dis_veri.md)).

### Bilinen sınırlar

Tamamı [REQUIREMENTS.md](REQUIREMENTS.md) §8'de; en önemlileri:

- Kimlik doğrulama yok; yalnızca 127.0.0.1, tek kullanıcı ([SECURITY.md](SECURITY.md)).
- Bir analiz yalnızca yüklenen dosyanın olaylarına bakar; iki dosyaya bölünmüş bir dizi görülmez.
- `actor` alanı ya kullanıcıyı ya IP'yi taşır; aynı saldırının web taraması ve yetki değişikliği
  ayrı gruplarda kalır.
- Dış veriyle deneme sınırlı ve zayıf: donmuş kurallarla görülmemiş senaryolarda 12/30,
  farklı araçlarla 4/145; yeni kuralların yanlış alarm oranı ölçülemedi
  ([README](README.md#dış-veriyle-deneme)).
- Puan ağırlıkları deneyseldir, gerçek veriyle ayarlanmamıştır.
- Tek arka plan işçisi, tek süreç; şema değişirse eski veritabanı açılmaz (göç yok).
- Arayüz ve rapor metinleri yalnızca Türkçe.
- Windows'ta yalnızca Docker yolu desteklenir.
