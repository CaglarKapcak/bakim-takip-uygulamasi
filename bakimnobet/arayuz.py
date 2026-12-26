"""BakımNöbet arayüzü."""
import csv
from datetime import date, datetime

from PySide6.QtCore import QDate, QDateTime, Qt
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDateEdit, QDateTimeEdit, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
                               QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from . import __version__, mantik
from .db import BakimHatasi, DURUMLAR, ONCELIK, TURLER, Veritabani

STIL = """
QWidget { font-size: 13px; }
QPushButton { padding: 6px 14px; }
QPushButton#birincil { background: #c2410c; color: white; border-radius: 4px; }
QPushButton#birincil:hover { background: #dc5a1c; }
QHeaderView::section { background: #7c2d12; color: white; padding: 5px; border: 0; font-weight: 600; }
QGroupBox { font-weight: 600; margin-top: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
QFrame#kart { background: white; border: 1px solid #e5e7eb; border-radius: 8px; }
"""
KIRMIZI, YESIL, SARI, GRI = QColor("#b3261e"), QColor("#1b7f3b"), QColor("#b45309"), QColor("#777777")
DURUM_AD = {"GECIKMIS": ("Gecikmiş", KIRMIZI), "YAKLASIYOR": ("Yaklaşıyor", SARI), "ZAMANINDA": ("Zamanında", YESIL)}
KRITIK_AD = {1: "Düşük", 2: "Orta", 3: "Yüksek"}


def uygulama_olustur():
    app = QApplication.instance()
    if app is None:
        app = QApplication([]); app.setStyle("Fusion"); app.setStyleSheet(STIL)
    return app


def tablo_yap(sutunlar):
    t = QTableWidget(0, len(sutunlar)); t.setHorizontalHeaderLabels(sutunlar)
    t.verticalHeader().setVisible(False); t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True); t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); t.horizontalHeader().setStretchLastSection(True)
    return t


def hucre(m, sag=False, renk=None, kalin=False, veri=None):
    h = QTableWidgetItem("" if m is None else str(m))
    if sag:
        h.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if renk:
        h.setForeground(renk)
    if kalin:
        f = h.font(); f.setBold(True); h.setFont(f)
    if veri is not None:
        h.setData(Qt.UserRole, veri)
    return h


def fmt(s):
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").strftime("%d.%m.%Y")
    except (TypeError, ValueError):
        return s or ""


def tarih_alan(gun=0):
    d = QDateEdit(QDate.currentDate().addDays(gun)); d.setCalendarPopup(True); d.setDisplayFormat("dd.MM.yyyy"); return d


def py(qd):
    return date(qd.year(), qd.month(), qd.day())


def sayi(deger=0.0, ust=1e9, ond=1):
    s = QDoubleSpinBox(); s.setDecimals(ond); s.setRange(0, ust); s.setValue(deger); return s


class Form(QDialog):
    def __init__(self, parent, baslik, alanlar, onay="Kaydet"):
        super().__init__(parent); self.setWindowTitle(baslik)
        f = QFormLayout()
        for e, w in alanlar:
            f.addRow(e, w)
        k = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        k.button(QDialogButtonBox.Ok).setText(onay); k.button(QDialogButtonBox.Cancel).setText("Vazgeç")
        k.accepted.connect(self.accept); k.rejected.connect(self.reject)
        l = QVBoxLayout(self); l.addLayout(f); l.addWidget(k); self.setMinimumWidth(420)


def uyar(parent, e):
    QMessageBox.warning(parent, "Uyarı", str(e))


def varlik_combo(db, bos=False):
    c = QComboBox()
    if bos:
        c.addItem("— tümü —", None)
    for v in db.varliklar():
        c.addItem(f'{v["kod"]} — {v["ad"]}', v["id"])
    return c


