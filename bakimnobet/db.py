"""SQLite veri katmanı."""
import sqlite3
import threading
from datetime import date, datetime

from . import mantik

TURLER = ["Periyodik", "Arıza", "İyileştirme"]
DURUMLAR = ["Açık", "Devam ediyor", "Tamamlandı"]
ONCELIK = ["Düşük", "Orta", "Yüksek", "Acil"]

SEMA = """
CREATE TABLE IF NOT EXISTS varlik (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kod TEXT NOT NULL UNIQUE, ad TEXT NOT NULL, konum TEXT DEFAULT '',
    kritiklik INTEGER NOT NULL DEFAULT 2 CHECK (kritiklik BETWEEN 1 AND 3), sayac_saat REAL NOT NULL DEFAULT 0, notlar TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS plan (
    id INTEGER PRIMARY KEY AUTOINCREMENT, varlik_id INTEGER NOT NULL REFERENCES varlik(id) ON DELETE CASCADE,
    ad TEXT NOT NULL, birim TEXT NOT NULL, deger INTEGER NOT NULL CHECK (deger > 0), son_yapilan TEXT NOT NULL,
    son_saat REAL NOT NULL DEFAULT 0, sorumlu TEXT DEFAULT '', sure_dk INTEGER DEFAULT 0, aktif INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS is_emri (
    id INTEGER PRIMARY KEY AUTOINCREMENT, varlik_id INTEGER NOT NULL REFERENCES varlik(id) ON DELETE CASCADE,
    plan_id INTEGER REFERENCES plan(id) ON DELETE SET NULL, tur TEXT NOT NULL, baslik TEXT NOT NULL, aciklama TEXT DEFAULT '',
    oncelik TEXT NOT NULL DEFAULT 'Orta', durum TEXT NOT NULL DEFAULT 'Açık', acilis TEXT NOT NULL, termin TEXT,
    tamamlanma TEXT, teknisyen TEXT DEFAULT '', maliyet REAL NOT NULL DEFAULT 0, is_suresi_dk INTEGER NOT NULL DEFAULT 0,
    ariza_baslangic TEXT, ariza_bitis TEXT);
"""


class BakimHatasi(ValueError):
    pass


def d_yaz(d):
    return d.isoformat() if isinstance(d, (date, datetime)) else d


def d_oku(s):
    return datetime.strptime(s[:10], "%Y-%m-%d").date()


