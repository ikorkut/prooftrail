// Arayüzün bütün metinleri (TASARIM §7). Tek dil: tr. Rapor ve bulgu metinleri motordan gelir.
// Yer tutucular {ad} biçimindedir; değerler metin olarak yerleştirilir (HTML yok).

const tr = {
  app: {
    name: "ProofTrail",
    motto: "Follow the evidence.",
  },
  nav: {
    label: "Ana menü",
    newAnalysis: "Yeni analiz başlat",
    overview: "Genel bakış",
    analyses: "Analizler",
    incidents: "Olay grupları",
    findings: "Bulgular",
    reports: "Raporlar",
    settings: "Ayarlar",
    local: "Yalnızca bu bilgisayar",
  },
  level: {
    high: "Yüksek",
    medium: "Orta",
    low: "Düşük",
  },
  levelLower: {
    high: "yüksek",
    medium: "orta",
    low: "düşük",
  },
  risk: "{level} risk",
  status: {
    queued: "Sırada",
    running: "Analiz ediliyor",
    completed: "Tamamlandı",
    failed: "Başarısız",
  },
  common: {
    loading: "Yükleniyor…",
    retry: "Yeniden dene",
    noFindings: "Tanımlı kurallara uyan bulgu yok.",
    more: "Daha fazla göster",
  },
  empty: {
    title: "Henüz analiz yok.",
    text: "İlk olay dosyanı yükle. ProofTrail izi çıkarır, puanı ve nedenini kanıtlarıyla gösterir.",
    action: "Yeni analiz başlat",
  },
  // API ve ağ hataları: ne oldu, ne yapılmalı (TASARIM §5).
  error: {
    NETWORK: {
      title: "ProofTrail'e ulaşılamıyor.",
      text: "Uygulama kapanmış olabilir. ProofTrail'i yeniden başlatıp sayfayı yenile.",
    },
    JOB_NOT_FOUND: {
      title: "Bu analiz bulunamadı.",
      text: "Adres eski ya da başka bir veritabanına ait olabilir. Analizler sayfasından seç.",
    },
    NOT_FOUND: {
      title: "Bu analizde böyle bir kayıt yok.",
      text: "Adres eski olabilir. Listeye dönüp yeniden seç.",
    },
    JOB_NOT_FINISHED: {
      title: "Analiz henüz bitmedi.",
      text: "Bitince sonuçlar burada görünür. Birazdan sayfayı yenile.",
    },
    JOB_FAILED: {
      title: "Bu analiz başarısız oldu.",
      text: "Sonuç kaydedilmedi. Nedeni Analizler sayfasında yazıyor.",
    },
    QUEUE_FULL: {
      title: "Sırada bekleyen analiz sınırı doldu.",
      text: "Sıradaki analizler bitince dosyayı yeniden yükle.",
    },
    TOO_MANY_UPLOADS: {
      title: "Aynı anda başka dosyalar yükleniyor.",
      text: "Onlar bitince yeniden dene.",
    },
    SHUTTING_DOWN: {
      title: "ProofTrail kapanıyor.",
      text: "Uygulamayı yeniden başlattıktan sonra dosyayı yükle.",
    },
    FILE_TOO_LARGE: {
      title: "Dosya çok büyük.",
      text: "Yükleme sınırı Ayarlar sayfasında yazıyor. Dosyayı bölüp parçaları ayrı ayrı yükle.",
    },
    UNSUPPORTED_FORMAT: {
      title: "Bu dosya türü desteklenmiyor.",
      text: "Yalnızca .csv ve .json uzantılı dosyalar yüklenebilir.",
    },
    UNSUPPORTED_MEDIA_TYPE: {
      title: "Dosya gönderilemedi.",
      text: "Sayfayı yenileyip dosyayı yeniden seç.",
    },
    EMPTY_FILE: {
      title: "Dosya boş.",
      text: "İçinde olay satırları olan bir dosya seç.",
    },
    INVALID_FILE: {
      title: "Dosya okunamadı.",
      text: "JSON bozuk, çok iç içe ya da metin UTF-8 değil olabilir. Dosyayı denetleyip yeniden yükle.",
    },
    MISSING_COLUMNS: {
      title: "Zorunlu sütunlar eksik.",
      text: "CSV başlığında event_id, timestamp, source, asset_id, event_type, severity ve actor bulunmalı.",
    },
    VALIDATION_ERROR: {
      title: "İstek geçersiz.",
      text: "Sayfanın adresi bozulmuş olabilir. Menüden yeniden aç.",
    },
    INTERNAL_ERROR: {
      title: "Beklenmeyen bir hata oluştu.",
      text: "Sayfayı yenile. Sorun sürerse ProofTrail'in kaydına (log) bak.",
    },
    other: {
      title: "Bir sorun oluştu.",
      text: "Sayfayı yenile. Sorun sürerse ProofTrail'i yeniden başlat.",
    },
  },
  // Başarısız analizin nedeni (error_code, §9).
  jobError: {
    INTERRUPTED: {
      title: "Analiz yarıda kaldı",
      text: "Uygulama bu analiz bitmeden kapandı. Yarım sonuç kaydedilmedi. Dosyayı yeniden yükleyerek baştan başlatabilirsin.",
    },
    PLUGIN_ERROR: {
      title: "Bir kural çalışırken hata verdi",
      text: "Eklenti hata verdiği için sonuç kaydedilmedi. Eklentinin adı aşağıda yazıyor; config.toml'daki eklenti listesini denetle.",
    },
    DATABASE_ERROR: {
      title: "Sonuç veritabanına yazılamadı",
      text: "Yarım sonuç kaydedilmedi. Diskte yer olduğunu denetleyip dosyayı yeniden yükle.",
    },
    INTERNAL_ERROR: {
      title: "Analiz beklenmedik bir hatayla durdu",
      text: "Yarım sonuç kaydedilmedi. Dosyayı yeniden yükle; sorun sürerse ProofTrail'in kaydına (log) bak.",
    },
    other: {
      title: "Analiz tamamlanamadı",
      text: "Yarım sonuç kaydedilmedi. Dosyayı yeniden yükleyerek baştan başlatabilirsin.",
    },
    reupload: "Dosyayı yeniden yükle",
  },
  // Olay türünün okunur adı: yalnız çeviri. İşaret, sıra ve başlık olay türüne bakmaz.
  eventType: {
    login_failed: "Başarısız giriş",
    login_success: "Başarılı giriş",
    file_changed: "Dosya değişti",
  },
  upload: {
    back: "Genel bakışa dön",
    drop: "Dosyayı buraya bırak veya seç",
    limits: "CSV veya JSON, en fazla {mb} MB",
    choose: "Olay dosyası seç",
    sample: "Örnek dosyayla dene",
    local: "Dosya yalnızca bu bilgisayarda işlenir. Dışarıya veri gönderilmez.",
    sending: "Dosya gönderiliyor…",
    steps: "Analizin durumu",
    found: "{n} olay grubu bulundu, {score} {level} risk.",
    none: "Olay grubu bulunmadı. Tanımlı kurallara uyan bulgu yok.",
    counts: "{new} yeni olay, {duplicates} tekrar, {invalid} geçersiz satır.",
    reused: "{n} olay daha önce yüklenmişti.",
    conflicts: "{n} satır daha önce yüklenen bir olayla çakışıyor.",
    openIncident: "Olay grubunu aç",
    openAnalysis: "Analizi aç",
    again: "Başka bir dosya seç",
    pollLost: "Analizin durumu okunamadı.",
  },
  incident: {
    title: "Olay grubu {n}",
    range: "{from} – {to} UTC",
    trail: "Kanıt izi",
    moreEvents: "{n} olay daha",
    severity: "severity {n}",
    finding: "Bulgu {n}",
    sharedWith: "Bulgu {n} ile ortak kanıt:",
    moreFindings: "{n} bulgu daha",
    allFindings: "Bütün bulguları aç",
    markOther: "Diğer olay",
    markSequence: "Sıra bulgusunun kanıtı",
    markCritical: "Kritik olay (severity 4)",
    removeLabel: "Bir sinyali çıkar, puanı izle",
    removeNone: "Hiçbirini çıkarma",
    removeS: "Şiddet (S)",
    removeF: "Sıklık (F)",
    removeQ: "Sıra (Q)",
    levelFrom: "{level} seviye {from} puandan başlar.",
    lowBelow: "{from} puanın altı düşük seviyedir.",
    dropS: "Şiddet sayılmasaydı {n} puan düşerdi.",
    dropF: "Sıklık sayılmasaydı {n} puan düşerdi.",
    dropQ: "Sıra sayılmasaydı {n} puan düşerdi.",
    sameS: "Şiddet sayılmasaydı puan değişmezdi.",
    sameF: "Sıklık sinyali yok; puan değişmezdi.",
    sameQ: "Sıra sinyali yok; puan değişmezdi.",
    tabs: "Ayrıntı katmanları",
    tabSummary: "Özet",
    tabAnalysis: "Analiz",
    tabEvidence: "Kanıt",
    why: "Neden önemli?",
    unknown: "Henüz bilmediklerimiz",
    noWhy: "Eklentiler bu bulgular için açıklama vermiyor.",
    noUnknown: "Eklentiler eksik bağlam bildirmiyor.",
    component: "Bileşen",
    source: "Nereden geliyor?",
    value: "Değer",
    without: "Olmasaydı",
    nameS: "Şiddet (S)",
    nameF: "Sıklık (F)",
    nameQ: "Sıra (Q)",
    whyS: "En yüksek severity {n} / {max}",
    whyF: "En yoğun pencerede {n} olay",
    whyFNone: "Sıklık sinyali yok",
    whyQ: "Sıra sinyali: {n} kanıt, {context} bağlam olayı",
    whyQNone: "Sıra sinyali yok",
    scored: "{score} {level}",
    notProbability:
      "Puan bir olasılık değil, açıklanabilir bir risk endeksidir. Bulguların tek başına puanları toplanmaz.",
    relationFindings: "Bulgu {a} ve Bulgu {b}",
    relationMore: "+{n}",
    relationGap: "{n} sn",
    moreRelations: "{n} ilişki daha",
    proximity: "Incident {n}, {gap} sn; ilişkisi kanıtlanmadı",
    sameInput: "Aynı dosya ve ayarlarla {n} analiz daha var.",
    analyses: "Analizler",
    missing: "Adreste analiz ya da olay grubu numarası yok.",
  },
  rows: {
    label: "Olay grupları",
    trailAll: "{n} olay: {parts}",
    trailSome: "{n} olay; ilk ve son {shown} olay gösteriliyor: {parts}",
    partOther: "{n} diğer olay",
    partSequence: "{n} sıra bulgusunun kanıtı",
    partCritical: "{n} kritik olay",
    more: "+{n}",
    hidden: "Tekrarlanan analizler gizli.",
    hiddenLink: "Bütün analizler",
    all: "Bütün olay grupları ({n})",
    none: "Olay grubu bulunmadı.",
    noneText: "Tanımlı kurallara uyan bulgu yok.",
    showMore: "Daha fazla göster",
  },
  recent: {
    title: "Son analizler",
    allNew: "{n} yeni olay",
    allReused: "{n} olay, hepsi daha önce kayıtlı",
    mixed: "{new} yeni olay, {reused} daha önce kayıtlı",
    noEvents: "Geçerli olay yok",
    clean: "Sorunlu satır yok",
    duplicates: "{n} tekrar",
    invalid: "{n} geçersiz satır",
    conflicts: "{n} çakışan satır",
    waiting: "Sonuç bekleniyor",
    all: "Bütün analizler",
  },
  analyses: {
    list: "Analiz listesi",
    oneGroup: "{n} olay grubu, {score}",
    manyGroups: "{n} olay grubu, en yüksek {score}",
    noGroup: "Olay grubu yok",
    noResult: "Sonuç yok",
    dataRows: "{n} veri satırı",
    kindNew: "Yeni olay",
    kindReused: "Daha önce kayıtlı",
    kindDuplicate: "Tekrar",
    kindConflict: "Çakışan",
    kindInvalid: "Geçersiz",
    legendNew: "{n} yeni olay",
    legendReused: "{n} daha önce kayıtlı",
    legendDuplicate: "{n} tekrar",
    legendConflict: "{n} çakışan",
    legendInvalid: "{n} geçersiz",
    stripLabel: "{n} veri satırının dağılımı",
    issues: "Sorunlu satırlar",
    noIssues: "Sorunlu satır yok.",
    issueLine: "{line}. satır, {id}",
    issueLineNoId: "{line}. satır",
    moreIssues: "Daha fazla göster",
    openGroups: "Olay gruplarını aç",
    errorCode: "error_code {code}",
    pending: "Bitince satırların hesabı burada görünür.",
    loadMore: "Daha eski analizler",
    open: "Aç",
    close: "Kapat",
  },
  groups: {
    ofJob: "{file} analizinin olay grupları.",
    ofJobLead: "Bu sayfa yalnızca bir analizin gruplarını gösteriyor.",
    allGroups: "Bütün olay grupları",
  },
  page: {
    "genel-bakis": {
      title: "Genel bakış",
      heading: "{n} olay grubu bulundu.",
      headingNone: "Olay grubu bulunmadı.",
      leadNone: "Tanımlı kurallara uyan bulgu yok. Yeni bir dosya yükleyebilir ya da analizlerin satır hesabına bakabilirsin.",
      lead: "En yüksek riskten başla. Her satırdaki iz, grubu oluşturan olayları sırasıyla gösterir.",
    },
    analizler: {
      title: "Analizler",
      heading: "Yüklenen her satırın hesabı burada.",
      lead: "Bir analizi aç, satırlarının ne olduğunu gör. Aynı dosyayı yeniden yüklersen olaylar çoğalmaz, yeni bir analiz açılır.",
    },
    "olay-gruplari": {
      title: "Olay grupları",
      heading: "Bütün olay grupları, en yüksek riskten.",
      lead: "Her grup, kanıtla birbirine bağlanan bulgulardan oluşur. Bir grubu aç; izini, puanını ve nedenini gör.",
    },
    "olay-grubu": { title: "Olay grubu" },
    bulgular: {
      title: "Bulgular",
      heading: "Her bulgunun arkasında kendi kanıtı var.",
      lead: "Bir bulgu seç; hangi kuralın, hangi olaylara bakarak ürettiğini gör.",
    },
    raporlar: {
      title: "Raporlar",
      heading: "Aynı sonuç, üç ayrıntı seviyesi.",
      lead: "Özeti yönetici okur, analizi uzman inceler, doğrulamayı sonucu sınamak isteyen kullanır. Hepsi aynı veriden üretilir.",
    },
    ayarlar: {
      title: "Ayarlar",
      heading: "Sonucu belirleyen kurallar açıkta.",
      leadBefore: "Bu değerler ",
      leadFile: "config.toml",
      leadAfter: " dosyasından okunur ve burada değiştirilemez. Dosyayı düzenledikten sonra ProofTrail'i yeniden başlat.",
    },
    "yeni-analiz": {
      title: "Yeni analiz",
      heading: "Follow the evidence.",
      lead: "Olay dosyasını bırak. ProofTrail izi çıkarır, puanı ve nedenini kanıtlarıyla gösterir.",
    },
  },
};

