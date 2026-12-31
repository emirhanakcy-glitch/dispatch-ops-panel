# Dispatch Ops Panel

> \*\*EN:\*\* A mobile-first dispatch operations panel (FastAPI + React/TypeScript): paste an insurer's job SMS,
> auto-extract service number / plate / company code / pick-up and drop-off addresses, estimate the driving
> distance with OpenStreetMap, attach 4 compressed photos, then send one e-mail to the insurer and append a row
> to a master Excel file in a single tap. All sample data in this repository is fictional.

Çekici (araç kurtarma) operasyonları için mobil öncelikli, tek operatörlü bir operasyon paneli.
Sigortadan gelen iş SMS'ini yapıştırırsınız; sistem **hizmet numarası, plaka, şirket kodu, alış ve varış adresini**
çıkarır, alış-varış arası **sürüş mesafesini (KM)** hesaplar, 4 fotoğrafı sıkıştırır ve **"Onayla ve Gönder"** ile
sigortaya tek bir mail atıp `master\_dispatch.xlsx` dosyasına yeni satır ekler. Gönderilen kayıt kilitlenir; aynı kayda
ikinci mail gitmez.

## Özellikler

* **SMS ayrıştırma:** Türkçe karakter/Unicode normalizasyonu, etiket varyantları (`Bırakılacağı Yer`, `Birakilacagi Yer`,
`BİRAKILACAĞI YER`...), `Not:` / `İşlem iptal` gibi blokların adrese karışmaması. İsteğe bağlı Claude desteği
(uydurma değerleri doğrulayıp eler); anahtar yoksa yalnızca yerel kurallar çalışır.
* **Otomatik KM:** Nominatim + OSRM (OpenStreetMap, anahtarsız). Zaman aşımı, veritabanı önbelleği, "bulunamadı"
için kısa süreli hafıza, yeniden deneme ve devre kesici içerir. **Elle girilen KM asla ezilmez.** Servis cevap
vermezse KM boş kalır ve elle girilir.
* **Fotoğraf:** 4 yuva, galeriden toplu yükleme, yüklemeden önce telefonda küçültme, sunucuda Pillow ile
yön düzeltme + JPEG sıkıştırma (HEIC desteği).
* **Tek tıkla gönderim:** mail (yalnızca plaka, şirket kodu, hizmet no ve fotoğraflar; Excel eki yok) + master Excel
güncellemesi; çift tıklamaya karşı atomik kilit, hata durumunda tekrar deneme.
* **Gün içi takip:** `Fotoğraf/KM Bekliyor` · `Mail Gönderildi` · `Mail Hatası` filtreleri, varsayılan şirket,
yinelenen kayıt uyarıları (aynı plaka veya aynı hizmet no).
* **Otomatik SMS yönlendirme:** `POST /api/webhook/sms` (gizli anahtarlı, tekrar gelen SMS'i yinelemez).

## Yapı

```
dispatch-ops-panel/
├── backend/                  FastAPI + SQLAlchemy (SQLite) + Pillow + openpyxl + aiosmtplib + httpx
│   ├── app/
│   │   ├── main.py, config.py, database.py, models.py, schemas.py, deps.py
│   │   ├── routers/          sms, records, companies, files, geo
│   │   └── services/         sms\_parser, geo\_service, photo/image\_service, mail\_service, excel\_service, record\_service
│   ├── scripts/              init\_db.py, try\_parse.py
│   ├── tests/                pytest
│   ├── requirements.txt      çalışma zamanı
│   ├── requirements-dev.txt  + pytest
│   └── .env.example          yer tutuculu örnek ayarlar
├── frontend/                 React + TypeScript + Tailwind CSS + Vite (mobil öncelikli, PWA manifest)
│   └── src/                  components, pages, lib, test
├── scripts/                  check.ps1 (PowerShell), check.sh (bash): tüm kontroller tek komutta
└── .github/workflows/ci.yml  pytest + tsc + vitest + vite build (Ubuntu ve Windows)
```

## Kurulum, test ve çalıştırma (Windows PowerShell)

Gereksinimler: **Python 3.13**, **Node.js 22 LTS** (en az 20.19) ve Git.

### 1\) Backend

```powershell
git clone https://github.com/<emirhanakcy-glitch>/dispatch-ops-panel.git
cd dispatch-ops-panel\\backend

py -3.13 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1          # "betik çalıştırma devre dışı" hatası: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
python -m pip install --upgrade pip
pip install -r requirements-dev.txt

Copy-Item .env.example .env           # değerleri düzenleyin (SMTP, GEO\_CONTACT, APP\_ACCESS\_KEY...)
python -m pytest                      # backend testleri
python -m scripts.init\_db             # veritabanı + boş master Excel
```

### 2\) Frontend

```powershell
cd ..\\frontend
npm install
npm run typecheck                     # tsc
npm test                              # vitest
npm run build                         # tsc -b + vite build  ->  frontend\\dist
```

### 3\) Çalıştırma

**Tek sunucu (önerilen):** `frontend\\dist` derlendiyse backend paneli de yayınlar.

```powershell
cd ..\\backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
# Panel:   http://localhost:8000      API dokümanı: http://localhost:8000/docs
```

**Geliştirme (iki terminal):**

```powershell
# Terminal 1 (backend\\)
uvicorn app.main:app --reload --port 8000
# Terminal 2 (frontend\\)
npm run dev                           # http://localhost:5173  (/api istekleri :8000'e yönlenir)
```

**Telefondan deneme (aynı Wi-Fi):** `ipconfig` ile bilgisayarın IPv4 adresini bulun, Windows Güvenlik Duvarı'nda
8000 portuna izin verin ve telefondan `http://<IPv4>:8000` açın. "Panodan yapıştır" düğmesi tarayıcı kuralı gereği
yalnızca **HTTPS** veya `localhost` üzerinde çalışır; düz `http` adreste kutuya uzun basıp yapıştırmak yeterlidir
(yapıştırınca otomatik ayrıştırılır).

### Tüm kontroller tek komutta

```powershell
cd <depo-kökü>
.\\scripts\\check.ps1                   # pytest + tsc + vitest + vite build   (Linux/macOS: ./scripts/check.sh)
```

### Webhook denemesi (PowerShell)

`.env` içinde `WEBHOOK\_SECRET` tanımlıyken:

```powershell
$sms  = "Hizmet No: 7788123`nSirket Kodu: INSA1`nPlaka: 34 ABC 123`nAlindigi Yer: Kadikoy Fikirtepe Mah.`nBirakilacagi Yer: Pendik Oto Sanayi`nNot: Arac kilitli.`nIslem iptal edilirse gecersizdir."
$json = @{ text = $sms } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/webhook/sms `
  -Headers @{ "X-Webhook-Secret" = "<WEBHOOK\_SECRET>" } `
  -ContentType "application/json; charset=utf-8" `
  -Body (\[System.Text.Encoding]::UTF8.GetBytes($json))
```

## Ayarlar (`backend/.env`)

Tüm ayarlar `backend/.env.example` içinde yer tutucu değerlerle listelidir. Başlıcaları:

|Ayar|Açıklama|
|-|-|
|`SMTP\_HOST`, `SMTP\_PORT`, `SMTP\_USERNAME`, `SMTP\_PASSWORD`, `MAIL\_FROM`|Mail sunucusu. `SMTP\_HOST` boşsa gönderim "SMTP ayarları eksik" hatası verir.|
|`MAIL\_SUBJECT\_PREFIX`, `MAIL\_FROM\_NAME`, `MAIL\_BCC`, `MAIL\_INCLUDE\_DETAILS`|Mail şablonu: konu öneki, gönderen adı, gizli kopya, gövdeye alış/varış/KM ekleme.|
|`APP\_ACCESS\_KEY`|Doluysa tüm API uçları `X-Access-Key` ister. İnternete açacaksanız zorunlu kabul edin.|
|`WEBHOOK\_SECRET`|Boşsa `/api/webhook/sms` kapalıdır.|
|`ANTHROPIC\_API\_KEY`|Opsiyonel; boşsa yalnızca yerel ayrıştırıcı çalışır.|
|`GEO\_ENABLED`, `GEO\_CONTACT`|Otomatik KM ve Nominatim için iletişim bilgisi (User-Agent'ta gönderilir).|
|`DATA\_DIR`, `MASTER\_EXCEL\_FILENAME`|Veritabanı, fotoğraflar ve Excel'in yeri (varsayılan `backend/data`, git'e girmez).|

Gerçek `.env`, `\*.db`/`\*.sqlite`, yüklenen fotoğraflar ve üretilen `\*.xlsx` dosyaları kök ve alt `.gitignore`
dosyalarıyla git dışında tutulur; yalnızca `.env.example` repoya girer.

Başka adlarla çalışan bir kurulumunuz varsa veritabanı/Excel dosyalarını `dispatch\_ops.db` ve
`master\_dispatch.xlsx` olarak yeniden adlandırın ya da `.env` içinde `DATABASE\_URL` / `MASTER\_EXCEL\_FILENAME`
ile mevcut adları gösterin. Eski veritabanları açılışta otomatik güncellenir (veri korunur).

## API özeti

`APP\_ACCESS\_KEY` doluysa `X-Access-Key` başlığı gerekir. Etkileşimli doküman: `/docs`.

|Uç|Açıklama|
|-|-|
|`POST /api/sms/parse`|SMS'i ayrıştırır (kayıt açmaz)|
|`POST /api/webhook/sms`|Otomatik SMS yönlendirme (`X-Webhook-Secret`)|
|`POST /api/geo/route`|İki adres arası sürüş km'si (hata olursa `km: null` + açıklama)|
|`GET /api/records?date=` · `POST /api/records`|Gün içi liste · kayıt aç (yinelenen plaka/hizmet no için 409)|
|`PATCH/DELETE /api/records/{id}`|Düzenle / sil (gönderilmiş kayıt kilitli)|
|`POST /api/records/{id}/recalculate-km`|KM'yi adreslerden yeniden hesapla|
|`POST /api/records/{id}/photos` · `PUT/DELETE .../photos/{1-4}`|Fotoğraf yükle / değiştir / sil|
|`GET /api/records/{id}/mail-preview` · `POST .../send`|Mail önizleme · **Onayla ve Gönder**|
|`POST /api/records/{id}/sync-excel`|Mail gitti, Excel yazılamadıysa yeniden dene|
|`GET/POST/PATCH/DELETE /api/companies`|Sigorta şirketleri, mailleri, varsayılan şirket|
|`GET /api/excel/download` · `POST /api/excel/rebuild`|Excel'i indir / veritabanından yeniden üret|

## Elle kontrol listesi (gerçek telefon)

1. **Yeni SMS** sekmesine örnek SMS'i yapıştırın: hizmet no, plaka, adresler dolmalı; altında **tek satırlık** küçük
bir durum şeridi görünmeli (büyük yeşil blok olmamalı). KM birkaç saniyede dolabilir ("otomatik hesaplandı").
2. KM'yi elle yazıp adresi değiştirin: KM **değişmemeli**.
3. Gönderilmiş bir kartı en dar ekranda açın: plaka, durum ve kilit rozetleri kartın içinde kalmalı.
4. Ayarlar'da şirket ekleyip "Varsayılan şirket" yapın; şirket kodsuz SMS'te kod otomatik yazılmalı.
5. Bir kaydı gönderin: mail konusunda/gövdesinde hizmet no görünmeli, Excel'e yeni satır eklenmeli,
ikinci gönderim engellenmeli.

## Bilinen sınırlar

* **Gerçek harita servisleri:** Otomatik KM, ortak Nominatim/OSRM sunucularını kullanır; bunlar düşük hacim
içindir (günde onlarca kayıt makul) ve adresler üçüncü taraf servislere gider. Bu geliştirme ortamından
OpenStreetMap'e erişilemediği için canlı servis **denenmedi**; davranış sahte HTTP yanıtlarıyla ve gerçek ağ
hatasıyla test edildi. İlk gerçek hesabı kendi ağınızda doğrulayın. Kurumsal kullanımda kendi
Nominatim/OSRM sunucunuzu `NOMINATIM\_URL` / `OSRM\_URL` ile bağlayın.
* **KM'nin anlamı:** Hesaplanan değer yalnızca **alış → varış sürüş mesafesidir**. Garajdan alış noktasına giden
boş yolu ve dönüşü içermez; gerçek kilometreden kısa olabilir. Gerekirse değeri elle değiştirin.
* **Adres bulma:** SMS adresleri kısaltmalı veya OSM'de eksik olabilir; bulunamazsa KM boş kalır (tahmin yürütülmez).
* **SMS biçimi:** Ayrıştırıcı etiket tabanlıdır (`Hizmet No:`, `Plaka:`, `Alındığı Yer:`...). Farklı bir sigorta
biçimi için `sms\_parser.py` içindeki `\_LABELS` listesini genişletin. Claude desteği opsiyoneldir ve çıktısı
doğrulanır, ancak gerçek SMS'lerle ayrıca ayarlanmalıdır.
* **Platform doğrulaması:** Testler Linux üzerinde Python 3.12 ve Node 22 ile çalıştırıldı. Windows PowerShell ve
Python 3.13 ortamında bu repo burada çalıştırılmadı; bağımlılık alt sınırları Python 3.13 için hazır paketlere
göre seçildi ve CI iş akışı (`windows-latest`, Python 3.13) bunu doğrulamak üzere hazırdır.
* **Arayüz:** Taşma korumaları sınıf düzeyinde test edilir; gerçek telefon tarayıcısında görsel doğrulama
yapılmadı. Yukarıdaki elle kontrol listesini uygulayın.
* **Mail:** Gönderim yerel sahte SMTP sunucusuyla denendi; gerçek bir sağlayıcıyla denenmedi. Birçok sağlayıcı
uygulama şifresi ister.
* **Kullanıcı modeli:** Tek operatör, SQLite ve paylaşılan erişim anahtarı; hesap/rol yoktur. İnternete açarken HTTPS
ve `APP\_ACCESS\_KEY` kullanın. Excel dosyası Excel'de açıkken Windows yazmaya izin vermez; uygulama bunu uyarır ve
mail gittikten sonra "Excel'i tekrar dene" sunar.

## Lisans

[MIT](LICENSE)

