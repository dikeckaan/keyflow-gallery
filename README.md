# KeyFlow Gallery

[KeyFlow](https://play.google.com/store/apps/details?id=com.kaandikec.keyflow)
için hazır akışlar.

**Galeri:** https://dikeckaan.github.io/keyflow-gallery/gallery.html

Uygulama listeyi buradan çekiyor. Akış eklemek için
[CONTRIBUTING.md](CONTRIBUTING.md).

## Yapı

```
flows/*.json     kaynak - insanların yazdığı ve incelendiği yer
docs/index.json  üretilmiş - uygulamanın çektiği dosya
docs/gallery.html üretilmiş - GitHub Pages sayfası
tools/           doğrulayıcı, üretici ve akış biçimi
```

`docs/` altındakiler `tools/build.js` tarafından üretiliyor. Türetilmiş veriyi
elle güncel tutmak, er ya da geç kaynakla şemanın ayrışması demek.

## Güvenlik

Bu galeri, insanların **başkasının yazdığı otomasyonu kendi telefonuna
kurduğu** yer. Tasarımın büyük kısmı bu yüzden var:

- Akışlar base64 değil **düz JSON** duruyor: kimse okuyamadığı bir şeyi
  inceleyemez.
- İçe aktarılan akış uygulamada **kapalı** gelir ve adımları kurulmadan önce
  listelenir.
- **Root adımı** ve **Lua betiği** içeren akışlar hem doğrulayıcıda hem
  galeride ayrıca işaretlenir.
- Root eylemleri uygulamada varsayılan olarak kapalı; kullanıcı açıkça
  açmadıkça çalışmazlar.
- Betikler kapalı bir kum havuzunda, komut sayacıyla sınırlı çalışır.

## Neden Firebase yok

Gerekmiyor. Galeri statik: GitHub Pages `index.json`'ı sunuyor, uygulama düz
bir HTTPS isteğiyle çekiyor. Sunucu, veritabanı ve kimlik doğrulama olmadan
çalışıyor — dolayısıyla bakımı, maliyeti ve gizlilik yükü de yok.

Katkılar pull request ile geliyor; bu bir eksiklik değil tercih: galeriye giren
her akış bir insan tarafından inceleniyor.