class Kart(QFrame):
    def __init__(self, baslik, renk="#334155"):
        super().__init__(); self.setObjectName("kart")
        self.l_sayi = QLabel("0"); self.l_sayi.setStyleSheet(f"font-size:30px; font-weight:700; color:{renk}")
        t = QLabel(baslik); t.setStyleSheet("color:#6b7280")
        l = QVBoxLayout(self); l.addWidget(self.l_sayi); l.addWidget(t)

    def ayarla(self, v):
        self.l_sayi.setText(str(v))


# ===================================================================== Pano
class Pano(QWidget):
    def __init__(self, db):
        super().__init__(); self.db = db
        self.k_gec, self.k_yak = Kart("Gecikmiş bakım", "#b3261e"), Kart("7 gün içinde", "#b45309")
        self.k_acik, self.k_acil = Kart("Açık iş emri"), Kart("Yüksek/acil iş emri", "#b3261e")
        self.k_var = Kart("Varlık")
        h = QHBoxLayout()
        for k in (self.k_gec, self.k_yak, self.k_acik, self.k_acil, self.k_var):
            h.addWidget(k)
        self.t_plan = tablo_yap(["Durum", "Varlık", "Bakım", "Vade / kalan", "Sorumlu"])
        self.t_is = tablo_yap(["Öncelik", "Varlık", "Başlık", "Tür", "Termin", "Durum"])
        g1 = QGroupBox("Dikkat gerektiren bakımlar"); QVBoxLayout(g1).addWidget(self.t_plan)
        g2 = QGroupBox("Açık iş emirleri"); QVBoxLayout(g2).addWidget(self.t_is)
        l = QVBoxLayout(self); l.addLayout(h); l.addWidget(g1, 1); l.addWidget(g2, 1)
        self.yenile()

    def yenile(self):
        o = self.db.ozet()
        for k, a in ((self.k_gec, "gecikmis"), (self.k_yak, "yaklasan"), (self.k_acik, "acik_is_emri"), (self.k_acil, "acil_is_emri"), (self.k_var, "varlik")):
            k.ayarla(o[a])
        pl = [p for p in self.db.planlar() if p["durum"] != "ZAMANINDA"]
        self.t_plan.setRowCount(len(pl))
        for i, p in enumerate(pl):
            ad, renk = DURUM_AD[p["durum"]]
            kalan = (f'{p["kalan"]} gün' if p["vade"] else f'{p["kalan"]:g} saat') if p["kalan"] >= 0 else (f'{-p["kalan"]} gün gecikti' if p["vade"] else f'{-p["kalan"]:g} saat aşıldı')
            vade = f'{p["vade"].strftime("%d.%m.%Y")} · ' if p["vade"] else ""
            for j, x in enumerate((hucre(ad, False, renk, True), hucre(f'{p["v_kod"]} — {p["v_ad"]}'), hucre(p["ad"], kalin=True), hucre(vade + kalan), hucre(p["sorumlu"]))):
                self.t_plan.setItem(i, j, x)
        ws = [w for w in self.db.is_emirleri() if w["durum"] != "Tamamlandı"]
        self.t_is.setRowCount(len(ws))
        for i, w in enumerate(ws):
            renk = KIRMIZI if w["oncelik"] in ("Acil", "Yüksek") else None
            for j, x in enumerate((hucre(w["oncelik"], False, renk, bool(renk)), hucre(w["v_kod"]), hucre(w["baslik"], kalin=True), hucre(w["tur"]),
                                   hucre(fmt(w["termin"])), hucre(w["durum"]))):
                self.t_is.setItem(i, j, x)


