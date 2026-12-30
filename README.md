<p align="center"><img src="docs/gorseller/logo.svg" alt="ProofTrail logosu" width="72"></p>

<h1 align="center">ProofTrail</h1>

<p align="center"><em>Follow the evidence.</em></p>

Gece sen uyurken neler yaşandığını loglardan çıkaran ve önce neye bakman gerektiğini
kanıtıyla gösteren bir inceleme aracı.

![Olay grubu sayfası: örnek dosyada üç başarısız girişin ardından gelen başarılı giriş, 80,50 puan, yüksek risk; altında dört olaylık zaman çizgisi ve iki bulgu.](docs/gorseller/olay-grubu.webp)

## Ne yapar, kime yarar

Bir sabah geldin ve gece sistemde neler olduğunu anlaman gerekiyor. Binlerce log satırını
tek tek okumak hem uzun sürer hem de önemli olanı gözden kaçırır. ProofTrail'e kayıtları
dosya olarak verirsin; ilişkili olayları birleştirir, her birine bir risk puanı verir ve en
dikkat çekeni en üste koyar. Puanın hangi olaylardan geldiğini de gösterir, böylece ona
körü körüne inanman gerekmez.

**Kime yarar:** Belli bir zaman aralığının günlüklerini sonradan inceleyen kişiye. Örneğin
bir sunucunun bir gecesini, bir olaydan sonra bakılacak birkaç saati ya da bir eğitim
ortamının kayıtlarını.

**Kime yaramaz:**

- Şirketin bütün verisini sürekli izleyen bir SIEM değildir. Canlı akış, alarm ve otomatik
  müdahale yoktur.
- Bir analiz tek dosyadır, en çok 10 MB. İşler sırayla, tek tek çalışır.
- Kimlik doğrulama yoktur. Uygulama yalnızca bu bilgisayardan (127.0.0.1) açılır.
- Puan bir saldırı olasılığı değildir (aşağıda "Puan nasıl çıkıyor").

