# exporter.py
"""Generator 4 laporan resmi Word A4 (kop surat ganda + tanda tangan ganda)."""

import io
from datetime import date, datetime, timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor, Twips

import calculator
import database

BULAN = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
         "Agustus", "September", "Oktober", "November", "Desember")
HITAM = RGBColor(0x00, 0x00, 0x00)
PUTIH = RGBColor(0xFF, 0xFF, 0xFF)
HEADER_BG = "0F766E"   # Tosca header bar
BIRU_BG = "1D4ED8"     # Biru header bar (masuk ompreng)
ZEBRA = "F3F4F6"
KUNING_PITA = "#FACC15"
NAMA_RUANG = {"Freezer": "FREEZER", "Chiller": "CHILLER",
              "Ruang Penyimpanan Kering": "GUDANG KERING", "Ruang Penyimpanan Basah": "GUDANG BASAH"}

KOLOM_GIZI = ("Foto", "Makanan", "Gram Bersih (g)", "BDD (%)", "Berat Kotor (g)",
              "Energi (kkal)", "Protein (g)", "Lemak (g)", "Karbohidrat (g)", "Serat (g)")
LEBAR_GIZI = (1.35, 4.2, 1.75, 1.05, 1.75, 1.6, 1.45, 1.35, 1.95, 1.55)   # cm, total 18 cm = lebar cetak A4


def tanggal_id(tgl) -> str:
    if isinstance(tgl, str):
        tgl = datetime.strptime(tgl[:10], "%Y-%m-%d").date()
    return f"{tgl.day} {BULAN[tgl.month - 1]} {tgl.year}"


def _hari_id(tgl) -> str:
    if isinstance(tgl, str):
        tgl = datetime.strptime(tgl[:10], "%Y-%m-%d").date()
    return calculator.HARI[tgl.weekday()] if tgl.weekday() < 5 else ("Sabtu", "Minggu")[tgl.weekday() - 5]


# ---------------------------------------------------------------------------
# Primitif dokumen
# ---------------------------------------------------------------------------

def _dokumen(landscape: bool = False) -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    sec.page_width, sec.page_height = (Mm(297), Mm(210)) if landscape else (Mm(210), Mm(297))
    sec.left_margin = sec.right_margin = Mm(15)
    sec.top_margin = sec.bottom_margin = Mm(12)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)
    return doc


def _border_tabel(table, aktif=True):
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single" if aktif else "none")
        el.set(qn("w:sz"), "6")
        el.set(qn("w:color"), "808080")
        borders.append(el)
    table._tbl.tblPr.append(borders)


def _shade(cell, fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shd)


def _teks(cell, teks, bold=False, size=8, align=WD_ALIGN_PARAGRAPH.CENTER, warna=HITAM):
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run(str(teks))
    run.bold = bold
    run.font.size = Pt(size)
    run.font.color.rgb = warna
    return run


def _gabung(table, r1, c1, r2, c2):
    """Merge sel persegi lalu buang paragraf kosong sisa merge agar tinggi baris tetap rapat."""
    cell = table.cell(r1, c1).merge(table.cell(r2, c2))
    for p in cell.paragraphs[1:]:
        p._element.getparent().remove(p._element)
    return cell


def _lebar_kolom(table, cm_list):
    """Lebar kolom fixed: grid + tcW tiap sel (termasuk sel ter-merge) — Word memakai tcW, bukan gridSpan saja."""
    table.autofit = False
    twips = [int(round(cm * 567)) for cm in cm_list]
    for col, w in zip(table._tbl.tblGrid.findall(qn("w:gridCol")), twips):
        col.set(qn("w:w"), str(w))
    for tr in table._tbl.tr_lst:
        idx = 0
        for tc in tr.tc_lst:
            tc.width = Twips(sum(twips[idx:idx + tc.grid_span]))
            idx += tc.grid_span


def _spasi(doc, pt=4):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(pt)
    p.paragraph_format.space_before = Pt(0)
    return p


def _tabel(doc, headers, rows, lebar=None, size=8, total_baris=False):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _border_tabel(table)
    for i, h in enumerate(headers):
        _teks(table.rows[0].cells[i], h, bold=True, size=size, warna=PUTIH)
        _shade(table.rows[0].cells[i], HEADER_BG)
    for r in rows:
        cells = table.add_row().cells
        is_total = total_baris and r is rows[-1]
        for i, v in enumerate(r):
            _teks(cells[i], v, size=size, bold=is_total, warna=HITAM)
            if is_total:
                _shade(cells[i], ZEBRA)
    if lebar:
        _lebar_kolom(table, lebar)
    return table