def dt_oku(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


class Veritabani:
    def __init__(self, yol=":memory:"):
        self.b = sqlite3.connect(yol, check_same_thread=False); self.b.row_factory = sqlite3.Row
        self.b.execute("PRAGMA foreign_keys = ON"); self.b.executescript(SEMA); self.kilit = threading.RLock()

    def _y(self, sql, a=()):
        with self.kilit:
            c = self.b.execute(sql, a); self.b.commit(); return c

    def _s(self, sql, a=()):
        with self.kilit:
            return self.b.execute(sql, a).fetchall()

    # ---------------------------------------------------------------- varlık
    def varlik_kaydet(self, kod, ad, konum="", kritiklik=2, sayac_saat=0, notlar="", id=None):
        if not kod.strip() or not ad.strip():
            raise BakimHatasi("Varlık kodu ve adı boş olamaz.")
        if sayac_saat < 0:
            raise BakimHatasi("Sayaç saati negatif olamaz.")
        try:
            if id is None:
                return self._y("INSERT INTO varlik(kod,ad,konum,kritiklik,sayac_saat,notlar) VALUES(?,?,?,?,?,?)",
                               (kod.strip(), ad.strip(), konum, kritiklik, sayac_saat, notlar)).lastrowid
            self._y("UPDATE varlik SET kod=?,ad=?,konum=?,kritiklik=?,sayac_saat=?,notlar=? WHERE id=?",
                    (kod.strip(), ad.strip(), konum, kritiklik, sayac_saat, notlar, id)); return id
        except sqlite3.IntegrityError:
            raise BakimHatasi(f"'{kod}' kodlu varlık zaten var.")

    def varlik_sil(self, id):
        self._y("DELETE FROM varlik WHERE id=?", (id,))

    def varlik_getir(self, id):
        r = self._s("SELECT * FROM varlik WHERE id=?", (id,)); return r[0] if r else None

    def varliklar(self):
        return self._s("SELECT * FROM varlik ORDER BY kod")

    def sayac_guncelle(self, varlik_id, saat):
        mevcut = self.varlik_getir(varlik_id)["sayac_saat"]
        if saat < mevcut:
            raise BakimHatasi(f"Sayaç geriye alınamaz (mevcut {mevcut:g} saat).")
        self._y("UPDATE varlik SET sayac_saat=? WHERE id=?", (saat, varlik_id))

    # ------------------------------------------------------------------ plan
    def plan_kaydet(self, varlik_id, ad, birim, deger, son_yapilan, son_saat=0, sorumlu="", sure_dk=0, id=None, aktif=1):
        if not ad.strip():
            raise BakimHatasi("Plan adı boş olamaz.")
        if birim not in mantik.BIRIMLER:
            raise BakimHatasi("Geçersiz periyot birimi.")
        if deger <= 0:
            raise BakimHatasi("Periyot 0'dan büyük olmalı.")
        if id is None:
            return self._y("INSERT INTO plan(varlik_id,ad,birim,deger,son_yapilan,son_saat,sorumlu,sure_dk,aktif) VALUES(?,?,?,?,?,?,?,?,?)",
                           (varlik_id, ad.strip(), birim, deger, d_yaz(son_yapilan), son_saat, sorumlu, sure_dk, aktif)).lastrowid
        self._y("UPDATE plan SET varlik_id=?,ad=?,birim=?,deger=?,son_yapilan=?,son_saat=?,sorumlu=?,sure_dk=?,aktif=? WHERE id=?",
                (varlik_id, ad.strip(), birim, deger, d_yaz(son_yapilan), son_saat, sorumlu, sure_dk, aktif, id)); return id

    def plan_sil(self, id):
        self._y("DELETE FROM plan WHERE id=?", (id,))

    def planlar(self, bugun=None):
        """Durum bilgisiyle birlikte; en acil olan önce."""
        bugun = bugun or date.today()
        out = []
        for p in self._s("SELECT p.*, v.kod AS v_kod, v.ad AS v_ad, v.sayac_saat, v.kritiklik FROM plan p JOIN varlik v ON v.id=p.varlik_id WHERE p.aktif=1"):
            d, kalan, vade = mantik.durum_hesapla(p["birim"], p["deger"], d_oku(p["son_yapilan"]), p["son_saat"], p["sayac_saat"], bugun)
            out.append(dict(p, durum=d, kalan=kalan, vade=vade))
        sira = {"GECIKMIS": 0, "YAKLASIYOR": 1, "ZAMANINDA": 2}
        out.sort(key=lambda x: (sira[x["durum"]], x["kalan"], -x["kritiklik"]))
        return out

    # -------------------------------------------------------------- iş emri
    def is_emri_ac(self, varlik_id, tur, baslik, aciklama="", oncelik="Orta", termin=None, plan_id=None, acilis=None, teknisyen="",
                   ariza_baslangic=None):
        if tur not in TURLER or oncelik not in ONCELIK:
            raise BakimHatasi("Geçersiz tür ya da öncelik.")
        if not baslik.strip():
            raise BakimHatasi("İş emri başlığı boş olamaz.")
        return self._y("""INSERT INTO is_emri(varlik_id,plan_id,tur,baslik,aciklama,oncelik,acilis,termin,teknisyen,ariza_baslangic)
                          VALUES(?,?,?,?,?,?,?,?,?,?)""",
                       (varlik_id, plan_id, tur, baslik.strip(), aciklama, oncelik, d_yaz(acilis or date.today()), d_yaz(termin), teknisyen, ariza_baslangic)).lastrowid

    def plandan_is_emri(self, plan_id, bugun=None):
        p = self._s("SELECT * FROM plan WHERE id=?", (plan_id,))[0]
        acik = self._s("SELECT id FROM is_emri WHERE plan_id=? AND durum!='Tamamlandı'", (plan_id,))
        if acik:
            raise BakimHatasi("Bu plan için zaten açık bir iş emri var.")
        bugun = bugun or date.today()
        return self.is_emri_ac(p["varlik_id"], "Periyodik", p["ad"], "", "Orta", termin=bugun, plan_id=plan_id, acilis=bugun, teknisyen=p["sorumlu"])

    def durum_degistir(self, id, durum):
        if durum not in DURUMLAR[:2]:
            raise BakimHatasi("Tamamlamak için 'tamamla' kullanılmalı.")
        self._y("UPDATE is_emri SET durum=? WHERE id=?", (durum, id))

    def tamamla(self, id, tarih=None, is_suresi_dk=0, maliyet=0, teknisyen=None, ariza_bitis=None, sayac_saat=None):
        """İş emrini kapatır. Periyodik planlıysa planın 'son yapılan' tarihi (ve saati) güncellenir."""
        tarih = tarih or date.today()
        with self.kilit:
            r = self._s("SELECT * FROM is_emri WHERE id=?", (id,))
            if not r:
                raise BakimHatasi("İş emri bulunamadı.")
            w = r[0]
            if w["durum"] == "Tamamlandı":
                raise BakimHatasi("İş emri zaten tamamlanmış.")
            if maliyet < 0 or is_suresi_dk < 0:
                raise BakimHatasi("Süre ve maliyet negatif olamaz.")
            if d_yaz(tarih) < w["acilis"]:
                raise BakimHatasi("Tamamlanma tarihi açılış tarihinden önce olamaz.")
            if w["tur"] == "Arıza":
                bit = ariza_bitis or w["ariza_bitis"]
                if w["ariza_baslangic"] and bit:
                    mantik.sure_saat(dt_oku(w["ariza_baslangic"]), dt_oku(bit))           # doğrulama (bitiş ≥ başlangıç)
                ariza_bitis = bit
            self._y("""UPDATE is_emri SET durum='Tamamlandı', tamamlanma=?, is_suresi_dk=?, maliyet=?, teknisyen=COALESCE(?,teknisyen), ariza_bitis=? WHERE id=?""",
                    (d_yaz(tarih), is_suresi_dk, maliyet, teknisyen, ariza_bitis, id))
            if sayac_saat is not None:
                self.sayac_guncelle(w["varlik_id"], max(sayac_saat, self.varlik_getir(w["varlik_id"])["sayac_saat"]))
            if w["plan_id"]:
                saat = self.varlik_getir(w["varlik_id"])["sayac_saat"]
                self._y("UPDATE plan SET son_yapilan=?, son_saat=? WHERE id=?", (d_yaz(tarih), saat, w["plan_id"]))

    def is_emirleri(self, durum=None, varlik_id=None, tur=None, limit=2000):
        s = "SELECT w.*, v.kod AS v_kod, v.ad AS v_ad FROM is_emri w JOIN varlik v ON v.id=w.varlik_id WHERE 1=1"; a = []
        for kol, deg in (("w.durum", durum), ("w.varlik_id", varlik_id), ("w.tur", tur)):
            if deg:
                s += f" AND {kol}=?"; a.append(deg)
        return self._s(s + " ORDER BY CASE w.durum WHEN 'Tamamlandı' THEN 1 ELSE 0 END, w.termin, w.id DESC LIMIT ?", a + [limit])

    # ----------------------------------------------------------------- rapor
    def varlik_raporu(self, baslangic: date, bitis: date, gunluk_saat=8.0):
        """Varlık bazlı: arıza adedi, duruş saati, MTBF, MTTR, kullanılabilirlik, maliyet, bakım sayısı, plan uyumu."""
        if bitis < baslangic:
            raise BakimHatasi("Bitiş tarihi başlangıçtan önce olamaz.")
        gun = (bitis - baslangic).days + 1
        planli = gun * gunluk_saat
        out = []
        for v in self.varliklar():
            wl = self._s("SELECT * FROM is_emri WHERE varlik_id=? AND durum='Tamamlandı' AND tamamlanma BETWEEN ? AND ?",
                         (v["id"], d_yaz(baslangic), d_yaz(bitis)))
            arizalar = [w for w in wl if w["tur"] == "Arıza"]
            dur = 0.0
            for w in arizalar:
                if w["ariza_baslangic"] and w["ariza_bitis"]:
                    dur += mantik.sure_saat(dt_oku(w["ariza_baslangic"]), dt_oku(w["ariza_bitis"]))
                else:
                    dur += w["is_suresi_dk"] / 60
            mtbf, mttr, kul = mantik.mtbf_mttr(len(arizalar), dur, planli)
            per = [w for w in wl if w["tur"] == "Periyodik" and w["termin"]]
            zamaninda = sum(1 for w in per if w["tamamlanma"] <= w["termin"])
            out.append(dict(varlik_id=v["id"], kod=v["kod"], ad=v["ad"], ariza=len(arizalar), durus_saat=dur, mtbf=mtbf, mttr=mttr,
                            kullanilabilirlik=kul, maliyet=sum(w["maliyet"] for w in wl), is_emri=len(wl),
                            periyodik=len(per), uyum=(zamaninda / len(per) if per else None)))
        return out

    def ozet(self, bugun=None):
        bugun = bugun or date.today()
        pl = self.planlar(bugun)
        acik = self._s("SELECT COUNT(*) c FROM is_emri WHERE durum!='Tamamlandı'")[0]["c"]
        acil = self._s("SELECT COUNT(*) c FROM is_emri WHERE durum!='Tamamlandı' AND oncelik IN ('Yüksek','Acil')")[0]["c"]
        return dict(gecikmis=sum(1 for p in pl if p["durum"] == "GECIKMIS"), yaklasan=sum(1 for p in pl if p["durum"] == "YAKLASIYOR"),
                    acik_is_emri=acik, acil_is_emri=acil, varlik=len(self.varliklar()))