# ================================================================== Varlıklar
class VarlikSekmesi(QWidget):
    def __init__(self, db, degisti):
        super().__init__(); self.db, self.degisti = db, degisti
        b1 = QPushButton("Varlık ekle"); b1.setObjectName("birincil"); b1.clicked.connect(self.ekle)
        b2 = QPushButton("Düzenle"); b2.clicked.connect(self.duzenle)
        b3 = QPushButton("Sayaç saatini güncelle"); b3.clicked.connect(self.sayac)
        b4 = QPushButton("Sil"); b4.clicked.connect(self.sil)
        h = QHBoxLayout()
        for b in (b1, b2, b3, b4):
            h.addWidget(b)
        h.addStretch()
        self.tablo = tablo_yap(["Kod", "Ad", "Konum", "Kritiklik", "Sayaç (saat)", "Notlar"])
        self.tablo.doubleClicked.connect(lambda *_: self.duzenle())
        l = QVBoxLayout(self); l.addLayout(h); l.addWidget(self.tablo, 1); self.yenile()

    def secili(self):
        i = self.tablo.currentRow(); it = self.tablo.item(i, 0) if i >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def yenile(self):
        v = self.db.varliklar(); self.tablo.setRowCount(len(v))
        for i, r in enumerate(v):
            for j, x in enumerate((hucre(r["kod"], kalin=True, veri=r["id"]), hucre(r["ad"]), hucre(r["konum"]),
                                   hucre(KRITIK_AD[r["kritiklik"]], False, KIRMIZI if r["kritiklik"] == 3 else None), hucre(f'{r["sayac_saat"]:g}', True), hucre(r["notlar"]))):
                self.tablo.setItem(i, j, x)

    def _form(self, r=None):
        kod, ad, konum, notlar = QLineEdit(r["kod"] if r else ""), QLineEdit(r["ad"] if r else ""), QLineEdit(r["konum"] if r else ""), QLineEdit(r["notlar"] if r else "")
        kr = QComboBox(); kr.addItems(["Düşük", "Orta", "Yüksek"]); kr.setCurrentIndex((r["kritiklik"] if r else 2) - 1)
        sa = sayi(r["sayac_saat"] if r else 0, 1e8)
        d = Form(self, "Varlık düzenle" if r else "Varlık ekle", [("Kod:", kod), ("Ad:", ad), ("Konum:", konum), ("Kritiklik:", kr), ("Sayaç saati:", sa), ("Notlar:", notlar)])
        if d.exec() != QDialog.Accepted:
            return None
        return dict(kod=kod.text(), ad=ad.text(), konum=konum.text(), kritiklik=kr.currentIndex() + 1, sayac_saat=sa.value(), notlar=notlar.text())

    def ekle(self):
        v = self._form()
        if v:
            try:
                self.db.varlik_kaydet(**v)
            except BakimHatasi as e:
                return uyar(self, e)
            self.degisti()

    def duzenle(self):
        i = self.secili()
        if i is None:
            return
        v = self._form(self.db.varlik_getir(i))
        if v:
            try:
                self.db.varlik_kaydet(id=i, **v)
            except BakimHatasi as e:
                return uyar(self, e)
            self.degisti()

    def sayac(self):
        i = self.secili()
        if i is None:
            return
        r = self.db.varlik_getir(i); s = sayi(r["sayac_saat"], 1e8)
        if Form(self, f"Sayaç — {r['kod']}", [("Güncel çalışma saati:", s)], "Güncelle").exec() == QDialog.Accepted:
            try:
                self.db.sayac_guncelle(i, s.value())
            except BakimHatasi as e:
                return uyar(self, e)
            self.degisti()

    def sil(self):
        i = self.secili()
        if i is not None and QMessageBox.question(self, "Sil", "Varlık; planları ve iş emirleriyle birlikte silinsin mi?") == QMessageBox.Yes:
            self.db.varlik_sil(i); self.degisti()


