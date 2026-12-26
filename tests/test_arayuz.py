import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QFileDialog, QMessageBox
from bakimnobet.__main__ import ornek_veri
from bakimnobet.arayuz import AnaPencere, uygulama_olustur
from bakimnobet.db import Veritabani


@pytest.fixture
def pencere():
    app = uygulama_olustur(); db = Veritabani(); ornek_veri(db); p = AnaPencere(db); p.show()
    yield p
    p.close(); app.processEvents()


def test_pano_ve_tablolar(pencere):
    assert pencere.varlik.tablo.rowCount() == 3 and pencere.plan.tablo.rowCount() == 5
    assert int(pencere.pano.k_acik.l_sayi.text()) == 2 and int(pencere.pano.k_gec.l_sayi.text()) >= 1
    assert pencere.pano.t_plan.rowCount() >= 1
    assert pencere.plan.tablo.item(0, 0).text() == "Gecikmiş"                    # en acil üstte


def test_is_emri_akisi(pencere, monkeypatch):
    plan = pencere.plan
    uyari = []; monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: uyari.append(a[2]))
    for i in range(plan.tablo.rowCount()):                                      # hangi plan olursa olsun ikinci çağrı uyarı verir
        plan.tablo.selectRow(i); plan.is_emri(); plan.is_emri()
    assert uyari and all("açık" in u for u in uyari)
    ie = pencere.is_emri; ie.c_durum.setCurrentText("Açık")
    assert ie.tablo.rowCount() >= 1
    # raporda kompresör arızaları görünür
    r = pencere.rapor; r.d1.setDate(r.d1.date().addDays(-30)); r.yenile()
    kmp = [i for i in range(r.tablo.rowCount()) if r.tablo.item(i, 0).text().startswith("KMP")][0]
    assert r.tablo.item(kmp, 1).text() == "2" and r.tablo.item(kmp, 2).text() == "8.0"


def test_rapor_disari(pencere, tmp_path, monkeypatch):
    y = str(tmp_path / "r.csv"); monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (y, ""))
    pencere.rapor.disari(); assert "MTBF" in open(y, encoding="utf-8-sig").read()
