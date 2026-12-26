<p align="center"><img src="assets/logo.png" width="120" alt="BakımNöbet"></p>

# BakımNöbet — Periyodik Bakım ve Arıza Takibi

Atölye ve fabrika ekipmanları için bakım planlama, iş emri ve arıza takip uygulaması. Python + PySide6 + SQLite, ek bağımlılık yok.

![Pano](docs/pano.png)

## Özellikler
- **Pano:** gecikmiş / yaklaşan bakımlar, açık ve acil iş emirleri tek ekranda
- **Varlıklar:** makine kartı (kod, konum, kritiklik, çalışma sayacı)
- **Bakım planları:** gün / hafta / ay ya da **çalışma saati** bazlı periyot; vade ve kalan süre otomatik, duruma göre renkli
  (gecikmiş · 7 gün / 50 saat içinde · zamanında). Ay hesabı ay sonlarını doğru işler (31 Ocak + 1 ay = 28/29 Şubat)
- **İş emirleri:** periyodik (plandan tek tıkla), arıza ve iyileştirme; öncelik, termin, teknisyen, süre, maliyet.
  Periyodik iş emri kapanınca planın "son yapılan" tarihi/saati kendiliğinden güncellenir; aynı plan için ikinci açık iş emri engellenir
- **Arıza kaydı:** duruş başlangıç/bitişi ile onarım süresi
- **Raporlar:** varlık bazında arıza sayısı, duruş, **MTBF**, **MTTR**, kullanılabilirlik, bakım uyumu (termininde tamamlanma oranı), maliyet; CSV çıktısı

## Kurulum
    python -m pip install -r requirements.txt
    python -m bakimnobet --ornek-veri
Veritabanı: `%USERPROFILE%\BakimNobet\bakim.db` (`BAKIMNOBET_VERI` ortam değişkeni ya da `--db` ile değişir).

## Göstergeler
MTBF = (planlı çalışma saati − duruş) / arıza sayısı · MTTR = toplam onarım süresi / arıza sayısı · Kullanılabilirlik = MTBF / (MTBF + MTTR).
Planlı çalışma saati = gün sayısı × günlük çalışma saati (raporda ayarlanır).

## Test
    python -m pip install pytest
    python -m pytest tests -q
Vade ve ay sonu hesabı, durum sınırları, saat tabanlı planlar, plan güncelleme, doğrulamalar ve MTBF/MTTR (3 arıza, 12 saat onarım, 240 saat → MTBF 76, MTTR 4) elle hesaplanmış değerlerle sınanır.