function lookup(path) {
  let node = tr;
  for (const part of path.split(".")) {
    if (node === null || typeof node !== "object" || !Object.hasOwn(node, part)) return undefined;
    node = node[part];
  }
  return node;
}

/** t("nav.overview"), t("risk", { level: "Yüksek" }); eksik anahtar: fallback ya da anahtar. */
export function t(path, vars = {}, fallback = undefined) {
  const found = lookup(path);
  if (typeof found !== "string") return fallback !== undefined ? fallback : path;
  return found.replace(/\{(\w+)\}/g, (whole, name) =>
    Object.hasOwn(vars, name) ? String(vars[name]) : whole,
  );
}

/** Bir hata kodunun başlığı ve metni; bilinmeyen kod için genel metin. */
export function errorText(group, code) {
  const entry = lookup(`${group}.${code}`);
  if (entry && typeof entry === "object" && typeof entry.title === "string") return entry;
  return lookup(`${group}.other`);
}

/** Olay türü: sözlükte varsa okunur adı, yoksa ham değer (TASARIM §4.2 kararı, 4. oturum). */
export function eventTypeLabel(eventType) {
  const names = tr.eventType;
  return typeof eventType === "string" && Object.hasOwn(names, eventType)
    ? names[eventType]
    : String(eventType);
}
