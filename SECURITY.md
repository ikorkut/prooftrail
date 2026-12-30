# Güvenlik

ProofTrail, tek bir kişinin kendi bilgisayarında, kendi günlüklerini incelemesi için yazıldı.
Bu belge neyi koruduğunu, neyi korumadığını ve bir açığı nasıl bildireceğini anlatır. Kararların
ayrıntısı [ARCHITECTURE.md](ARCHITECTURE.md) §11 ve §12'de (K numaraları), sınırların tamamı
[REQUIREMENTS.md](REQUIREMENTS.md) §8'dedir.

## Neyi, kime karşı koruyoruz

Korunan şey senin bilgisayarın ve yüklediğin kayıtlardır. İki tehdide karşı önlem var:

1. **Kötü niyetli ya da bozuk bir dosya.** İncelediğin günlüğü bir saldırgan da yazmış olabilir.
   Dosyadaki her metin güvenilmez veridir.
2. **Tarayıcında açık başka bir site.** Bir sayfa, bilgisayarındaki `127.0.0.1:8000`'e istek
   göndermeyi deneyebilir.

| Önlem | Nerede | Hangi test gösteriyor |
|---|---|---|
| Uygulama yalnızca 127.0.0.1'i dinler; Docker'da port yalnızca bu adrese açılır (K-17, K-38) | `config.toml`, README'deki `docker run` | `tests/unit/test_config.py` (varsayılan adres), `tests/unit/test_docker_config.py`, `scripts/docker_check.sh` |
| Host başlığı yalnızca `localhost` ya da `127.0.0.1` (DNS rebinding'e karşı) | `src/prooftrail/api/guard.py` | `test_api_limits.py::test_foreign_host_is_refused`, `::test_two_host_headers_are_refused` |
| Origin başlığı isteğin kendi kökeni olmalı; CORS katmanı yok | `api/guard.py` | `test_api_limits.py::test_origin_must_be_the_request_origin`, `::test_cross_origin_upload_is_refused_before_reading` |
| Sıkı CSP: yalnızca kendi kökeni, satır içi script ve stil yok, `frame-ancestors 'none'` (K-122) | `api/guard.py` | `tests/integration/test_web.py::test_csp_is_the_documented_policy`; tarayıcıda `scripts/ui_check.py` 1. bölüm |
| Güvenilmez metin sayfaya yalnızca `textContent` ile yazılır; `innerHTML` ve `eval` yok | `src/prooftrail/web/js/` | `tests/unit/test_web_static.py::test_no_html_sinks_or_eval`, `::test_shell_has_no_inline_script_style_or_handler`; `ui_check.py` 2. bölüm |
| Beklenmeyen hatada sabit 500 gövdesi; logda yalnızca hata sınıfı ve kod yeri (K-18, K-105) | `api/guard.py`, `core/` | `tests/integration/test_api.py::test_unexpected_error_is_a_fixed_500_without_details`, `tests/unit/test_logging_setup.py` |
| Bütün SQL parametreli (SQLAlchemy) | `src/prooftrail/persistence/` | Kod incelemesi; ayrı bir test yok |
| İkinci bir kopya çalışan işleri kesemez (açılış kilidi, K-62) | `core/startup.py` | `tests/integration/test_core_process.py::test_t47_second_copy_exits_and_changes_nothing` |
| Konteyner: salt okunur, bütün yetkiler düşürülmüş, bellek ve süreç sınırı (K-120) | `Dockerfile`, README | `scripts/docker_check.sh` |

Uygulama dışarıya hiçbir istek göndermez. Yazı tipleri, betikler ve stiller pakettedir.

## Yüklenen dosya güvenilmez veridir

- **Boyut.** Bir analiz en çok 10 MB (`max_upload_mb`). Sınır dosya akarken uygulanır: bildirilen
  uzunluk yanlış olsa da 10 MB'tan fazlası okunmaz (K-37, K-119). Aynı anda en çok 2 yükleme ve
  10 bekleyen iş kabul edilir. İç içelik derinliği 32'yi aşan JSON ayrıştırılmadan reddedilir
  (K-54). Testler: `test_api_limits.py` (sınırda tam kabul, bir bayt fazlası 413, parçalı
  gövde, eşzamanlı yükleme), `test_api.py::test_t35_depth_33_is_refused_before_parsing`.
- **Geçici kopya.** Dosya uygulamanın kendi geçici klasörüne yazılır, sistemin `/tmp`'sine
  değil; iş bitince her durumda silinir (K-16, K-53). Test:
  `test_api_limits.py::test_upload_never_touches_the_system_temp_dir`.
- **CSV formül enjeksiyonu.** CSV raporda `=`, `+`, `-`, `@`, sekme ya da `\r` ile başlayan
  metin hücrelerinin başına `'` eklenir; JSON rapordaki değerler değişmez (K-49). Test:
  `tests/unit/test_reporting.py::test_t31_formula_cells_get_a_quote_and_json_keeps_values`.
- **HTML ve betik enjeksiyonu.** Dosya adı, aktör ya da varlık `<img src=x onerror=…>` olsa bile
  metin olarak görünür; yukarıdaki CSP ve `textContent` satırlarına bak.
- **Görünmez karakterler.** NUL, ESC, sıfır genişlikli boşluk, yön değiştiren U+202E gibi
  karakterler değeri değiştirmeden saklanır, analizde aynen kullanılır, ekranda ve raporda
  görünür biçimde (`\x00`, `\u200b`) gösterilir ve bir uyarı çıkar (K-137). Böylece
  `alice\u200b` ile `alice` ekranda aynı görünmez. Testler:
  `tests/integration/test_invisible_characters.py`, `tests/unit/test_visible.py`.

## Kayıtlar kişisel veri içerebilir

Günlükler kullanıcı adları, IP adresleri ve makine adları taşır. ProofTrail onları şuralarda
tutar:

| Yer | Ne var | Ne zaman silinir |
|---|---|---|
| Veritabanı: `data/prooftrail.db` (ve yanındaki `-wal`, `-shm`); Docker'da `prooftrail-data` volume'u | Yüklenen her dosyanın olayları, bulgular, puanlar | Sen silene kadar. Silme ucu yok. |
| Geçici klasör: `data/tmp/` | Analizi süren dosyanın kopyası | İş bitince; ani kapanmada bir sonraki açılışta |
| İndirdiğin raporlar | JSON ve CSV, olay alanlarıyla | Onları sen saklarsın |
| Uygulama logu (stderr) | İş kimliği, olay adı, hata kodu; satır içeriği yok (K-18) | Terminal ya da `docker logs` |

**Silmek için** uygulamayı durdur, sonra:

```sh
rm data/prooftrail.db data/prooftrail.db-wal data/prooftrail.db-shm   # Python ile kurduysan
docker rm prooftrail && docker volume rm prooftrail-data             # Docker ile kurduysan
```

Gerçek bir kurumun günlüklerini yüklemeden önce bunun senin için uygun olduğundan emin ol.
Bu depodaki bütün örnek veriler sentetiktir.

## Neye karşı korumuyoruz

- **Kimlik doğrulama yok.** Bilgisayarına erişen herkes, yerel bir süreç ya da başka bir
  kullanıcı hesabı da, uygulamayı açabilir ve bütün analizleri okuyabilir.
- **Tek kullanıcı.** Kullanıcılar ve yetkiler yok.
- **Yalnızca 127.0.0.1.** Uygulamayı başka bir adrese açmak (`host = "0.0.0.0"`, ters vekil,
  port yönlendirme) desteklenmez. HTTPS yok.
- **Veritabanı şifrelenmez.** Disk şifrelemesi işletim sisteminin işidir.
- **Konteynerin dış ağı kapatılmaz.** Uygulama dışarıya istek göndermez, ama bunu ağ düzeyinde
  zorlayan bir ayar yok (K-120).
- **Dosyanın kendisine güven.** ProofTrail kayıtların gerçek olup olmadığını, silinip silinmediğini
  ya da değiştirilip değiştirilmediğini anlayamaz. Saldırgan günlüğü temizlediyse ProofTrail de
  göremez.
- **Hizmet engelleme.** Tek işçi ve sınırlı kuyruk, makineyi korumak içindir. Yerel bir sürecin
  kuyruğu doldurması engellenmez.

## Bir açık bildirmek

Lütfen güvenlik açıklarını herkese açık bir issue olarak yazma. GitHub'ın özel güvenlik
bildirimini kullan: deponun **Security** sekmesinde **Report a vulnerability**
(`https://github.com/ikorkut/prooftrail/security/advisories/new`).

Bildirimde şunlar yardımcı olur: sürüm (`0.1.0`), kurulum yolu (Docker ya da Python), adımlar ve
ne beklediğin. Gerçek günlük ya da kişisel veri ekleme; sorunu sentetik bir dosyayla göster.

Bu bir kişinin projesidir; yanıt süresi için bir söz veremiyorum, ama her bildirimi okuyacağım.
Desteklenen sürüm yalnızca en sonuncusudur.
