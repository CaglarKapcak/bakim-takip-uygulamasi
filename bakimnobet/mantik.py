"""Saf hesaplar: vade tarihi, durum sınıflandırma, MTBF/MTTR."""
import calendar
from datetime import date, datetime, timedelta

BIRIMLER = ["gün", "hafta", "ay", "çalışma saati"]
YAKLASAN_GUN = 7
YAKLASAN_SAAT = 50


def ay_ekle(d: date, n: int) -> date:
    """Ay ekler; gün ayın son gününü aşarsa ayın sonuna çeker (31 Ocak + 1 ay = 28/29 Şubat)."""
    ay = d.month - 1 + n
    yil, ay = d.year + ay // 12, ay % 12 + 1
    return date(yil, ay, min(d.day, calendar.monthrange(yil, ay)[1]))


def vade_tarihi(son_yapilan: date, birim: str, deger: int) -> date | None:
    """Takvim tabanlı periyotlarda sonraki bakım tarihi; saat tabanlıda None."""
    if deger <= 0:
        raise ValueError("Periyot 0'dan büyük olmalı.")
    if birim == "gün":
        return son_yapilan + timedelta(days=deger)
    if birim == "hafta":
        return son_yapilan + timedelta(weeks=deger)
    if birim == "ay":
        return ay_ekle(son_yapilan, deger)
    if birim == "çalışma saati":
        return None
    raise ValueError(f"Geçersiz periyot birimi: {birim}")


def durum_hesapla(birim, deger, son_yapilan, son_saat, sayac_saat, bugun):
    """Plan durumu: ('GECIKMIS'|'YAKLASIYOR'|'ZAMANINDA', kalan, vade_tarihi). kalan: gün (takvim) ya da saat."""
    if birim == "çalışma saati":
        kalan = (son_saat + deger) - sayac_saat
        d = "GECIKMIS" if kalan < 0 else ("YAKLASIYOR" if kalan <= YAKLASAN_SAAT else "ZAMANINDA")
        return d, kalan, None
    vade = vade_tarihi(son_yapilan, birim, deger)
    kalan = (vade - bugun).days
    d = "GECIKMIS" if kalan < 0 else ("YAKLASIYOR" if kalan <= YAKLASAN_GUN else "ZAMANINDA")
    return d, kalan, vade


def sure_saat(baslangic: datetime, bitis: datetime) -> float:
    if bitis < baslangic:
        raise ValueError("Bitiş, başlangıçtan önce olamaz.")
    return (bitis - baslangic).total_seconds() / 3600


def mtbf_mttr(ariza_sayisi, toplam_onarim_saat, planli_calisma_saat):
    """MTBF = (planlı çalışma − duruş) / arıza sayısı; MTTR = toplam onarım / arıza sayısı.
    Arıza yoksa (None, None); kullanılabilirlik = MTBF / (MTBF + MTTR) döndürülür."""
    if ariza_sayisi <= 0:
        return None, None, None
    mtbf = max(planli_calisma_saat - toplam_onarim_saat, 0) / ariza_sayisi
    mttr = toplam_onarim_saat / ariza_sayisi
    kul = mtbf / (mtbf + mttr) if (mtbf + mttr) > 0 else None
    return mtbf, mttr, kul
