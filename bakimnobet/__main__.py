"""Başlatma:  python -m bakimnobet [--db dosya.db] [--ornek-veri]"""
import argparse
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtGui import QIcon

from .arayuz import AnaPencere, uygulama_olustur
from .db import Veritabani


def varsayilan_yol():
    k = Path(os.environ.get("BAKIMNOBET_VERI") or Path.home() / "BakimNobet"); k.mkdir(parents=True, exist_ok=True)
    return str(k / "bakim.db")


def ornek_veri(db):
    if db.varliklar():
        return
    b = date.today()
    cnc = db.varlik_kaydet("CNC-01", "CNC torna tezgâhı", "Hol 1", 3, 4200)
    kmp = db.varlik_kaydet("KMP-02", "Vidalı kompresör", "Kompresör odası", 3, 8800)
    pres = db.varlik_kaydet("PRS-03", "Hidrolik pres", "Hol 2", 2, 1500)
    db.plan_kaydet(cnc, "Kızak yağlama", "hafta", 2, b - timedelta(days=20), sorumlu="Ali", sure_dk=30)
    db.plan_kaydet(cnc, "Soğutma sıvısı değişimi", "ay", 3, b - timedelta(days=80), sorumlu="Ali", sure_dk=90)
    db.plan_kaydet(kmp, "Yağ ve filtre değişimi", "çalışma saati", 2000, b - timedelta(days=200), son_saat=7000, sorumlu="Veli", sure_dk=120)
    db.plan_kaydet(pres, "Hidrolik yağ seviye kontrolü", "gün", 14, b - timedelta(days=10), sorumlu="Ayşe", sure_dk=20)
    w = db.is_emri_ac(cnc, "Arıza", "İş mili rulman sesi", "Yüksek devirde gürültü", "Yüksek", b + timedelta(days=2), acilis=b - timedelta(days=3),
                      ariza_baslangic=(datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M"))
    pid = db.plan_kaydet(pres, "Contaları kontrol", "ay", 1, b - timedelta(days=40), sorumlu="Ayşe")
    w2 = db.plandan_is_emri(pid); db.durum_degistir(w2, "Devam ediyor")
    for g, saat, mal in ((25, 3, 400), (12, 5, 950)):
        x = db.is_emri_ac(kmp, "Arıza", "Basınç düşüşü", acilis=b - timedelta(days=g), ariza_baslangic=(datetime.now() - timedelta(days=g)).strftime("%Y-%m-%d 08:00"))
        db.tamamla(x, b - timedelta(days=g), saat * 60, mal, "Veli", ariza_bitis=(datetime.now() - timedelta(days=g)).strftime(f"%Y-%m-%d {8 + saat:02d}:00"))


def main(argv=None):
    p = argparse.ArgumentParser(prog="bakimnobet"); p.add_argument("--db"); p.add_argument("--ornek-veri", action="store_true")
    a = p.parse_args(argv)
    app = uygulama_olustur()
    ikon = Path(__file__).resolve().parent.parent / "assets" / "icon.png"
    if ikon.exists():
        app.setWindowIcon(QIcon(str(ikon)))
    db = Veritabani(a.db or varsayilan_yol())
    if a.ornek_veri:
        ornek_veri(db)
    w = AnaPencere(db); w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