# ============================================================= Bakım planları
class PlanSekmesi(QWidget):
    def __init__(self, db, degisti):
        super().__init__(); self.db, self.degisti = db, degisti
        b1 = QPushButton("Plan ekle"); b1.setObjectName("birincil"); b1.clicked.connect(self.ekle)
        b2 = QPushButton("Düzenle"); b2.clicked.connect(self.duzenle)
        b3 = QPushButton("İş emri aç"); b3.clicked.connect(self.is_emri)
        b4 = QPushButton("Sil"); b4.clicked.connect(self.sil)
        h = QHBoxLayout()
        for b in (b1, b2, b3, b4):
            h.addWidget(b)
        h.addStretch()
        self.tablo = tablo_yap(["Durum", "Varlık", "Bakım", "Periyot", "Son yapılan", "Sonraki / kalan", "Sorumlu", "Süre (dk)"])
        self.tablo.doubleClicked.connect(lambda *_: self.duzenle())
        l = QVBoxLayout(self); l.addLayout(h); l.addWidget(self.tablo, 1); self.yenile()

    def secili(self):
        i = self.tablo.currentRow(); it = self.tablo.item(i, 0) if i >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def yenile(self):
        pl = self.db.planlar(); self.tablo.setRowCount(len(pl))
        for i, p in enumerate(pl):
            ad, renk = DURUM_AD[p["durum"]]
            sonraki = (f'{p["vade"].strftime("%d.%m.%Y")}  ({p["kalan"]} gün)' if p["vade"] else f'{p["son_saat"] + p["deger"]:g} saatte  ({p["kalan"]:g} saat)')
            son = fmt(p["son_yapilan"]) if p["vade"] else f'{p["son_saat"]:g}. saatte'
            for j, x in enumerate((hucre(ad, False, renk, True, p["id"]), hucre(f'{p["v_kod"]} — {p["v_ad"]}'), hucre(p["ad"], kalin=True),
                                   hucre(f'{p["deger"]} {p["birim"]}'), hucre(son), hucre(sonraki, False, renk if p["durum"] != "ZAMANINDA" else None),
                                   hucre(p["sorumlu"]), hucre(p["sure_dk"], True))):
                self.tablo.setItem(i, j, x)

    def _form(self, p=None):
        if not self.db.varliklar():
            QMessageBox.information(self, "Varlık yok", "Önce bir varlık ekleyin."); return None
        c = varlik_combo(self.db)
        ad = QLineEdit(p["ad"] if p else ""); b = QComboBox(); b.addItems(mantik.BIRIMLER); b.setCurrentText(p["birim"] if p else "ay")
        dg = QSpinBox(); dg.setRange(1, 100000); dg.setValue(p["deger"] if p else 1)
        sy = tarih_alan(); sh = sayi(p["son_saat"] if p else 0, 1e8); so = QLineEdit(p["sorumlu"] if p else ""); su = QSpinBox(); su.setRange(0, 100000); su.setValue(p["sure_dk"] if p else 0)
        if p:
            c.setCurrentIndex(max(0, c.findData(p["varlik_id"]))); sy.setDate(QDate.fromString(p["son_yapilan"], "yyyy-MM-dd"))
        d = Form(self, "Plan düzenle" if p else "Bakım planı ekle", [("Varlık:", c), ("Bakım adı:", ad), ("Periyot birimi:", b), ("Periyot:", dg),
                                                                  ("Son yapılan tarih:", sy), ("Son yapıldığı sayaç saati:", sh), ("Sorumlu:", so), ("Tahmini süre (dk):", su)])
        if d.exec() != QDialog.Accepted:
            return None
        return dict(varlik_id=c.currentData(), ad=ad.text(), birim=b.currentText(), deger=dg.value(), son_yapilan=py(sy.date()), son_saat=sh.value(),
                    sorumlu=so.text(), sure_dk=su.value())

    def ekle(self):
        v = self._form()
        if v:
            try:
                self.db.plan_kaydet(**v)
            except BakimHatasi as e:
                return uyar(self, e)
            self.degisti()

    def duzenle(self):
        i = self.secili()
        if i is None:
            return
        p = next(x for x in self.db.planlar() if x["id"] == i)
        v = self._form(p)
        if v:
            try:
                self.db.plan_kaydet(id=i, **v)
            except BakimHatasi as e:
                return uyar(self, e)
            self.degisti()

    def is_emri(self):
        i = self.secili()
        if i is not None:
            try:
                self.db.plandan_is_emri(i)
            except BakimHatasi as e:
                return uyar(self, e)
            self.degisti()

    def sil(self):
        i = self.secili()
        if i is not None and QMessageBox.question(self, "Sil", "Bakım planı silinsin mi?") == QMessageBox.Yes:
            self.db.plan_sil(i); self.degisti()