def _garis(doc):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(8)
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "thickThinSmallGap")  # Garis ganda standar dinas
    bottom.set(qn("w:sz"), "18")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "000000")
    pBdr.append(bottom)
    pPr.append(pBdr)


def _kop_surat(doc, profil: dict, judul: str, subjudul: str = None):
    table = doc.add_table(rows=1, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _border_tabel(table, aktif=False)
    for idx, rel in ((0, profil.get("logo_kiri_path")), (2, profil.get("logo_kanan_path"))):
        path = database.path_media(rel)
        if path:
            try:
                p_img = table.rows[0].cells[idx].paragraphs[0]
                p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_img.add_run().add_picture(str(path), width=Mm(21))
            except Exception:
                pass

    cell = table.rows[0].cells[1]
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.line_spacing = 1.12

    r1 = p.add_run("BADAN GIZI NASIONAL\n")
    r1.bold, r1.font.size, r1.font.color.rgb = True, Pt(10.5), HITAM

    r2 = p.add_run("SATUAN PELAYANAN PEMENUHAN GIZI (SPPG)\n")
    r2.bold, r2.font.size, r2.font.color.rgb = True, Pt(10.5), HITAM

    nama_sppg = (profil.get("nama_sppg") or "UNIT SPPG").upper()
    r3 = p.add_run(f"{nama_sppg}\n")
    r3.bold, r3.font.size, r3.font.color.rgb = True, Pt(13.5), HITAM

    nama_yayasan = (profil.get("nama_yayasan") or "").strip()
    alamat = (profil.get("alamat_sppg") or "").strip()
    baris_4 = f"Mitra {nama_yayasan}\n{alamat}" if nama_yayasan else alamat
    r4 = p.add_run(baris_4)
    r4.font.size, r4.font.color.rgb = Pt(8.5), HITAM

    _lebar_kolom(table, [2.6, 12.2, 2.6])
    _garis(doc)

    judul_p = doc.add_paragraph()
    judul_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    judul_p.paragraph_format.space_after = Pt(1)
    judul_p.paragraph_format.space_before = Pt(0)
    run = judul_p.add_run(judul.upper())
    run.bold, run.font.size, run.font.color.rgb = True, Pt(11.5), HITAM
    if subjudul:
        sub_p = doc.add_paragraph()
        sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        sub_p.paragraph_format.space_after = Pt(6)
        sub_p.paragraph_format.space_before = Pt(0)
        r_sub = sub_p.add_run(subjudul.upper())
        r_sub.bold, r_sub.font.size, r_sub.font.color.rgb = True, Pt(9.5), HITAM


def _meta(doc, kiri: list, kanan: list, lebar=(10.8, 7.2)):
    """Metadata 2 kolom tanpa border. Tiap item: (label, nilai, tebal)."""
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _border_tabel(table, aktif=False)
    for cell, daftar, align in ((table.rows[0].cells[0], kiri, WD_ALIGN_PARAGRAPH.LEFT),
                                (table.rows[0].cells[1], kanan, WD_ALIGN_PARAGRAPH.RIGHT)):
        for i, (label, nilai, tebal) in enumerate(daftar):
            p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
            p.alignment = align
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            r = p.add_run(f"{label} : {nilai}")
            r.bold, r.font.size, r.font.color.rgb = tebal, Pt(8), HITAM
    _lebar_kolom(table, list(lebar))


def _tanda_tangan(doc, profil: dict, keterangan_tanggal: str, landscape: bool = False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    r_tgl = p.add_run(keterangan_tanggal)
    r_tgl.font.size = Pt(9.5)

    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _border_tabel(table, aktif=False)
    _lebar_kolom(table, [13.35, 13.35] if landscape else [9.0, 9.0])

    for cell, jabatan, nama, nip in (
        (table.rows[0].cells[0], "PENGAWAS GIZI", profil.get("nama_ahli_gizi"), profil.get("nip_ahli_gizi")),
        (table.rows[0].cells[1], "Mengetahui,\nKA SPPG", profil.get("nama_kepala_sppg"), None),
    ):
        p0 = cell.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p0.paragraph_format.space_after = Pt(30)  # ruang tanda tangan
        r_jab = p0.add_run(jabatan)
        r_jab.bold, r_jab.font.size = True, Pt(9.5)

        p_nama = cell.add_paragraph()
        p_nama.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_nama.paragraph_format.space_after = Pt(1)
        r = p_nama.add_run(nama or "(..............................)")
        r.bold, r.underline, r.font.size = True, True, Pt(9.5)

        if nip:
            p_nip = cell.add_paragraph()
            p_nip.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_nip.paragraph_format.space_after = Pt(0)
            r_nip = p_nip.add_run(f"NIP. {nip}")
            r_nip.font.size = Pt(8.5)


def _foto(cell, rel, lebar_mm=24):
    path = database.path_media(rel)
    if not path:
        _teks(cell, "-", size=7)
        return
    try:
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(path), width=Mm(lebar_mm))
    except Exception:
        _teks(cell, "foto rusak", size=7)


def _simpan(doc) -> io.BytesIO:
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


# ---------------------------------------------------------------------------
# 1. Laporan harian kandungan gizi makanan
# ---------------------------------------------------------------------------

def _tabel_gizi(doc, judul: str, kelompok: str, rows: list, hasil: dict, foto_rel: str):
    """Satu tabel porsi (KECIL/BESAR): judul tosca, kolom foto ter-merge, TOTAL + baris evaluasi AKG."""
    n = len(KOLOM_GIZI)
    table = doc.add_table(rows=1, cols=n)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _border_tabel(table)

    c = _gabung(table, 0, 0, 0, n - 1)
    _teks(c, judul, bold=True, size=9, warna=PUTIH)
    _shade(c, HEADER_BG)

    kolom = table.add_row().cells
    for i, h in enumerate(KOLOM_GIZI):
        _teks(kolom[i], h, bold=True, size=7)
        _shade(kolom[i], ZEBRA)

    if not rows:
        kosong = table.add_row().cells
        c = _gabung(table, len(table.rows) - 1, 0, len(table.rows) - 1, n - 1)
        _teks(c, "Belum ada menu pada porsi ini.", size=7)
        _lebar_kolom(table, LEBAR_GIZI)
        return

    for r in rows:
        cells = table.add_row().cells
        _teks(cells[1], r["nama"], size=7, align=WD_ALIGN_PARAGRAPH.LEFT)
        _teks(cells[2], f"{r['berat_bersih_g']:.1f}", size=7)
        _teks(cells[3], f"{r['bdd_pct']:.0f}", size=7)
        _teks(cells[4], f"{r['berat_kotor_g']:.1f}", size=7)
        _teks(cells[5], f"{r['kalori']:.1f}", size=7)
        _teks(cells[6], f"{r['protein']:.1f}", size=7)
        _teks(cells[7], f"{r['lemak']:.1f}", size=7)
        _teks(cells[8], f"{r['karbo']:.1f}", size=7)
        _teks(cells[9], f"{r['serat']:.2f}", size=7)

    # Kolom Foto: satu sel ter-merge vertikal sepanjang baris bahan pangan
    _foto(_gabung(table, 2, 0, 1 + len(rows), 0), foto_rel, lebar_mm=13)

    total = hasil["total_asupan"]
    serat_total = hasil["total_mikro"]["serat"]
    baris_total = len(table.rows)
    table.add_row()
    _teks(_gabung(table, baris_total, 0, baris_total, 1), "TOTAL", bold=True, size=7)
    for i, v in enumerate((f"{sum(r['berat_bersih_g'] for r in rows):.1f}", "-",
                           f"{sum(r['berat_kotor_g'] for r in rows):.1f}", f"{total['kalori']:.1f}",
                           f"{total['protein']:.1f}", f"{total['lemak']:.1f}", f"{total['karbo']:.1f}",
                           f"{serat_total:.2f}"), start=2):
        _teks(table.cell(baris_total, i), v, bold=True, size=7)
    for i in range(n):
        _shade(table.cell(baris_total, i), ZEBRA)

    for label in database.KEBUTUHAN_AKG[kelompok]:
        kebutuhan = database.standar_akg(label) or {}
        persen = calculator.persen_kecukupan(total, serat_total, kebutuhan)
        for judul_baris, nilai, is_persen in (
            (label, [kebutuhan.get(k, 0.0) or 0.0 for k in ("energi", "protein", "lemak", "karbo", "serat")], False),
            ("% KECUKUPAN", [persen[k] for k in ("energi", "protein", "lemak", "karbo", "serat")], True),
        ):
            idx = len(table.rows)
            table.add_row()
            _teks(_gabung(table, idx, 0, idx, 4), judul_baris, bold=True, size=7, align=WD_ALIGN_PARAGRAPH.LEFT)
            for i, v in enumerate(nilai, start=5):
                _teks(table.cell(idx, i), f"{v:.1f}%" if is_persen else f"{v:g}", bold=is_persen, size=7)
            if not is_persen:
                for i in range(n):
                    _shade(table.cell(idx, i), "F0FDFA")

    _lebar_kolom(table, LEBAR_GIZI)


def _lampiran_mikro(doc, judul: str, hasil: dict):
    doc.add_paragraph(judul).runs[0].bold = True
    data_mikro = [(r["nama"], *[f"{r[k]:.2f}" for k in calculator.MIKRO_KEYS]) for r in hasil["rincian_menu"]]
    data_mikro.append(("TOTAL", *[f"{hasil['total_mikro'][k]:.2f}" for k in calculator.MIKRO_KEYS]))
    _tabel(doc, ["Bahan", *[calculator.MIKRO_LABEL[k] for k in calculator.MIKRO_KEYS]], data_mikro,
           lebar=[3.4] + [1.7] * len(calculator.MIKRO_KEYS), size=7, total_baris=True)


def laporan_gizi_harian(tgl, minggu: int, hari: str, jumlah_pk: int, jumlah_pb: int, jumlah_b3: int = 0,
                        sertakan_resep: bool = False, sertakan_mikro: bool = False) -> io.BytesIO:
    profil = database.ambil_profil()
    hasil = {}
    for p in database.KELOMPOK_PORSI:
        rows = database.ambil_menu_hari(minggu, hari, p)
        target = database.target_dari_akg(
            "Porsi Kecil (TK–SD 1–3)" if p == "kecil" else "Porsi Besar (SD 4–6–SMA)")
        hasil[p] = (rows, calculator.analisis_lengkap(rows, target))

    doc = _dokumen()
    _kop_surat(doc, profil, "Laporan Harian Kandungan Gizi Makanan")
    rows_menu = hasil["kecil"][0] or hasil["besar"][0]
    menu = ", ".join(dict.fromkeys(r["menu"] for r in rows_menu)) or "-"
    _meta(doc,
          [("Hari, Tanggal", f"{hari}, {tanggal_id(tgl)}", False), ("Menu", menu, False)],
          [("PK", jumlah_pk, True), ("PB", jumlah_pb, True), ("B3", jumlah_b3, True),
           ("Total PM", jumlah_pk + jumlah_pb + jumlah_b3, True)])
    _spasi(doc, 2)

    _tabel_gizi(doc, "INFORMASI KANDUNGAN GIZI PORSI KECIL", "kecil",
                hasil["kecil"][1]["rincian_menu"], hasil["kecil"][1], database.ambil_foto_ompreng("PK"))
    _spasi(doc, 4)
    _tabel_gizi(doc, "INFORMASI KANDUNGAN GIZI PORSI BESAR", "besar",
                hasil["besar"][1]["rincian_menu"], hasil["besar"][1], database.ambil_foto_ompreng("PB"))

    if sertakan_resep:
        doc.add_paragraph("A. Rincian Resep / Bahan Mentah").runs[0].bold = True
        data_resep = []
        for p, jumlah in (("kecil", jumlah_pk), ("besar", jumlah_pb)):
            for e in database.ambil_siklus(minggu, hari, p):
                if e["jenis"] != "resep":
                    continue
                resep = database.ambil_resep(e["ref_id"])
                if not resep:
                    continue
                total = sum(b["berat_kotor"] for b in resep["bahan"]) or 1
                faktor = e["berat_kotor"] / total
                for b in resep["bahan"]:
                    gram = round(b["berat_kotor"] * faktor, 1)
                    data_resep.append((database.PORSI_LABEL[p], resep["nama"], b["nama"], f"{gram:.1f}",
                                       f"{gram * jumlah:.1f}" if jumlah else "-"))
        if data_resep:
            _tabel(doc, ["Porsi", "Resep", "Bahan Mentah", "Gram / Porsi", "Total Belanja (g)"], data_resep,
                   lebar=[1.9, 4.6, 4.8, 2.5, 3.2])
        else:
            doc.add_paragraph("Tidak ada resep komposit pada menu hari ini.")

    if sertakan_mikro:
        for p in database.KELOMPOK_PORSI:
            _lampiran_mikro(doc, f"Lampiran Gizi Mikro — {database.PORSI_LABEL[p]}", hasil[p][1])

    _spasi(doc, 2)
    _tanda_tangan(doc, profil, f"{profil.get('nama_sppg') or 'SPPG'}, {tanggal_id(date.today())}")
    return _simpan(doc)


# ---------------------------------------------------------------------------
# 2. Siklus menu 2 minggu
# ---------------------------------------------------------------------------

def laporan_siklus_menu(porsi: str, tanggal_awal=None, tanggal_akhir=None) -> io.BytesIO:
    profil = database.ambil_profil()
    awal = tanggal_awal if tanggal_awal else date.today()
    akhir = tanggal_akhir if tanggal_akhir else awal + timedelta(days=13)
    doc = _dokumen(landscape=True)
    _kop_surat(doc, profil, "Siklus Menu", f"PERIODE · {tanggal_id(awal)} – {tanggal_id(akhir)}")
    doc.add_paragraph(f"Kelompok sasaran: {database.PORSI_LABEL[porsi]}").runs[0].bold = True

    for minggu, judul in ((1, "MINGGU PERTAMA"), (2, "MINGGU KEDUA")):
        doc.add_paragraph(judul).runs[0].bold = True
        matriks = database.matriks_siklus(minggu, porsi)
        data = [(k, *[matriks.get(h, {}).get(k, "—") for h in calculator.HARI]) for k in calculator.KOMPONEN]
        _tabel(doc, ["Komponen", *calculator.HARI], data, lebar=[3.6] + [4.6] * 5, size=8)

    _spasi(doc, 2)
    _tanda_tangan(doc, profil, f"{profil.get('nama_sppg') or 'SPPG'}, {tanggal_id(date.today())}",
                  landscape=True)
    return _simpan(doc)


# ---------------------------------------------------------------------------
# 3. Laporan harian rekapitulasi suhu makanan
# ---------------------------------------------------------------------------

KOLOM_SUHU = ("Kloter", "Kategori Menu", "Item Menu", "Waktu", "Suhu (°C)", "Foto",
              "Waktu", "Suhu (°C)", "Foto")
LEBAR_SUHU = (1.8, 2.5, 3.7, 1.35, 1.5, 2.1, 1.35, 1.5, 2.1)   # cm, total 17.9 cm


def laporan_suhu_masakan(tgl, jumlah_pk: int = 0, jumlah_pb: int = 0, jumlah_b3: int = 0) -> io.BytesIO:
    profil = database.ambil_profil()
    tgl_iso = tgl if isinstance(tgl, str) else tgl.strftime("%Y-%m-%d")
    rows = sorted(database.ambil_log_suhu_makanan(tgl_iso), key=lambda r: (r["kloter"] or "", r["id"]))
    menu = ", ".join(dict.fromkeys(r["item_menu"] for r in rows if r["item_menu"])) or "-"

    doc = _dokumen()
    _kop_surat(doc, profil, "Laporan Harian Rekapitulasi Suhu Makanan",
               "Proses Masak & Masakan Masuk Ompreng")
    _meta(doc,
          [("Hari, Tanggal", f"{_hari_id(tgl_iso)}, {tanggal_id(tgl_iso)}", False), ("Menu", menu, False)],
          [("PK", jumlah_pk, True), ("PB", jumlah_pb, True), ("B3", jumlah_b3, True),
           ("Total PM", jumlah_pk + jumlah_pb + jumlah_b3, True)])
    _spasi(doc, 4)

    if not rows:
        doc.add_paragraph("Belum ada data pencatatan suhu makanan pada tanggal tersebut.")
    else:
        table = doc.add_table(rows=2, cols=len(KOLOM_SUHU))
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        _border_tabel(table)

        # Header 2 tingkat: 3 kolom rowspan 2 + 2 grup colspan 3
        for c, teks in enumerate(KOLOM_SUHU[:3]):
            cell = _gabung(table, 0, c, 1, c)
            _teks(cell, teks, bold=True, size=7.5, warna=PUTIH)
            _shade(cell, HEADER_BG)
        for col0, judul, fill in ((3, "PROSES MASAK", HEADER_BG), (6, "MASUK OMPRENG", BIRU_BG)):
            cell = _gabung(table, 0, col0, 0, col0 + 2)
            _teks(cell, judul, bold=True, size=7.5, warna=PUTIH)
            _shade(cell, fill)
            for i, h in enumerate(("Waktu", "Suhu (°C)", "Foto")):
                sub = table.cell(1, col0 + i)
                _teks(sub, h, bold=True, size=7.5, warna=PUTIH)
                _shade(sub, fill)

        for r in rows:
            cells = table.add_row().cells
            _teks(cells[1], r["komponen"] or "-", size=7.5)
            _teks(cells[2], r["item_menu"] or "-", size=7.5, align=WD_ALIGN_PARAGRAPH.LEFT)
            _teks(cells[3], r["jam_masak"] or "-", size=7.5)
            _teks(cells[4], f"{r['suhu_masak']:.1f}" if r["suhu_masak"] is not None else "-", size=7.5)
            _foto(cells[5], r["foto_masak"], lebar_mm=15)
            _teks(cells[6], r["jam_ompreng"] or "-", size=7.5)
            suhu_ompreng = r["suhu_ompreng"]
            _teks(cells[7], f"{suhu_ompreng:.1f}" if suhu_ompreng is not None else "-", bold=True, size=7.5)
            if suhu_ompreng is not None and not calculator.status_suhu_makanan(suhu_ompreng):
                _shade(cells[7], "FEE2E2")
            _foto(cells[8], r["foto_ompreng_termo"], lebar_mm=15)

        # Gabung sel Kloter vertikal untuk item-item dalam kloter yang sama
        i = 0
        while i < len(rows):
            j = i
            while j + 1 < len(rows) and (rows[j + 1]["kloter"] or "") == (rows[i]["kloter"] or ""):
                j += 1
            cell = _gabung(table, 2 + i, 0, 2 + j, 0)
            _teks(cell, rows[i]["kloter"] or "-", bold=True, size=7.5, align=WD_ALIGN_PARAGRAPH.LEFT)
            i = j + 1

        _lebar_kolom(table, LEBAR_SUHU)
        doc.add_paragraph(
            "Catatan: makanan panas wajib berada pada suhu ≥ 60 °C sampai diserahkan ke penerima manfaat.").runs[0].font.size = Pt(8)

    _spasi(doc, 2)
    _tanda_tangan(doc, profil, f"{profil.get('nama_sppg') or 'SPPG'}, {tanggal_id(date.today())}")
    return _simpan(doc)


# ---------------------------------------------------------------------------
# 4. Diagram pencatatan suhu ruang
# ---------------------------------------------------------------------------

def _grafik_suhu_ruang(rows: list) -> io.BytesIO:
    fig, axes = plt.subplots(2, 2, figsize=(10.8, 6.0), dpi=150)
    warna = ("#E11D48", "#F43F5E", "#FB7185", "#BE123C")
    for ax, (titik, (bawah, atas)), w in zip(axes.flat, calculator.TITIK_RUANG.items(), warna):
        data = sorted([r for r in rows if r["titik"] == titik], key=lambda r: (r["tanggal"], r["sesi"]))
        suhu = [r["suhu"] for r in data]
        x = list(range(len(data)))
        lo = min(suhu + [atas]) - 3
        hi = max(suhu + [atas]) + 3
        ax.set_ylim(lo, hi)
        # Pita kuning = rentang batas aman; titik di luar pita langsung terbaca
        ax.axhspan(bawah if bawah > -50 else lo, atas, color=KUNING_PITA, alpha=0.45, lw=0, zorder=0)
        ax.axhline(atas, color="#B91C1C", ls="--", lw=1, zorder=1, label=f"Batas {atas:g} °C")
        if bawah > -50:
            ax.axhline(bawah, color="#B91C1C", ls="--", lw=1, zorder=1, label=f"Batas {bawah:g} °C")
        ax.plot(x, suhu, color=w, lw=1.6, marker="o", ms=4, zorder=2, label="Suhu tercatat")
        bahaya = [i for i, r in enumerate(data) if not calculator.status_suhu_ruang(titik, r["suhu"])]
        if bahaya:
            ax.plot([x[i] for i in bahaya], [suhu[i] for i in bahaya], "o", ms=8, color="#DC2626",
                    markeredgecolor="#FFFFFF", zorder=3, label="Di luar batas")
        ax.set_xticks(x, [f"{r['tanggal'][5:]} C{r['sesi']}" for r in data], rotation=45, ha="right", fontsize=7)
        ax.set_title(NAMA_RUANG.get(titik, titik.upper()), fontsize=10, fontweight="bold", color="#0F766E")
        ax.set_ylabel("Suhu (°C)", fontsize=8)
        ax.tick_params(axis="y", labelsize=7)
        ax.grid(True, color="#CBD5E1", lw=0.6)
        ax.legend(fontsize=6.5, frameon=False, loc="best")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def laporan_suhu_ruang(tanggal_awal, tanggal_akhir) -> io.BytesIO:
    profil = database.ambil_profil()
    awal = tanggal_awal if isinstance(tanggal_awal, str) else tanggal_awal.strftime("%Y-%m-%d")
    akhir = tanggal_akhir if isinstance(tanggal_akhir, str) else tanggal_akhir.strftime("%Y-%m-%d")
    rows = database.ambil_log_suhu_ruang(awal, akhir)

    doc = _dokumen(landscape=True)
    _kop_surat(doc, profil, "Diagram Pencatatan Suhu", " · ".join(NAMA_RUANG[t] for t in calculator.TITIK_RUANG))
    _meta(doc, [("Periode", f"{tanggal_id(awal)} – {tanggal_id(akhir)}", False)],
          [("Tanggal", tanggal_id(date.today()), False)], lebar=(13.35, 13.35))
    _spasi(doc, 4)

    if not rows:
        doc.add_paragraph("Belum ada data pencatatan suhu ruang pada periode tersebut.")
    else:
        doc.add_picture(_grafik_suhu_ruang(rows), width=Mm(225))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

        kunci = {}
        for r in rows:
            kunci.setdefault((r["tanggal"], r["titik"]), {})[r["sesi"]] = r

        def sel(rec, field, fmt="{:.1f}"):
            return "-" if rec is None or rec[field] is None else fmt.format(rec[field])

        def status(rec):
            if rec is None or rec["suhu"] is None:
                return "-"
            return "Sesuai" if calculator.status_suhu_ruang(rec["titik"], rec["suhu"]) else "Melebihi Batas"

        data = []
        for (tgl, titik) in sorted(kunci):
            c1, c2 = kunci[(tgl, titik)].get(1), kunci[(tgl, titik)].get(2)
            data.append((tanggal_id(tgl), NAMA_RUANG.get(titik, titik), sel(c1, "suhu"),
                         (c1 or {}).get("jam") or "-", status(c1),
                         sel(c2, "suhu"), (c2 or {}).get("jam") or "-", status(c2)))
        doc.add_paragraph("Rekapitulasi Pencatatan Suhu Ruang").runs[0].bold = True
        _tabel(doc, ["Tanggal", "Ruang", "Cek 1 (°C)", "Jam", "Status",
                     "Cek 2 (°C)", "Jam", "Status"], data,
               lebar=[3.3, 5.2, 2.2, 1.8, 3.2, 2.2, 1.8, 3.2])

        foto_rows = [(tanggal_id(r["tanggal"]), f"Cek {r['sesi']}", NAMA_RUANG.get(r["titik"], r["titik"]), "")
                     for r in rows if r["foto_path"]]
        if foto_rows:
            doc.add_paragraph("Lampiran Foto Bukti Termometer").runs[0].bold = True
            table = _tabel(doc, ["Tanggal", "Sesi", "Ruang", "Foto Termometer"], foto_rows,
                           lebar=[3.3, 2.2, 5.5, 8.0])
            for cell, r in zip([row.cells[3] for row in table.rows[1:]], [r for r in rows if r["foto_path"]]):
                _foto(cell, r["foto_path"], lebar_mm=34)

    _spasi(doc, 2)
    _tanda_tangan(doc, profil, f"{profil.get('nama_sppg') or 'SPPG'}, {tanggal_id(date.today())}",
                  landscape=True)
    return _simpan(doc)
