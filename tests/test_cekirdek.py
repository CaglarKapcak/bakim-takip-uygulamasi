import os, sys
from datetime import date, datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from bakimnobet import mantik as M
from bakimnobet.db import BakimHatasi, Veritabani

BUGUN = date(2026, 12, 26)


def test_ay_ekle():
    assert M.ay_ekle(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert M.ay_ekle(date(2028, 1, 31), 1) == date(2028, 2, 29)          # artık yıl
    assert M.ay_ekle(date(2026, 11, 15), 3) == date(2027, 2, 15)
    assert M.ay_ekle(date(2026, 12, 31), 12) == date(2027, 12, 31)

def test_vade_tarihi():
    s = date(2026, 12, 1)
    assert M.vade_tarihi(s, "gün", 10) == date(2026, 12, 11)
    assert M.vade_tarihi(s, "hafta", 2) == date(2026, 12, 15)
    assert M.vade_tarihi(s, "ay", 6) == date(2027, 6, 1)
    assert M.vade_tarihi(s, "çalışma saati", 500) is None
    for kotu in (("gün", 0), ("yıl", 1)):
        with pytest.raises(ValueError):
            M.vade_tarihi(s, *kotu)

@pytest.mark.parametrize("son,beklenen_durum,kalan", [
    (date(2026, 12, 10), "ZAMANINDA", 14), (date(2026, 12, 2), "YAKLASIYOR", 6), (date(2026, 12, 1), "YAKLASIYOR", 5),
    (date(2026, 11, 20), "GECIKMIS", -6),
])
def test_durum_takvim(son, beklenen_durum, kalan):
    d, k, vade = M.durum_hesapla("gün", 30, son, 0, 0, BUGUN)
    assert d == beklenen_durum and vade == son.fromordinal(son.toordinal() + 30)

def test_durum_gun_siniri():
    assert M.durum_hesapla("gün", 10, date(2026, 12, 16), 0, 0, BUGUN)[:2] == ("YAKLASIYOR", 0)        # vade bugün
    assert M.durum_hesapla("gün", 10, date(2026, 12, 15), 0, 0, BUGUN)[:2] == ("GECIKMIS", -1)
    assert M.durum_hesapla("gün", 17, date(2026, 12, 26), 0, 0, BUGUN)[:2] == ("ZAMANINDA", 17)

def test_durum_saat():
    assert M.durum_hesapla("çalışma saati", 500, None, 1000, 1200, BUGUN) == ("ZAMANINDA", 300, None)
    assert M.durum_hesapla("çalışma saati", 500, None, 1000, 1470, BUGUN)[:2] == ("YAKLASIYOR", 30)
    assert M.durum_hesapla("çalışma saati", 500, None, 1000, 1501, BUGUN)[:2] == ("GECIKMIS", -1)

def test_mtbf_mttr_bilinen_degerler():
    # 30 gün × 8 saat = 240 saat planlı; 3 arıza, toplam onarım 12 saat → MTBF = (240−12)/3 = 76, MTTR = 4
    mtbf, mttr, kul = M.mtbf_mttr(3, 12, 240)
    assert (mtbf, mttr) == (76, 4) and kul == pytest.approx(76 / 80)
    assert M.mtbf_mttr(0, 0, 240) == (None, None, None)

def test_sure_saat():
    assert M.sure_saat(datetime(2026, 12, 1, 8, 0), datetime(2026, 12, 1, 10, 30)) == 2.5
    with pytest.raises(ValueError):
        M.sure_saat(datetime(2026, 12, 2), datetime(2026, 12, 1))


@pytest.fixture
def db():
    d = Veritabani()
    d.v1 = d.varlik_kaydet("CNC-01", "CNC torna", "Hol 1", 3, 1000)
    d.v2 = d.varlik_kaydet("KMP-02", "Kompresör", "Hol 2", 2, 500)
    return d


def test_varlik_dogrulama(db):
    with pytest.raises(BakimHatasi):
        db.varlik_kaydet("CNC-01", "Aynı kod")
    with pytest.raises(BakimHatasi):
        db.varlik_kaydet("", "Adsız")
    with pytest.raises(BakimHatasi):
        db.sayac_guncelle(db.v1, 900)                                      # sayaç geri alınamaz
    db.sayac_guncelle(db.v1, 1100); assert db.varlik_getir(db.v1)["sayac_saat"] == 1100

def test_plan_siralama_ve_durum(db):
    db.plan_kaydet(db.v1, "Yağlama", "hafta", 2, date(2026, 12, 20))             # vade 3 Ocak → 8 gün → zamanında
    db.plan_kaydet(db.v1, "Filtre", "ay", 1, date(2026, 11, 20))                 # vade 20 Aralık → gecikmiş
    db.plan_kaydet(db.v2, "Yağ değişimi", "çalışma saati", 600, date(2026, 6, 1), son_saat=0)   # sayaç 500 → kalan 100 → zamanında
    db.plan_kaydet(db.v2, "Kayış", "gün", 35, date(2026, 11, 28))                # vade 2 Ocak → 7 gün → yaklaşıyor
    p = db.planlar(BUGUN)
    assert [x["ad"] for x in p][:2] == ["Filtre", "Kayış"]
    assert [x["durum"] for x in p] == ["GECIKMIS", "YAKLASIYOR", "ZAMANINDA", "ZAMANINDA"]
    assert db.ozet(BUGUN)["gecikmis"] == 1 and db.ozet(BUGUN)["yaklasan"] == 1

def test_periyodik_is_emri_plani_gunceller(db):
    pid = db.plan_kaydet(db.v1, "Filtre", "ay", 1, date(2026, 11, 20))
    w = db.plandan_is_emri(pid, BUGUN)
    with pytest.raises(BakimHatasi):
        db.plandan_is_emri(pid, BUGUN)                                         # ikinci açık iş emri engellenir
    db.tamamla(w, date(2026, 12, 27), 45, 120.5, "Ali")
    p = db.planlar(date(2026, 12, 27))[0]
    assert p["son_yapilan"] == "2026-12-27" and p["vade"] == date(2027, 1, 27) and p["durum"] == "ZAMANINDA"
    with pytest.raises(BakimHatasi):
        db.tamamla(w)                                                          # iki kez kapatılamaz
    assert db.plandan_is_emri(pid, date(2027, 1, 28))                          # tamamlanınca yenisi açılabilir

def test_saat_bazli_plan_tamamlayinca_sifirlanir(db):
    pid = db.plan_kaydet(db.v2, "Yağ", "çalışma saati", 100, date(2026, 6, 1), son_saat=300)
    assert db.planlar(BUGUN)[0]["durum"] == "GECIKMIS"                         # sayaç 500 > 400
    w = db.plandan_is_emri(pid, BUGUN); db.tamamla(w, BUGUN, sayac_saat=520)
    p = db.planlar(BUGUN)[0]
    assert p["son_saat"] == 520 and p["kalan"] == 100 and p["durum"] == "ZAMANINDA"

def test_tamamla_dogrulama(db):
    w = db.is_emri_ac(db.v1, "Arıza", "Mil rulmanı", acilis=date(2026, 12, 10), ariza_baslangic="2026-12-10 08:00")
    for kotu in (dict(maliyet=-1), dict(tarih=date(2026, 12, 1)), dict(ariza_bitis="2026-12-09 10:00")):
        with pytest.raises(BakimHatasi if "ariza_bitis" not in kotu else ValueError):
            db.tamamla(w, **{"tarih": date(2026, 12, 11), **kotu})
    with pytest.raises(BakimHatasi):
        db.is_emri_ac(db.v1, "Arıza", "  ")
    with pytest.raises(BakimHatasi):
        db.is_emri_ac(db.v1, "Bilinmeyen", "x")

def test_varlik_raporu(db):
    for gun, bas, bit, maliyet in ((5, "2026-12-05 08:00", "2026-12-05 12:00", 100), (12, "2026-12-12 09:00", "2026-12-12 15:00", 250),
                                   (20, "2026-12-20 10:00", "2026-12-20 12:00", 50)):
        w = db.is_emri_ac(db.v1, "Arıza", f"Arıza {gun}", acilis=date(2026, 12, gun), ariza_baslangic=bas)
        db.tamamla(w, date(2026, 12, gun), 60, maliyet, ariza_bitis=bit)
    for termin, tamam in ((date(2026, 12, 8), date(2026, 12, 8)), (date(2026, 12, 15), date(2026, 12, 18))):
        pid = db.plan_kaydet(db.v1, f"P{termin.day}", "gün", 30, date(2026, 11, 1))
        w = db.is_emri_ac(db.v1, "Periyodik", f"P{termin.day}", termin=termin, plan_id=pid, acilis=date(2026, 12, 1)); db.tamamla(w, tamam)
    r = {x["kod"]: x for x in db.varlik_raporu(date(2026, 12, 1), date(2026, 12, 30))}
    c = r["CNC-01"]
    assert c["ariza"] == 3 and c["durus_saat"] == pytest.approx(12)              # 4 + 6 + 2
    assert c["mtbf"] == pytest.approx((30 * 8 - 12) / 3) and c["mttr"] == pytest.approx(4)
    assert c["maliyet"] == pytest.approx(400) and c["uyum"] == 0.5 and c["periyodik"] == 2
    assert r["KMP-02"]["ariza"] == 0 and r["KMP-02"]["mtbf"] is None
    with pytest.raises(BakimHatasi):
        db.varlik_raporu(date(2026, 12, 30), date(2026, 12, 1))

def test_silme_zinciri(db):
    pid = db.plan_kaydet(db.v1, "X", "gün", 5, BUGUN); db.plandan_is_emri(pid, BUGUN)
    db.varlik_sil(db.v1)
    assert db.planlar(BUGUN) == [] and all(w["varlik_id"] != db.v1 for w in db.is_emirleri())
