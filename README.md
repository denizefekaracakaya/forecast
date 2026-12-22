# E-Forecast

[![CI](https://github.com/denizefekaracakaya/forecast/actions/workflows/ci.yml/badge.svg)](https://github.com/denizefekaracakaya/forecast/actions/workflows/ci.yml)

Günlük hisse fiyat takip ve tahmin platformu. Streamlit arayüzü geçmiş fiyatları, olası fiyat
aralığını, Prophet modeliyle karşılaştırmayı, temel verileri ve duygu analizli haberleri bir arada sunar; FastAPI gateway
fiyat/haber API'si, kullanıcı hesapları ve kişiselleştirilmiş haber akışı sağlar.

> **Uyarı:** Yatırım tavsiyesi değildir; yalnızca eğitim amaçlıdır.

## Desteklenen semboller

- **BIST (Türkiye):** 99 hisse (`THYAO.IS`, `ASELS.IS`, `GARAN.IS`, …)
- **ABD (US):** 105 hisse/ETF (`SPY`, `QQQ`, `AAPL`, `MSFT`, `NVDA`, …)

Tam liste `forecast/config.py` içinde ya da çalışan gateway'de `GET /api/v1/markets` ile görülebilir.

## Kurulum

**Python 3.11 veya 3.12** gerekir; `spacy==3.8.4` 3.13'ü desteklemez. Sisteminizde (ör. Anaconda) `python` 3.13 ise
ortamı uygun sürümle oluşturun: Windows'ta `py -3.12 -m venv .venv`.

```bash
python -m venv .venv
# Windows (PowerShell/CMD); Git Bash: source .venv/Scripts/activate
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements-dev.txt   # yalnızca çalıştırmak için: requirements.txt
cp .env.example .env                  # değerleri düzenleyin
```

Yerel geliştirmede Docker olmadan çalışmak için `.env` içinde SQLite kullanın:

```
DATABASE_URL=sqlite+aiosqlite:///./forecast.db
JWT_SECRET_KEY=<python -c "import secrets; print(secrets.token_urlsafe(48))" çıktısı>
```

## Çalıştırma

| Yöntem | Komut | Adresler |
| --- | --- | --- |
| Hepsi (yerel) | `python run_local.py` | UI `:8501`, API `:8000`, API dokümanı `:8000/docs` |
| Yalnızca UI | `streamlit run app.py` | `http://localhost:8501` |
| Yalnızca API | `python scripts/run_gateway.py` | `http://localhost:8000/docs` |
| Docker | `docker compose up --build` | PostgreSQL + UI + API + ingestion worker |

Gateway çalışmıyorsa UI tahmin ve haber özelliklerini yine sunar; giriş, izleme listesi ve
kişiselleştirilmiş haberler devre dışı kalır.

## Arayüz

- Açılışta doğrudan hisse sayfası gelir; giriş yalnızca izleme listesi ve kişisel haberler için gerekir.
- Hisse, tema ve dil adres çubuğunda tutulur: `/?symbol=AAPL&theme=dark&lang=en`.
- Günlük geçmiş `CACHE_TTL_SECONDS`, güncel fiyatlar 5 dakika önbelleklenir. Bir piyasanın bütün güncel
  fiyatları Yahoo'dan tek istekle alınır; alınamazsa sayfa son günlük kapanışla çalışır.
- Tahmin kartı seçilen vade için olası fiyat aralığını gösterir, yön tahmini yapmaz (bkz. [Tahmin yöntemi](#tahmin-yöntemi)).
- Prophet'in tahmini ve hatası **Model** bölümündedir; "fiyat değişmez" varsayımıyla arasındaki fark %10'dan azsa
  ikisi aynı düzeyde sayılır.

## API (özet)

| Uç nokta | Açıklama |
| --- | --- |
| `GET /health` | Sağlık kontrolü + sürüm |
| `GET /api/v1/markets` | Piyasa → sembol listesi |
| `GET /api/v1/prices/{ticker}?start=YYYY-MM-DD&end=YYYY-MM-DD` | Normalize OHLCV (varsayılan pencere `CACHE_TTL_SECONDS` boyunca önbelleklenir) |
| `GET /api/v1/news[/{ticker}]` | Piyasa / sembol haberleri |
| `POST /api/v1/auth/{register,login,verify-email,forgot-password,reset-password,…}` | Hesap işlemleri |
| `GET/PUT /api/v1/users/{id}/preferences`, `…/watchlist`, `…/feedback`, `…/news` | Kişiselleştirme (JWT gerekir) |

Tüm istek gövdeleri doğrulanır; hatalı alanlar `422` döner.

## Güvenlik notları

- `JWT_SECRET_KEY` boş ya da bilinen bir yer tutucuysa gateway rastgele, işlem başına bir anahtar
  kullanır ve uyarı loglar (yeniden başlatmada oturumlar düşer). Üretimde mutlaka ayarlayın.
- Şifreler bcrypt ile, e-posta doğrulama / şifre sıfırlama token'ları SHA-256 özetiyle saklanır.
- Başarısız girişler kimlik başına sınırlanır (`LOGIN_MAX_ATTEMPTS` deneme /
  `LOGIN_LOCKOUT_SECONDS` saniye, ardından `429`).
- Yeni şifreler en az `PASSWORD_MIN_LENGTH` (varsayılan 8) karakter olmalıdır.
- CORS kaynakları `CORS_ORIGINS` ile kısıtlanabilir.

## Test ve lint

```bash
pytest -q          # ~200 test; ağ erişimi gerektirmez
ruff check .
```

GitHub Actions her push/PR'da lint, testler ve Docker imaj derlemesini çalıştırır
(`.github/workflows/ci.yml`).

## Tahmin yöntemi

Sayfadaki tahmin son kapanışı merkez alır ve son 60 günün oynaklığından %80'lik bir aralık hesaplar
(`forecast/forecasting/baseline.py`). Yön tahmini yoktur, çünkü denenen modeller "fiyat değişmez" varsayımını
tutarlı biçimde geçemedi.

Aralık 2026'da 10 BIST ve 10 ABD hissesinde ölçülen değerler. Oran, modelin ortalama hatasının "fiyat değişmez"
hatasına bölümüdür; 1'in altı daha iyidir. Her hisse için son 10 dönemin (her biri 20 iş günü) medyanı:

| Aday | 1 gün | 5 gün | 10 gün | 20 gün |
| --- | --- | --- | --- | --- |
| Prophet, 2 yıl veri | 1,13 | 1,07 | 1,03 | 1,04 |
| Prophet, 5 yıl veri (yıllık mevsimsellik açık) | 1,16 | 1,06 | 1,07 | 1,02 |
| Prophet, son fiyata göre getiri, 2 yıl | 0,99 | 0,99 | 1,01 | 1,04 |
| Prophet, son fiyata göre getiri, 5 yıl | 1,00 | 1,00 | 1,00 | 1,02 |

Prophet ile son fiyatın ağırlıklı ortalaması ve modeli hisse hisse geçmiş başarısına göre seçmek de belirgin bir
kazanç sağlamadı.

### Karşılaştırmayı çalıştırma

```bash
python scripts/compare_models.py                       # 20 hisse, 1/5/10/20 gün; yaklaşık bir dakika
python scripts/compare_models.py THYAO.IS --horizons 5
```

Gösterilen aralık gerçek fiyatı ortalama %70'ten az ya da %90'dan çok içeriyorsa script exit code 1 döner.
Haftalık iş akışı (`.github/workflows/backtest.yml`) bunu çalıştırır ve sonucu artefakt olarak yükler.

### Prophet modeli ve tuning

- **Regresörler:** hacim, hacim değişimi, 7 günlük hareketli ortalama, RSI, 5 günlük momentum, SMA20/SMA50 kesişimi
- **Yıllık mevsimsellik:** yalnızca iki tam yıllık veri varsa açılır. Kısa geçmişte modeli bozuyordu: SPCX'te 20
  günlük ortalama hata %140'tan %7'ye indi
- **Değerlendirme:** kayan başlangıçlı backtest. Regresörler son bilinen değerde sabitlenir, gelecek
  verisi kullanılmaz. Geçmiş kısaysa sığan en uzun vade ölçülür
- **Varsayılan hiperparametreler:** `changepoint_prior_scale=0.05`, `seasonality_prior_scale=10.0`, `seasonality_mode=multiplicative`

```bash
python scripts/run_backtest.py SPCX --trials 30 --threshold 15
```

Optuna (TPE) ile `--trials` deneme yapılır (varsayılan `OPTUNA_N_TRIALS`), her deneme
`data/experiments.csv` dosyasına yazılır. Parametreler eski test dönemlerinde seçilir; raporlanan
MAPE, aramanın hiç görmediği en yeni dönemlerden gelir (CSV'de `holdout` satırı). MAPE eşiği aşılırsa script
exit code 1 döner.

## Proje yapısı

```
app.py                      # Streamlit hisse sayfası (akış)
run_local.py                # UI + gateway'i birlikte başlatır
forecast/
├── config.py               # Ayarlar (.env), sembol listeleri
├── i18n.py                 # TR/EN çeviriler
├── ui/                     # Arayüz: tema, grafik, üst çubuk/kenar listesi, bölümler, giriş pencereleri
├── data/                   # Fiyat sağlayıcıları, normalizasyon, önbellek, haber + NLP, ORM, e-posta
├── forecasting/            # Gösterilen aralık, Prophet modeli, backtest, Optuna tuning
├── gateway/                # FastAPI uygulaması, şemalar, güvenlik, auth/kişiselleştirme rotaları
├── ingestion/              # Periyodik veri çekme işçisi
├── personalization/        # Haber sıralama
└── templates/email/        # E-posta şablonları
scripts/                    # compare_models.py, run_backtest.py, run_gateway.py, run_ingestion.py
tests/                      # pytest paketi
```

## Streamlit Community Cloud ile deploy

1. Bu repoyu GitHub'a push edin.
2. [share.streamlit.io](https://share.streamlit.io) üzerinden **New app** oluşturun.
3. Repository, branch ve main file path olarak `app.py` seçin.
4. **Deploy** — yalnızca tahmin/haber özellikleri için ekstra secret gerekmez.

## Notlar

- Yahoo Finance sık istekte geçici rate limit uygular. Uygulama ve gateway bir kez daha dener, olmazsa
  `data/prices/` altındaki son başarılı veriyi uyarıyla gösterir (en fazla `PRICE_STORE_MAX_AGE_DAYS` gün,
  varsayılan 7). Kayıt yoksa gateway `503` döner. Backtest eski veri kullanmaz, limitin kalkmasını bekler.
- Diğer indirme hatalarında `YAHOO_MAX_RETRIES` deneme yapılır.
- Ingestion işçisinin önbelleği şimdilik işlem içidir (gateway ile paylaşılmaz); paylaşımlı bir
  arka uç (ör. Redis) yol haritasındadır.