![Olay grubu sayfasının "Aynı makinede başka gruplar" bölümü: WEB-01'de aynı gece görülen dört grup, puanları 17,50 ile 81,00 arasında; üstte bağlantılı olduklarının kanıtlanmadığı notu.](docs/gorseller/ayni-makine.webp)

## Hızlı başlangıç

### Docker ile

```sh
git clone https://github.com/ikorkut/prooftrail.git
cd prooftrail
docker build -t prooftrail:0.1.0.dev0 .
docker volume create prooftrail-data
docker run -d --name prooftrail -p 127.0.0.1:8000:8000 -v prooftrail-data:/data \
  --read-only --cap-drop ALL --security-opt no-new-privileges \
  --memory 2g --pids-limit 200 --stop-timeout 40 prooftrail:0.1.0.dev0
```

Hazır olmasını bekleyin. Sağlık denetimi ilk kez yaklaşık 40 saniye sonra "healthy" der:

```sh
until [ "$(docker inspect -f '{{.State.Health.Status}}' prooftrail)" = healthy ]; do sleep 2; done
```

### Python 3.14 ile

Python 3.14 gerekir. Daha eski bir sürüm kurulumda reddedilir; kod yine de çalıştırılırsa
sözdizimi hatası verir, çünkü ayraçsız çoklu `except` kullanılıyor (PEP 758).

```sh
git clone https://github.com/ikorkut/prooftrail.git
cd prooftrail
python3.14 -m venv .venv
.venv/bin/pip install -c constraints.txt .
.venv/bin/python -m prooftrail --config config.toml
```

Başka bir terminalde hazır olmasını bekleyin:

```sh
until curl -fsS http://127.0.0.1:8000/api/v1/health; do sleep 1; done   # {"status":"ok"}
```

Windows'ta yalnızca Docker yolu desteklenir (açılış kilidi `fcntl` kullanır).

### Örnek dosyayla deneme

Tarayıcıda `http://127.0.0.1:8000` adresini açın, **Yeni analiz başlat** sayfasında
**Örnek dosyayla dene**'yi seçin. Ya da aynı dosyayı API ile yükleyin:

```sh
curl -F file=@src/prooftrail/web/ornek/guide_7rows.csv http://127.0.0.1:8000/api/v1/analyses
```

Beklenen sonuç: 7 satırdan 5 geçerli olay, 1 tekrar eden satır, 1 geçersiz satır; **1 olay
grubu, 80,50, yüksek risk** (iki bulgu: "300 sn içinde 3 başarısız giriş." ve "Başarısız
girişlerin ardından 60 sn içinde başarılı giriş."). Bu sonuç temiz bir klonda iki yolla da
alındı.

## Kendi günlüğünü analiz et

ProofTrail yedi sütunlu CSV ya da JSON okur: `event_id, timestamp, source, asset_id,
event_type, severity (0-4), actor`. Linux günlükleri için `scripts/convert_raw_logs.py`
yalnızca standart kütüphaneyle bu biçime çevirir. sshd girişleri, sudo ve su, useradd,
Dovecot girişleri ve Apache/Nginx erişim kaydındaki 4xx yanıtları tanınır.

```sh
.venv/bin/python scripts/convert_raw_logs.py \
  --input WEB-01:/var/log/auth.log --input WEB-01:/var/log/apache2/access.log \
  --offset +00:00 --yearless-before 2026-12-31 \
  --out olaylar.csv --summary ozet.json
```

- `--input MAKİNE:DOSYA` birden çok kez verilebilir; `.gz` da okunur.
- Klasik syslog satırında yıl ve saat dilimi yoktur. `--offset` ve `--yearless-before` verilmezse
  dönüştürücü durur; tahmin etmez.
- Tanınmayan satırlar atılmaz: `ozet.json` dosya başına yazılan, olay sayılmayan ve
  anlaşılmayan satırları sayar.

Dört sshd satırı (3 `Failed password`, ardından `Accepted password`) ve üç 404 satırıyla
denendi: 7 olay yazıldı, bir CRON satırı "olay değil" diye sayıldı; analiz 80,50 verdi. Üç
web hatası 30'luk eşiğin altında kaldı.

## Dokuz kural

Eşikler `config.toml`'dadır. Ayrıntı: [REQUIREMENTS.md](REQUIREMENTS.md) §4 ve §8,
[ARCHITECTURE.md](ARCHITECTURE.md) §6.

| Kural | Ne arar | Hangi yanlış alarmı verebilir |
|---|---|---|
| FailedLoginBurst | 300 sn içinde aynı hesap ve makinede en az 3 başarısız giriş | Parolasını unutan kullanıcı |
| FailedThenSuccessfulLogin | Böyle bir dizinin ardından 300 sn içinde başarılı giriş | Parolasını birkaç kez yanlış yazıp giren kişi |
| CriticalSeverity | Severity 4 olan her olay | Kaynağın severity ölçeği başka bir anlamda kullanılmışsa |
| MassFileChange | 60 sn içinde en az 20 dosya değişikliği | Yedekleme, güncelleme, eşitleme |
| SourceEscalation | 300 sn içinde en az 3 farklı kaynakta severity'si her adımda yükselen olaylar | Olağan bir iş akışı; kaynakların ölçekleri karşılaştırılamayabilir |
| WebErrorBurst | 60 sn içinde aynı istemci ve makinede en az 30 web hatası (4xx) | Bozuk bir sayfa, silinmiş içerik, izleme botu |
| ScanAlert | Algılayıcının "tarama" dediği her uyarı | İnternete açık her sistem hemen her gün taranır |
| ServiceAccountPrivilege | Servis hesabıyla (`www-data`, `postgres`…) yapılan sudo ya da su | Bakım işleri; su ve sudo severity 1 ile geldiği için puan düşüktür (17,50) |
| NewAccountPrivilege | Açılan bir hesabın 1 saat içinde ilk başarılı yetki değişikliği | Yeni bir çalışana hesap açılıp sudo verilmesi, kurulum betikleri |

![Genel bakış sayfası: iki örnek analizden en yüksek riskli beş olay grubu; puanlar 81,00, 80,50, 80,50, 67,50 ve 67,46, her satırda grubu oluşturan olayların izi.](docs/gorseller/genel-bakis.webp)

## Puan nasıl çıkıyor

Her olay grubu için üç bileşen hesaplanır:

```
R = 100 × [1 − (1 − 0,7·S) × (1 − 0,5·F) × (1 − 0,6·Q)]
S = gruptaki kanıt olaylarının en yüksek severity'si / 4
F = 1 − 2^(−(n−1)/2), n = en yoğun penceredeki olay sayısı (sıklık bulgusu yoksa 0)
Q = 1, bir sıra bulgusu varsa (ör. başarısızlardan sonra başarılı giriş); yoksa 0
```

Örnek dosyada (E01–E04, aynı kullanıcı ve makine):

1. En yüksek severity 2 (başarısız girişler): S = 2/4 = 0,5, yani 1 − 0,35 = 0,65.
2. 300 sn'lik pencerede 3 başarısız giriş: F = 1 − 2^(−1) = 0,5, yani 1 − 0,25 = 0,75.
3. Başarısız girişlerin ardından başarılı giriş: Q = 1, yani 1 − 0,6 = 0,4.
4. R = 100 × (1 − 0,65 × 0,75 × 0,4) = 100 × (1 − 0,195) = **80,50**.

Düzeyler: 40'ın altı düşük, 40–69,99 orta, 70 ve üstü yüksek. Olay grubu sayfasında bir
bileşen çıkarılınca puanın ne olacağı da görünür (Q olmasaydı 51,25).

Bu puan bir olasılık değildir: 80,50 "yüzde 80,5 saldırı" demek değildir. Ağırlıklar
(0,7 / 0,5 / 0,6) deneyseldir ve gerçek veriyle ayarlanmamıştır. Puan, bakma sırasını
belirlemek için açıklanabilir bir risk endeksidir.

## Dış veriyle deneme

Kurallar, kamuya açık iki sentetik veri setinde denendi. Veri bu depoda yoktur. Bir saldırı
adımı, zaman aralığında kanıt olayı olan bir grup varsa "yakalandı" sayıldı; her eşleşme
ayrıca elle okundu.

| Deneme | Veri | Yakalanan adım |
|---|---|---|
| İlk çalıştırma (beş kural) | AIT-ADS, russellmitchell | **0/10** |
| WebErrorBurst eklendi, dönüşüm düzeltildi | AIT-ADS, russellmitchell | 3/10 |
| ScanAlert ve ServiceAccountPrivilege eklendi | AIT-ADS, beş geliştirme senaryosu | 20/49 |
| Kurallar donduruldu, görülmemiş senaryolar | AIT-ADS, fox, harrison, wardbeck | 12/30 (her biri 4/10) |
| Farklı araçlar, Wazuh uyarılarından | CAM-LDS, 7 senaryo | 3/145 |
| Aynı adımlar, ham günlükten | CAM-LDS, 7 senaryo | 4/145 |

**Neyi kanıtlamaz:**

- AIT-ADS'in sekiz senaryosu aynı saldırı betiğidir. 4/10, "aynı betik yeniden
  çalıştırıldığında bu dört aşama görülür" demektir; başka araçlarla çalışacağını göstermez.
- Yeni kuralların yanlış alarm oranı ölçülemedi: AIT-ADS'in sakin günlerinde onları
  tetikleyecek olay yoktu, CAM-LDS'te normal kullanıcı davranışı hiç yok. Eski kurallar sakin
  günlerde ölçüldü: geliştirme senaryolarının 9 gününde 14 FailedLoginBurst grubu, görülmemiş
  senaryoların 6 gününde hiç grup.
- Kaçan altı aşama (ağ taraması, web kabuğu, parola kırma, ters kabuk, servis durdurma, DNS
  ile veri sızdırma) hâlâ kaçıyor. Yakalanan bir adımın puanı düşük olabilir (yetki yükseltme 17,50).
- Senaryo sayısı azdır. Sonuçlar bir oran değil, bir sayımdır.

CAM-LDS'te sonucun düşük olmasının ana nedeni veridir: yedi senaryonun dördünde saldırının
hedefi Wazuh'ta görünmüyor; Wazuh yolunda 145 adımın 117'sinin veride izi yok. Ham günlük
denemesinde hydra'nın parola denemeleri (scenario_3) reposerver'ın `auth.log`'undan
FailedLoginBurst ile göründü; bulunan parolayla yapılan giriş FailedThenSuccessfulLogin ile
aynı gruba girdi (john, 82,40). Wazuh yolunda otomatik ölçüt bu adımı kaçırmıştı. Tahminler
ölçümden önce yazıldı; tutmayanlar da belgede. Ayrıntı: [docs/dis_veri.md](docs/dis_veri.md).

## Bilinen sınırlar ve sıradaki geliştirmeler

Sınırların tamamı [REQUIREMENTS.md](REQUIREMENTS.md) §8'de. En önemlileri:

- Analiz yalnızca yüklenen dosyanın olaylarını kullanır; iki dosyaya bölünmüş bir dizi görülmez.
- `actor` alanı ya kullanıcı ya IP taşır. Aynı saldırının web taraması (IP) ile yetki
  değişikliği (kullanıcı) ayrı gruplarda kalır; yalnızca "Aynı makinede başka gruplar"da yan
  yana görünür ve bu bir ilişki iddiası değildir.
- Bir rapor bellekte kurulur. Tahmini belleği `max_report_mb`'yi (512) aşarsa rapor üretilmez,
  sayfa sayfa okuyan sayfalar çalışır.
- Arka plan işçisi tektir; uygulama tek süreç olarak çalışır. Şema değişirse eski veritabanı
  açılmaz (migration yok).

Sıradaki geliştirmeler (ayrıntı: [ROADMAP.md](ROADMAP.md) §7):

- Uzun süren bir giriş hatası dizisinin tek grup olarak görünmesi.
- IP ve kullanıcıyı birlikte taşıyan bir alan.
- Çok sayıda porta ve makineye dokunmaya bakan bir tarama kuralı. Port alanı ve birden çok
  makineyi kapsayan bulgu gerektirir; ikisi de bugün yok.
- Farklı araçlarla ve normal kullanıcı davranışı içeren veriyle yeni deneme.
- Arayüz ve rapor metinlerinin İngilizcesi.

## Mimari, API ve testler

Modüler tek bir uygulama: FastAPI, SQLite ve SQLAlchemy, süreç içinde tek işçi. Ayrıntı:
[ARCHITECTURE.md](ARCHITECTURE.md).

```
dosya (CSV ya da JSON, en çok 10 MB)
  │   POST /api/v1/analyses
  ▼
ingest       doğrula, normalleştir; tekrar, çakışma ve geçersiz satırları ayır
  ▼
analysis     dokuz eklenti (plugins/) bulgu üretir
  ▼
correlation  ilişkili bulgular olay grubunda birleşir
  ▼
risk         S, F, Q ve puan; bir bileşen olmasaydı puanlar
  ▼
persistence  SQLite  ──►  reporting (JSON, CSV)  ·  REST API  ·  web arayüzü
```

Ana uçlar (`/api/v1` altında):

| Uç | Ne döner |
|---|---|
| `POST /analyses` (multipart, alan `file`) | 202, iş numarası; analiz arka planda çalışır |
| `GET /analyses`, `GET /analyses/{job_id}` | İşler, durum ve sayaçlar |
| `GET /analyses/{job_id}/findings` | Olay grupları, bulgular, puanlar, kanıtlar |
| `GET /analyses/{job_id}/report?format=json\|csv` | Rapor |
| `GET /incidents` | Analizlerin olay grupları, en yüksek puandan; sayfa sayfa (`limit`, `offset`) |
| `GET /health` | `{"status": "ok"}` |

Hatalar tek biçimdedir: `{"error": {"code": ..., "message": ..., "job_id": ...}}`.

Testler:

```sh
.venv/bin/pip install -c constraints.txt -e ".[dev]"
.venv/bin/python -m pytest -m "not slow"   # 1.380 test, 4 GB'lık makinede 9-11 dk
.venv/bin/ruff check . && .venv/bin/mypy
```

`slow` olarak işaretli 5 test 10 MB'lık dosyalarda süre ölçer; ayrıca `pytest -m slow` ile
çalışır.

## Yapay zekânın rolü

Kod Claude Code ile yazıldı. Hedef, kararlar, tasarımın yönü ve denemeler proje
sahibine aittir. Hangi aracın neyi önerdiği ve neyin kabul ya da reddedildiği
[AI_USAGE_LOG.md](AI_USAGE_LOG.md)'de yazılıdır.

## Atıflar ve lisanslar

**Veri setleri** (depoda yoktur; yalnızca deneme için kullanıldı, CC BY 4.0):

- AIT Alert Data Set (AIT-ADS), Zenodo 8263181. Landauer, M., Skopik, F., Wurzenberger, M.
  (2024): *Introducing a New Alert Data Set for Multi-Step Attack Analysis.* Proceedings of
  the 17th Cyber Security Experimentation and Test Workshop.
  Landauer, M., Skopik, F., Frank, M., Hotwagner, W., Wurzenberger, M., Rauber, A. (2023):
  *Maintainable Log Datasets for Evaluation of Intrusion Detection Systems.* IEEE TDSC 20(4),
  3466–3482.
- Cyber Attack Manifestations - Log Data Set (CAM-LDS) v2, Zenodo 18861762. Landauer, M.,
  Hotwagner, W., Boenke, T., Skopik, F., Wurzenberger, M. (2026): *CAM-LDS: Cyber Attack
  Manifestations for Automatic Interpretation of System Logs and Security Alerts.*
  International Journal of Information Security 25(5). doi:10.1007/s10207-026-01318-x

**Yazı tipleri** (arayüzle birlikte dağıtılır, SIL Open Font License 1.1; lisans metinleri
`src/prooftrail/web/fonts/` altında): Instrument Sans (The Instrument Sans Project Authors),
JetBrains Mono (The JetBrains Mono Project Authors).

**Python bağımlılıkları** (kurulumda indirilir, depoda yoktur): FastAPI, SQLAlchemy, pydantic,
anyio, h11, annotated-types, annotated-doc, typing-inspection (MIT); uvicorn, Starlette, click,
idna (BSD-3-Clause); python-multipart, opentelemetry-api (Apache-2.0); typing_extensions
(PSF-2.0). Sürümler `constraints.txt`'te.

**ProofTrail** MIT lisansıyla dağıtılır: [LICENSE](LICENSE).
