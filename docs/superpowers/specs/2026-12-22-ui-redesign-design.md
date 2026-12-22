# Arayüz yenileme: tasarım

**Durum:** onaylandı (2026-12-22)

## Amaç

Google Finance, TradingView ve Investing.com'daki yerleşik kalıpları kullanan, profesyonel ama
yeni başlayanın da anlayacağı bir hisse sayfası. İlk ekranda fiyat, grafik ve tahmin görünmeli.

## Kararlar

- Açılışta doğrudan hisse sayfası gelir. Giriş, pencere olarak açılır; yalnızca izleme listesi ve
  kişisel haberler için gerekir.
- Üst çubuk: arama, dil, tema, hesap. Sol: izleme listesi ve piyasa listesi (fiyat değişimleriyle).
- Başlık: şirket adı, büyük fiyat, renkli değişim, zaman, 52 haftalık aralık çubuğu.
- Grafik: alan/mum, hacim, 1A 3A 6A YB 1Y 2Y, vade 1/5/10/20 iş günü. "Tahmin Oluştur" düğmesi yok.
- Tahmin kartı, modelin naif tahmini geçip geçmediğini açıkça yazar.
- Bölümler: Genel Bakış, Teknik, Haberler, Model.
- Çalışan açık/koyu tema, mobil uyum, bütün metinler TR ve EN.
- Sembol, tema ve dil URL'de tutulur; sayfa yenilenince korunur ve bağlantı paylaşılabilir.

## Kapsam dışı

Gün içi (1G) grafik (veri günlük), model değişikliği, gateway API değişikliği.

## Yaklaşımlar

1. **Streamlit içinde yeniden yazım (seçilen):** giriş, tahmin ve yayınlama düzeni korunur.
2. **React/Next.js:** daha fazla görsel özgürlük, ama ikinci bir uygulama ve yayınlama düzeni.
3. **Yalnızca CSS:** yerleşim sorunlarını çözmez.
