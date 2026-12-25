# ProofTrail — AI Çalışma Kuralları

Sürüm 0.3 · 25 Aralık 2026

Bu belge, projede kullanılan AI araçlarına (Claude Code vb.) verilen bağlamı ve kuralları
tanımlar. Teknik sorumluluk proje sahibindedir; AI bir yardımcıdır.

## 1. Proje bağlamı (her görevde verilecek özet)

- **Proje:** ProofTrail, sentetik güvenlik olaylarını içe aktaran, ilişkilendiren, puanlayan
  ve kanıtını gösteren yerel analiz platformu. Python paketi `prooftrail`, `src/` düzeni.
- **Yarışma:** Operation Phantom, Challenge 002 (Phantom Core). Son teslim 4 Ocak 2027, 00.00 (UTC+3).
- **Belgeler:** `REQUIREMENTS.md` (gereksinimler, T testleri), `ARCHITECTURE.md` (modüller,
  algoritmalar, K kararları §12), `ROADMAP.md` (oturumlar). Çelişkide yarışma rehberi geçerlidir.
- **Mimari:** modüler monolit (K-19); FastAPI, SQLite + SQLAlchemy 2.x, süreç içi tek işçi (K-20, K-21).
- **Veri sözleşmesi:** event_id, timestamp, source, asset_id, event_type, severity (0-4), actor.

## 2. Çalışma kuralları

1. Önce planı ve hata durumlarını anlat; onaydan sonra küçük bir değişiklik yap.
2. Belirsizlikte tahmin etme, sor. Karar proje sahibinindir.
3. Her değişiklikle testini yaz ve çalıştır. Çalıştırmadığın şeye "geçti" deme.
4. Onaysız yeni bağımlılık ekleme, veri sözleşmesini veya bir K kararını değiştirme.
   Onaylı bağımlılık listesi K-20'dedir.
5. Commit öncesi diff'i göster ve onay bekle.
   **Push'u yalnızca proje sahibi yapar.** AI commit eder ama `git push` çalıştırmaz (2. oturum, 25.12.2026).
6. `AI_USAGE_LOG.md` dosyasına yalnızca gerçekten yaşananları, gerçek tarihle yaz.
7. Her adımı `docs/aciklamalar.md` içinde sade Türkçeyle açıkla.

## 3. Kısıtlar

- **Güvenlik:** Yalnızca yerel ve sentetik veri. Gerçek sistem taraması, parola denemesi,
  saldırı otomasyonu ve dış ağ erişimi yok. Gerçek olay kaydı, kişisel bilgi ve gizli anahtar
  AI servislerine veya GitHub'a gönderilmez.
- **Dış veri:** `data/external/` git dışıdır; içeriği AI'a toplu halde verilmez. Gerekirse
  yalnızca küçük, sentetik örnek satırlar paylaşılır.
- **Özgünlük:** Temel analiz, korelasyon ve risk karar mantığı projenin kendi kodudur.
  Hazır bir aracın çıktısı sarmalanmaz.
- **Determinizm:** Sonuç satır sırasına, eklenti sırasına ve saate bağlı olmamalıdır (T-13).
  Puan hesabı Decimal ile yapılır (K-33).
- **Test önceliği:** Kural testlerinin beklenen sonuçları analiz kodundan önce commit'lenir (K-46).
  Bir test geçmiyorsa beklenen değer, proje sahibi onaylamadan değiştirilmez.

## 4. Görev promptu şablonu

```
Görev: <tek, küçük görev; ilgili K-xx / T-xx>
Bağlam: <yalnızca ilgili dosyalar ve sözleşmeler>
Sınırlar: Veri sözleşmesini ve modül arayüzünü değiştirme. Yeni bağımlılık ekleme.
Önce: Planı ve hata durumlarını belirt.
Sonra: Küçük bir diff öner; <senaryolar> için pytest testleri yaz.
Doğrulama: Testleri çalıştır, gerçek çıktıyı göster. Doğrulanmamış sonucu başarılı sayma.
```

Gereksiz bağlam çıkarılır: bütün depoyu değil, görevin dokunduğu modülü ve arayüzünü ver.

## 5. Doğrulama ve kayıt

- AI'ın önerdiği her kod diff olarak incelenir; bağımlılıklar ve import sınırları
  (`ARCHITECTURE.md` §3.3) kontrol edilir.
- Hata ayıklamada önce kök neden hipotezi ve onu gösteren bir test istenir.
- AI'ın güvenlik önerileri kanıtlanmadan uygulanmaz. Belgeler gerçek davranışla karşılaştırılır.
- Commit mesajları ilgili numaraları taşır, örn. `ingest: dosya içi çakışma sayımı (K-27, T-21)`.
- Önemli her etkileşim `AI_USAGE_LOG.md`'ye işlenir: tarih/faz, görev, araç/model, prompt
  özeti, öneri, karar (kabul / değişiklik / ret) ve gerekçe, test komutu ve gerçek sonuç, commit.
