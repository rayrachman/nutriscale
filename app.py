# app.py
"""NutriScale SPPG — antarmuka Streamlit (tema Rose Pink)."""

import base64
import html
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import ai_agent
import calculator as calc
import database as db
import exporter

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR / "assets"))
from generate_logo import generate_logo  # noqa: E402

db.init_db()
LOGO_PNG, LOGO_ICO = generate_logo()

st.set_page_config(page_title="Nutriscale", page_icon=str(LOGO_PNG),
                   layout="wide", initial_sidebar_state="expanded")
css_file = BASE_DIR / "style.css"
st.markdown(
    f"<style>/* v-{int(css_file.stat().st_mtime)} */\n{css_file.read_text(encoding='utf-8')}</style>",
    unsafe_allow_html=True,
)

components.html(
    """
    <script>
    (function() {
        const doc = window.parent.document;
        function syncHeader() {
            if (window.parent.innerWidth <= 1024) return;
            const header = doc.querySelector('div[class*="st-key-floating_pill_header"]');
            const main = doc.querySelector('[data-testid="stMain"]') || doc.querySelector('.main');
            if (!header || !main) return;
            const rect = main.getBoundingClientRect();
            const pad = 24;
            header.style.left = (rect.left + pad) + 'px';
            header.style.width = Math.max(320, rect.width - pad * 2) + 'px';
            header.style.right = 'auto';
        }
        const ro = new ResizeObserver(syncHeader);
        const target = doc.querySelector('[data-testid="stAppViewContainer"]') || doc.body;
        ro.observe(target);
        const mainEl = doc.querySelector('[data-testid="stMain"]');
        if (mainEl) ro.observe(mainEl);
        window.parent.addEventListener('resize', syncHeader);
        setInterval(syncHeader, 300);
        syncHeader();
    })();
    </script>
    """,
    height=0,
    width=0,
)


# ---------------------------------------------------------------------------
# Komponen tampilan
# ---------------------------------------------------------------------------

def badge(teks: str, ok: bool) -> str:
    bg, fg = ("#DCFCE7", "#166534") if ok else ("#FEE2E2", "#991B1B")
    return f'<span class="badge" style="background:{bg};color:{fg}">{teks}</span>'


def kpi(judul: str, nilai, satuan: str = "", bawah: str = "") -> str:
    return (f'<div class="kpi-card"><div class="kpi-title">{judul}</div>'
            f'<div class="kpi-value">{nilai} <span>{satuan}</span></div>{bawah}</div>')


def hero(judul: str, subjudul: str):
    with st.container(key="floating_pill_header"):
        c_title, c_help, c_set = st.columns([5.2, 1.3, 0.55], vertical_alignment="center", gap="small")
        with c_title:
            st.markdown(
                f'<div class="page-title">{judul}</div>'
                f'<div class="page-subtitle" title="{subjudul}">{subjudul}</div>',
                unsafe_allow_html=True,
            )
        with c_help:
            with st.popover(":material/chat_bubble_outline: Bantuan", use_container_width=True):
                st.markdown("**Panduan Singkat Nutriscale**")
                st.caption("1. Atur identitas SPPG & logo kop surat melalui ikon gerigi di pojok kanan.")
                st.caption("2. Susun menu 2 minggu pada menu **Rencana**.")
                st.caption("3. Catat suhu masakan & ruang pada menu **Hari ini**, lalu cetak di **Laporan**.")
                st.divider()
                st.markdown("**Standar Keamanan Pangan**")
                st.caption("• Suhu ompreng panas: ≥ 60 °C")
                st.caption("• Freezer: ≤ -18 °C | Chiller: 0–5 °C")
                st.caption("• Gudang Kering: ≤ 25 °C | Basah: 10–15 °C")
        with c_set:
            if st.button(":material/settings:", key=f"btn_set_{judul}", help="Profil SPPG & Pengaturan"):
                st.session_state["buka_pengaturan"] = True
                st.rerun()


def simpan_unggahan(berkas, kategori: str) -> str:
    return db.simpan_foto(berkas.getvalue(), kategori) if berkas else ""


def hari_minggu_ini() -> tuple:
    tgl = date.today()
    hari = calc.HARI[tgl.weekday()] if tgl.weekday() < 5 else calc.HARI[0]
    return hari, (1 if tgl.isocalendar()[1] % 2 else 2)


def ringkasan(minggu: int, hari: str, porsi: str) -> tuple:
    rows = db.ambil_menu_hari(minggu, hari, porsi)
    kelompok = "Porsi Kecil (TK–SD 1–3)" if porsi == "kecil" else "Porsi Besar (SD 4–6–SMA)"
    return rows, calc.analisis_lengkap(rows, db.target_dari_akg(kelompok))


# ---------------------------------------------------------------------------
# Halaman 1 — Rencana siklus menu
# ---------------------------------------------------------------------------