# ================================================================ İş emirleri
class IsEmriSekmesi(QWidget):
    def __init__(self, db, degisti):
        super().__init__(); self.db, self.degisti = db, degisti
        self.c_durum = QComboBox(); self.c_durum.addItems(["Tümü"] + DURUMLAR); self.c_durum.setCurrentText("Tümü")
        self.c_tur = QComboBox(); self.c_tur.addItems(["Tümü"] + TURLER)
        self.c_var = varlik_combo(db, True)
        for c in (self.c_durum, self.c_tur, self.c_var):
            c.currentIndexChanged.connect(self.yenile)
        b1 = QPushButton("Arıza bildir"); b1.setObjectName("birincil"); b1.clicked.connect(lambda: self.ac("Arıza"))
        b2 = QPushButton("İş emri aç"); b2.clicked.connect(lambda: self.ac("İyileştirme"))
        b3 = QPushButton("Başlat"); b3.clicked.connect(self.baslat)
        b4 = QPushButton("Tamamla…"); b4.clicked.connect(self.tamamla)
        h = QHBoxLayout()
        for w in (QLabel("Durum:"), self.c_durum, QLabel("Tür:"), self.c_tur, QLabel("Varlık:"), self.c_var, b1, b2, b3, b4):
            h.addWidget(w)
        h.addStretch()
        self.tablo = tablo_yap(["No", "Öncelik", "Varlık", "Başlık", "Tür", "Durum", "Açılış", "Termin", "Tamamlanma", "Süre (dk)", "Maliyet", "Teknisyen"])
        l = QVBoxLayout(self); l.addLayout(h); l.addWidget(self.tablo, 1); self.yenile()

    def varliklari_yenile(self):
        s = self.c_var.currentData(); self.c_var.blockSignals(True); self.c_var.clear(); self.c_var.addItem("— tümü —", None)
        for v in self.db.varliklar():
            self.c_var.addItem(f'{v["kod"]} — {v["ad"]}', v["id"])
        self.c_var.setCurrentIndex(max(0, self.c_var.findData(s))); self.c_var.blockSignals(False)

    def secili(self):
        i = self.tablo.currentRow(); it = self.tablo.item(i, 0) if i >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def yenile(self):
        ws = self.db.is_emirleri(None if self.c_durum.currentText() == "Tümü" else self.c_durum.currentText(), self.c_var.currentData(),
                                 None if self.c_tur.currentText() == "Tümü" else self.c_tur.currentText())
        self.tablo.setRowCount(len(ws))
        bugun = date.today().isoformat()
        for i, w in enumerate(ws):
            gec = w["durum"] != "Tamamlandı" and w["termin"] and w["termin"] < bugun
            yaz = (YESIL if w["durum"] == "Tamamlandı" else (KIRMIZI if gec else None))
            for j, x in enumerate((hucre(w["id"], True, veri=w["id"]), hucre(w["oncelik"], False, KIRMIZI if w["oncelik"] in ("Acil", "Yüksek") else None, w["oncelik"] in ("Acil", "Yüksek")),
                                   hucre(w["v_kod"], kalin=True), hucre(w["baslik"]), hucre(w["tur"]), hucre(w["durum"], False, yaz, True), hucre(fmt(w["acilis"])),
                                   hucre(fmt(w["termin"]), False, KIRMIZI if gec else None, bool(gec)), hucre(fmt(w["tamamlanma"])),
                                   hucre(w["is_suresi_dk"] or "", True), hucre(f'{w["maliyet"]:,.2f}'.replace(",", " ") if w["maliyet"] else "", True), hucre(w["teknisyen"]))):
                self.tablo.setItem(i, j, x)

    def ac(self, tur):
        if not self.db.varliklar():
            return QMessageBox.information(self, "Varlık yok", "Önce bir varlık ekleyin.")
        c = varlik_combo(self.db); baslik = QLineEdit(); acik = QPlainTextEdit(); acik.setMaximumHeight(70)
        o = QComboBox(); o.addItems(ONCELIK); o.setCurrentText("Yüksek" if tur == "Arıza" else "Orta")
        termin = tarih_alan(1 if tur == "Arıza" else 7); tek = QLineEdit()
        alanlar = [("Varlık:", c), ("Başlık:", baslik), ("Açıklama:", acik), ("Öncelik:", o), ("Termin:", termin), ("Teknisyen:", tek)]
        ab = QDateTimeEdit(QDateTime.currentDateTime()); ab.setDisplayFormat("dd.MM.yyyy HH:mm"); ab.setCalendarPopup(True)
        if tur == "Arıza":
            alanlar.insert(4, ("Arıza (duruş) başlangıcı:", ab))
        d = Form(self, "Arıza bildir" if tur == "Arıza" else "İş emri aç", alanlar, "Aç")
        if d.exec() != QDialog.Accepted:
            return
        try:
            self.db.is_emri_ac(c.currentData(), tur, baslik.text(), acik.toPlainText(), o.currentText(), py(termin.date()), teknisyen=tek.text(),
                               ariza_baslangic=ab.dateTime().toString("yyyy-MM-dd HH:mm") if tur == "Arıza" else None)
        except BakimHatasi as e:
            return uyar(self, e)
        self.degisti()

    def baslat(self):
        i = self.secili()
        if i is not None:
            self.db.durum_degistir(i, "Devam ediyor"); self.degisti()

    def tamamla(self):
        i = self.secili()
        if i is None:
            return
        w = next(x for x in self.db.is_emirleri() if x["id"] == i)
        if w["durum"] == "Tamamlandı":
            return QMessageBox.information(self, "Bilgi", "Bu iş emri zaten tamamlanmış.")
        tar = tarih_alan(); sure = QSpinBox(); sure.setRange(0, 1000000); mal = sayi(0, 1e9, 2); tek = QLineEdit(w["teknisyen"])
        alanlar = [("Tamamlanma tarihi:", tar), ("İş süresi (dk):", sure), ("Maliyet:", mal), ("Teknisyen:", tek)]
        ab = None
        if w["tur"] == "Arıza":
            ab = QDateTimeEdit(QDateTime.currentDateTime()); ab.setDisplayFormat("dd.MM.yyyy HH:mm"); ab.setCalendarPopup(True)
            alanlar.insert(1, ("Arıza (duruş) bitişi:", ab))
        if Form(self, f"Tamamla — #{i} {w['baslik']}", alanlar, "Tamamla").exec() != QDialog.Accepted:
            return
        try:
            self.db.tamamla(i, py(tar.date()), sure.value(), mal.value(), tek.text(), ab.dateTime().toString("yyyy-MM-dd HH:mm") if ab else None)
        except (BakimHatasi, ValueError) as e:
            return uyar(self, e)
        self.degisti()


