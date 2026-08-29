# Akış eklemek

Galeriye kendi akışını eklemek için bir pull request aç. Android bilmene ya da
uygulamayı derlemene gerek yok.

## 1. Akışını dışa aktar

Uygulamada akışı aç → **Paylaş** → **Akış metni**. Panoya `keyflow1:` ile
başlayan bir metin kopyalanır.

## 2. Metni okunur JSON'a çevir

Galeride akışlar base64 olarak DEĞİL, düz JSON olarak duruyor. Sebebi
inceleme: kimse okuyamadığı bir metni gözden geçiremez, ve bu galeri
insanların *başkasının* otomasyonunu kendi telefonuna kurduğu yer.

Metnin `keyflow1:` sonrasını base64url olarak çöz — ya da akışı elle yaz,
`flows/` altındaki örnekler şablon olarak kullanılabilir.

## 3. `flows/<kısa-ad>.json` oluştur

```json
{
  "title":       { "en": "Beep when the phone starts", "tr": "Telefon açılınca bip" },
  "description": { "en": "One step, to check boot triggers work.",
                   "tr": "Açılış tetikleyicisini denemek için tek adım." },
  "author": "github-kullanici-adin",
  "tags": ["boot", "sound"],
  "flow": {
    "name": "Boot beep",
    "enabled": false,
    "steps": [ { "type": "BEEP" } ],
    "triggers": [ { "type": "BOOT" } ]
  }
}
```

Kurallar:

- `title.en` ve `description.en` **zorunlu**. Başka diller isteğe bağlı.
- `enabled` **false olmalı**. İçe aktarılan akışlar kapalı gelir; galeride de
  öyle durmalı.
- Akışta **root adımı** varsa dosyaya `"warnRoot": true` ekle.
- **Lua betiği** varsa `"warnScript": true` ekle.
- Bu iki bayrak olmadan doğrulayıcı PR'ı reddeder. Kasıt değil, unutmayı
  yakalamak için: root ve betik galeride ayrıca uyarı olarak gösteriliyor.

## 4. Kontrol et

```bash
node tools/validate.js     # akışları doğrular
node tools/build.js        # docs/index.json ve galeri sayfasını üretir
```

`docs/` altındaki dosyalar **üretilmiş**; commit'e dahil et ama elle düzenleme.

## Neye evet, neye hayır

**Evet:** işe yarayan, anlaşılır, kendi başına açıklanabilen akışlar. Kısa
olması iyi. Bir tekniği gösteren örnekler (koşul, döngü, hata yakalama)
özellikle değerli.

**Hayır:**

- Kullanıcının haberi olmadan bir şey gönderen, silen ya da satın alan akışlar.
- Belirli bir uygulamayı kötüleyen ya da onun işleyişini bozmayı amaçlayanlar.
- Ne yaptığı açıklamasından anlaşılmayan akışlar. Açıklama, adımların
  yaptığıyla uyuşmalı — okuyan biri kurup kurmayacağına buna bakarak karar
  veriyor.

Root ya da betik içeren akışlar kabul ediliyor ama daha dikkatli inceleniyor
ve galeride uyarı işaretiyle görünüyor.