def halaman_siklus():
    hero("Rencana Siklus Menu 2 Minggu", "Susun menu Senin–Jumat, validasi AKG & bahan pengganti.")


    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([1.1, 1.1, 1.4, 2])
        porsi = c1.selectbox("Kelompok Porsi", list(db.KELOMPOK_PORSI),
                             format_func=lambda x: db.PORSI_LABEL[x], key="siklus_porsi")
        minggu = c2.selectbox("Minggu Siklus", [1, 2], format_func=lambda x: f"Minggu ke-{x}", key="siklus_minggu")
        faktor = c3.number_input("Faktor Skala", 1.0, 3.0, 1.5, 0.1, key="faktor_skala",
                                help="Pengali gramasi saat menyalin Porsi Kecil ke Porsi Besar")
        if c4.button(":material/content_copy: Salin & Skalakan Porsi Kecil → Besar", width="stretch"):
            jumlah = db.salin_skala_porsi(faktor)
            st.success(f"{jumlah} sel menu Porsi Kecil disalin ke Porsi Besar (×{faktor}).")

    matriks = db.matriks_siklus(minggu, porsi)
    grid = pd.DataFrame([[matriks.get(h, {}).get(k, "—") for k in calc.KOMPONEN] for h in calc.HARI],
                        index=calc.HARI, columns=calc.KOMPONEN)
    st.markdown(f"##### Grid Menu — Minggu ke-{minggu} · {db.PORSI_LABEL[porsi]}")
    st.dataframe(grid, width="stretch")

    st.markdown("##### Validasi Kecukupan Gizi Harian")
    kolom = st.columns(5)
    for col, hari in zip(kolom, calc.HARI):
        rows, hasil = ringkasan(minggu, hari, porsi)
        if not rows:
            col.markdown(kpi(hari, "—", "belum diisi"), unsafe_allow_html=True)
            continue
        pct = hasil["persentase_akg"]["kalori_pct"]
        col.markdown(kpi(hari, f"{hasil['total_asupan']['kalori']:.0f}", "kkal",
                         badge(f"{pct:.0f}% AKG", calc.status_akg(pct))), unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown("#### Tambah / Ubah Komponen Menu")
        c1, c2, c3 = st.columns([1.2, 1.4, 1.6])
        hari = c1.selectbox("Hari", calc.HARI, key="edit_hari")
        komponen = c2.selectbox("Komponen", calc.KOMPONEN, key="edit_komponen")
        jenis = c3.radio("Sumber", ["Bahan TKPI", "Resep Komposit"], horizontal=True, key="edit_jenis")

        ref_id, label = None, ""
        if jenis == "Bahan TKPI":
            kata = st.text_input("Cari bahan TKPI", "", key="edit_kata",
                                 placeholder="Contoh: ayam, tempe, bayam…")
            hasil_cari = db.cari_bahan_pangan(kata.strip(), 50) if kata.strip() else []
            if hasil_cari:
                opsi = {f"{b['nama']} · {b['kalori']:.0f} kkal/100 g · BDD {b['bdd']:.0f}%": b["id"] for b in hasil_cari}
                label = st.selectbox("Pilih bahan", list(opsi), key="edit_bahan")
                ref_id = opsi[label]
            else:
                st.caption("Ketik kata kunci untuk mencari bahan pada database TKPI (1.100+ bahan).")
        else:
            daftar = db.ambil_resep_list()
            if daftar:
                opsi = {f"{r['nama']} · {r['komponen']} · {r['jumlah_bahan']} bahan": r["id"] for r in daftar}
                label = st.selectbox("Pilih resep komposit", list(opsi), key="edit_resep")
                ref_id = opsi[label]
            else:
                st.caption("Belum ada resep komposit. Tambahkan pada tab Resep Komposit di bawah.")

        c4, c5 = st.columns([1.4, 1.6])
        berat = c4.number_input("Berat kotor per porsi (g)", 1.0, 3000.0, 100.0, 5.0, key="edit_berat")
        if c5.button(":material/save: Simpan ke Grid", type="primary", width="stretch"):
            if ref_id:
                db.simpan_siklus(minggu, hari, komponen, porsi,
                                 "bahan" if jenis == "Bahan TKPI" else "resep", ref_id, berat)
                st.rerun()
            else:
                st.warning("Pilih bahan atau resep terlebih dahulu.")

        entri = db.ambil_siklus(minggu, hari, porsi)
        if entri:
            st.divider()
            c6, c7 = st.columns([4, 1])
            hapus_label = c6.selectbox(
                "Hapus entri menu",
                [f"{e['komponen']} — {e['nama']} ({e['berat_kotor']:.0f} g)" for e in entri], key="hapus_entri")
            if c7.button(":material/delete: Hapus", width="stretch"):
                db.hapus_siklus(entri[[f"{e['komponen']} — {e['nama']} ({e['berat_kotor']:.0f} g)"
                                       for e in entri].index(hapus_label)]["id"])
                st.rerun()

    with st.expander(":material/swap_horiz: Pencari Bahan Pengganti Otomatis (Non-AI)"):
        kata = st.text_input("Cari bahan yang akan diganti", "", key="ganti_kata")
        hasil_cari = db.cari_bahan_pangan(kata.strip(), 30) if kata.strip() else []
        if hasil_cari:
            opsi = {f"{b['nama']} · {b['kalori']:.0f} kkal · {b['protein']:.1f} g protein": b for b in hasil_cari}
            pilih = st.selectbox("Bahan asal", list(opsi), key="ganti_bahan")
            asal = opsi[pilih]
            saran = calc.cari_pengganti(asal, db.semua_bahan())
            st.caption("Kemiripan dihitung dari jarak ternormalisasi energi & protein per 100 g.")
            st.dataframe(pd.DataFrame([{
                "Alternatif": s["nama"], "Energi (kkal)": round(s["kalori"], 1),
                "Protein (g)": round(s["protein"], 1), "Lemak (g)": round(s["lemak"], 1),
                "KH (g)": round(s["karbohidrat"], 1), "BDD (%)": s["bdd"], "Skor Jarak": s["jarak"],
            } for s in saran]), width="stretch", hide_index=True)

    with st.expander(":material/restaurant_menu: Kelola Resep Komposit"):
        daftar = db.ambil_resep_list()
        if daftar:
            pilih = st.selectbox("Resep tersimpan", [r["nama"] for r in daftar], key="resep_pilih")
            resep = db.ambil_resep(next(r["id"] for r in daftar if r["nama"] == pilih))
            st.caption(resep["keterangan"] or "")
            st.dataframe(pd.DataFrame([{"Bahan": b["nama"], "Gram / Porsi": b["berat_kotor"],
                                        "Energi (kkal)": round(b["kalori"] * b["berat_kotor"] * (b["bdd"] or 100) / 10000, 1)}
                                       for b in resep["bahan"]]), width="stretch", hide_index=True)
            if st.button(":material/delete: Hapus resep ini", key="hapus_resep"):
                db.hapus_resep(resep["id"])
                st.rerun()
        st.divider()
        st.markdown("**Resep Baru**")
        c1, c2 = st.columns([2, 2])
        nama_resep = c1.text_input("Nama resep", "", key="resep_nama", placeholder="Contoh: Ayam Bumbu Kuning")
        komponen_resep = c2.selectbox("Komponen", calc.KOMPONEN, key="resep_komponen")
        ket = st.text_input("Keterangan (opsional)", "", key="resep_ket")

        draft = st.session_state.setdefault("draft_resep", [])
        c3, c4, c5 = st.columns([2.2, 1.2, 1.2])
        kata = c3.text_input("Cari bahan", "", key="resep_kata")
        hasil_cari = db.cari_bahan_pangan(kata.strip(), 30) if kata.strip() else []
        bahan_id = None
        if hasil_cari:
            opsi = {f"{b['nama']} · BDD {b['bdd']:.0f}%": b["id"] for b in hasil_cari}
            bahan_id = opsi[c3.selectbox("Bahan", list(opsi), key="resep_bahan")]
        gram = c4.number_input("Gram / porsi", 1.0, 3000.0, 50.0, 5.0, key="resep_gram")
        if c5.button(":material/add: Tambah bahan", width="stretch") and bahan_id:
            draft.append({"bahan_id": bahan_id, "nama": next(b["nama"] for b in hasil_cari if b["id"] == bahan_id),
                          "berat_kotor": gram})
            st.rerun()
        if draft:
            st.dataframe(pd.DataFrame([{"Bahan": d["nama"], "Gram": d["berat_kotor"]} for d in draft]),
                         width="stretch", hide_index=True)
            c6, c7 = st.columns([1, 1])
            if c6.button(":material/save: Simpan Resep", type="primary", width="stretch"):
                if not nama_resep.strip():
                    st.error("Nama resep wajib diisi.")
                else:
                    db.simpan_resep(nama_resep.strip(), komponen_resep, ket, draft)
                    st.session_state.draft_resep = []
                    st.rerun()
            if c7.button("Kosongkan draft", width="stretch"):
                st.session_state.draft_resep = []
                st.rerun()


# ---------------------------------------------------------------------------
# Halaman 2 — Hari ini (suhu makanan, suhu ruang, gizi & belanja)
# ---------------------------------------------------------------------------

def tab_suhu_makanan():
    hari, minggu = hari_minggu_ini()
    st.caption(f"Hari ini: {hari}, Minggu siklus ke-{minggu}. Makanan panas wajib ≥ 60 °C sampai diserahkan.")
    tgl = st.date_input("Tanggal pencatatan", date.today(), key="sm_tgl")

    with st.container(border=True):
        st.markdown("#### Input Pencatatan Suhu")
        c1, c2, c3 = st.columns(3)
        kloter = c1.text_input("Kloter", "Kloter 1", key="sm_kloter")
        komponen = c2.selectbox("Komponen menu", calc.KOMPONEN, key="sm_komponen")
        item = c3.text_input("Item menu", "", key="sm_item", placeholder="Contoh: Nasi putih + ayam")

        st.markdown("**1 · Proses masak**")
        a, b, c = st.columns([1, 1, 2])
        suhu_masak = a.number_input("Suhu (°C)", -20.0, 150.0, 85.0, 0.5, key="sm_suhu_masak")
        jam_masak = b.time_input("Jam", datetime.now().time(), key="sm_jam_masak")
        foto_masak = c.file_uploader("Foto termometer (proses masak)", type=["jpg", "jpeg", "png"], key="sm_foto_masak")

        st.markdown("**2 · Masuk ompreng**")
        a, b, c, d = st.columns([1, 1, 1.6, 1.6])
        suhu_ompreng = a.number_input("Suhu (°C) ", -20.0, 150.0, 65.0, 0.5, key="sm_suhu_ompreng")
        jam_ompreng = b.time_input("Jam ", datetime.now().time(), key="sm_jam_ompreng")
        foto_termo = c.file_uploader("Foto termometer (ompreng)", type=["jpg", "jpeg", "png"], key="sm_foto_termo")
        foto_ompreng = d.file_uploader("Foto ompreng", type=["jpg", "jpeg", "png"], key="sm_foto_ompreng")
        st.markdown(badge("Suhu ompreng sesuai (≥ 60 °C)", calc.status_suhu_makanan(suhu_ompreng))
                    if calc.status_suhu_makanan(suhu_ompreng)
                    else badge("Zona bahaya — di bawah 60 °C", False), unsafe_allow_html=True)

        if st.button(":material/save: Simpan Pencatatan Suhu Makanan", type="primary"):
            db.simpan_log_suhu_makanan(
                tgl.isoformat(), kloter, komponen, item, suhu_masak, jam_masak.strftime("%H:%M"),
                simpan_unggahan(foto_masak, "suhu"), suhu_ompreng, jam_ompreng.strftime("%H:%M"),
                simpan_unggahan(foto_termo, "suhu"), simpan_unggahan(foto_ompreng, "ompreng"))
            st.success("Pencatatan suhu makanan tersimpan.")
            st.rerun()

    rows = db.ambil_log_suhu_makanan(tgl.isoformat())
    st.markdown("#### Riwayat Pencatatan Hari Ini")
    if not rows:
        st.info("Belum ada pencatatan pada tanggal ini.")
        return
    st.dataframe(pd.DataFrame([{
        "Kloter": r["kloter"], "Komponen": r["komponen"], "Item": r["item_menu"],
        "Suhu Masak (°C)": r["suhu_masak"], "Jam": r["jam_masak"],
        "Suhu Ompreng (°C)": r["suhu_ompreng"], "Jam ": r["jam_ompreng"],
        "Status": "Sesuai" if r["suhu_ompreng"] is not None and calc.status_suhu_makanan(r["suhu_ompreng"])
        else "Zona Bahaya",
    } for r in rows]), width="stretch", hide_index=True)
    with st.expander(":material/delete: Hapus entri"):
        label = [f"#{r['id']} · {r['kloter']} · {r['komponen']} · {r['suhu_ompreng']} °C" for r in rows]
        pilih = st.selectbox("Entri", label, key="hapus_sm")
        if st.button("Hapus", key="hapus_sm_btn"):
            db.hapus_log_suhu_makanan(rows[label.index(pilih)]["id"])
            st.rerun()


def tab_suhu_ruang():
    st.caption("Dua sesi pengecekan per hari untuk 4 titik ukur standar.")
    c1, c2, c3 = st.columns(3)
    tgl = c1.date_input("Tanggal", date.today(), key="sr_tgl")
    sesi = c2.selectbox("Sesi", [1, 2], format_func=lambda s: f"Cek {s}", key="sr_sesi")
    jam = c3.time_input("Jam pengecekan", datetime.now().time(), key="sr_jam")

    lama = {r["titik"]: r for r in db.ambil_log_suhu_ruang(tgl.isoformat(), tgl.isoformat()) if r["sesi"] == sesi}
    entri = {}
    for titik, (bawah, atas) in calc.TITIK_RUANG.items():
        with st.container(border=True):
            st.markdown(f"**{titik}** · standar {'≤ ' + format(atas, 'g') if bawah <= -50 else format(bawah, 'g') + '–' + format(atas, 'g')} °C")
            a, b, c = st.columns([1, 1, 2])
            default = lama.get(titik, {}).get("suhu", (bawah if bawah > -50 else atas))
            suhu = a.number_input("Suhu (°C)", -40.0, 60.0, float(default), 0.5, key=f"sr_suhu_{titik}")
            j = b.time_input("Jam", datetime.now().time(), key=f"sr_jam_{titik}")
            foto = c.file_uploader("Foto termometer", type=["jpg", "jpeg", "png"], key=f"sr_foto_{titik}")
            st.markdown(badge("Sesuai standar", calc.status_suhu_ruang(titik, suhu))
                        if calc.status_suhu_ruang(titik, suhu) else badge("Melebihi batas", False),
                        unsafe_allow_html=True)
            entri[titik] = (suhu, simpan_unggahan(foto, "suhu") or lama.get(titik, {}).get("foto_path", ""),
                            j.strftime("%H:%M"))

    if st.button(":material/save: Simpan Suhu Ruang", type="primary"):
        db.simpan_log_suhu_ruang(tgl.isoformat(), sesi, jam.strftime("%H:%M"),
                                 {t: (v[0], v[1]) for t, v in entri.items()})
        st.success(f"Pengecekan Cek {sesi} tersimpan.")
        st.rerun()

    rows = db.ambil_log_suhu_ruang(tgl.isoformat(), tgl.isoformat())
    st.markdown("#### Riwayat Hari Ini")
    if not rows:
        st.info("Belum ada pencatatan suhu ruang pada tanggal ini.")
        return
    st.dataframe(pd.DataFrame([{
        "Sesi": f"Cek {r['sesi']}", "Titik": r["titik"], "Suhu (°C)": r["suhu"], "Jam": r["jam"],
        "Status": "Sesuai" if calc.status_suhu_ruang(r["titik"], r["suhu"]) else "Melebihi Batas",
    } for r in rows]), width="stretch", hide_index=True)
    with st.expander(":material/delete: Hapus entri"):
        label = [f"#{r['id']} · Cek {r['sesi']} · {r['titik']}" for r in rows]
        pilih = st.selectbox("Entri", label, key="hapus_sr")
        if st.button("Hapus", key="hapus_sr_btn"):
            db.hapus_log_suhu_ruang(rows[label.index(pilih)]["id"])
            st.rerun()


def tab_gizi_belanja():
    c1, c2, c3 = st.columns(3)
    minggu = c1.selectbox("Minggu Siklus", [1, 2], format_func=lambda x: f"Minggu ke-{x}", key="gz_minggu")
    hari = c2.selectbox("Hari", calc.HARI, key="gz_hari")
    porsi = c3.selectbox("Kelompok Porsi", list(db.KELOMPOK_PORSI),
                         format_func=lambda x: db.PORSI_LABEL[x], key="gz_porsi")

    rows, hasil = ringkasan(minggu, hari, porsi)
    if not rows:
        st.info("Menu hari ini belum diisi. Susun terlebih dahulu di halaman Rencana Siklus Menu.")
        return

    akg = hasil["persentase_akg"]
    kolom = st.columns(4)
    for col, (judul, kunci, satuan, nilai) in zip(kolom, (
        ("Energi", "kalori_pct", "kkal", hasil["total_asupan"]["kalori"]),
        ("Protein", "protein_pct", "g", hasil["total_asupan"]["protein"]),
        ("Lemak", "lemak_pct", "g", hasil["total_asupan"]["lemak"]),
        ("Karbohidrat", "karbo_pct", "g", hasil["total_asupan"]["karbo"]),
    )):
        pct = akg[kunci]
        col.markdown(kpi(judul, f"{nilai:.1f}", satuan, badge(f"{pct:.0f}% AKG", calc.status_akg(pct))),
                     unsafe_allow_html=True)

    st.markdown("#### Rincian Bahan & Gizi per Porsi")
    st.dataframe(pd.DataFrame([{
        "Komponen": r["komponen"], "Menu": r["menu"], "Bahan": r["nama"],
        "Berat Kotor (g)": r["berat_kotor_g"], "Berat Bersih (g)": r["berat_bersih_g"],
        "Energi (kkal)": r["kalori"], "Protein (g)": r["protein"],
        "Lemak (g)": r["lemak"], "KH (g)": r["karbo"],
    } for r in hasil["rincian_menu"]]), width="stretch", hide_index=True)

    with st.expander(":material/track_changes: Lampiran gizi mikro"):
        st.dataframe(pd.DataFrame([{
            "Bahan": r["nama"], **{calc.MIKRO_LABEL[k]: r[k] for k in calc.MIKRO_KEYS}
        } for r in hasil["rincian_menu"]]), width="stretch", hide_index=True)

    st.markdown("#### Kalkulator Belanja Massal")
    b1, b2 = st.columns(2)
    jumlah_pk = b1.number_input("Jumlah penerima — Porsi Kecil (PK)", 0, 10000, 100, 10)
    jumlah_pb = b2.number_input("Jumlah penerima — Porsi Besar (PB)", 0, 10000, 0, 10)
    rows_pk = db.ambil_menu_hari(minggu, hari, "kecil")
    rows_pb = db.ambil_menu_hari(minggu, hari, "besar")
    belanja = calc.belanja_massal(rows_pk, rows_pb, int(jumlah_pk), int(jumlah_pb))
    st.dataframe(pd.DataFrame(belanja).rename(columns={"bahan": "Bahan", "total_g": "Total (g)",
                                                       "kg_liter": "Total (kg/liter)"}),
                 width="stretch", hide_index=True)


def halaman_hari_ini():
    hero("Hari Ini", "Catat suhu masakan, suhu ruang, dan hitung gizi harian.")
    tab1, tab2, tab3 = st.tabs([":material/thermostat: Suhu Makanan", ":material/ac_unit: Suhu Ruang",
             ":material/calculate: Perhitungan Gizi"])
    with tab1:
        tab_suhu_makanan()
    with tab2:
        tab_suhu_ruang()
    with tab3:
        tab_gizi_belanja()


# ---------------------------------------------------------------------------
# Halaman 3 — Laporan A4: bilah kontrol + pratinjau lembar kertas di layar
# ---------------------------------------------------------------------------

MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
KEPALA_GIZI = ("Foto", "Makanan", "Gram Bersih (g)", "BDD (%)", "Berat Kotor (g)",
               "Energi (kkal)", "Protein (g)", "Lemak (g)", "Karbohidrat (g)", "Serat (g)")


def _e(nilai) -> str:
    return html.escape(str(nilai))


def _angka(nilai, fmt: str = "{:.1f}") -> str:
    return "-" if nilai is None else fmt.format(nilai)


def _uri(rel: str) -> str:
    path = db.path_media(rel)
    if not path:
        return ""
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def _img(rel: str, kelas: str) -> str:
    uri = _uri(rel)
    return f'<img class="{kelas}" src="{uri}">' if uri else ""


def _kop_html(profil: dict, judul: str, sub: str = "") -> str:
    yayasan = f"Mitra {profil['nama_yayasan']}" if profil.get("nama_yayasan") else ""
    sub_html = f'<div class="a4-sub">{_e(sub.upper())}</div>' if sub else ""
    return (
        f'<div class="a4-kop">{_img(profil.get("logo_kiri_path", ""), "a4-logo")}'
        f'<div class="a4-kop-teks"><b>BADAN GIZI NASIONAL</b><br>'
        f'<b>SATUAN PELAYANAN PEMENUHAN GIZI (SPPG)</b><br>'
        f'<span class="a4-unit">{_e((profil.get("nama_sppg") or "UNIT SPPG").upper())}</span><br>'
        f'<span class="a4-alamat">{_e(yayasan)}<br>{_e(profil.get("alamat_sppg", ""))}</span></div>'
        f'{_img(profil.get("logo_kanan_path", ""), "a4-logo")}</div>'
        f'<div class="a4-garis"></div><div class="a4-judul">{_e(judul.upper())}</div>{sub_html}'
    )


def _meta_html(kiri: list, kanan: list) -> str:
    def baris(daftar):
        isi = ""
        for label, nilai, tebal in daftar:
            kelas = ' class="tebal"' if tebal else ""
            isi += f"<div{kelas}>{_e(label)} : {_e(nilai)}</div>"
        return isi

    return f'<div class="a4-meta"><div>{baris(kiri)}</div><div class="a4-kanan">{baris(kanan)}</div></div>'


def _tabel_html(kepala, baris, kelas: str = "") -> str:
    th = "".join(f"<th>{_e(h)}</th>" for h in kepala)
    tr = "".join("<tr>" + "".join(f"<td>{_e(c)}</td>" for c in r) + "</tr>" for r in baris)
    return f'<table class="a4-tabel {kelas}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


def _lembar(isi: str) -> str:
    return f'<div class="a4-sheet">{isi}</div>'


def _pratinjau_gizi(tgl, minggu: int, hari: str, pk: int, pb: int, b3: int) -> str:
    profil = db.ambil_profil()
    hasil = {}
    for p in db.KELOMPOK_PORSI:
        rows = db.ambil_menu_hari(minggu, hari, p)
        target = db.target_dari_akg("Porsi Kecil (TK–SD 1–3)" if p == "kecil" else "Porsi Besar (SD 4–6–SMA)")
        hasil[p] = calc.analisis_lengkap(rows, target)

    def tabel_porsi(judul: str, kelompok: str, h: dict, foto_rel: str) -> str:
        rincian = h["rincian_menu"]
        n = len(rincian)
        foto = _img(foto_rel, "a4-foto") or "&mdash;"
        baris = [f'<tr class="a4-bar"><th colspan="{len(KEPALA_GIZI)}">{judul}</th></tr>',
                 '<tr class="a4-kolom">' + "".join(f"<th>{_e(k)}</th>" for k in KEPALA_GIZI) + "</tr>"]
        if not rincian:
            baris.append(f'<tr><td colspan="{len(KEPALA_GIZI)}">Belum ada menu pada porsi ini.</td></tr>')
        for i, r in enumerate(rincian):
            sel = [f'<td class="a4-sel-foto" rowspan="{n}">{foto}</td>'] if i == 0 else []
            sel.append(f'<td class="kiri">{_e(r["nama"])}</td>')
            sel += [f"<td>{r['berat_bersih_g']:.1f}</td>", f"<td>{r['bdd_pct']:.0f}</td>",
                    f"<td>{r['berat_kotor_g']:.1f}</td>", f"<td>{r['kalori']:.1f}</td>",
                    f"<td>{r['protein']:.1f}</td>", f"<td>{r['lemak']:.1f}</td>",
                    f"<td>{r['karbo']:.1f}</td>", f"<td>{r['serat']:.2f}</td>"]
            baris.append("<tr>" + "".join(sel) + "</tr>")
        if rincian:
            total, serat = h["total_asupan"], h["total_mikro"]["serat"]
            baris.append(
                '<tr class="a4-total"><td colspan="2">TOTAL</td>'
                f"<td>{sum(r['berat_bersih_g'] for r in rincian):.1f}</td><td>-</td>"
                f"<td>{sum(r['berat_kotor_g'] for r in rincian):.1f}</td>"
                f"<td>{total['kalori']:.1f}</td><td>{total['protein']:.1f}</td><td>{total['lemak']:.1f}</td>"
                f"<td>{total['karbo']:.1f}</td><td>{serat:.2f}</td></tr>")
            for label in db.KEBUTUHAN_AKG[kelompok]:
                kebutuhan = db.standar_akg(label) or {}
                persen = calc.persen_kecukupan(total, serat, kebutuhan)
                baris.append(f'<tr class="a4-kebutuhan"><td colspan="5" class="kiri">{_e(label)}</td>'
                             + "".join(f"<td>{kebutuhan.get(k, 0) or 0:g}</td>"
                                       for k in ("energi", "protein", "lemak", "karbo", "serat")) + "</tr>")
                baris.append('<tr class="a4-persen"><td colspan="5" class="kiri">% KECUKUPAN</td>'
                             + "".join(f"<td>{persen[k]:.1f}%</td>"
                                       for k in ("energi", "protein", "lemak", "karbo", "serat")) + "</tr>")
        return '<table class="a4-tabel a4-gizi">' + "".join(baris) + "</table>"

    menu = ", ".join(dict.fromkeys(
        r["menu"] for r in (hasil["kecil"]["rincian_menu"] or hasil["besar"]["rincian_menu"]))) or "-"
    isi = (
        _kop_html(profil, "Laporan Harian Kandungan Gizi Makanan")
        + _meta_html([("Hari, Tanggal", f"{hari}, {exporter.tanggal_id(tgl)}", False), ("Menu", menu, False)],
                     [("PK", pk, True), ("PB", pb, True), ("B3", b3, True), ("Total PM", pk + pb + b3, True)])
        + tabel_porsi("INFORMASI KANDUNGAN GIZI PORSI KECIL", "kecil", hasil["kecil"], db.ambil_foto_ompreng("PK"))
        + tabel_porsi("INFORMASI KANDUNGAN GIZI PORSI BESAR", "besar", hasil["besar"], db.ambil_foto_ompreng("PB"))
    )
    return _lembar(isi)


def _pratinjau_siklus(porsi: str, awal, akhir) -> str:
    profil = db.ambil_profil()
    isi = _kop_html(profil, "Siklus Menu", f"PERIODE · {exporter.tanggal_id(awal)} – {exporter.tanggal_id(akhir)}")
    isi += f'<div class="a4-catatan tebal">Kelompok sasaran: {_e(db.PORSI_LABEL[porsi])}</div>'
    for minggu, judul in ((1, "MINGGU PERTAMA"), (2, "MINGGU KEDUA")):
        matriks = db.matriks_siklus(minggu, porsi)
        data = [(k, *[matriks.get(h, {}).get(k, "—") for h in calc.HARI]) for k in calc.KOMPONEN]
        isi += f'<div class="a4-subjudul">{judul}</div>' + _tabel_html(["Komponen", *calc.HARI], data)
    return _lembar(isi)


def _pratinjau_suhu_masakan(tgl, pk: int, pb: int, b3: int) -> str:
    profil = db.ambil_profil()
    tgl_iso = tgl.isoformat()
    rows = sorted(db.ambil_log_suhu_makanan(tgl_iso), key=lambda r: (r["kloter"] or "", r["id"]))
    menu = ", ".join(dict.fromkeys(r["item_menu"] for r in rows if r["item_menu"])) or "-"
    isi = (
        _kop_html(profil, "Laporan Harian Rekapitulasi Suhu Makanan", "Proses Masak & Masakan Masuk Ompreng")
        + _meta_html([("Hari, Tanggal", f"{exporter._hari_id(tgl_iso)}, {exporter.tanggal_id(tgl)}", False),
                      ("Menu", menu, False)],
                     [("PK", pk, True), ("PB", pb, True), ("B3", b3, True), ("Total PM", pk + pb + b3, True)])
    )
    if not rows:
        return _lembar(isi + '<div class="a4-catatan">Belum ada data pencatatan suhu makanan pada tanggal tersebut.</div>')

    baris = ['<tr><th rowspan="2">Kloter</th><th rowspan="2">Kategori Menu</th><th rowspan="2">Item Menu</th>'
             '<th class="a4-biru" colspan="3">PROSES MASAK</th>'
             '<th class="a4-biru2" colspan="3">MASUK OMPRENG</th></tr>']
    baris.append("<tr>" + "".join(
        f'<th class="{"a4-biru" if i < 3 else "a4-biru2"}">{h}</th>'
        for i, h in enumerate(("Waktu", "Suhu (°C)", "Foto") * 2)) + "</tr>")

    i = 0
    while i < len(rows):
        j = i
        while j + 1 < len(rows) and (rows[j + 1]["kloter"] or "").strip() == (rows[i]["kloter"] or "").strip():
            j += 1
        for k in range(i, j + 1):
            r = rows[k]
            sel = [f'<td rowspan="{j - i + 1}" class="tebal">{_e(r["kloter"] or "-")}</td>'] if k == i else []
            sel.append(f'<td>{_e(r["komponen"] or "-")}</td><td class="kiri">{_e(r["item_menu"] or "-")}</td>')
            sel.append(f'<td>{_e(r["jam_masak"] or "-")}</td><td>{_angka(r["suhu_masak"])}</td>'
                       f'<td>{_img(r["foto_masak"], "a4-thumb") or "-"}</td>')
            ompreng = r["suhu_ompreng"]
            kelas = "" if ompreng is None or calc.status_suhu_makanan(ompreng) else ' class="a4-bahaya"'
            sel.append(f'<td>{_e(r["jam_ompreng"] or "-")}</td><td{kelas}>{_angka(ompreng)}</td>'
                       f'<td>{_img(r["foto_ompreng_termo"], "a4-thumb") or "-"}</td>')
            baris.append("<tr>" + "".join(sel) + "</tr>")
        i = j + 1

    isi += ('<table class="a4-tabel">' + "".join(baris) + "</table>"
            + '<div class="a4-catatan">Catatan: makanan panas wajib berada pada suhu ≥ 60 °C sampai '
              'diserahkan ke penerima manfaat.</div>')
    return _lembar(isi)


def _pratinjau_suhu_ruang(awal, akhir) -> str:
    profil = db.ambil_profil()
    rows = db.ambil_log_suhu_ruang(awal.isoformat(), akhir.isoformat())
    isi = (_kop_html(profil, "Diagram Pencatatan Suhu", " · ".join(exporter.NAMA_RUANG[t] for t in calc.TITIK_RUANG))
           + _meta_html([("Periode", f"{exporter.tanggal_id(awal)} – {exporter.tanggal_id(akhir)}", False)],
                        [("Tanggal", exporter.tanggal_id(date.today()), False)]))
    if not rows:
        return _lembar(isi + '<div class="a4-catatan">Belum ada data pencatatan suhu ruang pada periode tersebut.</div>')
    grafik = base64.b64encode(exporter._grafik_suhu_ruang(rows).getvalue()).decode()
    isi += f'<img class="a4-grafik" src="data:image/png;base64,{grafik}">'
    isi += ('<div class="a4-catatan">Rekapitulasi & lampiran foto termometer tercetak pada halaman '
            'berikutnya di dokumen Word.</div>')
    return _lembar(isi)


def _bilah_unduh(data, nama_file: str, pratinjau: str):
    st.download_button(":material/download: Unduh (.docx)", data=data, file_name=nama_file,
                       mime=MIME_DOCX, type="primary")
    st.markdown(pratinjau, unsafe_allow_html=True)


def halaman_laporan():
    hero("Laporan Resmi A4", "Atur periode, pratinjau lembar A4 di layar, lalu unduh dokumen Word siap tanda tangan.")
    jenis = st.radio("Jenis laporan", ["Kandungan Gizi Harian", "Siklus Menu 2 Minggu",
                                       "Suhu Masakan Harian", "Suhu Ruang per Periode"],
                     horizontal=True, key="lp_jenis")

    if jenis == "Kandungan Gizi Harian":
        with st.container(border=True):
            c = st.columns([1.05, 0.8, 0.85, 0.75, 0.75, 0.75])
            tgl = c[0].date_input("Tanggal", date.today(), key="lp_tgl")
            minggu = c[1].selectbox("Minggu", [1, 2], format_func=lambda x: f"Minggu {x}", key="lp_minggu")
            hari = c[2].selectbox("Hari", calc.HARI, key="lp_hari")
            pk = int(c[3].number_input("PK", 0, 10000, 100, 10, key="lp_pk"))
            pb = int(c[4].number_input("PB", 0, 10000, 0, 10, key="lp_pb"))
            b3 = int(c[5].number_input("B3", 0, 10000, 0, 10, key="lp_b3",
                                       help="Bumil, Busui, Balita"))
            o = st.columns(4)
            rincian = o[0].checkbox("Rincian Resep", True, key="lp_rincian")
            mikro = o[1].checkbox("Lampiran Gizi Mikro", True, key="lp_mikro")
            for i, (kode, label) in enumerate((("PK", "Foto ompreng PK"), ("PB", "Foto ompreng PB"))):
                berkas = o[2 + i].file_uploader(label, ["png", "jpg", "jpeg"], key=f"lp_foto_{kode.lower()}")
                if berkas and st.session_state.get(f"lp_foto_{kode}_id") != berkas.file_id:
                    db.simpan_foto_ompreng(kode, simpan_unggahan(berkas, "ompreng"))
                    st.session_state[f"lp_foto_{kode}_id"] = berkas.file_id
        data = exporter.laporan_gizi_harian(tgl, minggu, hari, pk, pb, b3, rincian, mikro)
        _bilah_unduh(data, f"Laporan_Gizi_{tgl}_{hari}.docx", _pratinjau_gizi(tgl, minggu, hari, pk, pb, b3))
    elif jenis == "Siklus Menu 2 Minggu":
        with st.container(border=True):
            c = st.columns(3)
            porsi = c[0].selectbox("Kelompok porsi", list(db.KELOMPOK_PORSI),
                                   format_func=lambda x: db.PORSI_LABEL[x], key="lp_siklus_porsi")
            awal = c[1].date_input("Periode awal", date.today(), key="lp_awal")
            akhir = c[2].date_input("Periode akhir", date.today() + timedelta(days=13), key="lp_akhir")
        data = exporter.laporan_siklus_menu(porsi, awal, akhir)
        _bilah_unduh(data, f"Laporan_Siklus_Menu_{porsi}.docx", _pratinjau_siklus(porsi, awal, akhir))
    elif jenis == "Suhu Masakan Harian":
        with st.container(border=True):
            c = st.columns(4)
            tgl = c[0].date_input("Tanggal", date.today(), key="lp_tgl_masak")
            pk = int(c[1].number_input("PK", 0, 10000, 100, 10, key="lp_sm_pk"))
            pb = int(c[2].number_input("PB", 0, 10000, 0, 10, key="lp_sm_pb"))
            b3 = int(c[3].number_input("B3", 0, 10000, 0, 10, key="lp_sm_b3"))
        data = exporter.laporan_suhu_masakan(tgl, pk, pb, b3)
        _bilah_unduh(data, f"Laporan_Suhu_Masakan_{tgl}.docx", _pratinjau_suhu_masakan(tgl, pk, pb, b3))
    else:
        with st.container(border=True):
            c = st.columns(2)
            awal = c[0].date_input("Dari tanggal", date.today() - timedelta(days=6), key="lp_awal_ruang")
            akhir = c[1].date_input("Sampai tanggal", date.today(), key="lp_akhir_ruang")
        if akhir < awal:
            st.warning("Tanggal akhir lebih awal dari tanggal mulai — periode ditukar otomatis.")
            awal, akhir = akhir, awal
        data = exporter.laporan_suhu_ruang(awal, akhir)
        _bilah_unduh(data, f"Laporan_Suhu_Ruang_{awal}_sd_{akhir}.docx",
                     _pratinjau_suhu_ruang(awal, akhir))


# ---------------------------------------------------------------------------
# Halaman 4 — Profil & pengaturan
# ---------------------------------------------------------------------------

def halaman_pengaturan():
    hero("Profil SPPG & Pengaturan", "Atur kop surat, standar AKG, database bahan & backup data.")
    tab1, tab2, tab3, tab4 = st.tabs([":material/apartment: Profil SPPG", ":material/track_changes: Standar AKG",
             ":material/database: Database Bahan", ":material/backup: Backup & Restore"])

    with tab1:
        profil = db.ambil_profil()
        with st.form("form_profil"):
            c1, c2 = st.columns(2)
            nama_yayasan = c1.text_input("Nama Yayasan", profil["nama_yayasan"])
            nama_sppg = c2.text_input("Nama SPPG", profil["nama_sppg"])
            alamat = st.text_area("Alamat SPPG", profil["alamat_sppg"], height=70)
            c3, c4 = st.columns(2)
            ahli = c3.text_input("Nama Ahli Gizi", profil["nama_ahli_gizi"])
            nip = c4.text_input("NIP Ahli Gizi", profil["nip_ahli_gizi"])
            kepala = st.text_input("Nama Kepala SPPG", profil["nama_kepala_sppg"])
            c5, c6 = st.columns(2)
            logo_kiri = c5.file_uploader("Logo kiri (instansi/BGN)", type=["png", "jpg", "jpeg"])
            logo_kanan = c6.file_uploader("Logo kanan (yayasan/dapur)", type=["png", "jpg", "jpeg"])
            for col, rel in ((c5, profil["logo_kiri_path"]), (c6, profil["logo_kanan_path"])):
                path = db.path_media(rel)
                if path:
                    col.image(str(path), width=90)
            if st.form_submit_button(":material/save: Simpan Profil", type="primary"):
                db.simpan_profil({
                    "nama_yayasan": nama_yayasan, "nama_sppg": nama_sppg, "alamat_sppg": alamat,
                    "nama_ahli_gizi": ahli, "nip_ahli_gizi": nip, "nama_kepala_sppg": kepala,
                    "logo_kiri_path": simpan_unggahan(logo_kiri, "logo") or profil["logo_kiri_path"],
                    "logo_kanan_path": simpan_unggahan(logo_kanan, "logo") or profil["logo_kanan_path"],
                })
                st.success("Profil SPPG tersimpan.")
                st.rerun()

    with tab2:
        st.caption("Acuan gizi per porsi makan (30–35% AKG harian). Nilai dapat disesuaikan.")
        df_akg = pd.DataFrame(db.ambil_standar_akg())[
            ["kelompok", "energi", "protein", "lemak", "karbo", "serat", "keterangan"]]
        edited = st.data_editor(df_akg, width="stretch", hide_index=True, disabled=["kelompok"],
                                column_config={"energi": st.column_config.NumberColumn("Energi (kkal)"),
                                               "protein": st.column_config.NumberColumn("Protein (g)"),
                                               "lemak": st.column_config.NumberColumn("Lemak (g)"),
                                               "karbo": st.column_config.NumberColumn("KH (g)"),
                                               "serat": st.column_config.NumberColumn("Serat (g)")},
                                key="editor_akg")
        if st.button(":material/save: Simpan Standar AKG", type="primary"):
            for _, r in edited.iterrows():
                db.simpan_standar_akg(r["kelompok"], float(r["energi"]), float(r["protein"]),
                                      float(r["lemak"]), float(r["karbo"]), r["keterangan"] or "",
                                      float(r["serat"] or 0))
            st.success("Standar AKG diperbarui.")

    with tab3:
        kata = st.text_input("Cari bahan", "", key="db_kata", placeholder="Kosongkan untuk menampilkan semua")
        df_db = db.daftar_bahan_editor(kata.strip())
        st.caption(f"{len(df_db)} bahan pangan.")
        edited = st.data_editor(df_db, width="stretch", hide_index=True, disabled=["id"],
                                key="editor_bahan",
                                column_config={"nama": st.column_config.TextColumn("Nama Bahan", required=True),
                                               "bdd": st.column_config.NumberColumn("% BDD", min_value=1.0, max_value=100.0)})
        if st.button(":material/save: Simpan Perubahan Bahan", type="primary"):
            for _, r in edited.iterrows():
                db.update_bahan_pangan(int(r["id"]), r["nama"], float(r["kalori"]), float(r["protein"]),
                                       float(r["lemak"]), float(r["karbohidrat"]), float(r["bdd"]))
            st.success("Perubahan bahan pangan disimpan.")
            st.rerun()

        st.divider()
        with st.form("form_bahan_baru", clear_on_submit=True):
            st.markdown("**Tambah bahan baru**")
            c1, c2, c3 = st.columns(3)
            nama = c1.text_input("Nama bahan *")
            kalori = c2.number_input("Energi (kkal/100 g)", 0.0, 1000.0, 0.0, 1.0)
            protein = c3.number_input("Protein (g/100 g)", 0.0, 100.0, 0.0, 0.1)
            c4, c5, c6 = st.columns(3)
            lemak = c4.number_input("Lemak (g/100 g)", 0.0, 100.0, 0.0, 0.1)
            karbo = c5.number_input("KH (g/100 g)", 0.0, 100.0, 0.0, 0.1)
            bdd = c6.number_input("% BDD", 1.0, 100.0, 100.0, 1.0)
            if st.form_submit_button(":material/add: Simpan Bahan", type="primary"):
                if nama.strip():
                    db.tambah_bahan_custom(nama.strip(), kalori, protein, lemak, karbo, bdd)
                    st.success(f"{nama} ditambahkan.")
                    st.rerun()
                else:
                    st.error("Nama bahan wajib diisi.")

    with tab4:
        st.download_button(":material/download: Unduh cadangan nutriscale.db", data=db.baca_db_bytes(),
                           file_name=f"nutriscale_backup_{date.today()}.db", mime="application/octet-stream")
        berkas = st.file_uploader("Pulihkan dari file .db", type=["db", "sqlite", "sqlite3"])
        if berkas and st.button(":material/warning: Pulihkan Database", type="primary"):
            if db.pulihkan_db(berkas.getvalue()):
                st.success("Database dipulihkan.")
                st.rerun()
            else:
                st.error("File bukan database SQLite NutriScale yang valid.")


# ---------------------------------------------------------------------------
# Halaman Asisten AI — RAG gizi/pedoman + input otomatis via chat
# ---------------------------------------------------------------------------

def widget_asisten_ai():
    """Chat AI mengambang (gaya landing page) — tombol chat di kanan bawah, tampil di semua halaman."""
    chat = st.session_state.setdefault("ai_chat", [])
    buka = st.session_state.setdefault("ai_open", False)

    def kirim(teks: str):
        chat.append({"role": "user", "content": teks})
        with st.spinner("Asisten AI sedang berpikir…"):
            hasil = ai_agent.tanya(teks)
        if hasil["tool"]:
            st.session_state["ai_pending"] = hasil["tool"]
            chat.append({"role": "assistant",
                         "content": f"Perintah `{hasil['tool']['tool']}` terdeteksi — periksa pratinjau "
                                    "parameter lalu klik **Konfirmasi & Simpan**."})
        else:
            chat.append({"role": "assistant", "content": hasil["jawaban"],
                         "engine": hasil.get("engine", ""), "detail": hasil.get("detail", "")})

    if buka:
        with st.container(key="ai_float_panel"):
            c_head, c_close = st.columns([5, 1], vertical_alignment="center", gap="small")
            c_head.markdown(
                '<div class="ai-panel-title"><span class="ai-panel-dot"></span>Nutriscale AI Assistant</div>'
                '<div class="ai-panel-sub">Custom SLM · TKPI &amp; Pedoman SPPG</div>',
                unsafe_allow_html=True,
            )
            if c_close.button("✕", key="ai_close", help="Tutup chat"):
                st.session_state["ai_open"] = False
                st.rerun()

            with st.container(key="ai_float_msgs"):
                if not chat:
                    st.markdown(
                        '<div class="ai-greet">Halo! Saya asisten AI <strong>Nutriscale SPPG</strong>. '
                        'Tanyakan kandungan gizi bahan pangan TKPI, batas suhu aman SPPG, atau cara '
                        'penggunaan aplikasi.</div>',
                        unsafe_allow_html=True,
                    )
                for m in chat:
                    with st.chat_message(m["role"]):
                        st.markdown(m["content"])
                        if m["role"] == "assistant" and m.get("engine"):
                            st.caption(f"Engine: {m['engine']}" +
                                       (f" · {m['detail']}" if m.get("detail") else ""))

                pending = st.session_state.get("ai_pending")
                if pending:
                    ok, pesan, aksi = ai_agent.validasi_tool(pending)
                    st.markdown(f"**Pratinjau perintah · `{pending['tool']}`**")
                    st.json(aksi if ok else pending.get("args"))
                    if ok:
                        st.success(pesan)
                    else:
                        st.error(pesan)
                    c1, c2 = st.columns(2)
                    if c1.button(":material/save: Konfirmasi & Simpan", type="primary",
                                 disabled=not ok, width="stretch", key="ai_confirm"):
                        berhasil, hasil = ai_agent.eksekusi_tool(pending)
                        st.session_state["ai_pending"] = None
                        chat.append({"role": "assistant",
                                     "content": ("✅ " if berhasil else "⚠️ ") + hasil})
                        st.rerun()
                    if c2.button("Batalkan", width="stretch", key="ai_cancel"):
                        st.session_state["ai_pending"] = None
                        chat.append({"role": "assistant",
                                     "content": "Dibatalkan — tidak ada data yang ditulis."})
                        st.rerun()

            kolom = st.columns(3)
            saran = (
                ("Suhu Aman", "Berapa batas suhu aman ompreng dan freezer SPPG?"),
                ("Gizi Tempe", "Berapa gizi 100g tempe?"),
                ("4 Laporan", "Apa saja 4 laporan Word A4 di Nutriscale?"),
            )
            for i, (col, (label, teks)) in enumerate(zip(kolom, saran), 1):
                if col.button(label, key=f"ai_chip_{i}", width="stretch"):
                    kirim(teks)
                    st.rerun()

            with st.form("ai_chat_form", clear_on_submit=True):
                c1, c2 = st.columns([4.2, 1.2])
                teks = c1.text_input("Pertanyaan atau perintah", label_visibility="collapsed",
                                     placeholder="Tulis pertanyaan gizi atau perintah input menu/suhu…")
                kirim_btn = c2.form_submit_button("Kirim", width="stretch")
            if kirim_btn and teks.strip():
                kirim(teks.strip())
                st.rerun()

            if chat and st.button("Bersihkan riwayat", key="ai_reset"):
                st.session_state["ai_chat"] = []
                st.session_state["ai_pending"] = None
                st.rerun()

    if st.button("✕ Tutup Asisten AI" if buka else ":material/smart_toy: Tanya Nutriscale AI",
                 key="ai_fab", type="primary"):
        st.session_state["ai_open"] = not buka
        st.rerun()


# ---------------------------------------------------------------------------
# Navigasi
# ---------------------------------------------------------------------------

profil_aktif = db.ambil_profil()
nama_unit = profil_aktif.get("nama_sppg") or "UNIT DAPUR SPPG"

with st.sidebar:
    c_logo, c_txt = st.columns([1, 2.8])
    with c_logo:
        st.image(str(LOGO_PNG), width=46)
    with c_txt:
        st.markdown(
            f"""
            <div style="padding-top: 2px;">
                <div style="font-size: 20px; font-weight: 800; color: #1F2937; line-height: 1.1;">Nutriscale</div>
                <div style="font-size: 9.5px; font-weight: 800; color: #E11D48; letter-spacing: 0.4px; margin-top: 3px;">SPPG NUTRITION WORKMATE</div>
                <div style="font-size: 11px; font-weight: 600; color: #6B7280; margin-top: 1px;">{nama_unit}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<hr style='margin: 12px 0 12px 0; border-color: #EAE4E8;'>", unsafe_allow_html=True)

    menu_opsi = [
        ":material/calendar_month: Rencana",
        ":material/home: Hari ini",
        ":material/history: Riwayat",
        ":material/description: Laporan",
        ":material/nutrition: Pangan",
    ]
    pilihan = st.radio("Navigasi", menu_opsi, label_visibility="collapsed")

    # Jika user mengklik menu sidebar, tutup mode pengaturan agar kembali ke halaman utama
    if st.session_state.get("last_menu") != pilihan:
        st.session_state["buka_pengaturan"] = False
        st.session_state["last_menu"] = pilihan

    st.markdown(
        f"""
        <div class="sidebar-info-card">
            <div style="font-size: 10px; font-weight: 800; color: #E11D48; letter-spacing: 0.5px;">● NUTRISCALE PRO</div>
            <div style="font-size: 12px; font-weight: 700; color: #1F2937; margin-top: 2px;">Database TKPI & Standar AKG</div>
            <div style="font-size: 10.5px; color: #6B7280; margin-top: 2px;">Mode Offline & Laporan Siap Cetak A4</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

if st.session_state.get("buka_pengaturan"):
    halaman_pengaturan()
elif "Rencana" in pilihan:
    halaman_siklus()
elif "Hari ini" in pilihan:
    halaman_hari_ini()
elif "Riwayat" in pilihan:
    # Menampilkan tab riwayat suhu & evaluasi harian
    halaman_hari_ini()
elif "Laporan" in pilihan:
    halaman_laporan()
elif "Pangan" in pilihan:
    # Membuka halaman pengaturan/database pangan
    halaman_pengaturan()

widget_asisten_ai()

st.markdown(
    '<div class="app-footer">Nutriscale SPPG · Dikembangkan untuk Ahli Gizi SPPG · '
    '<a href="https://github.com" target="_blank">@rayrachman</a></div>',
    unsafe_allow_html=True,
)