# =================================================================== Raporlar
class RaporSekmesi(QWidget):
    def __init__(self, db):
        super().__init__(); self.db = db
        self.d1 = tarih_alan(-30); self.d2 = tarih_alan(); self.s_saat = sayi(8, 24)
        b = QPushButton("Raporla"); b.setObjectName("birincil"); b.clicked.connect(self.yenile)
        b2 = QPushButton("CSV'ye aktar…"); b2.clicked.connect(self.disari)
        h = QHBoxLayout()
        for w in (QLabel("Başlangıç:"), self.d1, QLabel("Bitiş:"), self.d2, QLabel("Günlük çalışma saati:"), self.s_saat, b, b2):
            h.addWidget(w)
        h.addStretch()
        self.tablo = tablo_yap(["Varlık", "Arıza", "Duruş (saat)", "MTBF (saat)", "MTTR (saat)", "Kullanılabilirlik", "Bakım uyumu", "Maliyet"])
        self.l_not = QLabel("MTBF = (planlı çalışma − duruş) / arıza sayısı · MTTR = toplam onarım süresi / arıza sayısı · "
                            "Bakım uyumu = termininde tamamlanan periyodik iş emri oranı")
        self.l_not.setWordWrap(True); self.l_not.setStyleSheet("color:#6b7280")
        l = QVBoxLayout(self); l.addLayout(h); l.addWidget(self.tablo, 1); l.addWidget(self.l_not)
        self.satirlar = []; self.yenile()

    def yenile(self):
        try:
            self.satirlar = self.db.varlik_raporu(py(self.d1.date()), py(self.d2.date()), self.s_saat.value())
        except BakimHatasi as e:
            return uyar(self, e)
        self.tablo.setRowCount(len(self.satirlar))
        f = lambda v, p=1: "—" if v is None else f"{v:.{p}f}"
        for i, r in enumerate(self.satirlar):
            vs = (hucre(f'{r["kod"]} — {r["ad"]}', kalin=True), hucre(r["ariza"], True), hucre(f(r["durus_saat"]), True), hucre(f(r["mtbf"]), True), hucre(f(r["mttr"]), True),
                  hucre("—" if r["kullanilabilirlik"] is None else f'%{100 * r["kullanilabilirlik"]:.1f}', True),
                  hucre("—" if r["uyum"] is None else f'%{100 * r["uyum"]:.0f}  ({r["periyodik"]})', True), hucre(f'{r["maliyet"]:,.2f}'.replace(",", " "), True))
            for j, x in enumerate(vs):
                self.tablo.setItem(i, j, x)

    def disari(self):
        if not self.satirlar:
            return
        y, _ = QFileDialog.getSaveFileName(self, "Aktar", f"bakim_raporu_{datetime.now():%Y%m%d}.csv", "CSV (*.csv)")
        if y:
            with open(y, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";"); w.writerow(["Kod", "Ad", "Arıza", "Duruş saat", "MTBF saat", "MTTR saat", "Kullanılabilirlik", "Bakım uyumu", "Maliyet"])
                for r in self.satirlar:
                    w.writerow([r["kod"], r["ad"], r["ariza"], round(r["durus_saat"], 2), "" if r["mtbf"] is None else round(r["mtbf"], 2),
                                "" if r["mttr"] is None else round(r["mttr"], 2), "" if r["kullanilabilirlik"] is None else round(r["kullanilabilirlik"], 4),
                                "" if r["uyum"] is None else round(r["uyum"], 3), r["maliyet"]])


class AnaPencere(QMainWindow):
    def __init__(self, db: Veritabani):
        super().__init__(); self.db = db
        self.setWindowTitle(f"BakımNöbet — Bakım ve Arıza Takibi  v{__version__}"); self.resize(1300, 760)
        self.pano, self.varlik = Pano(db), VarlikSekmesi(db, self.yenile)
        self.plan, self.is_emri, self.rapor = PlanSekmesi(db, self.yenile), IsEmriSekmesi(db, self.yenile), RaporSekmesi(db)
        t = QTabWidget()
        for w, ad in ((self.pano, "Pano"), (self.varlik, "Varlıklar"), (self.plan, "Bakım planları"), (self.is_emri, "İş emirleri"), (self.rapor, "Raporlar")):
            t.addTab(w, ad)
        self.setCentralWidget(t)
        m = self.menuBar().addMenu("&Dosya"); a = QAction("Çıkış", self); a.triggered.connect(self.close); m.addAction(a)

    def yenile(self):
        self.varlik.yenile(); self.plan.yenile(); self.is_emri.varliklari_yenile(); self.is_emri.yenile(); self.pano.yenile(); self.rapor.yenile()
